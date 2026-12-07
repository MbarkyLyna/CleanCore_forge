"""Agent tests that need no Node: file policy, providers, HTTP retry, the retry loop, contract and the secret-free env."""
import json
import urllib.error

import pytest

from agent_support.scripted import ScriptedLLM, project_files
from agent_support.templates import load_fixtures
from cleancore_agent import pipeline
from cleancore_agent.contract import Contract, render_acceptance
from cleancore_agent.errors import GenerationError, ProviderConfigError, UnsafeFiles
from cleancore_agent.llm import AnthropicLLM, OllamaLLM, get_provider, parse_files, post_json
from cleancore_agent.pipeline import Step, check_files, clean_env, run, validate_name, write_project
from cleancore_check.cli import DEFAULT_CONFIG
from cleancore_check.rules import load_config, run_checks

CFG = load_config(DEFAULT_CONFIG)
EXPECTED_FLAW = {"expense-claim": "R5", "contract-release": "R3", "travel-request": "R6"}
GOOD = {"srv/service.cds": "service S {}", "srv/service.js": "module.exports = {};"}


# ---------------------------------------------------------------- known-good / known-bad projects vs the checker
@pytest.mark.parametrize("fixture", sorted(load_fixtures()))
def test_flawed_first_attempt_trips_the_expected_rule_and_retry_is_clean(tmp_path, fixture):
    for label, flawed in (("a", True), ("b", False)):
        write_project(tmp_path / label, project_files(fixture, True, flawed), True)
    first = {v.rule for v in run_checks(tmp_path / "a", CFG)}
    assert first == ({EXPECTED_FLAW[fixture]} if fixture in EXPECTED_FLAW else set())
    assert {v.rule for v in run_checks(tmp_path / "b", CFG)} == set()


# ---------------------------------------------------------------- file policy
@pytest.mark.parametrize("path", [
    "../evil.js", "srv/../../evil.js", "/etc/passwd", "a\\b.js", ".npmrc", "srv/.hidden.js", "node_modules/x/index.js",
    "package.json", "test/acceptance.test.js", "abap/abaplint.json", "abap/output/index.mjs", "run.sh", "srv/x.py",
    "srv//x.js", "",
])
def test_file_policy_refuses(path):
    assert check_files({path: "x"}, with_abap=True), path


def test_file_policy_accepts_normal_files_and_limits_size_and_count():
    assert check_files({"db/schema.cds": "x", "srv/service.js": "y", "abap/src/zcl_a.clas.abap": "z"}, True) == []
    assert check_files({"abap/src/zcl_a.clas.abap": "z"}, with_abap=False)          # ABAP not requested
    assert check_files({"srv/big.js": "x" * 200_001}, True)
    assert check_files({f"srv/f{i}.js": "x" for i in range(61)}, True)
    assert check_files({}, True) and check_files(None, True)
    assert check_files({"srv/a.js": 5}, True)


def test_write_project_refuses_and_writes_nothing(tmp_path):
    with pytest.raises(ValueError):
        write_project(tmp_path / "p", {"../evil.txt": "x"}, False)
    assert not (tmp_path / "evil.txt").exists()
    with pytest.raises(UnsafeFiles):
        write_project(tmp_path / "p", {"node_modules/a.js": "x"}, False)


def test_write_project_overwrites_stale_files_and_owns_package_json(tmp_path):
    p = tmp_path / "p"
    write_project(p, {**GOOD, "srv/old.js": "1"}, False)
    assert (p / "srv/old.js").exists()
    write_project(p, GOOD, False)
    assert not (p / "srv/old.js").exists()
    assert json.loads((p / "package.json").read_text())["name"] == "generated-extension"


# ---------------------------------------------------------------- project name
@pytest.mark.parametrize("name", ["demo", "eval-invoice-approval", "a_b-1"])
def test_valid_names(name):
    assert validate_name(name) == name


@pytest.mark.parametrize("name", ["../x", "..", "/abs", "a/b", "", "-x", "A", "x" * 65, "a b", None])
def test_invalid_names_never_reach_rmtree(name):
    with pytest.raises(ValueError):
        validate_name(name)


def test_run_does_not_delete_outside_the_output_folder(tmp_path):
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("precious")
    with pytest.raises(ValueError):
        run("r", "../victim", ScriptedLLM([GOOD]), out_root=tmp_path / "out", validator=lambda *a: [Step("x", True)])
    assert (victim / "keep.txt").read_text() == "precious"


# ---------------------------------------------------------------- execution gate and environment
def test_untrusted_provider_is_refused_without_opt_in(tmp_path):
    llm = ScriptedLLM([GOOD])
    llm.untrusted = True
    with pytest.raises(PermissionError):
        run("r", "x", llm, out_root=tmp_path, validator=lambda *a: [Step("x", True)])
    assert llm.calls == []                          # refused BEFORE asking the model anything
    assert run("r", "x", llm, out_root=tmp_path, allow_host_execution=True,
               validator=lambda *a: [Step("x", True)]).ok


