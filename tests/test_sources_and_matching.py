from typing import Any

from ingestion.arbeitnow_client import ArbeitnowClient, ArbeitnowConfig, matches_query
from ingestion.remotive_client import RemotiveClient
from ingestion.text import strip_html
from matching.data import manual_raw_id
from matching.profile_match import Candidate, Profile, rank_matches, skill_gap
from matching.skills import canonical, extract_skills


class FakeResponse:
    def __init__(self, payload: Any) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self._payload


# ---- sources -------------------------------------------------------------------------------------------------

def test_strip_html():
    assert strip_html("<p>Build &amp; ship</p><ul><li>Python</li><li>SQL</li></ul>") == "Build & ship\nPython\nSQL"
    assert strip_html("") == ""


def test_remotive_normalization(monkeypatch: Any) -> None:
    payload = {
        "jobs": [
            {
                "id": 42,
                "url": "https://remotive.com/remote-jobs/x/42",
                "title": "Data Engineer",
                "company_name": "Acme",
                "publication_date": "2026-08-29T10:00:00",
                "candidate_required_location": "Worldwide",
                "description": "<p>Python &amp; SQL</p>",
            },
            {"title": "no id, skipped"},
        ]
    }
    seen = {}

    def fake_get(url: str, **kwargs: Any) -> FakeResponse:
        seen.update(kwargs)
        return FakeResponse(payload)

    monkeypatch.setattr("ingestion.remotive_client.requests.get", fake_get)
    (job,) = RemotiveClient().fetch_jobs("data engineer")
    assert seen["params"] == {"search": "data engineer"}
    assert job["source"] == "remotive" and job["raw_id"] == "42" and job["company"] == "Acme"
    assert job["description"] == "Python & SQL" and job["url"].endswith("/42")


def test_arbeitnow_normalization_pagination_and_query_filter(monkeypatch: Any) -> None:
    pages = {
        1: {"data": [
            {"slug": "a", "title": "Data Engineer", "company_name": "X", "description": "<p>SQL</p>",
             "location": "Berlin", "remote": True, "url": "https://arbeitnow.com/a", "tags": [],
             "created_at": 1788000000},
            {"slug": "b", "title": "Barista", "company_name": "Y", "description": "coffee", "location": "Berlin",
             "remote": False, "url": "u", "tags": [], "created_at": 1788000000},
        ]},
        2: {"data": []},
    }
    calls = []

    def fake_get(url: str, **kwargs: Any) -> FakeResponse:
        calls.append(kwargs["params"]["page"])
        return FakeResponse(pages[kwargs["params"]["page"]])

    monkeypatch.setattr("ingestion.arbeitnow_client.requests.get", fake_get)
    jobs = ArbeitnowClient(ArbeitnowConfig(pages=3)).fetch_jobs("data engineer")
    assert calls == [1, 2]  # stops at the first empty page
    assert [j["raw_id"] for j in jobs] == ["a"]  # the barista job is filtered out by the query
    assert jobs[0]["location"] == "Berlin (remote)" and jobs[0]["posted_date"].startswith("2026-")
    assert matches_query({"title": "anything"}, "")


# ---- skills ----------------------------------------------------------------------------------------------------

def test_skill_extraction_boundaries_and_aliases():
    found = extract_skills("MySQL, JavaScript, React.js, Node, C++, Golang, CI/CD, k8s on AWS. Go is fun. .NET")
    assert found == {"mysql", "javascript", "react", "nodejs", "c++", "go", "ci/cd", "kubernetes", "aws", ".net"}
    assert "sql" not in found and "java" not in found  # no partial-word matches
    assert extract_skills("We like SQL.") == {"sql"}  # trailing punctuation is fine
    assert canonical(" JS ") == "javascript" and canonical("Obscure Tool") == "obscure tool"


# ---- matching --------------------------------------------------------------------------------------------------

def _job(i, title, desc, location="London", company="Co"):
    return Candidate(i, title, company, location, "test", "2026-08-29", desc)


JOBS = [
    _job(1, "Data Engineer", "Build pipelines with Python, SQL, AWS and Airflow."),
    _job(2, "Warehouse Operative", "Lift boxes. Night shifts. No experience needed."),
    _job(3, "Frontend Developer", "React, TypeScript, HTML and CSS.", location="Remote"),
    _job(4, "Backend Developer", "Python, Django, PostgreSQL, Docker and Kubernetes.", location="Berlin"),
]


def test_profile_from_inputs_uses_skills_and_resume_text():
    p = Profile.from_inputs("Python, JS", about="Built apps with Docker and PostgreSQL", roles_text="Data Engineer")
    assert {"python", "javascript", "docker", "postgresql"} <= p.skills
    assert p.target_roles == ("data engineer",)


def test_ranking_prefers_relevant_jobs_and_reports_gaps():
    profile = Profile.from_inputs("python, sql, aws", roles_text="data engineer")
    ranked = rank_matches(profile, JOBS, min_score=0)
    assert ranked[0].candidate.id == 1  # best skills + title match
    assert ranked[0].matched == ("aws", "python", "sql") and ranked[0].missing == ("airflow",)
    assert {m.candidate.id for m in ranked[-2:]} == {2, 3}  # unrelated jobs (no overlap at all) rank last
    assert ranked[-1].score == 0.0 and 0 < ranked[1].score < ranked[0].score <= 100
    assert ranked[0].skill_score == 3 / 4
    assert rank_matches(profile, JOBS, min_score=50)[0].candidate.id == 1 and len(rank_matches(profile, JOBS, limit=2)) == 2


def test_tiny_skill_lists_cannot_score_perfectly():
    job = _job(9, "Dev", "We use Python.")
    (m,) = rank_matches(Profile.from_inputs("python"), [job])
    assert m.skill_score == 1 / 3  # one listed skill is not strong evidence


def test_filters_remote_and_location():
    profile = Profile.from_inputs("python, react", remote_only=True)
    assert [m.candidate.id for m in rank_matches(profile, JOBS)] == [3]
    berlin = Profile.from_inputs("python, react", location="Berlin")
    assert {m.candidate.id for m in rank_matches(berlin, JOBS)} == {3, 4}  # Berlin job + the remote one


def test_skill_gap_counts_missing_skills():
    profile = Profile.from_inputs("python")
    gap = skill_gap(rank_matches(profile, JOBS))
    assert dict(gap)["docker"] == 1 and gap[0][1] >= gap[-1][1]


def test_manual_raw_id_is_stable():
    assert manual_raw_id("A", "B", "https://x/1") == manual_raw_id("different", "title", "HTTPS://X/1 ")
    assert manual_raw_id("A", "B", "") != manual_raw_id("A", "C", "")
