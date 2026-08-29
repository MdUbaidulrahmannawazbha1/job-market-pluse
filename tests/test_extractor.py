from __future__ import annotations

import json
from dataclasses import dataclass

from extraction.extractor import extract_structured_fields


@dataclass
class FakeLLMClient:
    responses: list[str]

    def generate_json(self, *, system_prompt: str, user_prompt: str) -> str:
        return self.responses.pop(0)


def _valid_payload(**overrides: object) -> str:
    payload = {
        "skills": ["python"],
        "seniority": "mid",
        "salary_range": None,
        "location": "Remote",
        "tech_stack": ["python"],
        "role_category": "data engineering",
        "full_description": "Python data engineering role",
        "requirements": ["python"],
        "benefits": [],
        "application_link": None,
        "employment_type": "full-time",
        "remote_policy": "remote",
        "recruiter_name": None,
        "contact_email": None,
        "company_name": None,
        "company_size_hint": None,
    }
    payload.update(overrides)
    return json.dumps(payload)


def test_extract_structured_fields_retries_once_on_malformed_json() -> None:
    llm = FakeLLMClient(
        responses=[
            '{"skills": ["python"]',
            _valid_payload(),
        ]
    )
    posting = {
        "title": "Data Engineer",
        "description": "Python data engineering role",
        "company": "Acme",
        "location": "Remote",
        "raw": {},
    }

    result = extract_structured_fields(posting, llm_client=llm)

    assert result.status == "succeeded"
    assert result.error is None
    assert result.extracted is not None
    assert result.extracted["skills"] == ["python"]


def test_extract_structured_fields_rejects_untraceable_contact_fields() -> None:
    llm = FakeLLMClient(
        responses=[
            _valid_payload(recruiter_name="John Doe"),
            _valid_payload(recruiter_name="John Doe"),
        ]
    )
    posting = {
        "title": "Data Engineer",
        "description": "Python data engineering role",
        "company": "Acme",
        "location": "Remote",
        "raw": {},
    }

    result = extract_structured_fields(posting, llm_client=llm)

    assert result.status == "failed"
    assert result.extracted is None
    assert "not traceable" in (result.error or "")

