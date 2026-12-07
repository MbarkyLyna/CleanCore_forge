const test = require('node:test');
const assert = require('node:assert/strict');
const { toCents, parseLimits, validateInvoice, checkReason, evaluateDecision } = require('../../srv/lib/rules');

const user = (...roles) => ({ is: (r) => roles.includes(r) });
const limitsCents = parseLimits({ EUR: 10000 });
const inv = (o = {}) => ({ ID: 'X', status: 'OPEN', amount: '100.00', currency: 'EUR', ...o });
const decide = (invoice, action, u) => evaluateDecision({ invoice, action, user: u, limitsCents });

test('toCents is exact for decimal strings and numbers', () => {
  assert.equal(toCents('10000.00'), 1000000);
  assert.equal(toCents(0.1 + 0.2), 30);          // 0.30000000000000004 must not leak through
  assert.equal(toCents('9999.99'), 999999);
  assert.throws(() => toCents('abc'), TypeError);
  assert.throws(() => toCents(NaN), TypeError);
});

test('parseLimits rejects missing, empty and malformed config', () => {
  for (const bad of [undefined, null, {}, [], { eur: 1 }, { EUR: 0 }, { EUR: -5 }, { EUR: '10' }, { EURO: 5 }]) {
    assert.throws(() => parseLimits(bad), Error, JSON.stringify(bad));
  }
  assert.deepEqual(parseLimits({ EUR: 10000, USD: 250.5 }), { EUR: 1000000, USD: 25050 });
});

test('exact limit needs no senior; one cent above does', () => {
  assert.equal(decide(inv({ amount: '10000.00' }), 'approve', user('approver')).ok, true);
  const over = decide(inv({ amount: '10000.01' }), 'approve', user('approver'));
  assert.deepEqual([over.ok, over.status], [false, 403]);
  assert.equal(decide(inv({ amount: '10000.01' }), 'approve', user('approver', 'senior_approver')).ok, true);
});

test('unknown currency fails closed (422), it is never compared against the EUR limit', () => {
  const r = decide(inv({ currency: 'JPY', amount: '5' }), 'approve', user('approver', 'senior_approver'));
  assert.deepEqual([r.ok, r.status], [false, 422]);
});

test('closed invoices cannot be decided again', () => {
  for (const status of ['APPROVED', 'REJECTED']) {
    for (const action of ['approve', 'reject']) {
      const r = decide(inv({ status }), action, user('approver'));
      assert.deepEqual([r.ok, r.status], [false, 409]);
    }
  }
});

test('reject is not subject to the amount limit', () => {
  assert.equal(decide(inv({ amount: '999999.00' }), 'reject', user('approver')).ok, true);
});

test('validateInvoice', () => {
  assert.deepEqual(validateInvoice({ amount: 10, currency: 'EUR', supplier_ID: 'S-1' }), []);
  assert.equal(validateInvoice({ amount: 0, currency: 'EUR', supplier_ID: 'S-1' }).length, 1);
  assert.equal(validateInvoice({ amount: -3, currency: 'EUR', supplier_ID: 'S-1' }).length, 1);
  assert.equal(validateInvoice({ amount: 5, currency: 'eur', supplier_ID: 'S-1' }).length, 1);
  assert.equal(validateInvoice({ currency: 'EUR', supplier_ID: 'S-1' }).length, 1);
  assert.equal(validateInvoice({ amount: 5, currency: 'EUR' }).length, 1);
  assert.deepEqual(validateInvoice({ description: 'only text' }, { partial: true }), []);
  assert.equal(validateInvoice({ amount: -1 }, { partial: true }).length, 1);
});

test('checkReason', () => {
  assert.equal(checkReason(undefined).ok, false);
  assert.equal(checkReason('   ').ok, false);
  assert.equal(checkReason('x'.repeat(501)).ok, false);
  assert.deepEqual(checkReason('  duplicate  '), { ok: true, reason: 'duplicate' });
});
