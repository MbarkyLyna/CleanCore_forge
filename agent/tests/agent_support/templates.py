"""TEST SUPPORT ONLY. Known-good and known-bad projects used to test the checker and the pipeline.
This is not a provider and is not reachable from the CLI. Deterministic, NOT a language model.

A fixture (agent/tests/agent_support/fixtures/*.json) names the business object; these templates turn it into
the files an LLM would return. Some fixtures describe a deliberately flawed FIRST attempt
("flaw") so the validation + retry loop has something real to catch.
"""
import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_fixtures():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES_DIR.glob("*.json"))}


def fill(text, **values):
    for key, value in values.items():
        text = text.replace(f"<<{key}>>", str(value))
    return text


SCHEMA = """namespace cleancore.gen;

entity <<E>> {
  key ID        : String(10);
      <<title>> : String(100);
      amount    : Decimal(15, 2);
      currency  : String(3);
      status    : String(10) default 'OPEN';
}
"""

SERVICE_CDS = """using cleancore.gen as db from '../db/schema';

@path: '/gen'
service GenService {
  @restrict: [{ grant: 'READ', to: 'authenticated-user' }]
  entity <<E>> as projection on db.<<E>> actions {
    @requires: 'approver'
    action <<approve>>() returns <<E>>;

<<reject_auth>>    action <<reject>>(reason : String) returns <<E>>;
  };
}
"""

HANDLER = """const cds = require('@sap/cds');
<<extra>>
const LIMIT = <<limit>>; // above this amount a senior approver is required

module.exports = cds.service.impl(function () {
  const { <<E>> } = cds.entities('cleancore.gen');

  async function decide(req, newStatus) {
    const key = req.params[0];
    const ID = typeof key === 'object' ? key.ID : key;
    const row = await SELECT.one.from(<<E>>).where({ ID });
    if (!row) return req.reject(404, `<<item>> ${ID} not found`);
    if (row.status !== 'OPEN') return req.reject(409, `<<item>> ${ID} is already ${row.status}`);
    if (newStatus === 'APPROVED' && row.amount > LIMIT && !req.user.is('senior_approver')) {
      return req.reject(403, `Amounts above ${LIMIT} need a senior approver`);
    }
    await UPDATE(<<E>>).set({ status: newStatus }).where({ ID });
    return SELECT.one.from(<<E>>).where({ ID });
  }

  this.on('<<approve>>', '<<E>>', (req) => decide(req, 'APPROVED'));
  this.on('<<reject>>', '<<E>>', (req) => decide(req, 'REJECTED'));
});
"""

TEST_JS = """const cds = require('@sap/cds');
const { GET, POST, axios } = cds.test(__dirname + '/..');
axios.defaults.validateStatus = () => true;
const as = (user) => ({ auth: { username: user, password: '' } });
const act = (id, name) => `/gen/<<E>>('${id}')/GenService.${name}`;

test('authenticated user can list <<E>>', async () => {
  const res = await GET('/gen/<<E>>', as('bob'));
  expect(res.status).toBe(200);
  expect(res.data.value).toHaveLength(3);
});

test('<<approve>>: approver approves a small open item', async () => {
  const res = await POST(act('<<P>>-001', '<<approve>>'), {}, as('alice'));
  expect(res.status).toBe(200);
  expect(res.data.status).toBe('APPROVED');
});

test('<<approve>>: second approval is a conflict', async () => {
  const res = await POST(act('<<P>>-001', '<<approve>>'), {}, as('alice'));
  expect(res.status).toBe(409);
});

test('<<approve>>: user without the approver role is forbidden', async () => {
  const res = await POST(act('<<P>>-002', '<<approve>>'), {}, as('bob'));
  expect(res.status).toBe(403);
});

test('<<approve>>: amount above the limit needs a senior approver', async () => {
  const denied = await POST(act('<<P>>-003', '<<approve>>'), {}, as('alice'));
  expect(denied.status).toBe(403);
  const ok = await POST(act('<<P>>-003', '<<approve>>'), {}, as('carol'));
  expect(ok.status).toBe(200);
});
<<reject_test>>"""

REJECT_TEST = """
test('<<reject>>: approver rejects an open item', async () => {
  const res = await POST(act('<<P>>-002', '<<reject>>'), { reason: 'not needed' }, as('alice'));
  expect(res.status).toBe(200);
  expect(res.data.status).toBe('REJECTED');
});
"""

CSV = """ID,<<title>>,amount,currency,status
<<P>>-001,Acme GmbH,1200.00,EUR,OPEN
<<P>>-002,Globex Ltd,450.00,EUR,OPEN
<<P>>-003,Initech SA,<<big>>,EUR,OPEN
"""

