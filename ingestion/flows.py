from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import psycopg2
import requests
from dotenv import load_dotenv
from prefect import flow, get_run_logger
from psycopg2.extras import Json

from ingestion.adzuna_client import AdzunaClient, AdzunaConfig
from ingestion.arbeitnow_client import ArbeitnowClient, ArbeitnowConfig
from ingestion.dedupe import dedupe_with_metrics
from ingestion.remotive_client import RemotiveClient, RemotiveConfig
from ingestion.remoteok_client import RemoteOKClient, RemoteOKConfig

REQUIRED_FIELDS = ("title", "company", "description", "location", "posted_date", "source", "raw_id")


def _as_non_empty(value: Any) -> str:
    return str(value or "").strip()


def _ensure_tables(cursor: psycopg2.extensions.cursor) -> None:
    cursor.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS raw_postings (
            id BIGSERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            posted_date TEXT NOT NULL,
            source TEXT NOT NULL,
            raw_id TEXT NOT NULL,
            raw_payload JSONB NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (source, raw_id)
        );
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS ingestion_runs (
            id BIGSERIAL PRIMARY KEY,
            run_started_at TIMESTAMPTZ NOT NULL,
            run_finished_at TIMESTAMPTZ NOT NULL,
            query TEXT NOT NULL,
            location_filter TEXT NOT NULL,
            fetched_count INTEGER NOT NULL,
            deduped_count INTEGER NOT NULL,
            duplicate_count INTEGER NOT NULL,
            dedupe_rate NUMERIC(8,6) NOT NULL,
            null_rate NUMERIC(8,6) NOT NULL,
            empty_description_rate NUMERIC(8,6) NOT NULL,
            source_failures JSONB NOT NULL,
            status TEXT NOT NULL,
            failure_message TEXT NOT NULL DEFAULT ''
        );
        """
    )


def _fetch_source_postings(
    query: str,
    location: str,
    country: str,
    adzuna_pages: int,
    timeout_seconds: int,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    logger = get_run_logger()
    failures: list[dict[str, str]] = []
    postings: list[dict[str, Any]] = []

    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    if app_id and app_key:
        adzuna_client = AdzunaClient(
            AdzunaConfig(
                app_id=app_id,
                app_key=app_key,
                country=country,
                timeout_seconds=timeout_seconds,
            )
        )
        try:
            for page in range(1, adzuna_pages + 1):
                postings.extend(
                    adzuna_client.fetch_jobs(
                        query=query,
                        location=location or None,
                        page=page,
                        results_per_page=50,
                    )
                )
            logger.info("Fetched %s rows from Adzuna.", len([row for row in postings if row.get("source") == "adzuna"]))
        except requests.RequestException as exc:
            failures.append({"source": "adzuna", "error": str(exc)})
            logger.error("Adzuna fetch failed: %s", exc)
    else:
        failures.append({"source": "adzuna", "error": "ADZUNA_APP_ID / ADZUNA_APP_KEY not set"})
        logger.warning("Skipping Adzuna because credentials are missing.")

    remoteok_client = RemoteOKClient(RemoteOKConfig(timeout_seconds=timeout_seconds))
    try:
        remote_rows = remoteok_client.fetch_jobs()
        postings.extend(remote_rows)
        logger.info("Fetched %s rows from RemoteOK.", len(remote_rows))
    except requests.RequestException as exc:
        failures.append({"source": "remoteok", "error": str(exc)})
        logger.error("RemoteOK fetch failed: %s", exc)

    remotive_client = RemotiveClient(RemotiveConfig(timeout_seconds=timeout_seconds))
    try:
        remotive_rows = remotive_client.fetch_jobs(query)
        postings.extend(remotive_rows)
        logger.info("Fetched %s rows from Remotive.", len(remotive_rows))
    except (requests.RequestException, ValueError) as exc:
        failures.append({"source": "remotive", "error": str(exc)})
        logger.error("Remotive fetch failed: %s", exc)

    arbeitnow_client = ArbeitnowClient(ArbeitnowConfig(timeout_seconds=timeout_seconds))
    try:
        arbeitnow_rows = arbeitnow_client.fetch_jobs(query)
        postings.extend(arbeitnow_rows)
        logger.info("Fetched %s rows from Arbeitnow.", len(arbeitnow_rows))
    except (requests.RequestException, ValueError) as exc:
        failures.append({"source": "arbeitnow", "error": str(exc)})
        logger.error("Arbeitnow fetch failed: %s", exc)

    return postings, failures


def _calculate_quality_metrics(
    fetched_count: int,
    deduped_rows: list[dict[str, Any]],
    duplicate_count: int,
) -> dict[str, float]:
    deduped_count = len(deduped_rows)
    if deduped_count == 0:
        return {"dedupe_rate": 1.0, "null_rate": 1.0, "empty_description_rate": 1.0}

    null_violations = 0
    empty_description_count = 0
    for row in deduped_rows:
        if any(not _as_non_empty(row.get(field)) for field in REQUIRED_FIELDS):
            null_violations += 1
        if not _as_non_empty(row.get("description")):
            empty_description_count += 1

    dedupe_rate = duplicate_count / fetched_count if fetched_count else 0.0
    null_rate = null_violations / deduped_count
    empty_description_rate = empty_description_count / deduped_count
    return {
        "dedupe_rate": dedupe_rate,
        "null_rate": null_rate,
        "empty_description_rate": empty_description_rate,
    }


def _validate_quality_thresholds(metrics: dict[str, float]) -> None:
    max_null_rate = float(os.getenv("MAX_NULL_RATE", "0.20"))
    max_empty_description_rate = float(os.getenv("MAX_EMPTY_DESCRIPTION_RATE", "0.35"))
    max_duplicate_rate = float(os.getenv("MAX_DUPLICATE_RATE", "0.90"))

    violations: list[str] = []
    if metrics["null_rate"] > max_null_rate:
        violations.append(f"null_rate={metrics['null_rate']:.3f} exceeds {max_null_rate:.3f}")
    if metrics["empty_description_rate"] > max_empty_description_rate:
        violations.append(
            f"empty_description_rate={metrics['empty_description_rate']:.3f} exceeds {max_empty_description_rate:.3f}"
        )
    if metrics["dedupe_rate"] > max_duplicate_rate:
        violations.append(f"dedupe_rate={metrics['dedupe_rate']:.3f} exceeds {max_duplicate_rate:.3f}")

    if violations:
        raise ValueError("Data quality gate failed: " + "; ".join(violations))


def _persist_postings(cursor: psycopg2.extensions.cursor, rows: list[dict[str, Any]]) -> None:
    cursor.executemany(
        """
        INSERT INTO raw_postings (
            title, company, description, location, posted_date, source, raw_id, raw_payload
        )
        VALUES (%(title)s, %(company)s, %(description)s, %(location)s, %(posted_date)s, %(source)s, %(raw_id)s, %(raw_payload)s)
        ON CONFLICT (source, raw_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            company = EXCLUDED.company,
            description = EXCLUDED.description,
            location = EXCLUDED.location,
            posted_date = EXCLUDED.posted_date,
            raw_payload = EXCLUDED.raw_payload,
            ingested_at = NOW();
        """,
        rows,
    )


def _log_ingestion_run(
    cursor: psycopg2.extensions.cursor,
    *,
    run_started_at: datetime,
    run_finished_at: datetime,
    query: str,
    location_filter: str,
    fetched_count: int,
    deduped_count: int,
    duplicate_count: int,
    dedupe_rate: float,
    null_rate: float,
    empty_description_rate: float,
    source_failures: list[dict[str, str]],
    status: str,
    failure_message: str = "",
) -> None:
    cursor.execute(
        """
        INSERT INTO ingestion_runs (
            run_started_at, run_finished_at, query, location_filter,
            fetched_count, deduped_count, duplicate_count,
            dedupe_rate, null_rate, empty_description_rate,
            source_failures, status, failure_message
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
        """,
        (
            run_started_at,
            run_finished_at,
            query,
            location_filter,
            fetched_count,
            deduped_count,
            duplicate_count,
            Decimal(str(dedupe_rate)),
            Decimal(str(null_rate)),
            Decimal(str(empty_description_rate)),
            Json(source_failures),
            status,
            failure_message,
        ),
    )


@flow(name="job-market-pulse-daily-ingestion")
def daily_ingestion(
    query: str = "data engineer",
    location: str = "",
    country: str = "gb",
    adzuna_pages: int = 1,
    similarity_threshold: float = 0.72,
) -> dict[str, Any]:
    load_dotenv()
    logger = get_run_logger()

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL is required.")

    timeout_seconds = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "20"))
    run_started_at = datetime.now(UTC)

    fetched_rows, source_failures = _fetch_source_postings(
        query=query,
        location=location,
        country=country,
        adzuna_pages=adzuna_pages,
        timeout_seconds=timeout_seconds,
    )
    deduped_rows: list[dict[str, Any]] = []
    duplicate_count = 0
    metrics = {"dedupe_rate": 0.0, "null_rate": 0.0, "empty_description_rate": 0.0}
    status = "succeeded"
    failure_message = ""
    if not fetched_rows:
        status = "failed"
        failure_message = "No postings fetched from any source."
    else:
        deduped_rows, duplicate_count = dedupe_with_metrics(
            fetched_rows,
            similarity_threshold=similarity_threshold,
        )
        metrics = _calculate_quality_metrics(
            fetched_count=len(fetched_rows),
            deduped_rows=deduped_rows,
            duplicate_count=duplicate_count,
        )
        try:
            _validate_quality_thresholds(metrics)
        except ValueError as exc:
            status = "failed"
            failure_message = str(exc)

    run_finished_at = datetime.now(UTC)

    with psycopg2.connect(database_url) as conn:
        with conn.cursor() as cur:
            _ensure_tables(cur)
            if status == "succeeded":
                rows_to_insert = [
                    {
                        "title": _as_non_empty(row.get("title")),
                        "company": _as_non_empty(row.get("company")),
                        "description": _as_non_empty(row.get("description")),
                        "location": _as_non_empty(row.get("location")),
                        "posted_date": _as_non_empty(row.get("posted_date")),
                        "source": _as_non_empty(row.get("source")),
                        "raw_id": _as_non_empty(row.get("raw_id")),
                        "raw_payload": Json(row.get("raw") or {}),
                    }
                    for row in deduped_rows
                ]
                _persist_postings(cur, rows_to_insert)

            _log_ingestion_run(
                cur,
                run_started_at=run_started_at,
                run_finished_at=run_finished_at,
                query=query,
                location_filter=location,
                fetched_count=len(fetched_rows),
                deduped_count=len(deduped_rows),
                duplicate_count=duplicate_count,
                dedupe_rate=metrics["dedupe_rate"],
                null_rate=metrics["null_rate"],
                empty_description_rate=metrics["empty_description_rate"],
                source_failures=source_failures,
                status=status,
                failure_message=failure_message,
            )
        conn.commit()

    summary = {
        "status": status,
        "query": query,
        "location_filter": location,
        "fetched_count": len(fetched_rows),
        "deduped_count": len(deduped_rows),
        "duplicate_count": duplicate_count,
        "dedupe_rate": round(metrics["dedupe_rate"], 4),
        "null_rate": round(metrics["null_rate"], 4),
        "empty_description_rate": round(metrics["empty_description_rate"], 4),
        "source_failures": source_failures,
        "run_started_at": run_started_at.isoformat(),
        "run_finished_at": run_finished_at.isoformat(),
    }
    logger.info("Ingestion run summary: %s", summary)

    if status != "succeeded":
        raise ValueError(failure_message)
    return summary


if __name__ == "__main__":
    print(daily_ingestion())
