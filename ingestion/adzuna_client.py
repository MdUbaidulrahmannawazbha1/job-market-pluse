from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests


@dataclass(frozen=True)
class AdzunaConfig:
    app_id: str
    app_key: str
    country: str = "gb"
    timeout_seconds: int = 20
    base_url: str = "https://api.adzuna.com/v1/api/jobs"


class AdzunaClient:
    def __init__(self, config: AdzunaConfig) -> None:
        self.config = config

    def fetch_jobs(
        self,
        query: str,
        location: str | None = None,
        page: int = 1,
        results_per_page: int = 50,
    ) -> list[dict[str, Any]]:
        params = {
            "app_id": self.config.app_id,
            "app_key": self.config.app_key,
            "what": query,
            "results_per_page": results_per_page,
            "content-type": "application/json",
            "sort_by": "date",
        }
        if location:
            params["where"] = location

        url = f"{self.config.base_url}/{self.config.country}/search/{page}"
        response = requests.get(url, params=params, timeout=self.config.timeout_seconds)
        response.raise_for_status()

        payload = response.json()
        results = payload.get("results", [])
        return [self._normalize(item) for item in results]

    @staticmethod
    def _normalize(item: dict[str, Any]) -> dict[str, Any]:
        company = ""
        if isinstance(item.get("company"), dict):
            company = item["company"].get("display_name") or ""

        location = ""
        if isinstance(item.get("location"), dict):
            location = item["location"].get("display_name") or ""

        raw_id = str(item.get("id") or item.get("redirect_url") or "")

        return {
            "raw_id": raw_id,
            "posted_date": item.get("created") or "",
            "source": "adzuna",
            "title": item.get("title") or "",
            "company": company,
            "location": location,
            "description": item.get("description") or "",
            "url": item.get("redirect_url") or "",
            "raw": item,
        }
