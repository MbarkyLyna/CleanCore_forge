'use strict';
// Refuses to start in production with development-only settings (mocked users, in-memory SQLite).

const kindOf = (x) => (typeof x === 'string' ? x : x && x.kind);

/** Returns the list of problems; empty means safe. Pure function, unit-tested. */
function productionProblems(env, processEnv = process.env) {
  if (processEnv.NODE_ENV !== 'production') return [];
  const problems = [];
  const auth = kindOf(env.requires && env.requires.auth);
  if (!auth || ['mocked', 'dummy', 'basic'].includes(auth)) {
    problems.push(`authentication is '${auth || 'none'}'; production needs xsuaa or ias`);
  }
  const db = env.requires && env.requires.db;
  const dbKind = kindOf(db);
  const url = db && db.credentials && db.credentials.url;
  if (!dbKind || dbKind.includes('sqlite') || url === ':memory:') {
    problems.push(`database is '${dbKind || 'none'}'${url ? ` (${url})` : ''}; production needs a persistent database such as hana`);
  }
  return problems;
}

function assertProductionSafe(env, processEnv = process.env) {
  const problems = productionProblems(env, processEnv);
  if (problems.length) throw new Error(`Refusing to start: ${problems.join('; ')}`);
}

module.exports = { productionProblems, assertProductionSafe };
