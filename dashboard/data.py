"""Data access and pure helpers for the dashboard (no Streamlit import, so it is unit-testable)."""
from __future__ import annotations

import os
from datetime import date
from typing import Any

from dotenv import load_dotenv


def connect() -> Any:
    import psycopg2

    load_dotenv()
    return psycopg2.connect(os.environ["DATABASE_URL"])


def rank_trends(
    rows: list[tuple[str, int, int, float | None]], min_count: int = 3, n: int = 10
) -> list[dict[str, Any]]:
    """Top-n skills by 7-day growth. rows: (skill, count_7d, prev_count_7d, growth_rate).

    Skills with no baseline (growth None) are shown as 'new' after ranked growers; tiny counts are dropped as noise.
    """
    kept = [r for r in rows if r[1] >= min_count]
    ranked = sorted((r for r in kept if r[3] is not None), key=lambda r: (-r[3], -r[1], r[0]))
    new = sorted((r for r in kept if r[3] is None), key=lambda r: (-r[1], r[0]))
    return [
        {"skill": s, "count_7d": c, "prev_count_7d": p, "growth_pct": None if g is None else round(g * 100, 1)}
        for s, c, p, g in (ranked + new)[:n]
    ]


def drift_summary(row: tuple[Any, ...] | None) -> str:
    """One-line status from a drift_runs row: (as_of, js_divergence, error_ratio, skill_drift, forecast_drift)."""
    if row is None:
        return "No drift checks have run yet."
    as_of, js, ratio, skill_drift, forecast_drift = row
    if not (skill_drift or forecast_drift):
        return f"Healthy as of {as_of}: no drift detected."
    kinds = [n for n, flag in (("skill mix", skill_drift), ("forecast error", forecast_drift)) if flag]
    return f"Drift detected as of {as_of} in " + " and ".join(kinds) + "."


def fetch_trends(conn: Any, schema: str = "analytics") -> list[tuple[str, int, int, float | None]]:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT skill, count_7d, prev_count_7d, growth_rate
            FROM {schema}.skill_trend_features
            WHERE as_of = (SELECT max(as_of) FROM {schema}.skill_trend_features);
            """
        )
        return cur.fetchall()


def fetch_skill_history(conn: Any, skill: str, schema: str = "analytics") -> list[tuple[date, int]]:
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT posted_date, posting_count FROM {schema}.fct_skill_demand WHERE skill = %s ORDER BY posted_date;",
            (skill,),
        )
        return cur.fetchall()


def fetch_forecast(conn: Any, skill: str, schema: str = "analytics") -> list[tuple[date, float, str]]:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT forecast_date, predicted_count, model
            FROM {schema}.skill_forecasts WHERE skill = %s ORDER BY forecast_date;
            """,
            (skill,),
        )
        return cur.fetchall()


def fetch_latest_drift(conn: Any, schema: str = "analytics") -> tuple[Any, ...] | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT as_of, js_divergence, error_ratio, skill_drift, forecast_drift
            FROM {schema}.drift_runs ORDER BY id DESC LIMIT 1;
            """
        )
        return cur.fetchone()


def fetch_overview(conn: Any, schema: str = "analytics") -> dict[str, Any]:
    """Headline numbers for the overview page."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*),
                   count(*) FILTER (WHERE ingested_at >= now() - interval '7 days'),
                   count(DISTINCT source),
                   max(ingested_at)
            FROM raw_postings;
            """
        )
        total, new_7d, sources, last_ingested = cur.fetchone()
        cur.execute(f"SELECT count(DISTINCT skill) FROM {schema}.fct_skill_demand;")
        skills = cur.fetchone()[0]
    return {
        "total": total,
        "new_7d": new_7d,
        "sources": sources,
        "skills": skills,
        "last_ingested": last_ingested,
    }


def fetch_source_breakdown(conn: Any) -> list[tuple[str, int]]:
    with conn.cursor() as cur:
        cur.execute("SELECT source, count(*) FROM raw_postings GROUP BY source ORDER BY count(*) DESC;")
        return cur.fetchall()


def fetch_demand_series(conn: Any, skills: list[str], days: int = 30, schema: str = "analytics") -> list[tuple]:
    """Daily posting counts for the given skills over the last `days` days of data."""
    if not skills:
        return []
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT posted_date, skill, posting_count
            FROM {schema}.fct_skill_demand
            WHERE skill = ANY(%s)
              AND posted_date > (SELECT max(posted_date) FROM {schema}.fct_skill_demand) - %s
            ORDER BY posted_date;
            """,
            (skills, days),
        )
        return cur.fetchall()
