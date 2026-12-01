// A CAP SERVICE exposes (projections of) the domain model as an OData V4 API at /invoices.
// Clean Core idea: this extension lives side-by-side with the core system and talks to it
// only through the service API - it never touches core tables.
using cleancore.invoices as db from '../db/schema';

@path: '/invoices'
service InvoiceService {

  // @restrict: who may do what. Any logged-in user can read; actions have their own @requires.
  @restrict: [{ grant: 'READ', to: 'authenticated-user' }]
  entity Suppliers as projection on db.Suppliers;

  @restrict: [{ grant: 'READ', to: 'authenticated-user' }]
  entity Invoices as projection on db.Invoices actions {
    // Bound actions: called on ONE invoice, e.g. POST /invoices/Invoices('INV-001')/InvoiceService.approveInvoice
    @requires: 'approver'
    action approveInvoice() returns Invoices;

    @requires: 'approver'
    action rejectInvoice(reason : String) returns Invoices;
  };
}
