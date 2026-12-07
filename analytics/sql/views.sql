-- SEMANTIC LAYER: analytic views = dimensions (what you slice by) + measures (what you add up).
-- Report authors query these views and never re-implement joins or measure formulas.
-- Every view carries `currency`: spend in different currencies is reported side by side, never summed.
CREATE OR REPLACE VIEW v_spend_monthly AS
SELECT d.year_month,
       d.year,
       d.month,
       f.currency,
       s.supplier_id,
       s.supplier_name,
       s.category,
       c.cost_center_id,
       c.cost_center_name,
       CAST(SUM(f.amount) AS DOUBLE) AS total_spend,       -- measure
       COUNT(*)                      AS invoice_count      -- measure
FROM fact_invoice f
JOIN dim_date        d ON f.date_key       = d.date_key
JOIN dim_supplier    s ON f.supplier_id    = s.supplier_id
JOIN dim_cost_center c ON f.cost_center_id = c.cost_center_id
GROUP BY d.year_month, d.year, d.month, f.currency, s.supplier_id, s.supplier_name, s.category,
         c.cost_center_id, c.cost_center_name;

CREATE OR REPLACE VIEW v_spend_by_month AS
SELECT currency,
       year_month,
       SUM(total_spend)                                AS total_spend,
       SUM(invoice_count)                              AS invoice_count,
       SUM(total_spend) / NULLIF(SUM(invoice_count), 0) AS avg_invoice   -- ratio measure: recomputed, never averaged
FROM v_spend_monthly
GROUP BY currency, year_month;

CREATE OR REPLACE VIEW v_spend_by_supplier AS
SELECT currency,
       supplier_id,
       supplier_name,
       SUM(total_spend)   AS total_spend,
       SUM(invoice_count) AS invoice_count
FROM v_spend_monthly
GROUP BY currency, supplier_id, supplier_name;

CREATE OR REPLACE VIEW v_kpis AS
SELECT currency,
       SUM(total_spend)                                 AS total_spend,
       SUM(invoice_count)                               AS invoice_count,
       SUM(total_spend) / NULLIF(SUM(invoice_count), 0) AS avg_invoice,
       COUNT(DISTINCT supplier_id)                      AS suppliers
FROM v_spend_monthly
GROUP BY currency;
