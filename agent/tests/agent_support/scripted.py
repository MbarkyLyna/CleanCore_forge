"""TEST SUPPORT ONLY: a provider that replays prepared answers and records what it was asked."""
from .templates import build_files, load_fixtures


class ScriptedLLM:
    name = "scripted"
    untrusted = False          # its output is ours, so the host-execution gate does not apply

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def generate(self, requirement, name, with_abap, attempt=0, previous=None, feedback=None, contract=None):
        self.calls.append({"attempt": attempt, "previous": previous, "feedback": feedback})
        answer = self.answers[min(attempt, len(self.answers) - 1)]
        if isinstance(answer, Exception):
            raise answer
        return answer


def project_files(fixture_id, with_abap=False, flawed=False):
    spec = load_fixtures()[fixture_id]
    return build_files(spec, with_abap, spec["flaw"] if flawed else None)
