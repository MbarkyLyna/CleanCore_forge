# CleanCore Forge

**Author:** Lyna Mbarky &lt;lyna.mbarky.ai@gmail.com&gt; · **License:** MIT

Tooling for building and governing custom extensions to SAP systems without modifying the SAP core ("Clean Core"), with three parts that work together: an approval application, an AI-assisted code generator with automatic quality gates, and a spend-analytics warehouse that loads invoice extracts.

## What it delivers

| Component | What it does | Business value |
|---|---|---|
| **Invoice approval service** (`cap-app`) | Approve or reject supplier invoices through a web API. Amounts above a per-currency limit require a senior approver. Every decision records who, when and why. | Enforced approval policy with a complete audit trail. Invoices cannot be changed once decided. |
| **Code generator and quality gates** (`agent`, `checker`, `eval`) | Takes a business requirement, asks an AI model for an SAP extension, then checks the result automatically: it must compile, pass its tests, pass an independent business-rule test, and follow Clean Core rules. Failures are fed back to the model for correction. | Faster delivery of extensions with consistent quality control, instead of reviewing AI output by hand. |
| **ABAP business rules** (`abap`) | The same approval rules as ABAP code with unit tests, plus a RAP application for use inside SAP. | One policy implemented consistently on both the side-by-side and in-system sides. An automated check fails if the two diverge. |
| **Spend analytics** (`analytics`) | Loads invoice extracts from CSV, rejects invalid rows with a recorded reason, and provides KPIs, monthly trends, top suppliers and a spend forecast by currency in a dashboard. | A single, reconciled definition of spend. Forecasts state when they are not better than a simple baseline. |

## Project status

| Area | Status |
|---|---|
| Business rules, startup safety checks, code-quality checker, generator pipeline, data validation, forecast logic | Covered by automated tests, passing. |
| Approval service end-to-end tests, ABAP unit tests, warehouse load and dashboard | Tests are written; they run as part of `make test` and in CI and need dependencies installed. A first full run in the target environment is the next step. |
| RAP application and BTP deployment descriptor | Delivered as source. They require validation on an SAP system before use. |
| AI generation quality | Depends on the chosen model. Measured by `make eval`; results are published in `eval/results.md` after a run. |

Details: [`docs/STATUS.md`](docs/STATUS.md).

## Controls built in

- **Approval policy:** per-currency limits, exact amount comparison, senior-approver rule, mandatory rejection reason, no deletion, and protection against two people deciding the same invoice at once.
- **Safe by default:** the service will not start in production with test users or an in-memory database.
- **AI output is untrusted:** generated files are restricted to approved types and locations, run without access to secrets, and are only executed after an explicit opt-in (intended for a container or VM).
- **Independent verification:** the business rule is tested by a check the AI model cannot edit or weaken.
- **Data quality:** invalid rows are refused and recorded, loads are repeatable without duplicates, and amounts in different currencies are never added together.

## Getting started

Requires Node.js 20+, Python 3.10+ and `make`.

```bash
make install                        # install dependencies
make test                           # run all automated tests
make run-app                        # approval service on http://localhost:4004 (test users, in-memory data)
make analytics INVOICES=extract.csv # load an invoice extract and build the forecast
make dashboard                      # dashboard on http://localhost:8501
make demo-analytics                 # try the analytics on clearly labelled synthetic data
```

Code generation needs an AI model (Anthropic API or a local Ollama model). Because generated code is executed, run it inside a container or VM:

```bash
export CLEANCORE_PROVIDER=anthropic ANTHROPIC_API_KEY=... ANTHROPIC_MODEL=<model id>
make agent-demo AGENT_FLAGS=--allow-host-execution
```

## Before production use

These items are outside the current scope and are required for a production rollout:

1. **Source-system connection:** invoices are created by a client holding the `integration` role. A connector to S/4HANA (released API `API_SUPPLIERINVOICE_PROCESS_SRV`) has to be built against the target system.
2. **Identity and access:** deploy to SAP BTP with XSUAA/IAS and assign role collections. Put the dashboard behind single sign-on; it has no login of its own.
3. **Authorization in ABAP:** connect the senior-approver check in the RAP handler to the organization's authorization object. Until then it denies by default.
4. **Currencies:** only EUR has a configured limit. Other currencies cannot be approved until limits are configured. No currency conversion is performed.
5. **Validation on SAP:** activate and test the RAP application on an ABAP system; validate the BTP descriptor with a trial deployment.
6. **Pinned dependencies:** commit the generated lock files after the first install.

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the step-by-step plan.

## Documentation

- [`docs/TECHNICAL.md`](docs/TECHNICAL.md): architecture, validation loop, Clean Core rules, analytics design
- [`docs/STATUS.md`](docs/STATUS.md): what is verified and what is not
- [`docs/ROADMAP.md`](docs/ROADMAP.md): path to production
- [`docs/CONCEPTS.md`](docs/CONCEPTS.md): glossary of SAP and analytics terms

This project is not an SAP product and is not certified or endorsed by SAP. The Clean Core rules are simplified internal checks, not SAP's official checks.

## License

MIT, Copyright (c) 2026 Lyna Mbarky &lt;lyna.mbarky.ai@gmail.com&gt;. See `LICENSE`.
