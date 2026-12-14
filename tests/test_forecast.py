from datetime import date, timedelta

from analytics.forecast import (
    build_daily_series,
    compute_forecasts,
    predict_linear_trend,
    predict_moving_average,
)

START = date(2026, 8, 1)


def _rows(skill, values):
    return [(START + timedelta(days=i), skill, v) for i, v in enumerate(values) if v]


def test_series_fills_missing_days_with_zero():
    series = build_daily_series([(START, "a", 2), (START + timedelta(days=3), "a", 1)])
    assert series["a"] == [2.0, 0.0, 0.0, 1.0]


def test_models_basic_behaviour():
    assert predict_moving_average([9.0] * 3 + [3.0] * 7, 3) == [3.0, 3.0, 3.0]
    rising = predict_linear_trend([float(i) for i in range(20)], 3)
    assert [round(x, 6) for x in rising] == [20.0, 21.0, 22.0]
    assert min(predict_linear_trend([10.0 - i for i in range(10)] + [0.0] * 5, 3)) >= 0.0


def test_linear_trend_wins_on_trending_skill():
    forecasts = compute_forecasts(_rows("python", list(range(1, 29))))
    assert {f.model for f in forecasts} == {"linear_trend"}
    assert len(forecasts) == 7
    assert forecasts[0].forecast_date == START + timedelta(days=28)
    assert forecasts[0].predicted_count > 25


def test_short_history_skipped_and_empty_input():
    assert compute_forecasts(_rows("rust", [1] * 5)) == []
    assert compute_forecasts([]) == []
