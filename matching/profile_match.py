from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

from matching.skills import canonical, extract_skills
from rag.embedder import Embedder, HashingEmbedder, cosine

W_SKILLS, W_TEXT, W_TITLE = 0.60, 0.25, 0.15
MIN_SKILLS_FOR_FULL_CONFIDENCE = 3  # a posting that lists 1 skill can't score a perfect skill match
TEXT_SIM_SCALE = 3.0  # hashing-embedding cosines are small (~0.1-0.3); scale so they use the 0-1 range


@dataclass(frozen=True)
class Profile:
    skills: frozenset[str] = frozenset()
    about: str = ""  # resume / summary text
    target_roles: tuple[str, ...] = ()
    remote_only: bool = False
    location: str = ""  # keep jobs whose location contains this, or that are remote

    @classmethod
    def from_inputs(
        cls, skills_text: str, about: str = "", roles_text: str = "", remote_only: bool = False, location: str = ""
    ) -> "Profile":
        typed = {canonical(s) for s in skills_text.replace("\n", ",").split(",") if s.strip()}
        # skills mentioned anywhere in the resume text count too
        skills = typed | extract_skills(about) | extract_skills(skills_text)
        roles = tuple(r.strip().lower() for r in roles_text.replace("\n", ",").split(",") if r.strip())
        return cls(frozenset(skills), about.strip(), roles, remote_only, location.strip().lower())


@dataclass(frozen=True)
class Candidate:
    id: int
    title: str
    company: str
    location: str
    source: str
    posted_date: str
    description: str
    url: str = ""
    skills: tuple[str, ...] = ()  # LLM-extracted skills, when the extraction stage has run


@dataclass(frozen=True)
class Match:
    candidate: Candidate
    score: float  # 0-100
    matched: tuple[str, ...]
    missing: tuple[str, ...]
    skill_score: float | None
    text_similarity: float
    title_match: bool


def is_remote(c: Candidate) -> bool:
    return "remote" in f"{c.location} {c.title} {c.description[:300]}".lower()


def passes_filters(profile: Profile, c: Candidate) -> bool:
    remote = is_remote(c)
    if profile.remote_only and not remote:
        return False
    if profile.location and not remote and profile.location not in c.location.lower():
        return False
    return True


def score_candidate(profile: Profile, c: Candidate, embedder: Embedder, profile_vec: list[float]) -> Match:
    text = f"{c.title}\n{c.description}"
    posting_skills = extract_skills(text) | {canonical(s) for s in c.skills}
    matched = sorted(posting_skills & profile.skills)
    missing = sorted(posting_skills - profile.skills)

    skill_score = len(matched) / max(len(posting_skills), MIN_SKILLS_FOR_FULL_CONFIDENCE) if posting_skills else None
    similarity = max(0.0, cosine(profile_vec, embedder.embed(text[:4000])))
    text_score = min(1.0, similarity * TEXT_SIM_SCALE)
    title_match = any(role in c.title.lower() for role in profile.target_roles)

    parts = [(W_TEXT, text_score), (W_TITLE, 1.0 if title_match else 0.0)]
    if skill_score is not None:
        parts.append((W_SKILLS, skill_score))
    total_weight = sum(w for w, _ in parts)
    score = 100 * sum(w * v for w, v in parts) / total_weight
    return Match(c, round(score, 1), tuple(matched), tuple(missing), skill_score, similarity, title_match)


def rank_matches(
    profile: Profile,
    candidates: Iterable[Candidate],
    limit: int = 20,
    min_score: float = 0.0,
    embedder: Embedder | None = None,
) -> list[Match]:
    embedder = embedder or HashingEmbedder()
    profile_text = " ".join([" ".join(sorted(profile.skills)), " ".join(profile.target_roles), profile.about])
    profile_vec = embedder.embed(profile_text)
    matches = [
        score_candidate(profile, c, embedder, profile_vec) for c in candidates if passes_filters(profile, c)
    ]
    matches = [m for m in matches if m.score >= min_score]
    matches.sort(key=lambda m: (-m.score, m.candidate.id))
    return matches[:limit]


def skill_gap(matches: list[Match], top_n: int = 10) -> list[tuple[str, int]]:
    """Skills most often missing across the given matches: what to learn to qualify for more of them."""
    counts: Counter[str] = Counter(skill for m in matches for skill in m.missing)
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]
