# CleanCore Forge

**Author:** Lyna Mbarky &lt;lyna.mbarky.ai@gmail.com&gt; · **License:** MIT

*An LLM agent that generates SAP CAP extensions and ABAP logic from a business requirement, validates them automatically, plus a small local analytics layer that mirrors the SAP reporting stack.*

> **Status (delete this note after your first green run):** this repository was written in an environment
> without network access, so the Node, CAP, abaplint, DuckDB and Streamlit parts have **not been run end to end yet**.
> `docs/STATUS.md` lists exactly what was and was not executed, and what to look at first if something fails.
> `eval/results.md` and `analytics/benchmark_results.md` contain no numbers until you run `make eval` / `make analytics`.

## What and why

A learning project, not a product. Everything is free and runs locally: no SAP account, no cloud account, no API key.
It exists to understand, hands-on:

- **SAP CAP**: CDS models, services, handlers, OData V4, `@restrict` / `@requires`, Fiori elements annotations.
- **Clean Core / side-by-side extensibility**: keep custom code outside the core and talk to it through released APIs.
- **ABAP basics**: classes, ABAP Unit, abapGit file layout, and the *shape* of a RAP application (CDS view entity, behavior definition, behavior implementation).
- **A semantic / analytic layer**: star schema, analytic views, measures, a forecast.
- **Validating AI-generated code automatically**: compile, test, lint, rule-check, feed failures back, retry.

## Architecture

```mermaid
flowchart LR
    REQ[Business requirement] --> AGENT[agent: generate]
    AGENT -->|mock fixtures or local Ollama| FILES[generated/NAME: CAP extension + optional ABAP class]
    FILES --> V1[cds compile]
    FILES --> V2[npm test - Jest]
    FILES --> V3[abaplint]
    FILES --> V4[transpiled ABAP Unit]
    FILES --> V5[Clean Core checker R1-R6]
    V1 & V2 & V3 & V4 & V5 -->|failures as feedback, max 3 retries| AGENT
    EVAL[eval: 5 requirements] --> AGENT
    EVAL --> RES[eval/results.md]
    CAP[cap-app: hand-written reference extension] --> V5
    ABAP[abap: ZCL_INVOICE_RULES + RAP files] --> V3
    SQL[analytics: DuckDB star schema, views, Holt-Winters] --> DASH[Streamlit dashboard]
```

## Quickstart

Requirements: **Node.js 20+** and **Python 3.10+** (authored against Node 22 and Python 3.12), `make`. Docker is optional.

```bash
make install     # npm install (root + cap-app) and a Python venv in .venv
make test        # CAP tests (Jest) + abaplint + ABAP Unit via transpiler + pytest
make agent-demo  # generate and validate one extension with the mock provider
make eval        # run the 5 eval requirements, write eval/results.md
make analytics   # DuckDB star schema, benchmark, forecast
make dashboard   # Streamlit on http://localhost:8501
make run-app     # CAP app with Fiori preview on http://localhost:4004
```

Dependency versions: Python packages are pinned in `requirements.txt`. The Node packages use caret ranges in `package.json`
because no lockfile could be generated offline; after your first successful `make install`, commit the generated
`package-lock.json` files (root and `cap-app/`) to pin them.

## Project structure

```
cap-app/     CAP extension "Supplier Invoice Approval": db/, srv/, app/ (Fiori annotations), test/, Dockerfile, mta.yaml
abap/        abapGit layout. src/: zcl_invoice_rules + ABAP Unit. rap/src/: CDS view entity, behavior definition + implementation
checker/     cleancore-check CLI (rules R1-R6) and its tests
agent/       agent CLI, providers (mock / ollama), mock fixtures, tests
eval/        requirements.yaml, run_eval.py, results.md
analytics/   DuckDB star schema (sql/), build, benchmark, forecast, Streamlit dashboard, tests
config/      released_apis.yaml (teaching list of released APIs)
docs/        CONCEPTS.md, LEARNING_PATH.md, STATUS.md
generated/   output of the agent (git-ignored)
```

## Commands

