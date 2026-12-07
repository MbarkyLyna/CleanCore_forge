"""Tests for the seven rules. Each test builds a tiny project in a temp folder."""
from cleancore_check.cli import DEFAULT_CONFIG
from cleancore_check.rules import load_config, run_checks

CFG = load_config(DEFAULT_CONFIG)

GOOD = {
    "db/schema.cds": "namespace t;\nentity A { key ID : String; }\n",
    "srv/s.cds": (
        "using t from '../db/schema';\n"
        "service S {\n"
        "  @restrict: [{ grant: 'READ', to: 'authenticated-user' }]\n"
        "  entity A as projection on t.A actions {\n"
        "    @requires: 'approver'\n"
        "    action go() returns A;\n"
        "  };\n"
        "}\n"
    ),
    "srv/s.js": "module.exports = function () {};\n",
    "test/s.test.js": "test('go works', async () => { await POST(`/s/A('1')/S.go`, {}); });\n",
}


def project(tmp_path, **overrides):
    files = {**GOOD, **overrides}
    for name, content in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return tmp_path


def rules_hit(tmp_path, **overrides):
    # fresh sub-folder per call, so several checks inside one test never see each other's files
    sub = tmp_path / f"p{len(list(tmp_path.iterdir()))}"
    sub.mkdir()
    return {v.rule for v in run_checks(project(sub, **overrides), CFG)}


def test_good_project_passes(tmp_path):
    assert rules_hit(tmp_path) == set()


def test_r1_import_outside_project(tmp_path):
    assert "R1" in rules_hit(tmp_path, **{"srv/s.js": "const x = require('../../core/thing');\n"})


def test_r2_unreleased_api_and_core_table(tmp_path):
    assert "R2" in rules_hit(tmp_path, **{"srv/s.js": "cds.connect.to('LEGACY_CORE_SRV');\n"})
    assert "R2" in rules_hit(tmp_path, **{"src/z.clas.abap": "SELECT * FROM lfa1 INTO TABLE lt.\n"})
    assert "R2" not in rules_hit(tmp_path, **{"srv/s.js": "cds.connect.to('API_BUSINESS_PARTNER');\n"})


def test_r3_url_and_secret(tmp_path):
    assert "R3" in rules_hit(tmp_path, **{"srv/s.js": "const u = 'https://rates.example.com/v1';\n"})
    assert "R3" in rules_hit(tmp_path, **{"srv/s.js": "const password = 'hunter2hunter2';\n"})
    assert "R3" not in rules_hit(tmp_path, **{"srv/s.js": "const u = 'http://localhost:4004';\n"})


def test_r3_inline_ignore(tmp_path):
    line = "const u = 'https://x.example.com'; // cleancore-ignore: R3\n"
    assert "R3" not in rules_hit(tmp_path, **{"srv/s.js": line})


def test_r4_raw_host_in_requires(tmp_path):
    pkg = '{"cds": {"requires": {"S4": {"kind": "odata", "credentials": {"url": "http://10.1.2.3/odata"}}}}}'
    assert "R4" in rules_hit(tmp_path, **{"package.json": pkg})
    ok = '{"cds": {"requires": {"S4": {"kind": "odata", "credentials": {"destination": "S4_API"}}}}}'
    assert "R4" not in rules_hit(tmp_path, **{"package.json": ok})


def test_r5_action_without_authorization(tmp_path):
    bad = GOOD["srv/s.cds"].replace("    @requires: 'approver'\n", "")
    assert "R5" in rules_hit(tmp_path, **{"srv/s.cds": bad})


def test_r5_entity_without_authorization(tmp_path):
    bad = GOOD["srv/s.cds"].replace("  @restrict: [{ grant: 'READ', to: 'authenticated-user' }]\n", "")
    assert "R5" in rules_hit(tmp_path, **{"srv/s.cds": bad})


def test_r5_service_level_annotation_covers_everything(tmp_path):
    svc = GOOD["srv/s.cds"].replace("service S {", "@requires: 'authenticated-user'\nservice S {")
    svc = svc.replace("  @restrict: [{ grant: 'READ', to: 'authenticated-user' }]\n", "")
    svc = svc.replace("    @requires: 'approver'\n", "")
    assert "R5" not in rules_hit(tmp_path, **{"srv/s.cds": svc})


def test_r6_action_without_test(tmp_path):
    assert "R6" in rules_hit(tmp_path, **{"test/s.test.js": "test('nothing', () => {});\n"})


def test_r6_comment_or_title_does_not_count_as_a_test(tmp_path):
    assert "R6" in rules_hit(tmp_path, **{"test/s.test.js": "// go\n/* go */\ntest('go is great', () => {});\n"})
    assert "R6" not in rules_hit(tmp_path, **{"test/s.test.js": "test('x', async () => { await POST(`/A('1')/S.go`); });\n"})


def test_r2_core_table_in_rap_cds_view(tmp_path):
    assert "R2" in rules_hit(tmp_path, **{"rap/z.ddls.asddls": "define view entity Z as select from lfa1 { key lifnr }\n"})
    assert "R2" not in rules_hit(tmp_path, **{"rap/z.ddls.asddls": "// select from lfa1\ndefine view entity Z as select from zinvoice { key id }\n"})


XS = '{"scopes": [{"name": "$XSAPPNAME.approver"}]}'


def test_r7_role_must_be_declared(tmp_path):
    assert "R7" not in rules_hit(tmp_path, **{"xs-security.json": XS})
    bad = GOOD["srv/s.cds"].replace("'approver'", "'aprover'")
    assert "R7" in rules_hit(tmp_path, **{"xs-security.json": XS, "srv/s.cds": bad})
    assert "R7" not in rules_hit(tmp_path, **{"srv/s.cds": bad})      # no xs-security.json: rule does not apply


def test_r7_pseudo_roles_and_lists(tmp_path):
    svc = GOOD["srv/s.cds"].replace("to: 'authenticated-user'", "to: ['approver', 'any']")
    assert "R7" not in rules_hit(tmp_path, **{"xs-security.json": XS, "srv/s.cds": svc})
    svc = GOOD["srv/s.cds"].replace("to: 'authenticated-user'", "to: ['approver', 'ghost']")
    assert "R7" in rules_hit(tmp_path, **{"xs-security.json": XS, "srv/s.cds": svc})
