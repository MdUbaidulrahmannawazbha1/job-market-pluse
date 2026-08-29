from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from pydantic import ValidationError

from extraction.llm_client import GroqConfig, GroqLLMClient, LLMClient
from extraction.schema import ExtractedJobPosting

try:
    from prefect import flow, get_run_logger
except ModuleNotFoundError:
    def flow(*args: Any, **kwargs: Any):  # type: ignore[misc]
        def decorator(func: Any) -> Any:
            return func

        return decorator

    class _FallbackLogger:
        def info(self, message: str, *args: Any) -> None:
            return None

    def get_run_logger() -> _FallbackLogger:  # type: ignore[misc]
        return _FallbackLogger()

CONTACT_FIELDS = ("recruiter_name", "contact_email", "company_name", "company_size_hint")

SYSTEM_PROMPT = """You extract structured fields from job postings.
Return valid JSON only.
Never infer recruiter/contact details. Extract recruiter_name, contact_email, company_name, company_size_hint only when literal text exists.
If a contact/recruiter/company field is not explicitly present in the posting text, set it to null.
"""


@dataclass
class ExtractionResult:
    status: str
    extracted: dict[str, Any] | None
    error: str | None


def _normalize_nullable(value: Any) -> str | None:
    normalized = str(value or "").strip()
    return normalized if normalized else None


def _validate_contact_traceability(extracted: ExtractedJobPosting, source_text: str) -> None:
    source_lower = source_text.lower()
    for field_name in CONTACT_FIELDS:
        field_value = getattr(extracted, field_name)
        if field_value is None:
            continue
        candidate = field_value.strip().lower()
        if candidate and candidate not in source_lower:
            raise ValueError(
                f"{field_name} value '{field_value}' is not traceable to a literal substring in source posting text"
            )


def _build_user_prompt(job_posting: dict[str, Any]) -> str:
    schema_json = json.dumps(ExtractedJobPosting.model_json_schema(), ensure_ascii=False)
    return (
        "Extract this posting into the target schema.\n"
        "Return strict JSON that matches the schema exactly.\n"
        "For contact/recruiter fields, do not guess. Use null unless exact text is present.\n"
        f"Schema:\n{schema_json}\n\n"
        f"Posting:\n{json.dumps(job_posting, ensure_ascii=False)}"
    )


def extract_structured_fields(
    job_posting: dict[str, Any],
    llm_client: LLMClient,
    max_attempts: int = 2,
) -> ExtractionResult:
    source_text = " ".join(
        [
            str(job_posting.get("title") or ""),
            str(job_posting.get("description") or ""),
            str(job_posting.get("company") or ""),
            str(job_posting.get("location") or ""),
            str(job_posting.get("raw") or ""),
        ]
    )
    user_prompt = _build_user_prompt(job_posting)
    last_error = "unknown extraction error"

    for _ in range(max_attempts):
        try:
            raw_json = llm_client.generate_json(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
            extracted = ExtractedJobPosting.model_validate_json(raw_json)
            _validate_contact_traceability(extracted, source_text=source_text)
            return ExtractionResult(status="succeeded", extracted=extracted.model_dump(), error=None)
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            last_error = str(exc)
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            break

    return ExtractionResult(status="failed", extracted=None, error=last_error)


def _ensure_structured_table(cursor: Any) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS postings_structured (
            id BIGSERIAL PRIMARY KEY,
            raw_posting_id BIGINT NOT NULL REFERENCES raw_postings(id),
            extraction_run_id UUID NOT NULL,
            status TEXT NOT NULL,
            extracted_payload JSONB,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (raw_posting_id, extraction_run_id)
        );
        """
    )


def _fetch_raw_rows(cursor: Any, limit: int) -> list[tuple[Any, ...]]:
    cursor.execute(
        """
        SELECT rp.id, rp.title, rp.company, rp.description, rp.location, rp.posted_date, rp.source, rp.raw_id, rp.raw_payload
        FROM raw_postings rp
        ORDER BY rp.ingested_at DESC
        LIMIT %s;
        """,
        (limit,),
    )
    return cursor.fetchall()


@flow(name="job-market-pulse-structured-extraction")
def run_structured_extraction(limit: int = 100) -> dict[str, Any]:
    import psycopg2
    from psycopg2.extras import Json

    load_dotenv()
    logger = get_run_logger()

    database_url = os.getenv("DATABASE_URL")
    groq_api_key = os.getenv("GROQ_API_KEY")
    groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    if not database_url:
        raise ValueError("DATABASE_URL is required")
    if not groq_api_key:
        raise ValueError("GROQ_API_KEY is required")

    llm_client = GroqLLMClient(GroqConfig(api_key=groq_api_key, model=groq_model))
    extraction_run_id = uuid4()
    started_at = datetime.now(UTC)

    succeeded = 0
    failed = 0
    with psycopg2.connect(database_url) as conn:
        with conn.cursor() as cur:
            _ensure_structured_table(cur)
            raw_rows = _fetch_raw_rows(cur, limit=limit)
            for row in raw_rows:
                raw_posting_id, title, company, description, location, posted_date, source, raw_id, raw_payload = row
                job_posting = {
                    "title": title,
                    "company": company,
                    "description": description,
                    "location": location,
                    "posted_date": posted_date,
                    "source": source,
                    "raw_id": raw_id,
                    "raw": raw_payload,
                }
                result = extract_structured_fields(job_posting=job_posting, llm_client=llm_client)
                if result.status == "succeeded":
                    succeeded += 1
                else:
                    failed += 1

                cur.execute(
                    """
                    INSERT INTO postings_structured (raw_posting_id, extraction_run_id, status, extracted_payload, error_message)
                    VALUES (%s, %s, %s, %s, %s);
                    """,
                    (
                        raw_posting_id,
                        str(extraction_run_id),
                        result.status,
                        Json(result.extracted) if result.extracted is not None else None,
                        _normalize_nullable(result.error),
                    ),
                )
        conn.commit()

    summary = {
        "extraction_run_id": str(extraction_run_id),
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "attempted": succeeded + failed,
        "succeeded": succeeded,
        "failed": failed,
    }
    logger.info("Structured extraction summary: %s", summary)
    return summary


if __name__ == "__main__":
    print(run_structured_extraction())
