// Service tests: cds.test boots the real service in-process (in-memory SQLite). Every test starts from the
// same rows, written in beforeEach, so tests do not depend on each other or on their order.
const cds = require('@sap/cds');
const { GET, POST, PATCH, DELETE, axios } = cds.test(__dirname + '/../..');

axios.defaults.validateStatus = () => true;             // assert on 4xx instead of throwing
const as = (user) => ({ auth: { username: user, password: '' } });
const action = (id, name) => `/invoices/Invoices('${id}')/InvoiceService.${name}`;

const SUPPLIERS = [
  { ID: 'S-001', name: 'Acme GmbH', country: 'DE' },
  { ID: 'S-002', name: 'Globex Ltd', country: 'GB' },
];
const INVOICES = [
  { ID: 'INV-001', supplier_ID: 'S-001', description: 'Office chairs', amount: 1200, currency: 'EUR', status: 'OPEN' },
  { ID: 'INV-002', supplier_ID: 'S-002', description: 'Consulting', amount: 450, currency: 'EUR', status: 'OPEN' },
  { ID: 'INV-003', supplier_ID: 'S-001', description: 'Servers', amount: 15800, currency: 'EUR', status: 'OPEN' },
  { ID: 'INV-004', supplier_ID: 'S-001', description: 'Paper', amount: 300, currency: 'EUR', status: 'OPEN' },
  { ID: 'INV-005', supplier_ID: 'S-002', description: 'Licence', amount: 9800, currency: 'EUR', status: 'APPROVED' },
  { ID: 'INV-006', supplier_ID: 'S-002', description: 'Yen order', amount: 50, currency: 'JPY', status: 'OPEN' },
  { ID: 'INV-007', supplier_ID: 'S-001', description: 'At the limit', amount: 10000, currency: 'EUR', status: 'OPEN' },
];

beforeEach(async () => {
  const { Invoices, Suppliers } = cds.entities('cleancore.invoices');
  await cds.run(DELETE.from(Invoices));
  await cds.run(DELETE.from(Suppliers));
  await cds.run(INSERT.into(Suppliers).entries(SUPPLIERS));
  await cds.run(INSERT.into(Invoices).entries(INVOICES));
});

describe('reading', () => {
  test('authenticated user can list invoices and suppliers', async () => {
    expect((await GET('/invoices/Invoices', as('bob'))).data.value).toHaveLength(INVOICES.length);
    expect((await GET('/invoices/Suppliers', as('bob'))).data.value).toHaveLength(SUPPLIERS.length);
  });
  test('anonymous user is rejected', async () => {
    expect((await GET('/invoices/Invoices')).status).toBe(401);
  });
});

describe('approveInvoice', () => {
  test('approver approves; decision is recorded with who and when', async () => {
    const res = await POST(action('INV-001', 'approveInvoice'), {}, as('alice'));
    expect(res.status).toBe(200);
    expect(res.data).toMatchObject({ status: 'APPROVED', decidedBy: 'alice' });
    expect(new Date(res.data.decidedAt).getTime()).not.toBeNaN();
  });
  test('approving twice is a conflict', async () => {
    await POST(action('INV-001', 'approveInvoice'), {}, as('alice'));
    expect((await POST(action('INV-001', 'approveInvoice'), {}, as('alice'))).status).toBe(409);
  });
  test('concurrent approvals: exactly one wins', async () => {
    const results = await Promise.all([
      POST(action('INV-004', 'approveInvoice'), {}, as('alice')),
      POST(action('INV-004', 'approveInvoice'), {}, as('carol')),
    ]);
    expect(results.map((r) => r.status).sort()).toEqual([200, 409]);
  });
  test('user without the approver role is forbidden', async () => {
    expect((await POST(action('INV-004', 'approveInvoice'), {}, as('bob'))).status).toBe(403);
  });
  test('above the limit needs a senior approver; exactly at the limit does not', async () => {
    expect((await POST(action('INV-003', 'approveInvoice'), {}, as('alice'))).status).toBe(403);
    expect((await POST(action('INV-003', 'approveInvoice'), {}, as('carol'))).status).toBe(200);
    expect((await POST(action('INV-007', 'approveInvoice'), {}, as('alice'))).status).toBe(200);
  });
  test('currency without a configured limit cannot be approved (fails closed)', async () => {
    expect((await POST(action('INV-006', 'approveInvoice'), {}, as('carol'))).status).toBe(422);
  });
  test('unknown invoice is not found', async () => {
    expect((await POST(action('NOPE', 'approveInvoice'), {}, as('alice'))).status).toBe(404);
  });
});

