"""Build analytics.duckdb: star schema, synthetic data (fixed seed), views, legacy wide table.

The data is SYNTHETIC. Invoice counts follow a trend plus yearly seasonality so the
forecast has something to learn; amounts are log-normal.
"""
import os

import numpy as np
import pandas as pd

from common import DB_PATH, connect, run_sql_file

SEED = 42
MONTHS = 36
START = "2023-01-01"
SUPPLIERS = 12
COST_CENTERS = 8


def make_data(seed=SEED):
    rng = np.random.default_rng(seed)
    suppliers = pd.DataFrame({
        "supplier_id": range(1, SUPPLIERS + 1),
        "supplier_name": [f"Supplier {i:02d}" for i in range(1, SUPPLIERS + 1)],
        "country": rng.choice(["DE", "FR", "GB", "US", "TN"], SUPPLIERS),
        "category": rng.choice(["IT", "Facilities", "Logistics", "Consulting"], SUPPLIERS),
    })
    cost_centers = pd.DataFrame({
        "cost_center_id": range(1, COST_CENTERS + 1),
        "cost_center_name": [f"CC-{i:02d}" for i in range(1, COST_CENTERS + 1)],
        "department": rng.choice(["Finance", "Operations", "Sales", "R&D"], COST_CENTERS),
    })
    months = pd.date_range(START, periods=MONTHS, freq="MS")
    dates = pd.date_range(months[0], months[-1] + pd.offsets.MonthEnd(0), freq="D")
    dim_date = pd.DataFrame({
        "date_key": dates.strftime("%Y%m%d").astype(int), "full_date": dates.date,
        "year": dates.year, "month": dates.month, "year_month": dates.strftime("%Y-%m"),
    })

    supplier_weights = rng.dirichlet(np.ones(SUPPLIERS))
    rows = []
    for m, start in enumerate(months):
        count = int(3000 * (1 + 0.004 * m) * (1 + 0.25 * np.sin(2 * np.pi * m / 12)))
        days = rng.integers(0, start.days_in_month, count)
        rows.append(pd.DataFrame({
            "date_key": (start + pd.to_timedelta(days, unit="D")).strftime("%Y%m%d").astype(int),
            "supplier_id": rng.choice(suppliers["supplier_id"], count, p=supplier_weights),
            "cost_center_id": rng.integers(1, COST_CENTERS + 1, count),
            "amount": np.round(rng.lognormal(6.5, 0.8, count), 2),
        }))
    fact = pd.concat(rows, ignore_index=True)
    fact.insert(0, "invoice_id", range(1, len(fact) + 1))
    return suppliers, cost_centers, dim_date, fact


def build(path=DB_PATH, seed=SEED):
    path = str(path)
    for suffix in ("", ".wal"):          # start from an empty database every time
        if os.path.exists(path + suffix):
            os.remove(path + suffix)
    suppliers, cost_centers, dim_date, fact = make_data(seed)
    con = connect(path)
    run_sql_file(con, "schema.sql")
    for table, df in (("dim_supplier", suppliers), ("dim_cost_center", cost_centers),
                      ("dim_date", dim_date), ("fact_invoice", fact)):
        con.register("df_tmp", df)
        con.execute(f"INSERT INTO {table} SELECT * FROM df_tmp")
        con.unregister("df_tmp")
    run_sql_file(con, "views.sql")
    # The "legacy" way: everything pre-joined into ONE wide table (names repeated on every row),
    # which every report then queries directly with its own copy of the formulas.
    con.execute("""
        CREATE TABLE legacy_invoice_wide AS
        SELECT f.invoice_id, d.full_date AS invoice_date, s.supplier_name, s.country, s.category,
               c.cost_center_name, c.department, f.amount
        FROM fact_invoice f
        JOIN dim_date d ON f.date_key = d.date_key
        JOIN dim_supplier s ON f.supplier_id = s.supplier_id
        JOIN dim_cost_center c ON f.cost_center_id = c.cost_center_id""")
    return con


if __name__ == "__main__":
    con = build()
    rows = con.execute("SELECT COUNT(*) FROM fact_invoice").fetchone()[0]
    print(f"built {DB_PATH.name}: {rows} invoices, seed {SEED}")
