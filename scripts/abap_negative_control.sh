#!/usr/bin/env bash
# Proves that `node output/index.mjs` FAILS when an ABAP Unit assertion fails. Without this, a green ABAP run could
# just mean "the runner ignores failures". Copies abap/ to a temp dir, breaks one expectation, expects a non-zero exit.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
cp -r "$ROOT/abap/src" "$ROOT/abap/abap_transpile.json" "$TMP/"
ln -s "$ROOT/node_modules" "$TMP/node_modules"
python3 - "$TMP/src/zcl_invoice_rules.clas.testclasses.abap" <<'PY'
import sys, re
p = sys.argv[1]; t = open(p).read()
broken = t.replace("act = mo_cut->needs_senior_approval( iv_amount = 15800 iv_currency = 'EUR' )\n      exp = abap_true",
                   "act = mo_cut->needs_senior_approval( iv_amount = 15800 iv_currency = 'EUR' )\n      exp = abap_false")
assert broken != t, "negative-control edit did not apply"
open(p, "w").write(broken)
PY
cd "$TMP" && "$ROOT/node_modules/.bin/abap_transpile" abap_transpile.json >/dev/null 2>&1 || { echo "transpile failed"; exit 2; }
if node output/index.mjs >/dev/null 2>&1; then
  echo "NEGATIVE CONTROL FAILED: a broken ABAP Unit test still exits 0. The ABAP test step proves nothing; do not trust it."
  exit 1
fi
echo "negative control ok: a failing ABAP Unit assertion makes the runner exit non-zero"
