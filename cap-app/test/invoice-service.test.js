// Service tests: cds.test starts the real service in-process with an in-memory SQLite DB,
// loads the seed CSVs, and gives us HTTP helpers. Users come from package.json (mocked auth).
const cds = require('@sap/cds');
const { GET, POST, axios } = cds.test(__dirname + '/..');

axios.defaults.validateStatus = () => true;             // let us assert on 403/404/409 instead of throwing
const as = (user) => ({ auth: { username: user, password: '' } });
const action = (id, name) => `/invoices/Invoices('${id}')/InvoiceService.${name}`;

describe('InvoiceService: reading', () => {
  test('authenticated user can list invoices', async () => {
    const res = await GET('/invoices/Invoices', as('bob'));
    expect(res.status).toBe(200);
    expect(res.data.value).toHaveLength(5);
  });

  test('anonymous user is rejected', async () => {
    const res = await GET('/invoices/Invoices');
    expect(res.status).toBe(401);
  });

  test('suppliers are readable', async () => {
    const res = await GET('/invoices/Suppliers', as('bob'));
    expect(res.data.value).toHaveLength(3);
  });
});

describe('InvoiceService: approveInvoice', () => {
  test('approver approves an open invoice below the limit', async () => {
    const res = await POST(action('INV-001', 'approveInvoice'), {}, as('alice'));
    expect(res.status).toBe(200);
    expect(res.data.status).toBe('APPROVED');
  });

  test('approving twice is a conflict', async () => {
    const res = await POST(action('INV-001', 'approveInvoice'), {}, as('alice'));
    expect(res.status).toBe(409);
  });

  test('user without the approver role is forbidden', async () => {
    const res = await POST(action('INV-004', 'approveInvoice'), {}, as('bob'));
    expect(res.status).toBe(403);
  });

  test('amount above the limit needs a senior approver', async () => {
    const denied = await POST(action('INV-003', 'approveInvoice'), {}, as('alice'));
    expect(denied.status).toBe(403);
    const ok = await POST(action('INV-003', 'approveInvoice'), {}, as('carol'));
    expect(ok.status).toBe(200);
    expect(ok.data.status).toBe('APPROVED');
  });

  test('unknown invoice is not found', async () => {
    const res = await POST(action('NOPE', 'approveInvoice'), {}, as('alice'));
    expect(res.status).toBe(404);
  });
});

describe('InvoiceService: rejectInvoice', () => {
  test('approver rejects an open invoice', async () => {
    const res = await POST(action('INV-002', 'rejectInvoice'), { reason: 'duplicate' }, as('alice'));
    expect(res.status).toBe(200);
    expect(res.data.status).toBe('REJECTED');
  });

  test('already approved invoice cannot be rejected', async () => {
    const res = await POST(action('INV-005', 'rejectInvoice'), { reason: 'late' }, as('alice'));
    expect(res.status).toBe(409);
  });

  test('user without the approver role is forbidden', async () => {
    const res = await POST(action('INV-004', 'rejectInvoice'), { reason: 'x' }, as('bob'));
    expect(res.status).toBe(403);
  });
});
