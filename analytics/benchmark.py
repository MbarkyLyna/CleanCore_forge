"""Time the legacy flat query against the modeled view. Real timings, written to benchmark_results.md.

Each query is run REPEATS times on a warm DuckDB connection; we report the median.
Expect small differences on a laptop-sized dataset: the point of the model is one shared
definition of the measures, not raw speed.
"""
import statistics
import time

from common import HERE, connect

REPEATS = 7

QUERIES = {
    "monthly spend by supplier and cost center": (
        """SELECT strftime(invoice_date, '%Y-%m') AS year_month, supplier_name, cost_center_name,
                  SUM(amount) AS total_spend, COUNT(*) AS invoice_count
           FROM legacy_invoice_wide GROUP BY 1, 2, 3""",
        "SELECT year_month, supplier_name, cost_center_name, SUM(total_spend), SUM(invoice_count) "
        "FROM v_spend_monthly GROUP BY 1, 2, 3",
    ),
    "total spend per supplier": (
        "SELECT supplier_name, SUM(amount) AS total_spend, COUNT(*) AS invoice_count "
        "FROM legacy_invoice_wide GROUP BY 1",
        "SELECT supplier_name, total_spend, invoice_count FROM v_spend_by_supplier",
    ),
    "KPI row": (
        "SELECT SUM(amount), COUNT(*), SUM(amount) / COUNT(*), COUNT(DISTINCT supplier_name) FROM legacy_invoice_wide",
        "SELECT total_spend, invoice_count, avg_invoice, suppliers FROM v_kpis",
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
    con = connect(read_only=True)
    rows = con.execute("SELECT COUNT(*) FROM fact_invoice").fetchone()[0]
    lines = ["# Benchmark results", "",
             f"Measured by `analytics/benchmark.py`: median of {REPEATS} runs, DuckDB, {rows} invoice rows.", "",
             "| query | legacy flat table (ms) | modeled view (ms) |", "|---|---|---|"]
    for name, (legacy, modeled) in QUERIES.items():
        median_ms(con, legacy), median_ms(con, modeled)           # warm-up
        lines.append(f"| {name} | {median_ms(con, legacy):.2f} | {median_ms(con, modeled):.2f} |")
    (HERE / "benchmark_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
