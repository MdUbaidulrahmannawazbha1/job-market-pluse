from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from monitoring.drift_check import DriftReport, run_drift_check

DEFAULT_COOLDOWN_DAYS = 3


def should_retrain(
    report: DriftReport,
    last_retrain_at: datetime | None,
    now: datetime,
    cooldown_days: int = DEFAULT_COOLDOWN_DAYS,
) -> tuple[bool, str]:
    """Decide whether to retrain; returns (decision, reason). A cooldown prevents retrain thrash."""
    if not report.drifted:
        return False, "no drift detected"
    if last_retrain_at is not None and now - last_retrain_at < timedelta(days=cooldown_days):
        return False, f"drift detected but within {cooldown_days}-day cooldown"
    kinds = [n for n, flag in (("skill mix", report.skill_drift), ("forecast error", report.forecast_drift)) if flag]
    return True, "drift in " + " and ".join(kinds)


def _last_retrain_at(schema: str) -> datetime | None:
    import psycopg2
    from dotenv import load_dotenv

    load_dotenv()
    with psycopg2.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT max(created_at) FROM {schema}.drift_runs WHERE retrain_triggered;")
        return cur.fetchone()[0]


def _mark_triggered(schema: str) -> None:
    import psycopg2

    with psycopg2.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            f"UPDATE {schema}.drift_runs SET retrain_triggered = TRUE "
            f"WHERE id = (SELECT max(id) FROM {schema}.drift_runs);"
        )


def trigger_retraining_if_needed(
    schema: str = "analytics",
    retrain: Callable[[], Any] | None = None,
    now: datetime | None = None,
) -> tuple[bool, str]:
    """Run the drift check; on drift (outside cooldown) refit the forecasts. Returns (retrained, reason)."""
    now = now or datetime.now(timezone.utc)
    report = run_drift_check(schema=schema)
    cooldown = int(os.getenv("RETRAIN_COOLDOWN_DAYS", DEFAULT_COOLDOWN_DAYS))
    decision, reason = should_retrain(report, _last_retrain_at(schema), now, cooldown)
    if decision:
        if retrain is None:
            from analytics.forecast import forecast_skill_trends

            retrain = lambda: forecast_skill_trends(schema=schema)  # noqa: E731 - models refit on every run
        retrain()
        _mark_triggered(schema)
    return decision, reason


if __name__ == "__main__":
    print(trigger_retraining_if_needed())
