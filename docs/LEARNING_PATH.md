# Learning path: optional next steps on real SAP free trials

These are optional steps *you* may do later on real SAP systems. **None of them has been done**, and nothing in the README claims them.
Trial availability, limits and terms change; check SAP's current pages before starting.

- [ ] **Not done:** Create an SAP BTP trial account and open a subaccount.
- [ ] **Not done:** Deploy `cap-app` to the BTP trial (Cloud Foundry): `cds add hana,xsuaa,mta`, `mbt build`, `cf deploy`. Compare with the local Docker run.
- [ ] **Not done:** Assign role collections for `approver` / `senior_approver` and call the real service with a real token.
- [ ] **Not done:** Replace the mocked data with a call to a released API through a BTP destination (the `API_BUSINESS_PARTNER` pattern in `config/released_apis.yaml`).
- [ ] **Not done:** Get an ABAP trial system (BTP ABAP environment trial or the ABAP Platform trial image) and ADT for Eclipse.
- [ ] **Not done:** Import `abap/src` with abapGit, run `zcl_invoice_rules` unit tests with ADT, and compare with the transpiler run.
- [ ] **Not done:** Create table `zinvoice`, activate the RAP files in `abap/rap/src`, fix whatever the real compiler rejects, and preview the generated service.
- [ ] **Not done:** Run ABAP Test Cockpit cloud-readiness checks on your ABAP code and compare with `cleancore-check`.
- [ ] **Not done:** Try an SAP Datasphere trial: model the same star schema as a space with an analytic model, and compare it with `analytics/sql/`.
- [ ] **Not done:** Try an SAP Analytics Cloud trial: rebuild the dashboard as a story and try its predictive features next to `forecast.py`.
