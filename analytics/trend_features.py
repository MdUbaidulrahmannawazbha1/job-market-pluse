from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Iterable

from dotenv import load_dotenv

WINDOW_DAYS = 7


@dataclass(frozen=True)
class SkillTrend:
    skill: str
    as_of: date
    count_7d: int
    prev_count_7d: int
    growth_rate: float | None  # None when there is no previous-window baseline


def compute_trend_features(
    rows: Iterable[tuple[date, str, int]],
    as_of: date,
    window_days: int = WINDOW_DAYS,
) -> list[SkillTrend]:
    """Compare each skill's demand in the last `window_days` against the window before it.

    rows: (posted_date, skill, posting_count) as produced by fct_skill_demand.
    Window is (as_of - window_days, as_of]; previous window is the same length, immediately before.
    """
    current_start = as_of - timedelta(days=window_days)
    prev_start = current_start - timedelta(days=window_days)

    current: dict[str, int] = defaultdict(int)
    previous: dict[str, int] = defaultdict(int)
    for posted_date, skill, count in rows:
        if current_start < posted_date <= as_of:
            current[skill] += count
        elif prev_start < posted_date <= current_start:
            previous[skill] += count

    trends = []
    for skill in sorted(set(current) | set(previous)):
        cur, prev = current[skill], previous[skill]
        growth = (cur - prev) / prev if prev > 0 else None
        trends.append(SkillTrend(skill, as_of, cur, prev, growth))
    return trends


def _connect() -> Any:
    import psycopg2

    load_dotenv()
    return psycopg2.connect(os.environ["DATABASE_URL"])


def build_trend_features(as_of: date | None = None, schema: str = "analytics") -> list[SkillTrend]:
    """Read fct_skill_demand (built by dbt), compute trend features, upsert into skill_trend_features."""
    as_of = as_of or date.today()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT posted_date, skill, posting_count FROM {schema}.fct_skill_demand;")
        trends = compute_trend_features(cur.fetchall(), as_of)

        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {schema}.skill_trend_features (
                skill TEXT NOT NULL,
                as_of DATE NOT NULL,
                count_7d INTEGER NOT NULL,
                prev_count_7d INTEGER NOT NULL,
                growth_rate DOUBLE PRECISION,
                PRIMARY KEY (skill, as_of)
            );
            """
        )
        for t in trends:
            cur.execute(
                f"""
                INSERT INTO {schema}.skill_trend_features (skill, as_of, count_7d, prev_count_7d, growth_rate)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (skill, as_of) DO UPDATE SET
                    count_7d = EXCLUDED.count_7d,
                    prev_count_7d = EXCLUDED.prev_count_7d,
                    growth_rate = EXCLUDED.growth_rate;
                """,
                (t.skill, t.as_of, t.count_7d, t.prev_count_7d, t.growth_rate),
            )
    return trends


if __name__ == "__main__":
    build_trend_features()
