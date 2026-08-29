from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests


@dataclass(frozen=True)
class RemoteOKConfig:
    timeout_seconds: int = 20
    feed_url: str = "https://remoteok.com/api"


class RemoteOKClient:
    def __init__(self, config: RemoteOKConfig | None = None) -> None:
        self.config = config or RemoteOKConfig()

    def fetch_jobs(self) -> list[dict[str, Any]]:
        response = requests.get(
            self.config.feed_url,
            timeout=self.config.timeout_seconds,
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()

        payload = response.json()
        if not isinstance(payload, list):
            return []

        records = [item for item in payload if isinstance(item, dict) and item.get("id")]
        return [self._normalize(item) for item in records]

    @staticmethod
    def _normalize(item: dict[str, Any]) -> dict[str, Any]:
        raw_id = str(item.get("id") or item.get("slug") or "")
        return {
            "raw_id": raw_id,
            "posted_date": item.get("date") or "",
            "source": "remoteok",
            "title": item.get("position") or "",
            "company": item.get("company") or "",
            "location": item.get("location") or "remote",
            "description": item.get("description") or "",
            "url": item.get("url") or "",
            "raw": item,
        }
