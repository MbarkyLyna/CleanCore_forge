"""Streamlit dashboard on the loaded data: KPIs, monthly trend, top suppliers, forecast. One currency at a time.
Run `make analytics` first. NOTE: this has no login. Anyone who can reach the port sees the data; put it behind your
company's authenticating reverse proxy or SSO before exposing it beyond localhost.
"""
import streamlit as st

from common import DB_PATH, connect

st.set_page_config(page_title="Supplier spend analytics", layout="wide")
st.title("Supplier spend")

if not DB_PATH.exists():
    st.error("No database yet. Run `make analytics INVOICES=<your extract.csv>` first.")
    st.stop()

con = connect(read_only=True)
try:
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "load_audit" not in tables or "fact_invoice" not in tables:
        st.error("The database has no invoice data. Load an extract with `make analytics INVOICES=<file>`.")
        st.stop()

    last = con.execute("SELECT source_file, loaded_at, rows_loaded, rows_rejected FROM load_audit "
                       "WHERE status = 'loaded' ORDER BY load_id DESC LIMIT 1").fetchone()
    if last is None:
        st.error("No successful load yet.")
        st.stop()
    max_date = con.execute("SELECT MAX(d.full_date) FROM fact_invoice f JOIN dim_date d ON f.date_key = d.date_key").fetchone()[0]
    if str(last[0]).startswith("demo_"):
        st.warning("DEMO DATA: this database was loaded from a synthetic file, not from real invoices.")
    st.caption(f"Latest load: {last[0]} at {last[1]:%Y-%m-%d %H:%M}, {last[2]:,} rows loaded, {last[3]:,} refused. "
               f"Data up to {max_date}.")

    currencies = [r[0] for r in con.execute("SELECT currency FROM v_kpis ORDER BY total_spend DESC").fetchall()]
    currency = st.sidebar.selectbox("Currency", currencies) if len(currencies) > 1 else currencies[0]
    st.sidebar.caption("Amounts in different currencies are never added together.")

    kpi = con.execute("SELECT * FROM v_kpis WHERE currency = ?", [currency]).df().iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Total spend ({currency})", f"{kpi.total_spend:,.0f}")
    c2.metric("Invoices", f"{int(kpi.invoice_count):,}")
    c3.metric("Average invoice", "n/a" if kpi.avg_invoice != kpi.avg_invoice else f"{kpi.avg_invoice:,.2f}")
    c4.metric("Suppliers", int(kpi.suppliers))

    st.subheader("Monthly spend")
    st.caption("The latest month may be incomplete.")
    st.line_chart(con.execute("SELECT year_month, total_spend FROM v_spend_by_month WHERE currency = ? ORDER BY 1",
                              [currency]).df().set_index("year_month"))

    st.subheader("Top suppliers")
    st.bar_chart(con.execute("SELECT supplier_name, total_spend FROM v_spend_by_supplier WHERE currency = ? "
                             "ORDER BY total_spend DESC LIMIT 8", [currency]).df().set_index("supplier_name")["total_spend"])

    st.subheader("Forecast")
    if "forecast_metrics" in tables:
        m = con.execute("SELECT * FROM forecast_metrics WHERE currency = ?", [currency]).df()
        if m.empty or m.iloc[0].status == "insufficient_history":
            st.info(m.iloc[0].note if not m.empty else "No forecast for this currency.")
        else:
            row = m.iloc[0]
            if not row.beats_baseline:
                st.warning(row.note)
            st.caption(f"Backtest on the last {int(row.holdout)} complete months: Holt-Winters MAPE {row.model_mape:.1f}% "
                       f"vs {row.baseline_mape:.1f}% for 'same month last year'.")
            fc = con.execute("SELECT year_month, kind, value FROM forecast_result WHERE currency = ?", [currency]).df()
            st.line_chart(fc.pivot(index="year_month", columns="kind", values="value"))
    else:
        st.info("Run `python analytics/forecast.py` (or `make analytics`) to create the forecast.")
finally:
    con.close()
