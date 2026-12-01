"""One interface, two providers: "mock" (offline, deterministic) and "ollama" (local LLM).

    llm.generate(requirement, name, with_abap, attempt, previous, feedback) -> {path: content}

`attempt` is 0 for the first try and 1..3 for retries; `previous` and `feedback` carry the
last files and the validation failures so a real model can repair its own output.
"""
import json
import os
import re
import urllib.request

from .templates import build_files, load_fixtures


class MockLLM:
    """Picks the fixture whose keywords best match the requirement. Ignores `feedback`."""
    name = "mock"

    def generate(self, requirement, name, with_abap, attempt=0, previous=None, feedback=None):
        fixtures = load_fixtures()
        text = requirement.lower()
        scores = {fid: sum(k in text for k in spec["keywords"]) for fid, spec in fixtures.items()}
        best = sorted(scores, key=lambda fid: (-scores[fid], fid))[0]   # most keyword hits, then name
        if scores[best] == 0:
            raise ValueError("mock provider has no fixture for this requirement; "
                             "add one in agent/fixtures/ or use --provider ollama")
        spec = fixtures[best]
        flaw = spec["flaw"] if attempt == 0 else None      # flawed first try, clean retry
        return build_files(spec, with_abap, flaw)


SYSTEM_PROMPT = """You generate a small SAP CAP (Node.js) extension and optionally an ABAP class.
Answer with ONE JSON object: {"files": {"<relative path>": "<file content>", ...}} and nothing else.
Required files: db/schema.cds (namespace cleancore.gen), srv/service.cds (@path '/gen', service GenService),
srv/service.js, test/service.test.js (cds.test + Jest), db/data/cleancore.gen-<Entity>.csv.
Rules: every service entity and action has @restrict or @requires; every action has a test;
no hard-coded URLs or credentials; external systems only via destination names.
Mocked test users: alice (approver), bob (no role), carol (approver + senior_approver).
If asked for ABAP, add abap/src/<name>.clas.abap, .clas.testclasses.abap and .clas.xml (abapGit layout,
plain ABAP, ABAP Unit tests, class name zcl_<name>_rules)."""


class OllamaLLM:
    """Local Ollama server. Configure with OLLAMA_HOST (default http://localhost:11434) and OLLAMA_MODEL."""
    name = "ollama"

    def __init__(self):
        self.host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        self.model = os.environ.get("OLLAMA_MODEL")
        if not self.model:
            raise ValueError("set OLLAMA_MODEL, e.g. OLLAMA_MODEL=qwen2.5-coder:7b")

    def generate(self, requirement, name, with_abap, attempt=0, previous=None, feedback=None):
        prompt = f"Project name: {name}\nWith ABAP: {with_abap}\nRequirement: {requirement}\n"
        if previous and feedback:
            prompt += f"\nYour previous files:\n{json.dumps(previous)}\n\nValidation failures to fix:\n{feedback}\n"
        body = json.dumps({"model": self.model, "stream": False, "format": "json", "messages": [
            {"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(f"{self.host}/api/chat", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            content = json.loads(resp.read())["message"]["content"]
        return parse_files(content)


def parse_files(content):
    """Extract {"files": {...}} from a model answer (tolerates ```json fences)."""
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.M).strip()
    files = json.loads(content)["files"]
    if not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()):
        raise ValueError("model answer must be {'files': {path: text}}")
    return files


def get_provider(name=None):
    name = name or os.environ.get("CLEANCORE_PROVIDER", "mock")
    if name == "mock":
        return MockLLM()
    if name == "ollama":
        return OllamaLLM()
    raise ValueError(f"unknown provider '{name}' (use mock or ollama)")
