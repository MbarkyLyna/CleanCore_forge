"""Generate -> validate -> feed failures back -> retry (max 3 retries).

Validation steps (each is a real tool run, nothing is simulated):
  0. file policy      is every file the model returned allowed to be written?
  1. cds compile      does the CDS model + service compile?
  2. npm test         do the model's own Jest tests pass?
  3. acceptance       independent Jest test rendered from the requirement's contract (if one is given)
  4. abaplint         static check of the ABAP class                    (only with ABAP)
  5. abap unit        transpile to JS and run ABAP Unit                  (only with ABAP)
  6. clean core check our rules R1-R7

SECURITY: the model's JavaScript is executed by step 2/3. Untrusted providers are therefore refused
unless the caller opts in (run the whole agent inside a container or VM, no secrets, no network).
"""
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from cleancore_check.cli import DEFAULT_CONFIG
from cleancore_check.rules import load_config, run_checks

from .contract import render_acceptance
from .errors import GenerationError, UnsafeFiles

ROOT = Path(__file__).resolve().parents[2]
CAP_APP = ROOT / "cap-app"
ABAPLINT = ROOT / "node_modules" / ".bin" / "abaplint"
ABAP_TRANSPILE = ROOT / "node_modules" / ".bin" / "abap_transpile"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
ALLOWED_EXT = {".cds", ".js", ".csv", ".abap", ".xml"}
RESERVED = {"package.json", "package-lock.json", "test/acceptance.test.js",
            "abap/abaplint.json", "abap/abap_transpile.json"}
MAX_FILES, MAX_FILE_BYTES = 60, 200_000

PACKAGE_JSON = {
    "name": "generated-extension", "version": "0.1.0", "private": True, "license": "MIT",
    "scripts": {"test": "jest --testPathIgnorePatterns=acceptance", "test:acceptance": "jest test/acceptance.test.js"},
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
        return bool(self.attempts) and bool(self.attempts[-1]) and all(s.ok for s in self.attempts[-1])


def validate_name(name):
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ValueError(f"invalid project name {name!r}: use 1-64 chars of a-z 0-9 _ - (must start with a letter or digit)")
    return name


def clean_env():
    """Environment for subprocesses that run model-written code: no API keys, no tokens, nothing inherited
    beyond what is needed to find node."""
    keep = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR", "SYSTEMROOT") if k in os.environ}
    return {**keep, "NODE_ENV": "test", "CI": "1", "NO_UPDATE_NOTIFIER": "1"}


def sh(cmd, cwd, timeout=600):
    """Run a tool. Never raises: a missing tool or a timeout is reported as a failed step with a clear message."""
    try:
        p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           env=clean_env())
    except FileNotFoundError as e:
        return 127, f"tool not found ({e.filename}); did you run `make install`?"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s: {' '.join(str(c) for c in cmd)}"
    return p.returncode, (p.stdout + p.stderr).strip()[-3000:]


def check_files(files, with_abap):
    """Return the list of policy violations for model output (empty list = allowed)."""
    if not isinstance(files, dict) or not files:
        return ["no files returned"]
    problems = []
    if len(files) > MAX_FILES:
        problems.append(f"too many files ({len(files)} > {MAX_FILES})")
    for path, content in files.items():
        parts = path.replace("\\", "/").split("/") if isinstance(path, str) else []
        if not parts or "\\" in path or path.startswith("/") or ".." in parts or "" in parts:
            problems.append(f"{path!r}: path must be relative, with no '..' and no backslashes")
        elif any(p.startswith(".") for p in parts):
            problems.append(f"{path}: dotfiles and dot-folders are not allowed")
        elif parts[0] == "node_modules" or parts[:2] == ["abap", "output"]:
            problems.append(f"{path}: reserved folder")
        elif path in RESERVED:
            problems.append(f"{path}: this file is written by the pipeline, not by the model")
        elif Path(path).suffix not in ALLOWED_EXT:
            problems.append(f"{path}: file type not allowed (allowed: {', '.join(sorted(ALLOWED_EXT))})")
        elif parts[0] == "abap" and not with_abap:
            problems.append(f"{path}: ABAP files were not requested")
        elif not isinstance(content, str) or len(content.encode("utf-8")) > MAX_FILE_BYTES:
            problems.append(f"{path}: content must be text of at most {MAX_FILE_BYTES} bytes")
    return problems


