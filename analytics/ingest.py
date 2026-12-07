"""Load a REAL invoice extract into the star schema: validated, idempotent, incremental, audited.

    python analytics/ingest.py invoices.csv [--db PATH] [--max-reject-pct 5] [--force]

Input: UTF-8 CSV with a header row and these columns
  required  invoice_id, invoice_date (YYYY-MM-DD), supplier_id, supplier_name, cost_center_id, cost_center_name,
            amount (e.g. 1234.56: max 2 decimals, no separators, negative = credit note), currency (ISO 4217, upper case)
  optional  country, category, department

Rules, in this order of consequence:
  * a missing required column or an empty file aborts the load (nothing is written except the audit row);
  * a bad row is REFUSED with its reason (table rejected_rows) instead of being silently fixed or dropped;
  * if more than --max-reject-pct of the rows are refused, the whole file is refused (fail closed);
  * loading is an upsert on invoice_id, so re-running a file or loading an overlapping extract never duplicates;
  * everything lands in ONE transaction, followed by an integrity check; any failure rolls it all back.
"""
import argparse
import datetime
import hashlib
import re
import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd

REQUIRED = ["invoice_id", "invoice_date", "supplier_id", "supplier_name", "cost_center_id", "cost_center_name",
            "amount", "currency"]
OPTIONAL = ["country", "category", "department"]
AMOUNT_RE = re.compile(r"^-?\d{1,13}(\.\d{1,2})?$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class SchemaError(ValueError):
    """The file is not an invoice extract at all (missing columns, empty)."""


class IngestAborted(RuntimeError):
    """The file was refused as a whole."""


def read_source(path):
    """Everything is read as TEXT: no type guessing (leading zeros in IDs survive, 'NA' is not turned into NaN)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def validate_frame(df, today=None):
    """Return (clean, rejected). `clean` has typed columns; `rejected` has source_row, invoice_id, reason."""
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise SchemaError(f"missing required column(s): {', '.join(missing)}")
    if len(df) == 0:
        raise SchemaError("the file has no data rows")
    today = today or datetime.date.today()

    df = df.copy()
    for c in REQUIRED + [c for c in OPTIONAL if c in df.columns]:
        df[c] = df[c].str.strip()
    for c in OPTIONAL:
        if c not in df.columns:
            df[c] = ""
    df["source_row"] = range(2, len(df) + 2)                      # line number in the file (header is line 1)

    reason = pd.Series("", index=df.index, dtype=object)

    def flag(mask, text):
        nonlocal reason
        reason = reason.mask(mask & (reason == ""), text)

    for c in REQUIRED:
        flag(df[c] == "", f"missing {c}")
    flag(~df["currency"].str.match(CURRENCY_RE), "currency must be an upper-case ISO 4217 code")
    dates = pd.to_datetime(df["invoice_date"], format="%Y-%m-%d", errors="coerce")
    dates = dates.where(df["invoice_date"].str.match(DATE_RE))     # pandas also accepts 2025-1-5; the contract does not
    flag(dates.isna(), "invoice_date must be a real date in YYYY-MM-DD")
    flag(dates > pd.Timestamp(today) + pd.Timedelta(days=1), "invoice_date is in the future")
    flag(~df["amount"].str.match(AMOUNT_RE), "amount must look like 1234.56 (max 2 decimals, no separators)")
    flag(df["amount"].str.match(AMOUNT_RE) & (df["amount"].map(lambda s: Decimal(s) if AMOUNT_RE.match(s) else 1) == 0),
         "amount is zero")

    ok = reason == ""
    later_wins = ok & df.duplicated("invoice_id", keep="last")
    flag(later_wins, "duplicate invoice_id in file (the later row wins)")

    rejected = pd.DataFrame({"source_row": df.loc[reason != "", "source_row"], "invoice_id": df.loc[reason != "", "invoice_id"],
                             "reason": reason[reason != ""]}).reset_index(drop=True)
    clean = df.loc[reason == ""].copy()
    clean["invoice_date"] = dates[reason == ""].dt.date
    clean["amount"] = clean["amount"].map(lambda s: f"{Decimal(s):.2f}")
    clean = clean.reset_index(drop=True)
    for c in OPTIONAL:                                            # empty optional text becomes NULL, on any pandas version
        clean[c] = pd.Series([None if v == "" else v for v in clean[c]], dtype=object)
    return clean, rejected


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_dim_date(con, first, last):
    days = pd.date_range(first, last, freq="D")
    dim = pd.DataFrame({"date_key": days.strftime("%Y%m%d").astype(int), "full_date": days.date,
                        "year": days.year, "month": days.month, "year_month": days.strftime("%Y-%m")})
    con.register("df_dim_date", dim)
    con.execute("INSERT INTO dim_date SELECT date_key, full_date, year, month, year_month FROM df_dim_date "
                "WHERE true ON CONFLICT (date_key) DO NOTHING")
    con.unregister("df_dim_date")


def integrity_problems(con):
    """Empty list = consistent. Orphan keys would be silently dropped by the views' inner joins."""
    problems = []
    for label, sql in (
        ("invoices without a date row", "SELECT COUNT(*) FROM fact_invoice f LEFT JOIN dim_date d ON f.date_key = d.date_key WHERE d.date_key IS NULL"),
        ("invoices without a supplier", "SELECT COUNT(*) FROM fact_invoice f LEFT JOIN dim_supplier s ON f.supplier_id = s.supplier_id WHERE s.supplier_id IS NULL"),
        ("invoices without a cost center", "SELECT COUNT(*) FROM fact_invoice f LEFT JOIN dim_cost_center c ON f.cost_center_id = c.cost_center_id WHERE c.cost_center_id IS NULL"),
    ):
        n = con.execute(sql).fetchone()[0]
        if n:
            problems.append(f"{n} {label}")
    fact = dict((r[0], (float(r[1]), r[2])) for r in con.execute(
        "SELECT currency, SUM(amount), COUNT(*) FROM fact_invoice GROUP BY currency").fetchall())
    view = dict((r[0], (float(r[1]), r[2])) for r in con.execute(
        "SELECT currency, SUM(total_spend), SUM(invoice_count) FROM v_spend_by_month GROUP BY currency").fetchall())
    for cur in sorted(set(fact) | set(view)):
        f, v = fact.get(cur, (0.0, 0)), view.get(cur, (0.0, 0))
        if f[1] != v[1] or abs(f[0] - v[0]) > 0.005 * max(1, f[1]):
            problems.append(f"{cur}: fact table has {f[1]} invoices / {f[0]:.2f}, the views report {v[1]} / {v[0]:.2f}")
    return problems


def _next_load_id(con):
    return con.execute("SELECT COALESCE(MAX(load_id), 0) + 1 FROM load_audit").fetchone()[0]


def _audit(con, load_id, source, sha, rows_in, rows_loaded, rejected, status):
    con.execute("INSERT INTO load_audit VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [load_id, datetime.datetime.now(), source, sha, rows_in, rows_loaded, len(rejected), status])
    if len(rejected):
        r = rejected.assign(load_id=load_id)[["load_id", "source_row", "invoice_id", "reason"]]
        con.register("df_rej", r)
        con.execute("INSERT INTO rejected_rows SELECT load_id, source_row, invoice_id, reason FROM df_rej")
        con.unregister("df_rej")


def ingest_file(path, db_path=None, max_reject_pct=5.0, force=False, today=None):
    """Load one extract. Returns a summary dict. Raises SchemaError / IngestAborted / RuntimeError."""
    from common import DB_PATH, connect, run_sql_file
    path = Path(path)
    sha = file_sha256(path)
    df = read_source(path)
    clean, rejected = validate_frame(df, today)          # SchemaError propagates: nothing is written
    rows_in = len(df)

    con = connect(db_path or DB_PATH)
    try:
        run_sql_file(con, "schema.sql")
        load_id = _next_load_id(con)
        pct = 100.0 * len(rejected) / rows_in
        if pct > max_reject_pct:
            _audit(con, load_id, path.name, sha, rows_in, 0, rejected, "aborted")
            raise IngestAborted(f"{len(rejected)} of {rows_in} rows ({pct:.1f}%) were refused, more than the allowed "
                                f"{max_reject_pct}%. Nothing was loaded; see rejected_rows for load {load_id}.")
        if not force and con.execute("SELECT COUNT(*) FROM load_audit WHERE source_sha256 = ? AND status = 'loaded'",
                                     [sha]).fetchone()[0]:
            return {"status": "skipped", "reason": "this exact file was already loaded (use --force)", "load_id": None}
        if len(clean) == 0:
            _audit(con, load_id, path.name, sha, rows_in, 0, rejected, "aborted")
            raise IngestAborted("no valid rows in the file")

        con.execute("BEGIN")
        try:
            sup = (clean.drop_duplicates("supplier_id", keep="last")[["supplier_id", "supplier_name", "country", "category"]])
            cc = (clean.drop_duplicates("cost_center_id", keep="last")[["cost_center_id", "cost_center_name", "department"]])
            conflicts = int((clean.groupby("supplier_id")["supplier_name"].nunique() > 1).sum()
                            + (clean.groupby("cost_center_id")["cost_center_name"].nunique() > 1).sum())
            con.register("df_sup", sup)
            con.execute("INSERT INTO dim_supplier SELECT * FROM df_sup WHERE true ON CONFLICT (supplier_id) DO UPDATE "
                        "SET supplier_name = excluded.supplier_name, country = excluded.country, category = excluded.category")
            con.register("df_cc", cc)
            con.execute("INSERT INTO dim_cost_center SELECT * FROM df_cc WHERE true ON CONFLICT (cost_center_id) DO UPDATE "
                        "SET cost_center_name = excluded.cost_center_name, department = excluded.department")
            ensure_dim_date(con, min(clean["invoice_date"]), max(clean["invoice_date"]))
            fact = pd.DataFrame({
                "invoice_id": clean["invoice_id"],
                "date_key": pd.to_datetime(clean["invoice_date"]).dt.strftime("%Y%m%d").astype(int),
                "supplier_id": clean["supplier_id"], "cost_center_id": clean["cost_center_id"],
                "currency": clean["currency"], "amount": clean["amount"]})
            con.register("df_fact", fact)
            con.execute("INSERT INTO fact_invoice SELECT invoice_id, date_key, supplier_id, cost_center_id, currency, "
                        "CAST(amount AS DECIMAL(18, 2)) FROM df_fact WHERE true ON CONFLICT (invoice_id) DO UPDATE SET "
                        "date_key = excluded.date_key, supplier_id = excluded.supplier_id, "
                        "cost_center_id = excluded.cost_center_id, currency = excluded.currency, amount = excluded.amount")
            run_sql_file(con, "views.sql")
            problems = integrity_problems(con)
            if problems:
                raise RuntimeError("integrity check failed, load rolled back: " + "; ".join(problems))
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        _audit(con, load_id, path.name, sha, rows_in, len(clean), rejected, "loaded")
        return {"status": "loaded", "load_id": load_id, "rows_in": rows_in, "rows_loaded": len(clean),
                "rows_rejected": len(rejected), "dimension_name_conflicts": conflicts}
    finally:
        con.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--db", default=None)
    ap.add_argument("--max-reject-pct", type=float, default=5.0)
    ap.add_argument("--force", action="store_true", help="load even if this exact file was loaded before")
    args = ap.parse_args(argv)
    try:
        summary = ingest_file(args.file, args.db, args.max_reject_pct, args.force)
    except (SchemaError, IngestAborted, RuntimeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
