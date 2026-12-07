// Business logic behind invoice-service.cds. The rules themselves live in lib/rules.js (pure, unit-tested).
const cds = require('@sap/cds');
const { parseLimits, validateInvoice, checkReason, evaluateDecision } = require('./lib/rules');

const LOG = cds.log('invoice-approval');
const DECISION_FIELDS = ['status', 'decidedBy', 'decidedAt', 'decisionReason'];

module.exports = cds.service.impl(function () {
  const { Invoices, Suppliers } = cds.entities('cleancore.invoices');   // DB entities, not the projections
  const limitsCents = parseLimits(cds.env.approval && cds.env.approval.limits);   // bad config stops startup

  const clientError = (req, status, message) => req.reject(status, message);

  // ---- ingestion: only the `integration` role gets here (see @restrict) --------------------------
  this.before(['CREATE', 'UPDATE'], 'Invoices', async (req) => {
    const touched = DECISION_FIELDS.filter((f) => req.data[f] !== undefined);
    if (touched.length) return clientError(req, 400, `${touched.join(', ')} can only be set by approve/reject`);

    if (req.event === 'UPDATE') {
      const ID = req.data.ID || (req.params[0] && (req.params[0].ID || req.params[0]));
      const current = await SELECT.one.from(Invoices).columns('status').where({ ID });
      if (!current) return clientError(req, 404, `Invoice ${ID} not found`);
      if (current.status !== 'OPEN') return clientError(req, 409, `Invoice ${ID} is already ${current.status}`);
    }
    const problems = validateInvoice(req.data, { partial: req.event === 'UPDATE' });
    if (problems.length) return clientError(req, 400, problems.join('; '));

    if (req.data.supplier_ID) {
      const supplier = await SELECT.one.from(Suppliers).columns('ID').where({ ID: req.data.supplier_ID });
      if (!supplier) return clientError(req, 400, `Unknown supplier ${req.data.supplier_ID}`);
    }
  });

  // ---- decisions ----------------------------------------------------------------------------------
  async function decide(req, action) {
    const key = req.params[0];
    const ID = typeof key === 'object' ? key.ID : key;
    const newStatus = action === 'approve' ? 'APPROVED' : 'REJECTED';

    let reason = null;
    if (action === 'reject') {
      const checked = checkReason(req.data.reason);
      if (!checked.ok) return clientError(req, 400, checked.message);
      reason = checked.reason;
    }

    const invoice = await SELECT.one.from(Invoices).where({ ID });
    if (!invoice) return clientError(req, 404, `Invoice ${ID} not found`);
    const verdict = evaluateDecision({ invoice, action, user: req.user, limitsCents });
    if (!verdict.ok) {
      LOG.warn(`${action} ${ID} denied for ${req.user.id}: ${verdict.message}`);
      return clientError(req, verdict.status, verdict.message);
    }

    // Conditional update: only succeeds if the invoice is STILL open. Two concurrent decisions
    // cannot both win, whatever happened between the SELECT above and this statement.
    const changed = await UPDATE(Invoices)
      .set({ status: newStatus, decidedBy: req.user.id, decidedAt: (req.timestamp || new Date()).toISOString(),
             decisionReason: reason })
      .where({ ID, status: 'OPEN' });
    if (!changed) {
      const now = await SELECT.one.from(Invoices).columns('status').where({ ID });
      return clientError(req, 409, `Invoice ${ID} is already ${now ? now.status : 'gone'}`);
    }
    LOG.info(`${action} ${ID} by ${req.user.id}`);
    return SELECT.one.from(Invoices).where({ ID });
  }

  this.on('approveInvoice', 'Invoices', (req) => decide(req, 'approve'));
  this.on('rejectInvoice', 'Invoices', (req) => decide(req, 'reject'));
});
