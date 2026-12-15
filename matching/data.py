from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from matching.profile_match import Candidate


def fetch_candidates(conn: Any, limit: int = 1000) -> list[Candidate]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT rp.id, rp.title, rp.company, rp.location, rp.source, rp.posted_date, rp.description,
                   COALESCE(rp.raw_payload ->> 'url', rp.raw_payload ->> 'redirect_url', ''),
                   (SELECT ps.extracted_payload -> 'skills'
                    FROM postings_structured ps
                    WHERE ps.raw_posting_id = rp.id AND ps.status = 'succeeded'
                    ORDER BY ps.created_at DESC LIMIT 1)
            FROM raw_postings rp
            ORDER BY rp.ingested_at DESC
            LIMIT %s;
            """,
            (limit,),
        )
        return [
            Candidate(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7] or "", tuple(r[8] or []))
            for r in cur.fetchall()
        ]


def manual_raw_id(title: str, company: str, url: str) -> str:
    """Stable id so pasting the same job twice updates it instead of duplicating it."""
    key = (url.strip() or f"{title.strip()}|{company.strip()}").lower()
    return "manual-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def add_manual_posting(
    conn: Any, title: str, company: str, location: str, description: str, url: str = ""
) -> str:
    """Add a job the user pasted in (e.g. copied from LinkedIn). Returns its raw_id."""
    from psycopg2.extras import Json

    if not (title.strip() and description.strip()):
        raise ValueError("A job needs at least a title and a description.")
    raw_id = manual_raw_id(title, company, url)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO raw_postings (title, company, description, location, posted_date, source, raw_id, raw_payload)
            VALUES (%s, %s, %s, %s, %s, 'manual', %s, %s)
            ON CONFLICT (source, raw_id) DO UPDATE SET
                title = EXCLUDED.title, company = EXCLUDED.company, description = EXCLUDED.description,
                location = EXCLUDED.location, raw_payload = EXCLUDED.raw_payload;
            """,
            (
                title.strip(),
                company.strip() or "Unknown",
                description.strip(),
                location.strip() or "unspecified",
                datetime.now(UTC).isoformat(),
                raw_id,
                Json({"url": url.strip(), "added_by": "user"}),
            ),
        )
    return raw_id