def write_project(project, files, with_abap, contract=None):
    """Write model output into the project folder after the file policy has passed."""
    problems = check_files(files, with_abap)
    if problems:
        raise UnsafeFiles("; ".join(problems))
    project.mkdir(parents=True, exist_ok=True)
    for old in project.iterdir():              # a retry starts clean, so no stale files survive
        if old.name != "node_modules":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    root = project.resolve()
    for rel, content in files.items():
        target = (project / rel).resolve()
        if not target.is_relative_to(root):                       # belt and braces after check_files
            raise UnsafeFiles(f"refusing to write outside the project: {rel}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    (project / "package.json").write_text(json.dumps(PACKAGE_JSON, indent=2), encoding="utf-8")
    if contract is not None:
        (project / "test").mkdir(exist_ok=True)
        (project / "test" / "acceptance.test.js").write_text(render_acceptance(contract), encoding="utf-8")
    link = project / "node_modules"            # reuse the CAP app's dependencies, no network needed
    deps = CAP_APP / "node_modules"
    if deps.is_dir() and not link.is_symlink() and not link.exists():
        link.symlink_to(deps, target_is_directory=True)
    # without `make install` there is nothing to link; the tool steps then fail with "did you run make install?"
    if with_abap:
        (project / "abap").mkdir(exist_ok=True)
        for fname in ("abaplint.json", "abap_transpile.json"):
            shutil.copy(ROOT / "abap" / fname, project / "abap" / fname)


def validate(project, with_abap, cfg, contract=None):
    steps = []
    rc, out = sh(["npx", "--no-install", "cds", "compile", "srv", "--to", "json"], project)
    steps.append(Step("cds compile", rc == 0, 0, "" if rc == 0 else out))

    rc, out = sh(["npm", "test", "--silent"], project)
    steps.append(Step("npm test", rc == 0, 0, "" if rc == 0 else out))

    if contract is not None:
        rc, out = sh(["npm", "run", "test:acceptance", "--silent"], project)
        steps.append(Step("acceptance", rc == 0, 0, "" if rc == 0 else out))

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


def run(requirement, name, llm, with_abap=False, max_retries=3, out_root=None, contract=None,
        allow_host_execution=False, validator=validate):
    """Generate and validate. `validator` is injectable so the loop can be tested without Node."""
    validate_name(name)
    if getattr(llm, "untrusted", True) and not allow_host_execution:
        raise PermissionError(
            f"provider '{llm.name}' returns untrusted code and this pipeline would execute it (npm test) on this machine. "
            "Run the agent inside a container/VM without secrets or network, then pass --allow-host-execution.")
    base = Path(out_root or ROOT / "generated").resolve()
    project = base / name
    if project.parent != base:
        raise ValueError("project path escapes the output folder")
    shutil.rmtree(project, ignore_errors=True)
    cfg = load_config(DEFAULT_CONFIG)
    report = Report(name, requirement, llm.name)
    started, files, feedback = time.time(), None, None

    for attempt in range(max_retries + 1):
        try:
            new_files = llm.generate(requirement, name, with_abap, attempt, files, feedback, contract)
            write_project(project, new_files, with_abap, contract)
        except GenerationError as e:
            report.attempts.append([Step("generation", False, 0, str(e))])
            feedback = f"## generation FAILED\n{e}\nAnswer again with ONE valid JSON object."
            continue
        except UnsafeFiles as e:
            report.attempts.append([Step("file policy", False, 0, str(e))])
            files = new_files if isinstance(new_files, dict) else files
            feedback = f"## file policy FAILED\n{e}"
            continue
        files = new_files
        steps = validator(project, with_abap, cfg, contract)
        report.attempts.append(steps)
        if all(s.ok for s in steps):
            break
        feedback = feedback_text(steps)

    report.seconds = time.time() - started
    return report
