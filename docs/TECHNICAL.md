# Technical reference

Engineering detail for developers. For the overview and project status, see the main `README.md`.

## Architecture

```mermaid
flowchart LR
    REQ[Business requirement] --> AGENT[agent: generate]
    AGENT -->|Anthropic API or local Ollama| FILES[generated/NAME: CAP extension + optional ABAP class]
    FILES --> V1[cds compile]
    FILES --> V2[npm test - Jest]
    FILES --> V3[abaplint]
    FILES --> V4[transpiled ABAP Unit]
    FILES --> V5[Clean Core checker R1-R7]
    FILES --> V6[independent acceptance test from the contract]
    V1 & V2 & V3 & V4 & V5 & V6 -->|failures as feedback, max 3 retries| AGENT
    EVAL[eval: 5 requirements + contracts] --> AGENT
    EVAL --> RES[eval/results.md]
    CAP[cap-app: reference extension] --> V5
    ABAP[abap: ZCL_INVOICE_RULES + RAP files] --> V3
    SQL[analytics: ingest of real extracts, DuckDB star schema, views, Holt-Winters vs baseline] --> DASH[Streamlit dashboard]
```

## The CAP app: what it does and does not do

Service `/invoices` (OData V4). Roles: `approver`, `senior_approver`, `integration`.
- `integration` creates invoices and corrects them while OPEN (`status` and the decision fields are read-only input). Nobody can delete.
- `approveInvoice` / `rejectInvoice` are the only way to change status. Decisions record `decidedBy`, `decidedAt`, `decisionReason` (reason mandatory on reject).
- Approval limit is **per currency** (`cds.approval.limits`, default `{ "EUR": 10000 }`), compared in integer cents. A currency without a limit cannot be approved (422, fail closed). At the limit: no senior needed; one cent above: senior.
- Status change is one conditional `UPDATE ... WHERE status='OPEN'`: concurrent decisions cannot both win.
- In production (`NODE_ENV=production`) the app refuses to start with mocked auth or SQLite; `/health` exists for the MTA readiness check.
- Sample data lives in `test/data` (development only), so it is not deployed to a production database.

**Not included:** a connector that pulls invoices from S/4HANA. Creating invoices is done by an integration client with the `integration` role; the source-system connection (destination, released API `API_SUPPLIERINVOICE_PROCESS_SRV`) must be built against the target system. The `Dockerfile` is a local dev image (mocked users). `mta.yaml` was never deployed.

## ABAP and RAP

`abap/src/zcl_invoice_rules.clas.abap` is plain ABAP (limit per currency, same rules as the CAP service) with ABAP Unit tests, checked by abaplint and run by `@abaplint/transpiler` on Node. `checker/tests/test_rule_parity.py` fails if the ABAP limit and `cds.approval.limits` drift apart. `scripts/abap_negative_control.sh` confirms that a failing ABAP Unit assertion makes the test runner exit non-zero.

`abap/rap/src` is a complete RAP object (view entity, behavior definition with `approveInvoice` / `rejectInvoice(reason)`, handler, abstract entity) and `abap/rap/ddic/zinvoice.tabl.astabldef` is its table. **It has never been activated or run**: RAP cannot run locally and has not been validated on an ABAP system. `lcl_authorization->is_senior_approver` fails closed until it is wired to a real authorization object.

## How the validation loop works

1. The agent asks a **real** provider (`anthropic` or `ollama`; no default, no mock) for `{"files": {path: content}}`.
2. **File policy** (before anything is written): relative paths only, no `..`, no dotfiles, no `node_modules`, only `.cds .js .csv .abap .xml`, size and count limits, `package.json` and the acceptance test belong to the pipeline.
3. `validate()`: `cds compile` · the model's own tests · **independent acceptance test rendered from the requirement's contract** (the model cannot weaken it) · abaplint · transpile + ABAP Unit · checker R1-R7.
4. Failures (including provider errors and policy violations) go back to the model with its previous files; max 3 retries.
5. Subprocesses get a minimal environment (no API keys). Model-written JavaScript runs on the host machine: the pipeline **refuses untrusted providers unless `--allow-host-execution` is passed**, which should only be used inside a container or VM without secrets or network.

Project names are restricted to `a-z 0-9 _ -`, so a name cannot point outside the output folder.

## The Clean Core checker

`cleancore-check <path>` prints a readable report (or JSON with `--format json`) and exits 1 on violations.
**These are simplified rules, not official SAP checks.**

| Rule | Checks |
|---|---|
| R1 | Imports/`using` stay inside the project folder |
| R2 | `connect.to(...)`, `API_*` names and ABAP/CDS-view `FROM`/`JOIN` (incl. RAP source files) use only released APIs / no core tables |
| R3 | No hard-coded URLs, credentials or secrets (a line can opt out with `cleancore-ignore: R3`) |
| R4 | `cds.requires.*.credentials` uses a destination name, not a raw host; no raw IPs |
| R5 | Every service entity and action has `@restrict` / `@requires` |
| R6 | Every action is **called** by test code (a comment or a test title that merely mentions it does not count) |
| R7 | Every role used in `@requires`/`@restrict` is a scope in `xs-security.json` (when that file exists) |

## Analytics

`make analytics INVOICES=file.csv` loads a real extract (`analytics/ingest.py` documents the format) into a DuckDB star schema.
- Everything is read as text; each bad row is **refused with a reason** (`rejected_rows`), never silently fixed; if more than 5% are refused the whole file is refused.
- Loading is an upsert on `invoice_id` inside one transaction followed by an integrity check (orphan keys and fact/view reconciliation); reloading or overlapping extracts never duplicates. Every load is in `load_audit`.
- `dim_date` grows with the data (no fixed calendar). **Spend is never summed across currencies**: every view and the dashboard are per currency. No FX conversion is done.
- `forecast.py`: Holt-Winters per currency, trained on complete months only, **no forecast with under 30 complete months**, judged against "same month last year"; the result says when the model does not beat that baseline.
- `demo_data.py` / `make demo-analytics` generate synthetic data for trying the pipeline; the dashboard shows a DEMO banner for it.
- The dashboard has **no login**; put it behind an authenticating proxy before exposing it beyond localhost.

*This is not SAP Datasphere or SAP Analytics Cloud.*

## Scope: local equivalents versus SAP services

| Area | Local equivalent in this repository | SAP service it stands in for | Not covered |
|---|---|---|---|
| **SAP BTP** | Node.js, SQLite, Docker; mocked users for development (the production profile refuses them); `mta.yaml` descriptor | BTP subaccounts, Cloud Foundry / Kyma, SAP HANA Cloud, XSUAA/IAS, Destination service | Account and entitlement setup, deployment (`cf`/`mbt`), role collections, HANA specifics, operations |
| **ABAP RAP runtime** | abaplint and a transpiler for plain ABAP; RAP files are static | ABAP environment / S/4HANA with ADT, RAP runtime, transports, ABAP Test Cockpit | RAP runtime behavior (draft, locking, numbering, OData generation), transports, SAP Clean Core ATC checks |
| **SAP Datasphere** | DuckDB star schema and SQL views | Spaces, remote tables, replication flows, analytic models | Datasphere objects, source-system connections, data access controls |
| **SAP Analytics Cloud** | Streamlit and statsmodels Holt-Winters | Stories, models, planning, predictive scenarios | SAC stories, planning, live connections |
