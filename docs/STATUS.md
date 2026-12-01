# Status: what was and was not run when this repository was written

The repository was authored in a sandbox **without network access**: `npm install` and `pip install` were impossible.
It was written without being run end to end. Delete this file (and the status note in `README.md`) after your first green `make install && make test`.

## Actually executed during authoring

- Checker unit tests (10) and agent unit tests (10 cases): all pass (run with a small stand-in for pytest, because pytest could not be installed).
- `python -m cleancore_check cap-app`: 0 violations.
- Mock provider: for all five fixtures, the first attempt triggers exactly the expected checker rule (R5 / R3 / R6, or none) and the retry attempt is clean.
- Python syntax check of every `.py` file; `node --check` on the CAP handler and its test; JSON files parse.
- Analytics data generator (pandas/numpy only): 12 suppliers, 8 cost centers, 1096 dates over 36 months, 115,346 invoices, deterministic for seed 42.

## Not executed (no network, so the tools could not be installed)

`npm install`, `cds compile`, `cds watch`, Jest tests of `cap-app` and of generated projects, abaplint, the ABAP transpiler and ABAP Unit run,
DuckDB views and benchmark, statsmodels forecast and MAPE, Streamlit, pytest itself, the Docker build, `make eval`, the zip's `make test`.

## First places to look if something fails

1. **Dependency versions.** Node packages are caret ranges (`@sap/cds ^9`, `@cap-js/sqlite ^2`, `@abaplint/*`) chosen from memory and never resolved. If CAP's major version differs, align `@sap/cds`, `@cap-js/sqlite` and `@sap/cds-dk`.
2. **Transpiler unit-test run.** Unknown: whether `cl_abap_unit_assert` is provided by the transpiler runtime without extra libraries, and how the `output/index.mjs` runner reports failures (the pipeline treats exit code 0 as pass). Check `abap/output/`.
3. **abaplint on RAP files.** `abap/rap/abaplint.json` only enables the parser; a parser error on RAP syntax would show up in `make abap-test`. Adjust the skeleton rather than switching the check off.
4. **CAP specifics.** Shape of `req.params[0]` for bound actions (handled for both object and plain key), mocked users logging in with an empty password, the qualified bound-action URL `/invoices/Invoices('X')/InvoiceService.approveInvoice`, and the in-memory SQLite setting in `package.json`.
5. **Generated projects.** They use a symlinked `cap-app/node_modules`; if Jest or `npx --no-install cds` does not resolve through the link, copy or install dependencies into the generated folder instead.
6. **DuckDB / statsmodels.** Multi-statement SQL is split on `;`; Holt-Winters may emit convergence warnings; `tests/test_analytics.py` was never run.
7. **`cap-app/mta.yaml`** is hand-written; `make mta` regenerates it.
8. **Lockfiles** do not exist yet; commit them after the first install.