describe('rejectInvoice', () => {
  test('approver rejects with a reason; reason and decider are stored', async () => {
    const res = await POST(action('INV-002', 'rejectInvoice'), { reason: ' duplicate ' }, as('alice'));
    expect(res.status).toBe(200);
    expect(res.data).toMatchObject({ status: 'REJECTED', decidedBy: 'alice', decisionReason: 'duplicate' });
  });
  test('a reason is mandatory', async () => {
    expect((await POST(action('INV-002', 'rejectInvoice'), {}, as('alice'))).status).toBe(400);
    expect((await POST(action('INV-002', 'rejectInvoice'), { reason: '  ' }, as('alice'))).status).toBe(400);
  });
  test('already approved invoice cannot be rejected', async () => {
    expect((await POST(action('INV-005', 'rejectInvoice'), { reason: 'late' }, as('alice'))).status).toBe(409);
  });
  test('user without the approver role is forbidden', async () => {
    expect((await POST(action('INV-004', 'rejectInvoice'), { reason: 'x' }, as('bob'))).status).toBe(403);
  });
});

describe('ingestion (integration role)', () => {
  const fresh = { ID: 'INV-100', supplier_ID: 'S-001', description: 'New', amount: 75.5, currency: 'EUR' };

  test('integration user creates an invoice; it starts OPEN', async () => {
    const res = await POST('/invoices/Invoices', fresh, as('dave'));
    expect(res.status).toBe(201);
    expect(res.data.status).toBe('OPEN');
  });
  test('approvers and ordinary users cannot create invoices', async () => {
    expect((await POST('/invoices/Invoices', fresh, as('alice'))).status).toBe(403);
    expect((await POST('/invoices/Invoices', fresh, as('bob'))).status).toBe(403);
  });
  test('duplicate ID is a conflict, not an overwrite', async () => {
    expect((await POST('/invoices/Invoices', { ...fresh, ID: 'INV-001' }, as('dave'))).status).toBe(409);
  });
  test('invalid data is rejected', async () => {
    for (const bad of [{ amount: 0 }, { amount: -5 }, { currency: 'eur' }, { supplier_ID: 'NOPE' }]) {
      expect((await POST('/invoices/Invoices', { ...fresh, ...bad }, as('dave'))).status).toBe(400);
    }
  });
  test('status cannot be set through CREATE or UPDATE', async () => {
    expect((await POST('/invoices/Invoices', { ...fresh, status: 'APPROVED' }, as('dave'))).status).toBe(400);
    expect((await PATCH("/invoices/Invoices('INV-001')", { status: 'APPROVED' }, as('dave'))).status).toBe(400);
  });
  test('an OPEN invoice can be corrected, a decided one cannot', async () => {
    expect((await PATCH("/invoices/Invoices('INV-001')", { description: 'fixed' }, as('dave'))).status).toBe(200);
    expect((await PATCH("/invoices/Invoices('INV-005')", { description: 'late edit' }, as('dave'))).status).toBe(409);
  });
  test('nobody can delete invoices', async () => {
    for (const u of ['alice', 'carol', 'dave']) {
      expect((await DELETE("/invoices/Invoices('INV-001')", as(u))).status).toBe(403);
    }
  });
});
