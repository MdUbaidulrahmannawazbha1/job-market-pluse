from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from ingestion.text import strip_html


@dataclass(frozen=True)
class RemotiveConfig:
    timeout_seconds: int = 20
    api_url: str = "https://remotive.com/api/remote-jobs"


class RemotiveClient:
    """Remotive public API (no key). Their terms: fetch at most ~4 times a day, show the source and link
    back to the Remotive URL, and do not resubmit these jobs to other job sites."""

    def __init__(self, config: RemotiveConfig | None = None) -> None:
        self.config = config or RemotiveConfig()

    def fetch_jobs(self, query: str = "") -> list[dict[str, Any]]:
        response = requests.get(
            self.config.api_url,
            params={"search": query} if query else None,
            timeout=self.config.timeout_seconds,
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()
        payload = response.json()
        jobs = payload.get("jobs") if isinstance(payload, dict) else None
        if not isinstance(jobs, list):
            return []
        return [self._normalize(item) for item in jobs if isinstance(item, dict) and item.get("id")]

    @staticmethod
    def _normalize(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "raw_id": str(item.get("id")),
            "posted_date": item.get("publication_date") or "",
            "source": "remotive",
            "title": item.get("title") or "",
            "company": item.get("company_name") or "",
            "location": item.get("candidate_required_location") or "remote",
            "description": strip_html(item.get("description") or ""),
            "url": item.get("url") or "",
            "raw": item,
        }
