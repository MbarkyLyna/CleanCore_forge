-- STAR SCHEMA: one fact table (the measurable events) surrounded by dimension tables (the descriptive context).
-- Keys are the SOURCE SYSTEM's identifiers (strings: supplier numbers have leading zeros, document numbers are not integers).
-- Integrity is enforced at load time by ingest.py (orphan keys, duplicates) and re-checked by integrity_report().
CREATE TABLE IF NOT EXISTS dim_supplier (
  supplier_id   VARCHAR PRIMARY KEY,
  supplier_name VARCHAR NOT NULL,
  country       VARCHAR,
  category      VARCHAR
);

CREATE TABLE IF NOT EXISTS dim_cost_center (
  cost_center_id   VARCHAR PRIMARY KEY,
  cost_center_name VARCHAR NOT NULL,
  department       VARCHAR
);

CREATE TABLE IF NOT EXISTS dim_date (
  date_key   INTEGER PRIMARY KEY,   -- 20240131
  full_date  DATE NOT NULL,
  year       INTEGER NOT NULL,
  month      INTEGER NOT NULL,
  year_month VARCHAR NOT NULL       -- '2024-01'
);

CREATE TABLE IF NOT EXISTS fact_invoice (
  invoice_id     VARCHAR PRIMARY KEY,   -- reloading the same invoice updates it instead of duplicating it
  date_key       INTEGER NOT NULL,
  supplier_id    VARCHAR NOT NULL,
  cost_center_id VARCHAR NOT NULL,
  currency       VARCHAR NOT NULL,      -- ISO 4217. Amounts of different currencies are NEVER added together.
  amount         DECIMAL(18, 2) NOT NULL  -- negative = credit note
);

-- Every load attempt, successful or not, and every row that was refused with the reason.
CREATE TABLE IF NOT EXISTS load_audit (
  load_id        INTEGER PRIMARY KEY,
  loaded_at      TIMESTAMP NOT NULL,
  source_file    VARCHAR NOT NULL,
  source_sha256  VARCHAR NOT NULL,
  rows_in        INTEGER NOT NULL,
  rows_loaded    INTEGER NOT NULL,
  rows_rejected  INTEGER NOT NULL,
  status         VARCHAR NOT NULL       -- loaded | aborted
);

CREATE TABLE IF NOT EXISTS rejected_rows (
  load_id    INTEGER NOT NULL,
  source_row INTEGER NOT NULL,          -- line number in the source file (header = line 1)
  invoice_id VARCHAR,
  reason     VARCHAR NOT NULL
);
