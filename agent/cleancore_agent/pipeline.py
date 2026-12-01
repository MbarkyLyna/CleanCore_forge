"""Generate -> validate -> feed failures back -> retry (max 3 retries).

Validation steps (each is a real tool run, nothing is simulated):
  1. cds compile      does the CDS model + service compile?
  2. npm test         do the Jest tests of the generated service pass?
  3. abaplint         static check of the ABAP class       (only with ABAP)
  4. abap unit        transpile to JS and run ABAP Unit     (only with ABAP)
  5. clean core check our six teaching rules
"""
import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from cleancore_check.cli import DEFAULT_CONFIG
from cleancore_check.rules import load_config, run_checks

ROOT = Path(__file__).resolve().parents[2]
CAP_APP = ROOT / "cap-app"
ABAPLINT = ROOT / "node_modules" / ".bin" / "abaplint"
ABAP_TRANSPILE = ROOT / "node_modules" / ".bin" / "abap_transpile"

PACKAGE_JSON = {
    "name": "generated-extension", "version": "0.1.0", "private": True, "license": "MIT",
    "scripts": {"test": "jest"},
    "jest": {"testEnvironment": "node"},
    "cds": {"requires": {
        "db": {"kind": "sqlite", "credentials": {"url": ":memory:"}},
        "auth": {"kind": "mocked", "users": {
            "alice": {"roles": ["approver"]},
            "bob": {"roles": []},
            "carol": {"roles": ["approver", "senior_approver"]}}}}},
}


@dataclass
class Step:
    name: str
    ok: bool
    findings: int = 0          # abaplint findings or checker violations
    output: str = ""


@dataclass
class Report:
    name: str
    requirement: str
    provider: str
    attempts: list = field(default_factory=list)    # list of list[Step]
    seconds: float = 0.0

    @property
    def retries_used(self):
        return len(self.attempts) - 1

    @property
    def ok(self):
        return all(s.ok for s in self.attempts[-1])


def sh(cmd, cwd, timeout=600):
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).strip()[-3000:]


def write_project(project, files, with_abap):
    """Write model output into the project folder. Paths may not escape it (see rule R1)."""
    project.mkdir(parents=True, exist_ok=True)
    for old in project.iterdir():              # a retry starts clean, so no stale files survive
        if old.name != "node_modules":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    for rel, content in files.items():
        target = (project / rel).resolve()
        if not target.is_relative_to(project.resolve()):
            raise ValueError(f"refusing to write outside the project: {rel}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    (project / "package.json").write_text(json.dumps(PACKAGE_JSON, indent=2), encoding="utf-8")
    link = project / "node_modules"            # reuse the CAP app's dependencies, no network needed
    if not link.exists():
        link.symlink_to(CAP_APP / "node_modules", target_is_directory=True)
    if with_abap:
        for fname in ("abaplint.json", "abap_transpile.json"):
            shutil.copy(ROOT / "abap" / fname, project / "abap" / fname)


def validate(project, with_abap, cfg):
    steps = []
    rc, out = sh(["npx", "--no-install", "cds", "compile", "srv", "--to", "json"], project)
    steps.append(Step("cds compile", rc == 0, 0, "" if rc == 0 else out))

    rc, out = sh(["npm", "test", "--silent"], project)
    steps.append(Step("npm test", rc == 0, 0, "" if rc == 0 else out))

    if with_abap:
        abap = project / "abap"
        rc, out = sh([ABAPLINT, "abaplint.json"], abap)
        found = re.search(r"(\d+) issue", out)
        steps.append(Step("abaplint", rc == 0, int(found.group(1)) if found else (0 if rc == 0 else 1),
                          "" if rc == 0 else out))

        shutil.rmtree(abap / "output", ignore_errors=True)
        rc, out = sh([ABAP_TRANSPILE, "abap_transpile.json"], abap)
        if rc == 0:
            rc, out = sh(["node", "output/index.mjs"], abap)
        steps.append(Step("abap unit", rc == 0, 0, "" if rc == 0 else out))

    violations = run_checks(project, cfg)
    text = "\n".join(f"[{v.rule}] {v.file}:{v.line} {v.message}" for v in violations)
    steps.append(Step("clean core check", not violations, len(violations), text))
    return steps


def feedback_text(steps):
    return "\n\n".join(f"## {s.name} FAILED\n{s.output}" for s in steps if not s.ok)


def run(requirement, name, llm, with_abap=False, max_retries=3, out_root=None):
    project = Path(out_root or ROOT / "generated") / name
    shutil.rmtree(project, ignore_errors=True)
    cfg = load_config(DEFAULT_CONFIG)
    report = Report(name, requirement, llm.name)
    started, files, feedback = time.time(), None, None

    for attempt in range(max_retries + 1):
        files = llm.generate(requirement, name, with_abap, attempt, files, feedback)
        write_project(project, files, with_abap)
        steps = validate(project, with_abap, cfg)
        report.attempts.append(steps)
        if all(s.ok for s in steps):
            break
        feedback = feedback_text(steps)

    report.seconds = time.time() - started
    return report
