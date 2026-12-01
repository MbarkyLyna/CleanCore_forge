"""Agent tests that need no Node: mock provider, flawed-first-attempt fixtures, safe file writing."""
import pytest

from cleancore_agent.llm import MockLLM, parse_files
from cleancore_agent.pipeline import write_project
from cleancore_check.cli import DEFAULT_CONFIG
from cleancore_check.rules import load_config, run_checks

CFG = load_config(DEFAULT_CONFIG)
REQUIREMENTS = {
    "invoice-approval": "Supplier invoice approval with a senior approver above 10000",
    "purchase-request": "Approve purchase requests (requisitions) by budget owners",
    "expense-claim": "Employee expense claims need manager approval",
    "contract-release": "Release a contract only after legal review",
    "travel-request": "Approve business travel requests before booking",
}
EXPECTED_FLAW = {"expense-claim": "R5", "contract-release": "R3", "travel-request": "R6"}


def generate(tmp_path, text, attempt):
    files = MockLLM().generate(text, "t", True, attempt)
    write_project(tmp_path, files, True)
    return {v.rule for v in run_checks(tmp_path, CFG)}


def test_mock_is_deterministic():
    a = MockLLM().generate(REQUIREMENTS["invoice-approval"], "x", True)
    b = MockLLM().generate(REQUIREMENTS["invoice-approval"], "x", True)
    assert a == b


def test_mock_rejects_unknown_requirement():
    with pytest.raises(ValueError):
        MockLLM().generate("Build me a spaceship", "x", False)


def test_abap_files_only_when_requested():
    assert not any(p.startswith("abap/") for p in MockLLM().generate(REQUIREMENTS["invoice-approval"], "x", False))
    assert any(p.startswith("abap/") for p in MockLLM().generate(REQUIREMENTS["invoice-approval"], "x", True))


@pytest.mark.parametrize("fixture", sorted(REQUIREMENTS))
def test_retry_attempt_is_clean_and_first_attempt_has_expected_flaw(tmp_path, fixture):
    first = generate(tmp_path / "a", REQUIREMENTS[fixture], 0)
    assert first == ({EXPECTED_FLAW[fixture]} if fixture in EXPECTED_FLAW else set())
    assert generate(tmp_path / "b", REQUIREMENTS[fixture], 1) == set()


def test_write_project_refuses_path_escape(tmp_path):
    with pytest.raises(ValueError):
        write_project(tmp_path / "p", {"../evil.txt": "x"}, False)


def test_parse_files_accepts_fenced_json():
    assert parse_files('```json\n{"files": {"a.txt": "hi"}}\n```') == {"a.txt": "hi"}
