# Verification status

This page lists what is covered by passing automated tests and what still has to be validated in the target environment.

## Covered by passing automated tests
- **Clean Core checker:** rule tests R1-R7, plus tests that fail when the CAP limits and the ABAP limit diverge.
- **Code generator:** file restrictions, project-name validation, the execution opt-in, secret-free subprocesses, the retry loop with feedback, provider request and response handling, HTTP retry behaviour, contract rendering and evaluation metrics.
- **Approval rules and startup safety checks** (`cap-app/srv/lib`): unit tests.
- **Analytics:** invoice-extract validation (every row rule), SQL script handling, forecast helpers. The schema, views and upsert logic were also exercised against an alternative SQL engine to confirm repeatable loads, per-currency separation and reconciliation of fact table and views.

## Tests written, first full run pending
Run with `make test` after `make install`:
1. **Approval service tests** (Jest, `cap-app/test/service`): handler, access restrictions, read-only decision fields, concurrency.
2. **CAP build and runtime:** `cds compile`, `cds watch`, Fiori annotations, the production profile and the `@cap-js/hana` / `@sap/xssec` dependency ranges.
3. **ABAP:** abaplint and the transpiled ABAP Unit run. `scripts/abap_negative_control.sh` (part of `make abap-test`) confirms that a failing assertion fails the run.
4. **Warehouse:** `ingest_file` against DuckDB, `ON CONFLICT` upserts, views, benchmark, forecast (`analytics/tests/test_warehouse.py`).
5. **Dashboard** (Streamlit).
6. **AI providers** against the live Anthropic and Ollama services (request handling is covered with a simulated transport).
7. **Evaluation:** `make eval` requires a real model; `eval/results.md` is empty until it is run.

## Requires an SAP system
- **RAP application** (`abap/rap`): view entity, behavior definition, handler, abstract entity and table definition have not been activated. The senior-approver check denies by default until connected to an authorization object.
- **BTP deployment** (`cap-app/mta.yaml`, `xs-security.json`): not yet deployed.

## If a first run fails, check in this order
1. `make install && make test-cap`: align the major versions of `@sap/cds`, `@cap-js/sqlite`, `@cap-js/hana`, `@sap/xssec` and `@sap/cds-dk`.
2. `make abap-test`: read the negative-control result first.
3. `analytics/tests/test_warehouse.py` after installing `requirements.txt`.
4. `make mta`, then compare with the shipped descriptor.