| Command | What it does |
|---|---|
| `make install` | Installs Node tools, CAP dependencies and the Python venv |
| `make test` | `test-cap` + `abap-test` + `test-py` |
| `make test-cap` | Jest tests for the CAP service and both actions |
| `make abap-test` | abaplint on `abap/src` (plain ABAP) and `abap/rap/src` (RAP files), then transpile and run the ABAP Unit tests on Node |
| `make test-py` | pytest for checker, agent and analytics |
| `make run-app` | `cds watch` for `cap-app` |
| `make check` | Clean Core checker on `cap-app` |
| `make agent-demo` | Agent with the mock provider and ABAP output |
| `make eval` | Writes `eval/results.md` from real runs |
| `make analytics` / `make dashboard` | Analytics build + benchmark + forecast / Streamlit |
| `make mta` | Regenerates `cap-app/mta.yaml` with `cds add hana,xsuaa,mta` (overwrites the hand-written file) |

CLIs directly: `python -m cleancore_check <path> [--format json] [--json-out FILE]` and
`python -m cleancore_agent "<requirement>" --name demo [--abap] [--provider mock|ollama]`
(with `PYTHONPATH=checker:agent`, which the Makefile sets; or `pip install -e .` for the `cleancore-check` / `cleancore-agent` commands).

## The CAP app and deployment prep

`cap-app` implements an extension in the CAP programming model: entities `Suppliers` and `Invoices`, an OData V4 service at `/invoices`,
bound actions `approveInvoice` and `rejectInvoice`, seed CSVs, `@restrict` / `@requires`, and list-page annotations.
Business rules: only OPEN invoices can be decided; invoices above 10000 need the `senior_approver` role. Test users (`alice`, `bob`, `carol`)
are mocked users from `package.json`.

The `Dockerfile` runs the app locally in a container (in-memory SQLite, mocked users). **Running that image is not a deployment to SAP BTP.**
`mta.yaml` and `xs-security.json` show what a BTP deployment descriptor looks like; the `mta.yaml` in the repo is hand-written
to match the usual `cds add hana,xsuaa,mta` output, and `make mta` replaces it with the real generated one. Nothing here was ever deployed.

## ABAP and RAP

`abap/src/zcl_invoice_rules.clas.abap` is plain ABAP with ABAP Unit tests (`*.clas.testclasses.abap`), run locally by
`@abaplint/transpiler`, which converts the ABAP to JavaScript, executed with Node:

```bash
cd abap
../node_modules/.bin/abaplint abaplint.json                                   # static check
../node_modules/.bin/abap_transpile abap_transpile.json && node output/index.mjs   # run ABAP Unit
```

`abap/rap/src` holds RAP-shaped files for the same domain (`ZI_Invoice` CDS view entity, behavior definition, behavior implementation class skeleton),
checked by `abap/rap/abaplint.json`, which only enables the parser (`check_syntax` is off because the derived types the handler uses are generated from the behavior definition, which abaplint does not do).

**abaplint and the transpiler check and run plain ABAP only. The RAP framework cannot run locally. The RAP files are static, syntax-checked learning artifacts and were never executed on a real ABAP system.**

## How the validation loop works

1. The agent asks a provider for files (`{"files": {path: content}}`) and writes them to `generated/<name>`. Paths that escape the folder are refused.
2. `validate()` runs: `npx cds compile srv` · `npm test` · abaplint · transpile + run ABAP Unit · the Clean Core checker. Each step is a real tool run.
3. If any step fails, the failure output is sent back to the provider with the previous files; the project folder is rewritten from scratch. At most 3 retries (4 attempts).
4. The report lists every step per attempt. `make eval` aggregates first-attempt and after-retry results over 5 requirements.

The generated project reuses `cap-app/node_modules` through a symlink, so a run needs no network.

**Providers.** `mock` (default) is deterministic and offline: it matches the requirement to a fixture in `agent/fixtures/` and fills code templates.
It is **not a language model**. Three fixtures deliberately ship a flawed first attempt (a missing `@requires`, a hard-coded URL, a missing action test) and a clean second attempt,
so the retry loop is exercised; the mock ignores the feedback text. **Mock results only test the pipeline, not model quality.**
`ollama` talks to a local Ollama server (`OLLAMA_HOST`, default `http://localhost:11434`; `OLLAMA_MODEL`, required), e.g.
`CLEANCORE_PROVIDER=ollama OLLAMA_MODEL=<model> make eval`.

## The Clean Core checker