def test_subprocess_env_has_no_secrets(monkeypatch=None):
    import os
    os.environ["ANTHROPIC_API_KEY"] = "sk-secret"
    os.environ["GITHUB_TOKEN"] = "ghp_secret"
    try:
        env = clean_env()
    finally:
        del os.environ["ANTHROPIC_API_KEY"], os.environ["GITHUB_TOKEN"]
    assert "ANTHROPIC_API_KEY" not in env and "GITHUB_TOKEN" not in env
    assert env["NODE_ENV"] == "test"


def test_sh_reports_missing_tool_and_timeout_instead_of_raising(tmp_path):
    rc, out = pipeline.sh(["definitely-not-a-tool-xyz"], tmp_path)
    assert rc == 127 and "make install" in out
    rc, out = pipeline.sh(["sleep", "5"], tmp_path, timeout=1)
    assert rc == 124 and "timed out" in out


# ---------------------------------------------------------------- the retry loop
def test_failure_output_is_fed_back_and_second_attempt_can_pass(tmp_path):
    results = iter([[Step("npm test", False, 0, "expected 403 got 200")], [Step("npm test", True)]])
    llm = ScriptedLLM([GOOD, {**GOOD, "srv/fix.js": "1"}])
    rep = run("r", "x", llm, out_root=tmp_path, validator=lambda *a: next(results))
    assert rep.ok and rep.retries_used == 1
    assert llm.calls[0]["feedback"] is None
    assert "expected 403 got 200" in llm.calls[1]["feedback"]
    assert llm.calls[1]["previous"] == GOOD


def test_retries_are_bounded_and_failure_is_reported(tmp_path):
    llm = ScriptedLLM([GOOD])
    rep = run("r", "x", llm, max_retries=2, out_root=tmp_path, validator=lambda *a: [Step("npm test", False, 0, "boom")])
    assert not rep.ok and len(rep.attempts) == 3 and len(llm.calls) == 3


def test_provider_errors_become_failed_attempts_not_crashes(tmp_path):
    llm = ScriptedLLM([GenerationError("HTTP 503"), GOOD])
    rep = run("r", "x", llm, out_root=tmp_path, validator=lambda *a: [Step("npm test", True)])
    assert rep.ok and rep.attempts[0][0].name == "generation" and not rep.attempts[0][0].ok
    assert "HTTP 503" in llm.calls[1]["feedback"]


def test_unsafe_files_become_a_failed_attempt_with_feedback(tmp_path):
    llm = ScriptedLLM([{"../evil.js": "x"}, GOOD])
    rep = run("r", "x", llm, out_root=tmp_path, validator=lambda *a: [Step("npm test", True)])
    assert rep.ok and rep.attempts[0][0].name == "file policy"
    assert "'..'" in llm.calls[1]["feedback"]
    assert not (tmp_path.parent / "evil.js").exists()


def test_config_errors_are_not_retried(tmp_path):
    with pytest.raises(ProviderConfigError):
        run("r", "x", ScriptedLLM([ProviderConfigError("no key")]), out_root=tmp_path, validator=lambda *a: [])


def test_empty_report_is_not_ok():
    assert not pipeline.Report("n", "r", "p").ok


# ---------------------------------------------------------------- parsing model answers
def test_parse_files_variants():
    assert parse_files('```json\n{"files": {"a.txt": "hi"}}\n```') == {"a.txt": "hi"}
    assert parse_files('Sure! Here you go:\n{"files": {"a.txt": "hi"}}\nHope that helps.') == {"a.txt": "hi"}
    assert parse_files('{"files": {"a.cds": "x {\\n}"}}') == {"a.cds": "x {\n}"}


@pytest.mark.parametrize("bad", ["", "not json", "[]", '{"files": []}', '{"files": {}}', '{"files": {"a": 1}}', '{"other": 1}'])
def test_parse_files_rejects(bad):
    with pytest.raises(GenerationError):
        parse_files(bad)


# ---------------------------------------------------------------- providers
def test_no_default_provider_and_no_mock():
    with pytest.raises(ProviderConfigError):
        get_provider(None, environ={})
    with pytest.raises(ProviderConfigError):
        get_provider("mock", environ={})


def test_provider_requires_key_and_model():
    with pytest.raises(ProviderConfigError):
        AnthropicLLM(environ={"ANTHROPIC_MODEL": "m"})
    with pytest.raises(ProviderConfigError):
        AnthropicLLM(environ={"ANTHROPIC_API_KEY": "k"})
    with pytest.raises(ProviderConfigError):
        OllamaLLM(environ={})


