// Handler = the custom business logic behind the service definition in invoice-service.cds.
const cds = require('@sap/cds');

// Same business rule as abap/src/zcl_invoice_rules.clas.abap (needs_senior_approval).
const SENIOR_LIMIT = 10000;

module.exports = cds.service.impl(function () {
  // Use the DATABASE entity for reads/writes inside handlers (not the service projection).
  const { Invoices } = cds.entities('cleancore.invoices');

  // Shared logic for both actions: load, check the rules, update the status, return the row.
  async function decide(req, newStatus) {
    const key = req.params[0];                         // the invoice the action was called on
    const ID = typeof key === 'object' ? key.ID : key;
    const invoice = await SELECT.one.from(Invoices).where({ ID });

    if (!invoice) return req.reject(404, `Invoice ${ID} not found`);
    if (invoice.status !== 'OPEN') return req.reject(409, `Invoice ${ID} is already ${invoice.status}`);
    if (newStatus === 'APPROVED' && invoice.amount > SENIOR_LIMIT && !req.user.is('senior_approver')) {
      return req.reject(403, `Amounts above ${SENIOR_LIMIT} need a senior approver`);
    }

    await UPDATE(Invoices).set({ status: newStatus }).where({ ID });
    return SELECT.one.from(Invoices).where({ ID });
  }

  this.on('approveInvoice', 'Invoices', (req) => decide(req, 'APPROVED'));
  this.on('rejectInvoice', 'Invoices', (req) => decide(req, 'REJECTED'));
});
