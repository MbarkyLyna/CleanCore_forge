const test = require('node:test');
const assert = require('node:assert/strict');
const { productionProblems, assertProductionSafe } = require('../../srv/lib/guard');

const prod = { NODE_ENV: 'production' };

test('anything goes outside production', () => {
  const env = { requires: { auth: { kind: 'mocked' }, db: { kind: 'sqlite', credentials: { url: ':memory:' } } } };
  assert.deepEqual(productionProblems(env, { NODE_ENV: 'development' }), []);
});

test('production refuses mocked auth and in-memory sqlite', () => {
  const env = { requires: { auth: { kind: 'mocked' }, db: { kind: 'sqlite', credentials: { url: ':memory:' } } } };
  assert.equal(productionProblems(env, prod).length, 2);
  assert.throws(() => assertProductionSafe(env, prod), /Refusing to start/);
});

test('production refuses missing auth and db', () => {
  assert.equal(productionProblems({ requires: {} }, prod).length, 2);
  assert.equal(productionProblems({}, prod).length, 2);
});

test('production accepts xsuaa + hana (string or object form)', () => {
  assert.deepEqual(productionProblems({ requires: { auth: 'xsuaa', db: 'hana' } }, prod), []);
  assert.deepEqual(productionProblems({ requires: { auth: { kind: 'xsuaa' }, db: { kind: 'hana' } } }, prod), []);
});
