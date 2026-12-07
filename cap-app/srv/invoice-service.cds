// OData V4 API at /invoices.
// Clean Core idea: this extension lives side-by-side with the core system. Invoices arrive through
// the `integration` role (CREATE/UPDATE while OPEN); decisions happen only through the bound actions.
using cleancore.invoices as db from '../db/schema';

@path: '/invoices'
service InvoiceService {

  @restrict: [
    { grant: 'READ',                to: 'authenticated-user' },
    { grant: ['CREATE', 'UPDATE'],  to: 'integration' }
  ]
  entity Suppliers as projection on db.Suppliers;

  // No DELETE grant for anybody: invoices are never removed through this API.
  @restrict: [
    { grant: 'READ',                to: 'authenticated-user' },
    { grant: ['CREATE', 'UPDATE'],  to: 'integration' }
  ]
  entity Invoices as projection on db.Invoices actions {
    // POST /invoices/Invoices('INV-001')/InvoiceService.approveInvoice
    @requires: 'approver'
    action approveInvoice() returns Invoices;

    @requires: 'approver'
    action rejectInvoice(reason : String) returns Invoices;
  };
}

// The decision fields can only be written by the actions, never by CREATE/UPDATE input.
annotate InvoiceService.Invoices with {
  status         @readonly;
  decidedBy      @readonly;
  decidedAt      @readonly;
  decisionReason @readonly;
};
