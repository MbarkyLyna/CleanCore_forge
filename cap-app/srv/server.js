// Custom server bootstrap: production safety guard + /health for the MTA readiness check.
const cds = require('@sap/cds');
const { assertProductionSafe } = require('./lib/guard');

cds.on('bootstrap', (app) => {
  assertProductionSafe(cds.env);
  app.get('/health', (_req, res) => res.json({ status: 'UP' }));
});

module.exports = cds.server;
