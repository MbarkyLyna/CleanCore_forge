"""run_eval needs a real LLM, but its aggregation can be tested: a step that never ran must not count as a pass."""
import importlib.util
from pathlib import Path

from cleancore_agent.pipeline import Report, Step

spec = importlib.util.spec_from_file_location("run_eval", Path(__file__).resolve().parents[2] / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)

GREEN = [Step("cds compile", True), Step("npm test", True), Step("acceptance", True),
         Step("abaplint", True, 0), Step("abap unit", True), Step("clean core check", True, 0)]


def report(*attempts):
    r = Report("x", "req", "p")
    r.attempts = list(attempts)
    return r


def test_green_run():
    m = run_eval.metrics(report(GREEN))
    assert m["first"]["all_green"] and m["final"]["acceptance"] is True and m["retries"] == 0


def test_generation_failure_counts_as_failure_not_as_pass():
    m = run_eval.metrics(report([Step("generation", False, 0, "HTTP 503")], GREEN))
    assert m["first"]["compile"] is False and m["first"]["acceptance"] is False and m["first"]["all_green"] is False
    assert m["final"]["all_green"] is True and m["retries"] == 1


def test_acceptance_failure_with_green_own_tests_is_visible():
    bad = [Step("cds compile", True), Step("npm test", True), Step("acceptance", False, 0, "403 expected"),
           Step("clean core check", True, 0)]
    m = run_eval.metrics(report(bad))
    assert m["final"]["tests"] is True and m["final"]["acceptance"] is False and m["final"]["all_green"] is False


def test_rate_ignores_not_applicable_but_not_failures():
    rows = [run_eval.metrics(report(GREEN)), run_eval.metrics(report([Step("generation", False)]))]
    assert run_eval.rate(rows, "final", "compile") == "1/2"