ABAP_CLASS = """CLASS <<cls>> DEFINITION PUBLIC FINAL CREATE PUBLIC.
  PUBLIC SECTION.
    TYPES ty_amount TYPE p LENGTH 15 DECIMALS 2.
    CONSTANTS c_limit TYPE ty_amount VALUE <<limit>>.

    METHODS can_decide
      IMPORTING iv_status        TYPE string
      RETURNING VALUE(rv_result) TYPE abap_bool.

    METHODS needs_senior_approval
      IMPORTING iv_amount        TYPE ty_amount
      RETURNING VALUE(rv_result) TYPE abap_bool.
ENDCLASS.

CLASS <<cls>> IMPLEMENTATION.

  METHOD can_decide.
    IF iv_status = 'OPEN'.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

  METHOD needs_senior_approval.
    IF iv_amount > c_limit.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

ENDCLASS.
"""

ABAP_TEST = """CLASS ltcl_rules DEFINITION FINAL FOR TESTING DURATION SHORT RISK LEVEL HARMLESS.
  PRIVATE SECTION.
    DATA mo_cut TYPE REF TO <<cls>>.
    METHODS setup.
    METHODS open_can_be_decided FOR TESTING.
    METHODS closed_cannot_be_decided FOR TESTING.
    METHODS at_limit_no_senior FOR TESTING.
    METHODS above_limit_needs_senior FOR TESTING.
ENDCLASS.

CLASS ltcl_rules IMPLEMENTATION.

  METHOD setup.
    CREATE OBJECT mo_cut.
  ENDMETHOD.

  METHOD open_can_be_decided.
    cl_abap_unit_assert=>assert_equals( act = mo_cut->can_decide( 'OPEN' ) exp = abap_true ).
  ENDMETHOD.

  METHOD closed_cannot_be_decided.
    cl_abap_unit_assert=>assert_equals( act = mo_cut->can_decide( 'APPROVED' ) exp = abap_false ).
  ENDMETHOD.

  METHOD at_limit_no_senior.
    cl_abap_unit_assert=>assert_equals( act = mo_cut->needs_senior_approval( <<limit>> ) exp = abap_false ).
  ENDMETHOD.

  METHOD above_limit_needs_senior.
    cl_abap_unit_assert=>assert_equals( act = mo_cut->needs_senior_approval( <<big>> ) exp = abap_true ).
  ENDMETHOD.

ENDCLASS.
"""

ABAP_XML = """<?xml version="1.0" encoding="utf-8"?>
<abapGit version="v1.0.0" serializer="LCL_OBJECT_CLAS" serializer_version="v1.0.0">
 <asx:abap xmlns:asx="http://www.sap.com/abapxml" version="1.0">
  <asx:values>
   <VSEO_CLASS>
    <CLSNAME><<CLS>></CLSNAME>
    <LANGU>E</LANGU>
    <DESCRIPT>Generated approval rules</DESCRIPT>
    <STATE>1</STATE>
    <CLSCCINCL>X</CLSCCINCL>
    <FIXPT>X</FIXPT>
    <UNICODE>X</UNICODE>
   </VSEO_CLASS>
  </asx:values>
 </asx:abap>
</abapGit>
"""


def build_files(spec, with_abap, flaw):
    """Return {relative_path: content}. `flaw` is None for a clean result."""
    item, entity = spec["item"], spec["entity"]
    prefix = item[:3].upper()
    big = spec["threshold"] * 2
    cls = "zcl_" + spec["id"].replace("-", "_") + "_rules"
    v = dict(E=entity, item=item, title=spec["title_field"], approve=spec["approve_action"],
             reject=spec["reject_action"], limit=spec["threshold"], big=big, P=prefix, cls=cls, CLS=cls.upper())

    reject_auth = "" if flaw == "missing_auth" else "    @requires: 'approver'\n"
    extra = "const RATES_URL = 'https://rates.example.com/v1/latest';\n" if flaw == "hardcoded_url" else ""
    reject_test = "" if flaw == "no_reject_test" else REJECT_TEST

    files = {
        "db/schema.cds": fill(SCHEMA, **v),
        "srv/service.cds": fill(SERVICE_CDS, reject_auth=reject_auth, **v),
        "srv/service.js": fill(HANDLER, extra=extra, **v),
        "test/service.test.js": fill(fill(TEST_JS, reject_test=reject_test, **v), **v),
        f"db/data/cleancore.gen-{entity}.csv": fill(CSV, **v),
    }
    if with_abap:
        files[f"abap/src/{cls}.clas.abap"] = fill(ABAP_CLASS, **v)
        files[f"abap/src/{cls}.clas.testclasses.abap"] = fill(ABAP_TEST, **v)
        files[f"abap/src/{cls}.clas.xml"] = fill(ABAP_XML, **v)
    return files