`cleancore-check <path>` prints a readable report (or JSON with `--format json`) and exits 1 on violations.
**These are simplified teaching rules, not official SAP checks.**

| Rule | Checks |
|---|---|
| R1 | Imports/`using` stay inside the project folder |
| R2 | `connect.to(...)`, `API_*` names and ABAP `FROM`/`JOIN` use only released APIs / no core tables (`config/released_apis.yaml`) |
| R3 | No hard-coded URLs, credentials or secrets (a line can opt out with `cleancore-ignore: R3`) |
| R4 | `cds.requires.*.credentials` uses a destination name, not a raw host; no raw IPs |
| R5 | Every service entity and action has `@restrict` / `@requires` (own, service-level, or granted by the entity's `@restrict`) |
| R6 | Every action name appears in at least one test file |

## Analytics

`analytics/` builds a DuckDB star schema (`dim_supplier`, `dim_cost_center`, `dim_date`, `fact_invoice`) from synthetic data (seed 42, 36 months),
analytic views with measures and dimensions (`v_spend_monthly`, `v_spend_by_month`, `v_spend_by_supplier`, `v_kpis`), and a "legacy" pre-joined wide table
queried the old way. `benchmark.py` times both (median of 7 runs) and writes `analytics/benchmark_results.md`. `forecast.py` fits Holt-Winters (additive trend and seasonality, period 12),
reports MAPE on a 6-month holdout and stores a 6-month forecast. `dashboard.py` shows KPIs, trend, top suppliers and the forecast.

**This teaches the concepts of semantic modeling, migration and forecasting. It is not SAP Datasphere or SAP Analytics Cloud and does not teach their interfaces.**

## Limitations

- The checker is regex/token based: it understands the CDS patterns used in this repo, not all of CDS. It is not an SAP product or certification.
- The mock provider is templates, not AI. Eval numbers from it say nothing about model quality; with Ollama they depend on the model you choose and were never measured here.
- ABAP: only plain ABAP is checked and run. RAP files are static artifacts, and the table `zinvoice` they reference is not defined in this repo.
- Mocked users, in-memory SQLite and a symlinked `node_modules` are conveniences for learning, not production practice.
- The analytics benchmark runs on a small synthetic dataset in a columnar engine; a pre-joined table can be as fast as the modeled view. The model's value is one shared definition of each measure, not speed.
- Nothing in this repository ran on a real SAP system, and none of it is SAP-certified or endorsed by SAP.

## Local stand-in vs real SAP service vs what this does NOT teach

| Area | Local stand-in here | Real SAP service | What this does NOT teach |
|---|---|---|---|
| **SAP BTP** | Node.js + SQLite + Docker, mocked users, `mta.yaml` as a file | BTP subaccounts, Cloud Foundry / Kyma runtime, SAP HANA Cloud, XSUAA/IAS, Destination service | Account/entitlement setup, real deployment (`cf`/`mbt`), identity and role collections, HANA specifics, operations |
| **ABAP RAP runtime** | abaplint + transpiler for plain ABAP; RAP files checked statically | ABAP environment / S/4HANA with ADT, the RAP runtime, transports, ABAP Test Cockpit | RAP runtime behavior (draft, locking, numbering, OData generation), ADT, transports, real Clean Core ATC checks |
| **SAP Datasphere** | DuckDB star schema + SQL views | Spaces, remote tables, replication/transformation flows, analytic models | Datasphere UI and objects, connections to source systems, data access controls |
| **SAP Analytics Cloud** | Streamlit + statsmodels Holt-Winters | Stories, models, planning, Smart Predict / predictive scenarios | SAC UI, story design, planning, live data connections |

## What I learned

*(Fill this in yourself. Prompts:)*

- What is the difference between a CDS entity in `db/` and a projection in `srv/`, and why does CAP separate them?
- Which Clean Core rule surprised me most, and which of the six would I find hard to check in a real project?
- What did the validation loop catch that I would have missed by reading the generated code?
- Where does the transpiler stop being "real ABAP"? What would only fail on a real system?
- Did the modeled views beat the flat query in my benchmark? Why or why not?
- What would I need to change to point the agent at a real model, and how would I measure whether it is any good?

## License

MIT, Copyright (c) 2026 Lyna Mbarky &lt;lyna.mbarky.ai@gmail.com&gt;. See `LICENSE`.
