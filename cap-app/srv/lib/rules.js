'use strict';
// Pure business rules (no CAP, no database), so they are unit-tested with plain `node --test`.
// Same rules as abap/src/zcl_invoice_rules.clas.abap; checker/tests/test_rule_parity.py keeps the limits in sync.

const CURRENCY_RE = /^[A-Z]{3}$/;

/** Exact amount arithmetic: compare in integer cents, never in floating point units. */
function toCents(value) {
  const n = typeof value === 'string' ? Number(value) : value;
  if (typeof n !== 'number' || !Number.isFinite(n)) throw new TypeError(`not a valid amount: ${value}`);
  return Math.round(n * 100);
}

/** Validate the configured limits ({ EUR: 10000 }) once, at startup. Fails loudly on bad config. */
function parseLimits(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw) || Object.keys(raw).length === 0) {
    throw new Error('cds.approval.limits must be a non-empty object like { "EUR": 10000 }');
  }
  const out = {};
  for (const [currency, limit] of Object.entries(raw)) {
    if (!CURRENCY_RE.test(currency)) throw new Error(`approval limit: '${currency}' is not an ISO 4217 code`);
    if (typeof limit !== 'number' || !Number.isFinite(limit) || limit <= 0) {
      throw new Error(`approval limit for ${currency} must be a positive number`);
    }
    out[currency] = toCents(limit);
  }
  return out;
}

/** Validate the data of a new or changed invoice. Returns a list of problems (empty = valid). */
function validateInvoice(data, { partial = false } = {}) {
  const problems = [];
  const has = (k) => data[k] !== undefined && data[k] !== null;
  if (!partial || has('amount')) {
    try {
      if (toCents(data.amount) <= 0) problems.push('amount must be greater than 0');
    } catch { problems.push('amount is required and must be a number'); }
  }
  if (!partial || has('currency')) {
    if (typeof data.currency !== 'string' || !CURRENCY_RE.test(data.currency)) {
      problems.push('currency must be an upper-case ISO 4217 code such as EUR');
    }
  }
  if (!partial && !(typeof data.supplier_ID === 'string' && data.supplier_ID)) problems.push('supplier_ID is required');
  return problems;
}

/** A rejection must say why. Returns { ok, reason | message }. */
function checkReason(reason) {
  const text = typeof reason === 'string' ? reason.trim() : '';
  if (!text) return { ok: false, message: 'A reason is required to reject an invoice' };
  if (text.length > 500) return { ok: false, message: 'The reason is limited to 500 characters' };
  return { ok: true, reason: text };
}

/**
 * Can this user approve/reject this invoice right now?
 * Returns { ok: true } or { ok: false, status, message } with an HTTP status.
 * `limitsCents` comes from parseLimits(). Unknown currency fails closed.
 */
function evaluateDecision({ invoice, action, user, limitsCents }) {
  if (invoice.status !== 'OPEN') {
    return { ok: false, status: 409, message: `Invoice ${invoice.ID} is already ${invoice.status}` };
  }
  if (action === 'approve') {
    const limit = limitsCents[invoice.currency];
    if (limit === undefined) {
      return { ok: false, status: 422, message: `No approval limit is configured for currency ${invoice.currency}` };
    }
    if (toCents(invoice.amount) > limit && !user.is('senior_approver')) {
      return { ok: false, status: 403, message: `Amounts above ${limit / 100} ${invoice.currency} need a senior approver` };
    }
  }
  return { ok: true };
}

module.exports = { toCents, parseLimits, validateInvoice, checkReason, evaluateDecision };
