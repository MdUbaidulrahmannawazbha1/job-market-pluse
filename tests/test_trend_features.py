from datetime import date

from analytics.trend_features import compute_trend_features

AS_OF = date(2026, 8, 29)


def test_growth_between_windows():
    rows = [
        (date(2026, 8, 28), "python", 6),  # current window
        (date(2026, 8, 25), "python", 4),  # current window
        (date(2026, 8, 20), "python", 5),  # previous window
    ]
    (trend,) = compute_trend_features(rows, AS_OF)
    assert (trend.count_7d, trend.prev_count_7d) == (10, 5)
    assert trend.growth_rate == 1.0


def test_no_baseline_gives_none_growth():
    (trend,) = compute_trend_features([(date(2026, 8, 29), "rust", 3)], AS_OF)
    assert trend.count_7d == 3 and trend.growth_rate is None


def test_window_boundaries_and_old_rows_ignored():
    rows = [
        (date(2026, 8, 22), "go", 2),  # boundary: belongs to previous window
        (date(2026, 8, 30), "go", 9),  # future: ignored
        (date(2026, 8, 1), "go", 9),  # too old: ignored
    ]
    (trend,) = compute_trend_features(rows, AS_OF)
    assert (trend.count_7d, trend.prev_count_7d) == (0, 2)
    assert trend.growth_rate == -1.0
