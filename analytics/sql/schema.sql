-- STAR SCHEMA: one fact table (the measurable events) surrounded by dimension tables
-- (the descriptive context). Keys are plain integers; no FOREIGN KEY constraints, to keep
-- bulk loading simple (a real warehouse would enforce or at least test them).
CREATE TABLE dim_supplier (
  supplier_id   INTEGER PRIMARY KEY,
  supplier_name VARCHAR,
  country       VARCHAR,
  category      VARCHAR
);

CREATE TABLE dim_cost_center (
  cost_center_id   INTEGER PRIMARY KEY,
  cost_center_name VARCHAR,
  department       VARCHAR
);

CREATE TABLE dim_date (
  date_key   INTEGER PRIMARY KEY,   -- 20240131
  full_date  DATE,
  year       INTEGER,
  month      INTEGER,
  year_month VARCHAR                -- '2024-01'
);

CREATE TABLE fact_invoice (
  invoice_id     INTEGER,
  date_key       INTEGER,
  supplier_id    INTEGER,
  cost_center_id INTEGER,
  amount         DECIMAL(15, 2)     -- the measure
);
