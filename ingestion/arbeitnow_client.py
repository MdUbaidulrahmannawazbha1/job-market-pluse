from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

from ingestion.text import strip_html


@dataclass(frozen=True)
class ArbeitnowConfig:
    timeout_seconds: int = 20
    api_url: str = "https://www.arbeitnow.com/api/job-board-api"
    pages: int = 2


def matches_query(item: dict[str, Any], query: str) -> bool:
    """Arbeitnow has no search parameter, so keep a job only if every query word appears in it."""
    words = query.lower().split()
    if not words:
        return True
    haystack = " ".join(
        [str(item.get("title") or ""), " ".join(item.get("tags") or []), str(item.get("description") or "")]
    ).lower()
    return all(word in haystack for word in words)


class ArbeitnowClient:
    """Arbeitnow public job board API (no key); Europe-focused plus remote roles."""

    def __init__(self, config: ArbeitnowConfig | None = None) -> None:
        self.config = config or ArbeitnowConfig()

    def fetch_jobs(self, query: str = "") -> list[dict[str, Any]]:
        jobs: list[dict[str, Any]] = []
        for page in range(1, self.config.pages + 1):
            response = requests.get(
                self.config.api_url,
                params={"page": page},
                timeout=self.config.timeout_seconds,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            payload = response.json()
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, list) or not data:
                break
            jobs.extend(item for item in data if isinstance(item, dict) and item.get("slug"))
        return [self._normalize(item) for item in jobs if matches_query(item, query)]

    @staticmethod
    def _normalize(item: dict[str, Any]) -> dict[str, Any]:
        created = item.get("created_at")
        posted = datetime.fromtimestamp(created, UTC).isoformat() if isinstance(created, (int, float)) else ""
        location = item.get("location") or ""
        if item.get("remote") and "remote" not in location.lower():
            location = f"{location} (remote)".strip()
        return {
            "raw_id": str(item.get("slug")),
            "posted_date": posted,
            "source": "arbeitnow",
            "title": item.get("title") or "",
            "company": item.get("company_name") or "",
            "location": location or "unspecified",
            "description": strip_html(item.get("description") or ""),
            "url": item.get("url") or "",
            "raw": item,
        }
