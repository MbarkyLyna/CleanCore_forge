"""Simplified Clean Core rules R1-R7.

These are SIMPLIFIED, EDUCATIONAL checks. They are NOT official SAP checks and say
nothing about real Clean Core compliance (SAP's own tooling, e.g. ABAP Test Cockpit
with cloud-readiness checks, does that). Every rule is one small function:

    rule(root: Path, files: list[Path], cfg: dict) -> list[Violation]
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

SKIP_DIRS = {"node_modules", ".git", "gen", "output", "__pycache__", ".venv", "dist", "coverage"}
SKIP_FILES = {"package-lock.json"}
SCAN_EXT = {".js", ".mjs", ".ts", ".cds", ".json", ".yaml", ".yml", ".abap", ".xml", ".py",
            ".asddls", ".asbdef", ".asdcls", ".astabldef"}
ABAP_LIKE = {".abap", ".asddls", ".asbdef", ".asdcls"}
CODE_EXT = {".js", ".mjs", ".ts", ".cds"}


@dataclass
class Violation:
    rule: str
    file: str
    line: int
    message: str


def load_config(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def project_files(root):
    """All text files worth scanning, without dependency / build folders."""
    out = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).parts
        if not p.is_file() or any(part in SKIP_DIRS for part in rel) or p.name in SKIP_FILES:
            continue
        if p.suffix in SCAN_EXT or p.name == ".env" or p.name.startswith(".env."):
            out.append(p)
    return out


def read(path):
    return path.read_text(encoding="utf-8", errors="ignore")


def ignored(line, rule):
    """A line can opt out of a rule with a comment: cleancore-ignore: R3"""
    m = re.search(r"cleancore-ignore:\s*([\w, ]+)", line)
    return bool(m) and rule in m.group(1)


def rel(root, f):
    return str(f.relative_to(root))


# --------------------------------------------------------------------------- R1
IMPORT_RE = re.compile(r"""(?:require\(\s*|from\s+|import\s+)['"](\.{1,2}/[^'"]*)['"]""")


def r1_stay_inside_project(root, files, cfg):
    """Extension code must not reach outside its own project folder (e.g. '../../core/x')."""
    out = []
    for f in files:
        if f.suffix not in CODE_EXT:
            continue
        for n, line in enumerate(read(f).splitlines(), 1):
            for m in IMPORT_RE.finditer(line):
                target = (f.parent / m.group(1)).resolve()
                if not target.is_relative_to(root) and not ignored(line, "R1"):
                    out.append(Violation("R1", rel(root, f), n, f"import '{m.group(1)}' leaves the project folder"))
    return out


# --------------------------------------------------------------------------- R2
CONNECT_RE = re.compile(r"""connect\.to\(\s*['"]([^'"]+)['"]""")
API_RE = re.compile(r"\bAPI_[A-Z0-9_]+")
TABLE_RE = re.compile(r"\b(?:FROM|JOIN)\s+(\w+)", re.IGNORECASE)


def r2_released_apis_only(root, files, cfg):
    """Core data is consumed only through released APIs (config/released_apis.yaml)."""
    allowed = {a["name"] for a in cfg.get("released_apis", [])}
    tables = {t.upper() for t in cfg.get("core_tables", [])}
    out = []
    for f in files:
        for n, line in enumerate(read(f).splitlines(), 1):
            if ignored(line, "R2"):
                continue
            for name in CONNECT_RE.findall(line):
                if name != "db" and name not in allowed:
                    out.append(Violation("R2", rel(root, f), n, f"connect.to('{name}') is not a released API"))
            for name in API_RE.findall(line):
                if name not in allowed:
                    out.append(Violation("R2", rel(root, f), n, f"{name} is not listed in released_apis.yaml"))
            if f.suffix in ABAP_LIKE and not line.lstrip().startswith(("*", '"', "//")):
                for t in TABLE_RE.findall(line):
                    if t.upper() in tables:
                        out.append(Violation("R2", rel(root, f), n, f"direct read of core table {t.upper()}"))
    return out


# --------------------------------------------------------------------------- R3
URL_RE = re.compile(r"https?://([^/\s'\"<>:]+)")
SECRET_RE = re.compile(
    r"""(password|passwd|secret|api[_-]?key|token)\w*["']?\s*[:=]\s*["'][^"']{4,}["']""", re.IGNORECASE
)
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "www.w3.org", "www.sap.com", "json-schema.org",
                 "json.schemastore.org", "cap.cloud.sap", "docs.oasis-open.org"}


def r3_no_hardcoded_secrets(root, files, cfg):
    """No hard-coded URLs, credentials or secrets in source files."""
    out = []
    for f in files:
        for n, line in enumerate(read(f).splitlines(), 1):
            if ignored(line, "R3"):
                continue
            for host in URL_RE.findall(line):
                if host.lower() not in ALLOWED_HOSTS and "$" not in host and "{" not in host:
                    out.append(Violation("R3", rel(root, f), n, f"hard-coded URL host '{host}'"))
            if SECRET_RE.search(line):
                out.append(Violation("R3", rel(root, f), n, "possible hard-coded credential"))
    return out


# --------------------------------------------------------------------------- R4
IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def r4_destinations_only(root, files, cfg):
    """External systems are referenced by destination NAME (config/env), never by raw host."""
    out = []
    for f in files:
        text = read(f)
        if f.name in {"package.json", ".cdsrc.json"}:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            requires = (data.get("cds", {}) if f.name == "package.json" else data).get("requires", {})
            for name, conf in requires.items():
                cred = conf.get("credentials", {}) if isinstance(conf, dict) else {}
                url = cred.get("url") if isinstance(cred, dict) else None
                if url and name != "db" and ":memory:" not in url and not url.endswith(".sqlite"):
                    out.append(Violation("R4", rel(root, f), 1,
                                         f"requires.{name}.credentials.url is a raw host; use credentials.destination"))
        for n, line in enumerate(text.splitlines(), 1):
            if IP_RE.search(line) and not ignored(line, "R4"):
                out.append(Violation("R4", rel(root, f), n, "raw IP address; reference a destination name instead"))
    return out


# ------------------------------------------------------------- CDS mini-parser
def _skip_balanced(text, j):
    """text[j] is one of ( [ {. Return the index just after the matching closer."""
    depth = 0
    while j < len(text):
        ch = text[j]
        if ch in "'\"":
            j = text.find(ch, j + 1)
            if j < 0:
                return len(text)
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return j


def _skip_value(text, k):
    if k < len(text) and text[k] in "([{":
        return _skip_balanced(text, k)
    if k < len(text) and text[k] in "'\"":
        end = text.find(text[k], k + 1)
        return len(text) if end < 0 else end + 1
    m = re.compile(r"[^\s;,{}()]+").match(text, k)
    return m.end() if m else k


def cds_tokens(text):
    """Yield (kind, value, line); kind is 'ann' (a whole annotation), 'word' or 'punct'."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    word_re = re.compile(r"[A-Za-z_][\w.]*")
    i, line, n = 0, 1, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            line, i = line + 1, i + 1
        elif c.isspace():
            i += 1
        elif c == "@":
            j = i + 1
            if text[j:j + 1] == "(":
                j = _skip_balanced(text, j)
            else:
                while j < n and (text[j].isalnum() or text[j] in "_.#"):
                    j += 1
                k = j
                while k < n and text[k] in " \t":
                    k += 1
                if k < n and text[k] == ":":
                    k += 1
                    while k < n and text[k].isspace():
                        k += 1
                    j = _skip_value(text, k)
            yield "ann", text[i:j], line
            line, i = line + text[i:j].count("\n"), j
        elif c in "'\"":
            end = text.find(c, i + 1)
            i = n if end < 0 else end + 1
        else:
            m = word_re.match(text, i)
            if m:
                yield "word", m.group(), line
                i = m.end()
            else:
                yield "punct", c, line
                i += 1


def cds_declarations(text):
    """Entities and actions declared inside `service` blocks, with their annotations."""
    decls, stack = [], []          # stack frames: {"kind", "ann", "parent"}
    pending, svc_pre, last_kw, expect, last_entity = [], [], None, None, None
    for kind, val, line in cds_tokens(text):
        top = stack[-1] if stack else None
        if kind == "ann":
            pending.append(val)
        elif kind == "word":
            if expect:                                   # the name right after 'entity' / 'action'
                decls[-1]["name"], expect = val, None
            elif val == "service":
                svc_pre, pending, last_kw = pending, [], "service"
            elif val == "actions":
                last_kw = "actions"
            elif val == "entity" and top and top["kind"] == "service":
                decls.append({"kind": "entity", "name": "?", "line": line, "ann": " ".join(pending),
                              "svc_ann": top["ann"], "parent_ann": "", "parent": None})
                last_entity, pending, expect = decls[-1], [], True
            elif val in ("action", "function") and top and top["kind"] in ("service", "actions"):
                parent = top["parent"] if top["kind"] == "actions" else None
                decls.append({"kind": "action", "name": "?", "line": line, "ann": " ".join(pending),
                              "svc_ann": _service_ann(stack), "parent_ann": parent["ann"] if parent else "",
                              "parent": parent["name"] if parent else None})
                pending, expect = [], True
        elif val == "{":
            if last_kw == "service":
                stack.append({"kind": "service", "ann": " ".join(svc_pre + pending), "parent": None})
            elif last_kw == "actions":
                stack.append({"kind": "actions", "ann": "", "parent": last_entity})
            else:
                stack.append({"kind": "body", "ann": "", "parent": None})
            pending, last_kw = [], None
        elif val == "}":
            if stack:
                stack.pop()
            pending = []
        elif val == ";":
            pending, last_kw = [], None
    return decls


def _service_ann(stack):
    return next((f["ann"] for f in reversed(stack) if f["kind"] == "service"), "")


def has_auth(annotations):
    return bool(re.search(r"(?<![\w.])(restrict|requires)\b", annotations))


def cds_files(files):
    return [f for f in files if f.suffix == ".cds"]


# --------------------------------------------------------------------------- R5
def r5_authorization(root, files, cfg):
    """Every service entity and action carries @restrict/@requires (own, service-level, or entity grant)."""
    out = []
    for f in cds_files(files):
        for d in cds_declarations(read(f)):
            if has_auth(d["ann"]) or has_auth(d["svc_ann"]):
                continue
            if d["kind"] == "action" and re.search(rf"\b{re.escape(d['name'])}\b", d["parent_ann"]):
                continue                                  # entity @restrict grants this action explicitly
            out.append(Violation("R5", rel(root, f), d["line"],
                                 f"{d['kind']} '{d['name']}' has no @restrict/@requires annotation"))
    return out


# --------------------------------------------------------------------------- R6
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
LINE_COMMENT_RE = re.compile(r"(?m)(?<![:'\"`])//[^\n]*")
TEST_TITLE_RE = re.compile(r"\b(?:test|it|describe)(?:\.\w+)?\s*\(\s*(['\"`])(?:\\.|(?!\1).)*\1", re.S)


def test_code_without_noise(text):
    """Test source with comments and test/describe titles removed: what is left is code that can call an action."""
    text = BLOCK_COMMENT_RE.sub("", text)
    text = LINE_COMMENT_RE.sub("", text)
    return TEST_TITLE_RE.sub("test(", text)


def r6_action_tests(root, files, cfg):
    """Every action name is used by test code (a comment or a test title that merely mentions it does not count)."""
    tests = "\n".join(
        test_code_without_noise(read(f)) for f in files
        if f.suffix in {".js", ".mjs", ".ts"} and (
            {"test", "tests", "__tests__"} & set(f.relative_to(root).parts) or ".test." in f.name or ".spec." in f.name)
    )
    out = []
    for f in cds_files(files):
        for d in cds_declarations(read(f)):
            if d["kind"] == "action" and not re.search(rf"\b{re.escape(d['name'])}\b", tests):
                out.append(Violation("R6", rel(root, f), d["line"], f"action '{d['name']}' is not called by any test"))
    return out


# --------------------------------------------------------------------------- R7
PSEUDO_ROLES = {"authenticated-user", "any", "system-user", "internal-user", "identified-user"}
ROLE_ANN_RE = re.compile(r"(?:\bto|@requires)\s*:\s*(\[[^\]]*\]|'[^']*'|\"[^\"]*\")")


def declared_scopes(root):
    """Role names declared in xs-security.json (`$XSAPPNAME.approver` -> `approver`), or None if no such file."""
    xs = root / "xs-security.json"
    if not xs.exists():
        return None
    try:
        data = json.loads(read(xs))
    except json.JSONDecodeError:
        return set()
    return {str(s.get("name", "")).rsplit(".", 1)[-1] for s in data.get("scopes", [])}


def r7_roles_declared(root, files, cfg):
    """Roles used in @requires/@restrict must exist as scopes in xs-security.json (a typo silently locks users out)."""
    scopes = declared_scopes(root)
    if scopes is None:
        return []
    out = []
    for f in cds_files(files):
        text = BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group().count("\n"), read(f))
        text = re.sub(r"//[^\n]*", "", text)
        for n, line in enumerate(text.splitlines(), 1):
            for group in ROLE_ANN_RE.findall(line):
                for role in re.findall(r"['\"]([^'\"]+)['\"]", group) or [group.strip("'\"")]:
                    if role not in PSEUDO_ROLES and role not in scopes:
                        out.append(Violation("R7", rel(root, f), n, f"role '{role}' is not a scope in xs-security.json"))
    return out


RULES = {
    "R1": ("extension code stays inside its own project folder", r1_stay_inside_project),
    "R2": ("core data only through released APIs", r2_released_apis_only),
    "R3": ("no hard-coded URLs, credentials or secrets", r3_no_hardcoded_secrets),
    "R4": ("external systems via destination names, not raw hosts", r4_destinations_only),
    "R5": ("every entity and action has an authorization annotation", r5_authorization),
    "R6": ("every action is called by at least one test", r6_action_tests),
    "R7": ("roles used in annotations are declared in xs-security.json", r7_roles_declared),
}


def run_checks(root, cfg):
    root = Path(root).resolve()
    files = project_files(root)
    violations = []
    for _, (_, fn) in RULES.items():
        violations += fn(root, files, cfg)
    return violations