def test_anthropic_request_shape_and_parsing():
    seen = {}

    def fake_post(url, body, headers):
        seen.update(url=url, body=body, headers=headers)
        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"files": {"a.cds": "x"}}'}]}

    llm = AnthropicLLM(post=fake_post, environ={"ANTHROPIC_API_KEY": "k", "ANTHROPIC_MODEL": "m1"})
    contract = Contract("Invoices", "approveInvoice", "rejectInvoice", 10000)
    assert llm.generate("req", "n", False, contract=contract) == {"a.cds": "x"}
    assert seen["url"].endswith("/v1/messages") and seen["headers"]["x-api-key"] == "k"
    assert seen["body"]["model"] == "m1" and seen["body"]["max_tokens"] > 0
    assert "approveInvoice" in seen["body"]["messages"][0]["content"]


def test_anthropic_truncated_output_is_an_error():
    llm = AnthropicLLM(post=lambda *a: {"stop_reason": "max_tokens", "content": []},
                       environ={"ANTHROPIC_API_KEY": "k", "ANTHROPIC_MODEL": "m"})
    with pytest.raises(GenerationError):
        llm.generate("r", "n", False)


def test_ollama_parsing_and_truncation():
    ok = OllamaLLM(post=lambda *a: {"message": {"content": '{"files": {"a.cds": "x"}}'}}, environ={"OLLAMA_MODEL": "m"})
    assert ok.generate("r", "n", False) == {"a.cds": "x"}
    cut = OllamaLLM(post=lambda *a: {"done_reason": "length", "message": {"content": "{"}}, environ={"OLLAMA_MODEL": "m"})
    with pytest.raises(GenerationError):
        cut.generate("r", "n", False)


# ---------------------------------------------------------------- HTTP retry behaviour
class FakeResponse:
    def __init__(self, body): self.body = body
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False


def http_error(code):
    import io
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(b"details"))


def scripted_opener(*outcomes):
    queue = list(outcomes)
    def opener(req, timeout):
        o = queue.pop(0)
        if isinstance(o, Exception):
            raise o
        return FakeResponse(o)
    return opener


def test_post_json_retries_transient_errors_with_backoff():
    sleeps = []
    out = post_json("http://x", {}, opener=scripted_opener(http_error(429), http_error(503), b'{"ok": 1}'), sleep=sleeps.append)
    assert out == {"ok": 1} and sleeps == [1, 2]


def test_post_json_does_not_retry_client_errors_and_hides_nothing_secret():
    with pytest.raises(GenerationError):
        post_json("http://x", {}, headers={"x-api-key": "SECRET"}, opener=scripted_opener(http_error(400)), sleep=lambda s: None)
    try:
        post_json("http://x", {}, headers={"x-api-key": "SECRET"}, opener=scripted_opener(http_error(401)), sleep=lambda s: None)
    except GenerationError as e:
        assert "SECRET" not in str(e)


def test_post_json_gives_up_after_the_attempt_budget_and_handles_network_errors():
    with pytest.raises(GenerationError):
        post_json("http://x", {}, attempts=3, sleep=lambda s: None,
                  opener=scripted_opener(urllib.error.URLError("dns"), TimeoutError(), ConnectionError()))
    with pytest.raises(GenerationError):
        post_json("http://x", {}, opener=scripted_opener(b"<html>"), sleep=lambda s: None)


# ---------------------------------------------------------------- contract + acceptance rendering
def test_contract_validation():
    ok = Contract("Invoices", "approveInvoice", "rejectInvoice", 10000)
    assert ok.currency == "EUR"
    for bad in (dict(entity="invoices"), dict(entity="A;B"), dict(approve="Approve"), dict(reject="approveInvoice"),
                dict(threshold=0), dict(threshold=True), dict(currency="eur")):
        with pytest.raises(ValueError):
            Contract(**{**dict(entity="Invoices", approve="approveInvoice", reject="rejectInvoice", threshold=10000), **bad})
    with pytest.raises(ValueError):
        Contract.from_dict({"entity": "Invoices", "approve": "a", "reject": "b", "threshold": 1, "evil": 1})


def test_acceptance_test_is_rendered_from_the_contract_only():
    js = render_acceptance(Contract("Claims", "approveClaim", "rejectClaim", 2000, "USD"))
    assert '"entity": "Claims"' in js and '"threshold": 2000' in js and '"currency": "USD"' in js
    assert "__CONTRACT__" not in js


def test_acceptance_file_is_written_by_the_pipeline(tmp_path):
    c = Contract("Invoices", "approveInvoice", "rejectInvoice", 10000)
    write_project(tmp_path / "p", GOOD, False, contract=c)
    assert "GENERATED BY THE PIPELINE" in (tmp_path / "p/test/acceptance.test.js").read_text()
