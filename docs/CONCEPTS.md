# Concepts (plain-language glossary)

**SAP BTP (Business Technology Platform)** SAP's cloud platform for building and running extensions and integrations next to SAP's business systems: runtimes (Cloud Foundry, Kyma), databases (SAP HANA Cloud), identity, and services.

**CAP (Cloud Application Programming model)** SAP's framework for backend services. You describe data and services in CDS, add handlers in Node.js or Java, and CAP gives you the database layer, OData APIs, and authorization. Used in `cap-app/`.

**CDS (Core Data Services)** A declarative language for data models (`entity Invoices {...}`), services (`service InvoiceService {...}`), and annotations (`@restrict`, `UI.LineItem`). Also the name of the view language inside ABAP (see RAP). Same idea, different dialects.

**RAP (ABAP RESTful Application Programming model)** The modern way to build transactional apps in ABAP: a **CDS view entity** (data model), a **behavior definition** (what operations, actions and validations exist), and a **behavior implementation** class (the code). The framework generates the OData service. Only the *shape* is shown in `abap/rap/`; it cannot run locally.

**Clean Core** SAP's guidance to keep the core ERP system free of modifications so upgrades stay easy. Custom logic lives in extensions that use released, stable interfaces.

**Side-by-side extensibility** Extension code runs outside the core system (for example on BTP) and talks to it through APIs and events. `cap-app/` is a side-by-side extension. The alternative, *in-app/developer extensibility*, runs custom ABAP inside the system using only released objects.

**OData** A REST-style protocol for querying and changing data: `GET /invoices/Invoices?$filter=status eq 'OPEN'`. CAP exposes services as OData V4; many SAP core APIs use OData V2.

**Released APIs** Interfaces SAP declares stable for customers (for example `API_BUSINESS_PARTNER` on api.sap.com). Using only these is a core Clean Core rule. `config/released_apis.yaml` is a small reference list, not the official one.

**Semantic layer** A modeled layer between raw tables and reports that defines *dimensions* (what you slice by: supplier, month) and *measures* (what you add up: spend, invoice count) once, so every report uses the same definitions. SAP Datasphere and SAP Analytics Cloud work with this idea; `analytics/` demonstrates it with SQL views.

**Star schema** A fact table (events with measures, such as invoices) joined to dimension tables (descriptions, such as suppliers and dates).

**ABAP Unit** ABAP's built-in test framework: a local class `FOR TESTING` with test methods and `cl_abap_unit_assert` assertions.

**abapGit layout** A file naming convention for ABAP objects in Git, such as `zcl_foo.clas.abap`, `zcl_foo.clas.testclasses.abap`, `zcl_foo.clas.xml`.

**Transpiler** `@abaplint/transpiler` converts plain ABAP to JavaScript so logic and unit tests can run on Node.js. It does not provide the SAP database, the RAP framework or most SAP-delivered classes.

**Holt-Winters** A forecasting method that models a level, a trend and a repeating seasonal pattern. **MAPE** (mean absolute percentage error) is the average of `|actual - forecast| / actual` in percent.
