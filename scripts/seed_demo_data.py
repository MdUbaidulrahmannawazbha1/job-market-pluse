"""Seed synthetic postings so the whole pipeline can be tried without API keys. Wipes raw_postings!"""
from __future__ import annotations

import json
import os
import random
from datetime import date, timedelta

import psycopg2
from dotenv import load_dotenv

from extraction.extractor import _ensure_structured_table
from ingestion.flows import _ensure_tables

SKILLS = ["python", "sql", "aws", "docker", "kubernetes", "react", "pytorch", "rust"]
DAYS, PER_DAY = 45, 8


def main() -> None:
    load_dotenv()
    random.seed(1)
    today = date.today()
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    conn.autocommit = True
    cur = conn.cursor()
    _ensure_tables(cur)
    _ensure_structured_table(cur)
    cur.execute("TRUNCATE postings_structured, raw_postings RESTART IDENTITY CASCADE")
    n = 0
    for age in range(DAYS):
        posted = today - timedelta(days=age)
        for _ in range(PER_DAY):
            # rust demand surges in the last week, so trend and drift features have something to find
            weights = [3, 3, 2, 2, 1, 1, 1, 0.2] if age > 7 else [3, 3, 2, 2, 1, 1, 1, 3]
            skills = sorted({random.choices(SKILLS, weights)[0] for _ in range(3)})
            n += 1
            cur.execute(
                """
                INSERT INTO raw_postings (title, company, description, location, posted_date, source, raw_id, raw_payload)
                VALUES (%s, %s, %s, 'London', %s, 'demo', %s, '{}') RETURNING id
                """,
                (
                    f"{skills[0].title()} Engineer",
                    f"Company {n % 9}",
                    f"We need {', '.join(skills)} experience. Build data systems.",
                    posted.isoformat() + "T09:00:00Z",
                    f"demo-{n}",
                ),
            )
            raw_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO postings_structured (raw_posting_id, extraction_run_id, status, extracted_payload)
                VALUES (%s, gen_random_uuid(), 'succeeded', %s)
                """,
                (raw_id, json.dumps({"skills": skills, "seniority": "mid"})),
            )
    print(f"seeded {n} demo postings")


if __name__ == "__main__":
    main()
