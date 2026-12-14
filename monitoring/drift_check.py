from __future__ import annotations

import math
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Iterable

from dotenv import load_dotenv

CURRENT_DAYS = 7
REFERENCE_DAYS = 28
DEFAULT_JS_THRESHOLD = 0.15
DEFAULT_ERROR_RATIO = 1.5
MIN_POSTINGS = 20  # below this a distribution is too noisy to judge


@dataclass(frozen=True)
class DriftReport:
    as_of: date
    js_divergence: float | None  # None when either window has too little data
    realized_mae: float | None  # None when no forecasts have actuals yet
    backtest_mae: float | None
    error_ratio: float | None
    skill_drift: bool
    forecast_drift: bool

    @property
    def drifted(self) -> bool:
        return self.skill_drift or self.forecast_drift


def skill_distribution(
    rows: Iterable[tuple[date, str, int]], start_exclusive: date, end_inclusive: date
) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for posted_date, skill, count in rows:
        if start_exclusive < posted_date <= end_inclusive:
            counts[skill] += count
    return dict(counts)


def js_divergence(p_counts: dict[str, int], q_counts: dict[str, int]) -> float:
    """Jensen-Shannon divergence in bits: 0 = identical, 1 = disjoint."""
    p_total, q_total = sum(p_counts.values()), sum(q_counts.values())
    if p_total == 0 or q_total == 0:
        raise ValueError("both distributions need at least one count")
    total = 0.0
    for skill in set(p_counts) | set(q_counts):
        p = p_counts.get(skill, 0) / p_total
        q = q_counts.get(skill, 0) / q_total
        m = (p + q) / 2
        if p > 0:
            total += 0.5 * p * math.log2(p / m)
        if q > 0:
            total += 0.5 * q * math.log2(q / m)
    return max(0.0, min(1.0, total))


def realized_forecast_mae(
    forecasts: Iterable[tuple[str, date, float, float]],
    actuals: dict[tuple[str, date], int],
    as_of: date,
) -> tuple[float, float] | None:
    """(realized MAE, mean backtest MAE) over forecasts whose date has passed, or None.

    forecasts: (skill, forecast_date, predicted_count, backtest_mae). A missing actual means 0 postings.
    """
    errors, backtests = [], []
    for skill, forecast_date, predicted, backtest in forecasts:
        if forecast_date <= as_of:
            errors.append(abs(actuals.get((skill, forecast_date), 0) - predicted))
            backtests.append(backtest)
    if not errors:
        return None
    return sum(errors) / len(errors), sum(backtests) / len(backtests)


def evaluate_drift(
    demand_rows: list[tuple[date, str, int]],
    forecasts: list[tuple[str, date, float, float]],
    as_of: date,
    js_threshold: float = DEFAULT_JS_THRESHOLD,
    error_ratio_threshold: float = DEFAULT_ERROR_RATIO,
) -> DriftReport:
    current_start = as_of - timedelta(days=CURRENT_DAYS)
    reference_start = current_start - timedelta(days=REFERENCE_DAYS)
    current = skill_distribution(demand_rows, current_start, as_of)
    reference = skill_distribution(demand_rows, reference_start, current_start)

    js = None
    if sum(current.values()) >= MIN_POSTINGS and sum(reference.values()) >= MIN_POSTINGS:
        js = js_divergence(current, reference)

    actuals = {(skill, d): c for d, skill, c in demand_rows}
    realized = realized_forecast_mae(forecasts, actuals, as_of)
    mae = backtest = ratio = None
    if realized:
        mae, backtest = realized
        # a perfect backtest (0) would make any error infinite; floor it at 1 posting
        ratio = mae / max(backtest, 1.0)

    return DriftReport(
        as_of=as_of,
        js_divergence=js,
        realized_mae=mae,
        backtest_mae=backtest,
        error_ratio=ratio,
        skill_drift=js is not None and js > js_threshold,
        forecast_drift=ratio is not None and ratio > error_ratio_threshold,
    )


def _connect() -> Any:
    import psycopg2

    load_dotenv()
    return psycopg2.connect(os.environ["DATABASE_URL"])


def run_drift_check(as_of: date | None = None, schema: str = "analytics") -> DriftReport:
    """Evaluate drift from warehouse tables, persist the result, and log it to MLflow."""
    as_of = as_of or date.today()
    js_threshold = float(os.getenv("DRIFT_JS_THRESHOLD", DEFAULT_JS_THRESHOLD))
    ratio_threshold = float(os.getenv("DRIFT_ERROR_RATIO", DEFAULT_ERROR_RATIO))

    with _connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT posted_date, skill, posting_count FROM {schema}.fct_skill_demand;")
        demand = cur.fetchall()
        cur.execute(f"SELECT skill, forecast_date, predicted_count, backtest_mae FROM {schema}.skill_forecasts;")
        forecasts = cur.fetchall()
        report = evaluate_drift(demand, forecasts, as_of, js_threshold, ratio_threshold)

        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {schema}.drift_runs (
                id BIGSERIAL PRIMARY KEY,
                as_of DATE NOT NULL,
                js_divergence DOUBLE PRECISION,
                realized_mae DOUBLE PRECISION,
                backtest_mae DOUBLE PRECISION,
                error_ratio DOUBLE PRECISION,
                skill_drift BOOLEAN NOT NULL,
                forecast_drift BOOLEAN NOT NULL,
                retrain_triggered BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        )
        cur.execute(
            f"""
            INSERT INTO {schema}.drift_runs
                (as_of, js_divergence, realized_mae, backtest_mae, error_ratio, skill_drift, forecast_drift)
            VALUES (%s, %s, %s, %s, %s, %s, %s);
            """,
            (
                report.as_of,
                report.js_divergence,
                report.realized_mae,
                report.backtest_mae,
                report.error_ratio,
                report.skill_drift,
                report.forecast_drift,
            ),
        )

    from analytics.mlflow_tracking import log_metrics

    metrics = {"skill_drift": float(report.skill_drift), "forecast_drift": float(report.forecast_drift)}
    for name in ("js_divergence", "realized_mae", "error_ratio"):
        value = getattr(report, name)
        if value is not None:
            metrics[name] = value
    log_metrics("drift-check", metrics, {"as_of": str(as_of), "js_threshold": js_threshold})
    return report


if __name__ == "__main__":
    print(run_drift_check())
