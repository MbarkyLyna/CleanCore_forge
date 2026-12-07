"""Forecast helpers that need neither DuckDB nor statsmodels."""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import forecast  # noqa: E402


def rows(start, n, value=100.0):
    months = pd.period_range(start, periods=n, freq="M")
    return pd.DataFrame({"year_month": [str(m) for m in months], "total_spend": [value] * n})


def test_mape_formula_and_zero_handling():
    assert math.isclose(forecast.mape([100, 200], [110, 180]), 10.0)
    assert math.isclose(forecast.mape([0, 100], [5, 110]), 10.0)          # the zero month is skipped, not a crash
    assert math.isnan(forecast.mape([0, 0], [1, 1]))


def test_seasonal_naive_is_same_month_last_year():
    y = np.arange(1, 25)                               # 24 months
    assert list(forecast.seasonal_naive(y, 6)) == [7, 8, 9, 10, 11, 12]    # predictions for months 19..24 are months 7..12
    with pytest.raises(ValueError):
        forecast.seasonal_naive(np.arange(10), 6)


def test_partial_last_month_is_dropped():
    s = forecast.month_series(rows("2024-01", 3), max_date="2024-03-14")
    assert [str(p) for p in s.index] == ["2024-01", "2024-02"]


def test_complete_last_month_is_kept_including_leap_february():
    assert len(forecast.month_series(rows("2024-01", 3), max_date="2024-03-31")) == 3
    assert len(forecast.month_series(rows("2023-12", 3), max_date="2024-02-29")) == 3
    assert len(forecast.month_series(rows("2023-12", 3), max_date="2024-02-28")) == 2


def test_gaps_are_zero_filled_so_the_series_is_contiguous():
    r = pd.DataFrame({"year_month": ["2024-01", "2024-04"], "total_spend": [10.0, 40.0]})
    s = forecast.month_series(r, max_date="2024-04-30")
    assert list(s.values) == [10.0, 0.0, 0.0, 40.0]


def test_empty_input_does_not_crash():
    assert forecast.month_series(pd.DataFrame({"year_month": [], "total_spend": []}), "2024-01-31").empty


def test_short_history_gives_no_forecast_instead_of_an_invented_one():
    s = forecast.month_series(rows("2023-01", 20), max_date="2024-08-31")
    metrics, frame = forecast.evaluate(s)
    assert frame is None and metrics["status"] == "insufficient_history" and "need at least 30" in metrics["note"]
    assert metrics["model_mape"] is None
