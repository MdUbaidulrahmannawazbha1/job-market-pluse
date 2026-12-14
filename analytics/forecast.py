from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Iterable

from dotenv import load_dotenv

from analytics.mlflow_tracking import log_metrics

HORIZON_DAYS = 7
MIN_HISTORY_DAYS = 14  # need enough points for a holdout backtest


@dataclass(frozen=True)
class SkillForecast:
    skill: str
    model: str
    forecast_date: date
    predicted_count: float
    backtest_mae: float


def build_daily_series(rows: Iterable[tuple[date, str, int]]) -> dict[str, list[float]]:
    """Dense daily series per skill (missing days = 0), from first to last date seen across all skills."""
    by_skill: dict[str, dict[date, int]] = defaultdict(dict)
    all_dates: list[date] = []
    for posted_date, skill, count in rows:
        by_skill[skill][posted_date] = by_skill[skill].get(posted_date, 0) + count
        all_dates.append(posted_date)
    if not all_dates:
        return {}
    start, end = min(all_dates), max(all_dates)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return {skill: [float(d.get(day, 0)) for day in days] for skill, d in by_skill.items()}


def predict_moving_average(history: list[float], horizon: int, window: int = 7) -> list[float]:
    recent = history[-window:]
    level = sum(recent) / len(recent)
    return [level] * horizon


def predict_linear_trend(history: list[float], horizon: int, window: int = 14) -> list[float]:
    """Least-squares line over the last `window` points, extrapolated; clipped at 0."""
    ys = history[-window:]
    n = len(ys)
    xs = list(range(n))
    x_mean, y_mean = sum(xs) / n, sum(ys) / n
    denom = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denom if denom else 0.0
    intercept = y_mean - slope * x_mean
    return [max(0.0, intercept + slope * (n + i)) for i in range(horizon)]


MODELS: dict[str, Callable[[list[float], int], list[float]]] = {
    "moving_average": predict_moving_average,
    "linear_trend": predict_linear_trend,
}


def backtest_mae(model: Callable[[list[float], int], list[float]], series: list[float], holdout: int) -> float:
    train, actual = series[:-holdout], series[-holdout:]
    predicted = model(train, holdout)
    return sum(abs(a - p) for a, p in zip(actual, predicted)) / holdout


def forecast_series(
    skill: str, series: list[float], last_date: date, horizon: int = HORIZON_DAYS
) -> list[SkillForecast] | None:
    """Pick the model with the lowest holdout MAE and forecast `horizon` days ahead."""
    if len(series) < MIN_HISTORY_DAYS:
        return None
    holdout = min(horizon, len(series) // 3)
    scores = {name: backtest_mae(fn, series, holdout) for name, fn in MODELS.items()}
    best = min(scores, key=scores.get)  # ties resolve to the simpler, first-listed model
    predictions = MODELS[best](series, horizon)
    return [
        SkillForecast(skill, best, last_date + timedelta(days=i + 1), round(p, 4), round(scores[best], 4))
        for i, p in enumerate(predictions)
    ]


def compute_forecasts(
    rows: Iterable[tuple[date, str, int]], horizon: int = HORIZON_DAYS
) -> list[SkillForecast]:
    rows = list(rows)
    if not rows:
        return []
    last_date = max(r[0] for r in rows)
    out: list[SkillForecast] = []
    for skill, series in sorted(build_daily_series(rows).items()):
        result = forecast_series(skill, series, last_date, horizon)
        if result:
            out.extend(result)
    return out


def _connect() -> Any:
    import psycopg2

    load_dotenv()
    return psycopg2.connect(os.environ["DATABASE_URL"])


def forecast_skill_trends(schema: str = "analytics", horizon: int = HORIZON_DAYS) -> list[SkillForecast]:
    """Forecast daily demand per skill from fct_skill_demand, store results, log metrics to MLflow."""
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT posted_date, skill, posting_count FROM {schema}.fct_skill_demand;")
        forecasts = compute_forecasts(cur.fetchall(), horizon)

        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {schema}.skill_forecasts (
                skill TEXT NOT NULL,
                forecast_date DATE NOT NULL,
                model TEXT NOT NULL,
                predicted_count DOUBLE PRECISION NOT NULL,
                backtest_mae DOUBLE PRECISION NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (skill, forecast_date)
            );
            """
        )
        for f in forecasts:
            cur.execute(
                f"""
                INSERT INTO {schema}.skill_forecasts (skill, forecast_date, model, predicted_count, backtest_mae)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (skill, forecast_date) DO UPDATE SET
                    model = EXCLUDED.model,
                    predicted_count = EXCLUDED.predicted_count,
                    backtest_mae = EXCLUDED.backtest_mae,
                    created_at = NOW();
                """,
                (f.skill, f.forecast_date, f.model, f.predicted_count, f.backtest_mae),
            )

    if forecasts:
        per_skill = {f.skill: f for f in forecasts}
        log_metrics(
            run_name="skill-forecast",
            metrics={
                "skills_forecast": float(len(per_skill)),
                "mean_backtest_mae": sum(f.backtest_mae for f in per_skill.values()) / len(per_skill),
            },
            params={"horizon_days": horizon, "models": ",".join(MODELS)},
        )
    return forecasts


if __name__ == "__main__":
    forecast_skill_trends()
