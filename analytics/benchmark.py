"""Time a pre-joined 'legacy' flat table against the modeled views ON YOUR LOADED DATA. Real timings.

The legacy table is built as a TEMP table for the benchmark only (it is not part of the warehouse).
Median of REPEATS runs on a warm connection. On a small dataset expect little difference: the value of the model is
one shared definition of each measure, not speed.
"""
import statistics
import time

from common import HERE, connect

REPEATS = 7

QUERIES = {
    "monthly spend by supplier and cost center": (
        "SELECT currency, year_month, supplier_name, cost_center_name, SUM(amount), COUNT(*) FROM legacy_invoice_wide GROUP BY 1, 2, 3, 4",
        "SELECT currency, year_month, supplier_name, cost_center_name, SUM(total_spend), SUM(invoice_count) FROM v_spend_monthly GROUP BY 1, 2, 3, 4",
    ),
    "total spend per supplier": (
        "SELECT currency, supplier_id, SUM(amount), COUNT(*) FROM legacy_invoice_wide GROUP BY 1, 2",
        "SELECT currency, supplier_id, total_spend, invoice_count FROM v_spend_by_supplier",
    ),
    "KPI row": (
        "SELECT currency, SUM(amount), COUNT(*), SUM(amount) / COUNT(*), COUNT(DISTINCT supplier_id) FROM legacy_invoice_wide GROUP BY 1",
        "SELECT currency, total_spend, invoice_count, avg_invoice, suppliers FROM v_kpis",
    ),
}


def median_ms(con, sql):
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        con.execute(sql).fetchall()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def main():
    con = connect()
    con.execute("""CREATE OR REPLACE TEMP TABLE legacy_invoice_wide AS
        SELECT f.invoice_id, d.year_month, d.full_date AS invoice_date, f.currency, s.supplier_id, s.supplier_name,
               c.cost_center_name, f.amount
        FROM fact_invoice f JOIN dim_date d ON f.date_key = d.date_key
        JOIN dim_supplier s ON f.supplier_id = s.supplier_id JOIN dim_cost_center c ON f.cost_center_id = c.cost_center_id""")
    rows = con.execute("SELECT COUNT(*) FROM fact_invoice").fetchone()[0]
    lines = ["# Benchmark results", "", f"Measured by `analytics/benchmark.py`: median of {REPEATS} runs, DuckDB, {rows} invoice rows.", "",
             "| query | legacy flat table (ms) | modeled view (ms) |", "|---|---|---|"]
    for name, (legacy, modeled) in QUERIES.items():
        median_ms(con, legacy), median_ms(con, modeled)           # warm-up
        lines.append(f"| {name} | {median_ms(con, legacy):.2f} | {median_ms(con, modeled):.2f} |")
    (HERE / "benchmark_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
