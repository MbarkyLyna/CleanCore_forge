# Roadmap to production

Open work items, in suggested order. None of them is done yet; trial availability, limits and terms of SAP offerings change, so check SAP's current pages before starting.

- [ ] **First full test run:** `make install && make test` in CI; commit the generated lock files.
- [ ] **Source-system connection:** build the S/4HANA connector through a BTP destination using the released API in `config/released_apis.yaml`.
- [ ] **BTP deployment:** create a subaccount, run `make mta`, compare with the shipped `mta.yaml`, then `mbt build` and `cf deploy`.
- [ ] **Identity:** assign role collections for `approver`, `senior_approver` and `integration`; call the service with a real token.
- [ ] **Currency limits:** agree the approval limits per currency with Finance and configure `cds.approval.limits`.
- [ ] **ABAP system:** import `abap/src` with abapGit and run the unit tests in ADT.
- [ ] **RAP application:** create table `zinvoice` (`abap/rap/ddic`), activate the RAP files, fix anything the compiler rejects, and preview the service.
- [ ] **Authorization:** connect `lcl_authorization->is_senior_approver` to the organization's authorization object.
- [ ] **ABAP Test Cockpit:** run cloud-readiness checks on the ABAP code and compare with `cleancore-check`.
- [ ] **Dashboard access:** place the dashboard behind single sign-on.
- [ ] **Model evaluation:** run `make eval` with the chosen model several times and record results.
- [ ] **Reporting alternatives (optional):** evaluate SAP Datasphere and SAP Analytics Cloud against `analytics/`.
