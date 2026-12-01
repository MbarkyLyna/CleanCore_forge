"""Analytics tests: star schema loads, the modeled views reconcile with the legacy table, forecast runs."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # analytics/ modules import each other by name

import build   # noqa: E402
import forecast   # noqa: E402


def make_db(tmp_path, seed=build.SEED):
    return build.build(str(tmp_path / "t.duckdb"), seed)


def test_star_schema_has_36_months_and_rows(tmp_path):
    con = make_db(tmp_path)
    assert con.execute("SELECT COUNT(DISTINCT year_month) FROM dim_date").fetchone()[0] == 36
    assert con.execute("SELECT COUNT(*) FROM fact_invoice").fetchone()[0] > 50_000


def test_view_total_matches_legacy_total(tmp_path):
    con = make_db(tmp_path)
    legacy = con.execute("SELECT SUM(amount) FROM legacy_invoice_wide").fetchone()[0]
    modeled = con.execute("SELECT total_spend FROM v_kpis").fetchone()[0]
    assert math.isclose(float(legacy), modeled, rel_tol=1e-9)


def test_same_seed_gives_same_data():
    first, second = build.make_data(), build.make_data()
    assert first[3].equals(second[3])               # the fact tables are identical


def test_mape_formula():
    assert math.isclose(forecast.mape([100, 200], [110, 180]), 10.0)


def test_forecast_runs_and_stores_result(tmp_path):
    con = make_db(tmp_path)
    score, frame = forecast.run(con)
    assert math.isfinite(score) and score >= 0
    assert set(frame["kind"]) == {"actual", "backtest", "forecast"}
    assert con.execute("SELECT COUNT(*) FROM forecast_result WHERE kind = 'forecast'").fetchone()[0] == 6
