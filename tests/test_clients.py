from typing import Any

from ingestion.adzuna_client import AdzunaClient, AdzunaConfig
from ingestion.remoteok_client import RemoteOKClient, RemoteOKConfig


class FakeResponse:
    def __init__(self, payload: Any) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self._payload


def test_adzuna_normalization(monkeypatch: Any) -> None:
    payload = {
        "results": [
            {
                "id": "123",
                "title": "Data Engineer",
                "description": "Build pipelines",
                "redirect_url": "https://adzuna.example/123",
                "created": "2026-01-01T00:00:00Z",
                "company": {"display_name": "Acme"},
                "location": {"display_name": "London"},
            }
        ]
    }

    def fake_get(*args: Any, **kwargs: Any) -> FakeResponse:
        return FakeResponse(payload)

    monkeypatch.setattr("ingestion.adzuna_client.requests.get", fake_get)

    client = AdzunaClient(AdzunaConfig(app_id="id", app_key="key"))
    jobs = client.fetch_jobs(query="data engineer")

    assert len(jobs) == 1
    assert jobs[0]["source"] == "adzuna"
    assert jobs[0]["raw_id"] == "123"
    assert jobs[0]["company"] == "Acme"
    assert jobs[0]["location"] == "London"
    assert jobs[0]["posted_date"] == "2026-01-01T00:00:00Z"


def test_remoteok_normalization(monkeypatch: Any) -> None:
    payload = [
        {"legal": "https://remoteok.com"},
        {
            "id": 999,
            "position": "ML Engineer",
            "company": "Globex",
            "location": "Remote",
            "description": "Train models",
            "url": "https://remoteok.com/remote-jobs/999",
            "date": "2026-01-02T00:00:00Z",
        },
    ]

    def fake_get(*args: Any, **kwargs: Any) -> FakeResponse:
        return FakeResponse(payload)

    monkeypatch.setattr("ingestion.remoteok_client.requests.get", fake_get)

    client = RemoteOKClient(RemoteOKConfig())
    jobs = client.fetch_jobs()

    assert len(jobs) == 1
    assert jobs[0]["source"] == "remoteok"
    assert jobs[0]["raw_id"] == "999"
    assert jobs[0]["title"] == "ML Engineer"
    assert jobs[0]["posted_date"] == "2026-01-02T00:00:00Z"
