from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

TOKEN_ALIASES = {
    "sr": "senior",
    "jr": "junior",
    "eng": "engineer",
    "dev": "developer",
    "inc": "incorporated",
    "corp": "corporation",
}


def _normalize_text(value: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", value.lower())
    normalized_tokens = [TOKEN_ALIASES.get(token, token) for token in tokens]
    return " ".join(normalized_tokens)


def _token_jaccard(a: str, b: str) -> float:
    a_tokens = set(a.split())
    b_tokens = set(b.split())
    if not a_tokens and not b_tokens:
        return 1.0
    if not a_tokens or not b_tokens:
        return 0.0
    return len(a_tokens & b_tokens) / len(a_tokens | b_tokens)


def _build_similarity_text(posting: dict[str, Any]) -> str:
    title = _normalize_text(str(posting.get("title") or ""))
    company = _normalize_text(str(posting.get("company") or ""))
    description = _normalize_text(str(posting.get("description") or ""))
    return f"{title} {company} {description}".strip()


def _field_similarity(a: str, b: str) -> float:
    sequence_ratio = SequenceMatcher(None, a, b).ratio()
    jaccard_ratio = _token_jaccard(a, b)
    return (sequence_ratio * 0.55) + (jaccard_ratio * 0.45)


def similarity_score(a: dict[str, Any], b: dict[str, Any]) -> float:
    a_title = _normalize_text(str(a.get("title") or ""))
    b_title = _normalize_text(str(b.get("title") or ""))
    a_company = _normalize_text(str(a.get("company") or ""))
    b_company = _normalize_text(str(b.get("company") or ""))
    a_description = _normalize_text(str(a.get("description") or ""))
    b_description = _normalize_text(str(b.get("description") or ""))

    if not any([a_title, b_title, a_company, b_company, a_description, b_description]):
        return 1.0

    title_score = _field_similarity(a_title, b_title)
    company_score = _field_similarity(a_company, b_company)
    description_score = _field_similarity(a_description, b_description)
    combined_score = _field_similarity(_build_similarity_text(a), _build_similarity_text(b))
    return (
        (title_score * 0.30)
        + (company_score * 0.20)
        + (description_score * 0.30)
        + (combined_score * 0.20)
    )


def is_duplicate(
    candidate: dict[str, Any],
    existing: dict[str, Any],
    similarity_threshold: float,
) -> bool:
    candidate_source = str(candidate.get("source") or "").strip().lower()
    candidate_raw_id = str(candidate.get("raw_id") or "").strip().lower()
    existing_source = str(existing.get("source") or "").strip().lower()
    existing_raw_id = str(existing.get("raw_id") or "").strip().lower()
    if candidate_source and candidate_raw_id and candidate_source == existing_source and candidate_raw_id == existing_raw_id:
        return True

    return similarity_score(candidate, existing) >= similarity_threshold


def dedupe_with_metrics(
    postings: list[dict[str, Any]],
    similarity_threshold: float = 0.72,
) -> tuple[list[dict[str, Any]], int]:
    unique: list[dict[str, Any]] = []
    duplicate_count = 0

    for posting in postings:
        if any(is_duplicate(posting, kept, similarity_threshold) for kept in unique):
            duplicate_count += 1
            continue
        unique.append(posting)

    return unique, duplicate_count


def dedupe_postings(
    postings: list[dict[str, Any]],
    similarity_threshold: float = 0.72,
) -> list[dict[str, Any]]:
    unique, _ = dedupe_with_metrics(postings=postings, similarity_threshold=similarity_threshold)
    return unique
