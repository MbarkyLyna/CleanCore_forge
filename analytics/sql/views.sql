-- SEMANTIC LAYER: analytic views = dimensions (what you slice by) + measures (what you add up).
-- Report authors query these views and never re-implement joins or measure formulas.
CREATE VIEW v_spend_monthly AS
SELECT d.year_month,
       d.year,
       d.month,
       s.supplier_name,
       s.category,
       c.cost_center_name,
       CAST(SUM(f.amount) AS DOUBLE) AS total_spend,       -- measure
       COUNT(*)                      AS invoice_count      -- measure
FROM fact_invoice f
JOIN dim_date        d ON f.date_key       = d.date_key
JOIN dim_supplier    s ON f.supplier_id    = s.supplier_id
JOIN dim_cost_center c ON f.cost_center_id = c.cost_center_id
GROUP BY d.year_month, d.year, d.month, s.supplier_name, s.category, c.cost_center_name;

CREATE VIEW v_spend_by_month AS
SELECT year_month,
       SUM(total_spend)                       AS total_spend,
       SUM(invoice_count)                     AS invoice_count,
       SUM(total_spend) / SUM(invoice_count)  AS avg_invoice      -- ratio measure: recomputed, never averaged
FROM v_spend_monthly
GROUP BY year_month;

CREATE VIEW v_spend_by_supplier AS
SELECT supplier_name,
       SUM(total_spend)   AS total_spend,
       SUM(invoice_count) AS invoice_count
FROM v_spend_monthly
GROUP BY supplier_name;

CREATE VIEW v_kpis AS
SELECT SUM(total_spend)                       AS total_spend,
       SUM(invoice_count)                     AS invoice_count,
       SUM(total_spend) / SUM(invoice_count)  AS avg_invoice,
       COUNT(DISTINCT supplier_name)          AS suppliers
FROM v_spend_monthly;
