from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from analytics.mlflow_tracking import log_metrics
from extraction.extractor import extract_structured_fields
from extraction.llm_client import GroqConfig, GroqLLMClient, LLMClient
from extraction.schema import ExtractedJobPosting

LIST_FIELDS = ("skills", "tech_stack", "requirements", "benefits")
SCALAR_FIELDS = (
    "seniority",
    "location",
    "role_category",
    "full_description",
    "application_link",
    "employment_type",
    "remote_policy",
    "recruiter_name",
    "contact_email",
    "company_name",
    "company_size_hint",
)
CONTACT_FIELDS = ("recruiter_name", "contact_email", "company_name", "company_size_hint")


def _normalize_scalar(value: Any) -> str | None:
    normalized = str(value or "").strip().lower()
    return normalized if normalized else None


def _normalize_list(values: list[Any]) -> set[str]:
    return {_normalize_scalar(item) for item in values if _normalize_scalar(item)}  # type: ignore[arg-type]


def _safe_divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _score_field_level(golden: dict[str, Any], predicted: dict[str, Any]) -> dict[str, float]:
    tp = 0.0
    fp = 0.0
    fn = 0.0

    for field in LIST_FIELDS:
        gold = _normalize_list(golden.get(field, []))
        pred = _normalize_list(predicted.get(field, []))
        tp += len(gold & pred)
        fp += len(pred - gold)
        fn += len(gold - pred)

    for field in SCALAR_FIELDS:
        gold_value = _normalize_scalar(golden.get(field))
        pred_value = _normalize_scalar(predicted.get(field))
        if gold_value is None and pred_value is None:
            continue
        if gold_value is not None and pred_value == gold_value:
            tp += 1
        elif gold_value is None and pred_value is not None:
            fp += 1
        elif gold_value is not None and pred_value is None:
            fn += 1
        else:
            fp += 1
            fn += 1

    precision = _safe_divide(tp, tp + fp)
    recall = _safe_divide(tp, tp + fn)
    f1 = _safe_divide(2 * precision * recall, precision + recall)
    return {"precision": precision, "recall": recall, "f1": f1}


def _contact_false_positive_rate(gold_items: list[dict[str, Any]], predicted_items: list[dict[str, Any]]) -> float:
    negative_cases = 0
    false_positives = 0
    for gold, pred in zip(gold_items, predicted_items):
        gold_has_contact = any(_normalize_scalar(gold.get(field)) for field in CONTACT_FIELDS)
        pred_has_contact = any(_normalize_scalar(pred.get(field)) for field in CONTACT_FIELDS)
        if not gold_has_contact:
            negative_cases += 1
            if pred_has_contact:
                false_positives += 1
    return _safe_divide(false_positives, negative_cases)


def _load_golden_set(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        records.append(json.loads(line))
    return records


def evaluate_golden_set(golden_set_path: Path, llm_client: LLMClient) -> dict[str, float]:
    records = _load_golden_set(golden_set_path)
    if not records:
        raise ValueError("Golden set is empty.")

    scores: list[dict[str, float]] = []
    gold_items: list[dict[str, Any]] = []
    predicted_items: list[dict[str, Any]] = []
    failed_extractions = 0

    for record in records:
        expected = ExtractedJobPosting.model_validate(record["expected"]).model_dump()
        posting = record["posting"]
        extraction = extract_structured_fields(job_posting=posting, llm_client=llm_client)
        if extraction.status != "succeeded" or extraction.extracted is None:
            failed_extractions += 1
            predicted = ExtractedJobPosting().model_dump()
        else:
            predicted = ExtractedJobPosting.model_validate(extraction.extracted).model_dump()
        scores.append(_score_field_level(expected, predicted))
        gold_items.append(expected)
        predicted_items.append(predicted)

    precision = sum(item["precision"] for item in scores) / len(scores)
    recall = sum(item["recall"] for item in scores) / len(scores)
    f1 = sum(item["f1"] for item in scores) / len(scores)
    contact_fpr = _contact_false_positive_rate(gold_items=gold_items, predicted_items=predicted_items)

    metrics = {
        "extraction_precision": precision,
        "extraction_recall": recall,
        "extraction_f1": f1,
        "contact_false_positive_rate": contact_fpr,
        "failed_extractions": float(failed_extractions),
    }
    log_metrics(
        run_name="phase2-extraction-eval",
        metrics=metrics,
        params={"golden_set_records": len(records)},
    )
    return metrics


def main() -> None:
    path = Path(__file__).parent / "golden_set.jsonl"
    groq_api_key = os.getenv("GROQ_API_KEY")
    groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    if not groq_api_key:
        raise ValueError("GROQ_API_KEY is required to run extraction eval.")
    llm_client = GroqLLMClient(GroqConfig(api_key=groq_api_key, model=groq_model))
    metrics = evaluate_golden_set(path, llm_client=llm_client)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
