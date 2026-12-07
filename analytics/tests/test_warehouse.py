"""End-to-end on a real DuckDB file with the DEMO generator. Skipped where duckdb/statsmodels are not installed."""
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("statsmodels")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo_data  # noqa: E402
import forecast  # noqa: E402
import ingest  # noqa: E402
from common import connect  # noqa: E402

TODAY = pd.Timestamp("2030-01-01").date()


def write_demo(tmp_path, name="demo_x.csv", **kw):
    p = tmp_path / name
    demo_data.make_frame(**kw).to_csv(p, index=False)
    return p


def test_load_reload_and_overlap_never_duplicate(tmp_path):
    db = tmp_path / "t.duckdb"
    p = write_demo(tmp_path, months=3, per_month=100)
    s1 = ingest.ingest_file(p, db, today=TODAY)
    assert s1["status"] == "loaded" and s1["rows_rejected"] == 0
    assert ingest.ingest_file(p, db, today=TODAY)["status"] == "skipped"
    assert ingest.ingest_file(p, db, force=True, today=TODAY)["status"] == "loaded"
    con = connect(db, read_only=True)
    assert con.execute("SELECT COUNT(*) FROM fact_invoice").fetchone()[0] == s1["rows_loaded"]
    assert con.execute("SELECT COUNT(*) FROM load_audit").fetchone()[0] == 2


def test_views_reconcile_with_the_fact_table_per_currency(tmp_path):
    db = tmp_path / "t.duckdb"
    frame = demo_data.make_frame(months=3, per_month=100)
    frame.loc[:30, "currency"] = "USD"
    p = tmp_path / "demo_multi.csv"
    frame.to_csv(p, index=False)
    ingest.ingest_file(p, db, today=TODAY)
    con = connect(db, read_only=True)
    assert ingest.integrity_problems(con) == []
    cur = dict(con.execute("SELECT currency, invoice_count FROM v_kpis").fetchall())
    assert set(cur) == {"EUR", "USD"} and cur["USD"] == 31


def test_too_many_bad_rows_abort_the_whole_file_and_are_audited(tmp_path):
    db = tmp_path / "t.duckdb"
    frame = demo_data.make_frame(months=2, per_month=50)
    frame.loc[:20, "amount"] = "oops"
    p = tmp_path / "bad.csv"
    frame.to_csv(p, index=False)
    with pytest.raises(ingest.IngestAborted):
        ingest.ingest_file(p, db, today=TODAY)
    con = connect(db, read_only=True)
    assert con.execute("SELECT COUNT(*) FROM fact_invoice").fetchone()[0] == 0
    assert con.execute("SELECT status FROM load_audit").fetchone()[0] == "aborted"
    assert con.execute("SELECT COUNT(*) FROM rejected_rows").fetchone()[0] == 21


def test_a_few_bad_rows_are_refused_with_reason_and_the_rest_loads(tmp_path):
    db = tmp_path / "t.duckdb"
    frame = demo_data.make_frame(months=2, per_month=100)
    frame.loc[3, "currency"] = "eur"
    p = tmp_path / "some_bad.csv"
    frame.to_csv(p, index=False)
    s = ingest.ingest_file(p, db, today=TODAY)
    assert s["rows_rejected"] == 1 and s["rows_loaded"] == len(frame) - 1
    con = connect(db, read_only=True)
    assert "currency" in con.execute("SELECT reason FROM rejected_rows").fetchone()[0]


def test_data_outside_any_fixed_calendar_is_loaded_not_dropped(tmp_path):
    db = tmp_path / "t.duckdb"
    p = tmp_path / "old.csv"
    f = demo_data.make_frame(months=1, per_month=20, start="2009-05-01")
    f.to_csv(p, index=False)
    ingest.ingest_file(p, db, today=TODAY)
    con = connect(db, read_only=True)
    assert con.execute("SELECT SUM(invoice_count) FROM v_spend_by_month").fetchone()[0] == len(f)


def test_forecast_on_enough_history_beats_or_flags_the_baseline(tmp_path):
    db = tmp_path / "t.duckdb"
    p = write_demo(tmp_path, months=36, per_month=200)
    ingest.ingest_file(p, db, today=TODAY)
    con = connect(db)
    out = forecast.run(con)["EUR"]
    assert out["status"] in {"ok", "model_not_better_than_baseline"}
    assert math.isfinite(out["model_mape"]) and math.isfinite(out["baseline_mape"])
    assert con.execute("SELECT COUNT(*) FROM forecast_result WHERE kind = 'forecast'").fetchone()[0] == 6
