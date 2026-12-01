"""Holt-Winters forecast of monthly spend plus a MAPE backtest on a held-out period."""
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from common import connect

HOLDOUT = 6      # months kept back to measure the error


def mape(actual, predicted):
    """Mean absolute percentage error, in percent."""
    actual, predicted = np.asarray(actual, float), np.asarray(predicted, float)
    return float(np.mean(np.abs((actual - predicted) / actual)) * 100)


def fit(values):
    return ExponentialSmoothing(values, trend="add", seasonal="add", seasonal_periods=12).fit()


def run(con, holdout=HOLDOUT):
    """Backtest on the last `holdout` months, refit on everything, forecast `holdout` months ahead.
    Stores the result in table forecast_result(year_month, kind, value) and returns (score, frame)."""
    series = con.execute("SELECT year_month, total_spend FROM v_spend_by_month ORDER BY year_month").df()
    y = series["total_spend"].to_numpy(float)
    backtest = fit(y[:-holdout]).forecast(holdout)
    score = mape(y[-holdout:], backtest)
    future = fit(y).forecast(holdout)

    last = pd.Period(series["year_month"].iloc[-1], freq="M")
    future_months = [str(last + i) for i in range(1, holdout + 1)]
    frame = pd.concat([
        pd.DataFrame({"year_month": series["year_month"], "kind": "actual", "value": y}),
        pd.DataFrame({"year_month": series["year_month"].iloc[-holdout:], "kind": "backtest", "value": backtest}),
        pd.DataFrame({"year_month": future_months, "kind": "forecast", "value": future}),
    ], ignore_index=True)
    con.execute("DROP TABLE IF EXISTS forecast_result")
    con.register("df_tmp", frame)
    con.execute("CREATE TABLE forecast_result AS SELECT * FROM df_tmp")
    con.unregister("df_tmp")
    return score, frame


if __name__ == "__main__":
    con = connect()
    score, _ = run(con)
    print(f"Holt-Winters (additive trend + additive seasonality, period 12), "
          f"MAPE on the last {HOLDOUT} months: {score:.2f}%")
