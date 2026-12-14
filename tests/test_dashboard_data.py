from datetime import date

from dashboard.data import drift_summary, rank_trends


def test_rank_trends_orders_filters_and_marks_new():
    rows = [
        ("python", 20, 10, 1.0),
        ("sql", 12, 10, 0.2),
        ("rust", 9, 0, None),  # no baseline -> after the ranked growers
        ("cobol", 2, 1, 1.0),  # below min_count -> dropped as noise
        ("go", 6, 8, -0.25),
    ]
    out = rank_trends(rows)
    assert [r["skill"] for r in out] == ["python", "sql", "go", "rust"]
    assert out[0]["growth_pct"] == 100.0 and out[-1]["growth_pct"] is None
    assert len(rank_trends(rows, n=2)) == 2


def test_drift_summary():
    assert drift_summary(None) == "No drift checks have run yet."
    d = date(2026, 8, 31)
    assert "no drift" in drift_summary((d, 0.01, 0.5, False, False))
    assert drift_summary((d, 0.4, 3.0, True, True)) == "Drift detected as of 2026-08-31 in skill mix and forecast error."
