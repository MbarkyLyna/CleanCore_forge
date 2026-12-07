"""Holt-Winters forecast of monthly spend, PER CURRENCY, judged against a seasonal-naive baseline.

Guards against what breaks on real data:
  * the last month is dropped if the data does not reach its last day (a half month looks like a collapse in spend);
  * months without invoices are zero-filled so the series is contiguous;
  * with fewer than MIN_TRAIN months to train on, NO forecast is produced (status 'insufficient_history'): Holt-Winters
    needs two full seasons, and a number from less would be invented;
  * the model is compared with 'same month last year'. If it does not beat that, the result says so (beats_baseline).
Stores forecast_result(currency, year_month, kind, value) and forecast_metrics(...).
"""
import datetime

import numpy as np
import pandas as pd

HOLDOUT = 6        # months kept back to measure the error
PERIOD = 12
MIN_TRAIN = 24     # two full seasons


def mape(actual, predicted):
    """Mean absolute percentage error in percent. Months with actual == 0 are skipped; NaN if none remain."""
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    keep = a != 0
    if not keep.any():
        return float("nan")
    return float(np.mean(np.abs((a[keep] - p[keep]) / a[keep])) * 100)


def seasonal_naive(y, holdout, period=PERIOD):
    """Prediction for each of the last `holdout` points = the value `period` months earlier."""
    y = np.asarray(y, float)
    if len(y) < holdout + period:
        raise ValueError("not enough history for a seasonal-naive baseline")
    return y[len(y) - holdout - period: len(y) - period]


def month_series(rows, max_date):
    """rows: DataFrame(year_month, total_spend) for ONE currency. Returns a contiguous, COMPLETE-months Series."""
    s = pd.Series(rows["total_spend"].to_numpy(float), index=pd.PeriodIndex(rows["year_month"], freq="M")).sort_index()
    if s.empty:
        return s
    if (pd.Timestamp(max_date) + pd.Timedelta(days=1)).day != 1:          # data stops mid-month
        s = s[s.index < pd.Period(max_date, freq="M")]
    if s.empty:
        return s
    return s.reindex(pd.period_range(s.index[0], s.index[-1], freq="M"), fill_value=0.0)


def fit(values):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing    # imported here: heavy, and only needed to fit
    return ExponentialSmoothing(values, trend="add", seasonal="add", seasonal_periods=PERIOD).fit()


def evaluate(series, holdout=HOLDOUT):
    """Return (metrics dict, frame of actual/backtest/forecast rows or None)."""
    n = len(series)
    base = {"months": n, "holdout": holdout, "model_mape": None, "baseline_mape": None, "beats_baseline": None}
    if n - holdout < MIN_TRAIN:
        return {**base, "status": "insufficient_history",
                "note": f"{n} complete months; need at least {MIN_TRAIN + holdout} (two seasons to train + {holdout} to test)"}, None
    y = series.to_numpy(float)
    backtest = fit(y[:-holdout]).forecast(holdout)
    model_mape = mape(y[-holdout:], backtest)
    baseline_mape = mape(y[-holdout:], seasonal_naive(y, holdout))
    future = fit(y).forecast(holdout)
    months = [str(series.index[-1] + i) for i in range(1, holdout + 1)]
    frame = pd.concat([
        pd.DataFrame({"year_month": [str(p) for p in series.index], "kind": "actual", "value": y}),
        pd.DataFrame({"year_month": [str(p) for p in series.index[-holdout:]], "kind": "backtest", "value": backtest}),
        pd.DataFrame({"year_month": months, "kind": "forecast", "value": future})], ignore_index=True)
    beats = bool(model_mape < baseline_mape)
    return {**base, "model_mape": model_mape, "baseline_mape": baseline_mape, "beats_baseline": beats,
            "status": "ok" if beats else "model_not_better_than_baseline",
            "note": "" if beats else "Holt-Winters did not beat 'same month last year'; do not rely on this forecast"}, frame


def run(con, holdout=HOLDOUT):
    max_date = con.execute("SELECT MAX(d.full_date) FROM fact_invoice f JOIN dim_date d ON f.date_key = d.date_key").fetchone()[0]
    if max_date is None:
        raise RuntimeError("no invoices loaded; run ingest first")
    con.execute("DROP TABLE IF EXISTS forecast_result")
    con.execute("DROP TABLE IF EXISTS forecast_metrics")
    con.execute("CREATE TABLE forecast_result (currency VARCHAR, year_month VARCHAR, kind VARCHAR, value DOUBLE)")
    con.execute("CREATE TABLE forecast_metrics (currency VARCHAR, months INTEGER, holdout INTEGER, model_mape DOUBLE, "
                "baseline_mape DOUBLE, beats_baseline BOOLEAN, status VARCHAR, note VARCHAR, last_complete_month VARCHAR)")
    out = {}
    for (currency,) in con.execute("SELECT DISTINCT currency FROM v_spend_by_month ORDER BY 1").fetchall():
        rows = con.execute("SELECT year_month, total_spend FROM v_spend_by_month WHERE currency = ? ORDER BY year_month",
                           [currency]).df()
        series = month_series(rows, max_date)
        metrics, frame = evaluate(series, holdout)
        out[currency] = metrics
        last = str(series.index[-1]) if len(series) else None
        con.execute("INSERT INTO forecast_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [currency, metrics["months"], holdout, metrics["model_mape"], metrics["baseline_mape"],
                     metrics["beats_baseline"], metrics["status"], metrics["note"], last])
        if frame is not None:
            frame.insert(0, "currency", currency)
            con.register("df_fc", frame)
            con.execute("INSERT INTO forecast_result SELECT currency, year_month, kind, value FROM df_fc")
            con.unregister("df_fc")
    return out


if __name__ == "__main__":
    from common import connect
    con = connect()
    for cur, m in run(con).items():
        if m["model_mape"] is None:
            print(f"{cur}: {m['status']}: {m['note']}")
        else:
            print(f"{cur}: Holt-Winters MAPE {m['model_mape']:.2f}% vs seasonal-naive {m['baseline_mape']:.2f}% "
                  f"on the last {m['holdout']} months -> {m['status']}")
