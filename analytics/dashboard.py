"""Streamlit dashboard: KPIs, monthly trend and forecast. Run `make analytics` first."""
import streamlit as st

from common import DB_PATH, connect

st.set_page_config(page_title="Spend analytics (local demo)", layout="wide")
st.title("Supplier spend: local analytics demo")
st.caption("Synthetic data. Teaches semantic modeling and forecasting; not SAP Datasphere or SAP Analytics Cloud.")

if not DB_PATH.exists():
    st.error("No database yet. Run `make analytics` first.")
    st.stop()

con = connect(read_only=True)
kpi = con.execute("SELECT * FROM v_kpis").df().iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total spend", f"{kpi.total_spend:,.0f}")
c2.metric("Invoices", f"{int(kpi.invoice_count):,}")
c3.metric("Average invoice", f"{kpi.avg_invoice:,.2f}")
c4.metric("Suppliers", int(kpi.suppliers))

st.subheader("Monthly spend")
trend = con.execute("SELECT year_month, total_spend FROM v_spend_by_month ORDER BY 1").df()
st.line_chart(trend.set_index("year_month"))

st.subheader("Top suppliers")
st.bar_chart(con.execute("SELECT * FROM v_spend_by_supplier ORDER BY total_spend DESC LIMIT 8").df()
             .set_index("supplier_name")["total_spend"])

st.subheader("Forecast (Holt-Winters)")
tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
if "forecast_result" in tables:
    fc = con.execute("SELECT * FROM forecast_result").df().pivot(index="year_month", columns="kind", values="value")
    st.line_chart(fc)
else:
    st.info("Run `python analytics/forecast.py` (or `make analytics`) to create the forecast.")
