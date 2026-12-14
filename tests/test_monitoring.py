from datetime import date, datetime, timedelta, timezone

import pytest

from monitoring.drift_check import DriftReport, evaluate_drift, js_divergence, realized_forecast_mae
from monitoring.retrain_trigger import should_retrain

AS_OF = date(2026, 8, 31)


def test_js_divergence_bounds():
    same = {"python": 5, "sql": 5}
    assert js_divergence(same, {"python": 50, "sql": 50}) == pytest.approx(0.0)
    assert js_divergence({"a": 3}, {"b": 3}) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        js_divergence({}, {"a": 1})


def _demand(current_skill, reference_skill):
    rows = [(AS_OF - timedelta(days=i), reference_skill, 5) for i in range(8, 36)]  # reference window
    rows += [(AS_OF - timedelta(days=i), current_skill, 5) for i in range(0, 7)]  # current window
    return rows


def test_skill_mix_shift_is_flagged_and_stable_mix_is_not():
    shifted = evaluate_drift(_demand("rust", "python"), [], AS_OF)
    assert shifted.skill_drift and shifted.js_divergence > 0.9 and shifted.drifted
    stable = evaluate_drift(_demand("python", "python"), [], AS_OF)
    assert not stable.skill_drift and not stable.drifted


def test_too_little_data_is_not_judged():
    report = evaluate_drift([(AS_OF, "python", 3)], [], AS_OF)
    assert report.js_divergence is None and not report.skill_drift


def test_forecast_error_drift():
    day = date(2026, 8, 30)
    forecasts = [("python", day, 10.0, 1.0), ("python", date(2026, 9, 5), 10.0, 1.0)]  # 2nd is in the future
    assert realized_forecast_mae(forecasts, {("python", day): 4}, AS_OF) == (6.0, 1.0)
    report = evaluate_drift([(day, "python", 4)], forecasts, AS_OF)
    assert report.forecast_drift and report.error_ratio == 6.0
    assert realized_forecast_mae([("python", date(2026, 9, 5), 1.0, 1.0)], {}, AS_OF) is None


def _report(skill=False, forecast=False):
    return DriftReport(AS_OF, None, None, None, None, skill, forecast)


def test_retrain_decision_and_cooldown():
    now = datetime(2026, 8, 31, tzinfo=timezone.utc)
    assert should_retrain(_report(), None, now) == (False, "no drift detected")
    assert should_retrain(_report(skill=True), None, now) == (True, "drift in skill mix")
    assert should_retrain(_report(True, True), None, now)[1] == "drift in skill mix and forecast error"
    recent = now - timedelta(days=1)
    assert should_retrain(_report(skill=True), recent, now)[0] is False
    assert should_retrain(_report(skill=True), now - timedelta(days=4), now)[0] is True
