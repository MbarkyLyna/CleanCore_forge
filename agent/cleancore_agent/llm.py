"""Real providers only. No default and no fake: you choose one explicitly.

    llm.generate(requirement, name, with_abap, attempt, previous, feedback, contract) -> {path: content}

  anthropic  Messages API.   ANTHROPIC_API_KEY, ANTHROPIC_MODEL (required), ANTHROPIC_BASE_URL, ANTHROPIC_MAX_TOKENS
  ollama     local server.   OLLAMA_MODEL (required), OLLAMA_HOST

Output of these providers is UNTRUSTED code: the pipeline refuses to execute it on the host unless you allow that.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from .errors import GenerationError, ProviderConfigError

SYSTEM_PROMPT = """You generate a small SAP CAP (Node.js) extension and optionally an ABAP class.
Answer with ONE JSON object: {"files": {"<relative path>": "<file content>", ...}} and nothing else.
Allowed file types: .cds .js .csv .abap .xml. Do not create package.json, dotfiles, node_modules or config files.
Required files: db/schema.cds (namespace cleancore.gen), srv/service.cds (@path '/gen', service GenService),
srv/service.js, test/service.test.js (cds.test + Jest; call actions through HTTP), db/data/cleancore.gen-<Entity>.csv.
Rules: every service entity and action has @restrict or @requires; every action is called by a test;
no hard-coded URLs or credentials; external systems only via destination names.
A status change must be one conditional UPDATE ... WHERE status = 'OPEN' and must reject with 409 if no row changed.
Mocked test users: alice (approver), bob (no role), carol (approver + senior_approver).
If asked for ABAP, add abap/src/<name>.clas.abap, .clas.testclasses.abap and .clas.xml (abapGit layout,
plain ABAP, ABAP Unit tests, class name zcl_<name>_rules).
When failures are listed, fix the root cause in the code; never weaken, delete or skip a test to make it pass."""


def build_prompt(requirement, name, with_abap, previous=None, feedback=None, contract=None):
    prompt = f"Project name: {name}\nWith ABAP: {with_abap}\nRequirement: {requirement}\n"
    if contract is not None:
        prompt += "\n" + contract.as_prompt()
    if previous and feedback:
        prompt += f"\nYour previous files:\n{json.dumps(previous)}\n\nValidation failures to fix:\n{feedback}\n"
    return prompt


def parse_files(content):
    """Extract {"files": {path: text}} from a model answer. Tolerates fences and a sentence around the JSON."""
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    candidates = [text]
    if "{" in text and "}" in text:
        candidates.append(text[text.index("{"): text.rindex("}") + 1])
    data = None
    for cand in candidates:
        try:
            data = json.loads(cand)
            break
        except json.JSONDecodeError:
            continue
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise GenerationError("model answer is not a JSON object of the form {\"files\": {path: text}}")
    files = data["files"]
    if not files or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        raise GenerationError("'files' must be a non-empty object of path -> text")
    return files


RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


def post_json(url, body, headers=None, timeout=600, attempts=4, sleep=time.sleep, opener=urllib.request.urlopen):
    """POST JSON, retry transient failures with exponential backoff, raise GenerationError otherwise.
    Never puts request headers (API keys) into an error message."""
    data = json.dumps(body).encode()
    last = "no attempt made"
    for i in range(attempts):
        req = urllib.request.Request(url, data, {"Content-Type": "application/json", **(headers or {})}, method="POST")
        try:
            with opener(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            snippet = e.read()[:300].decode("utf-8", "replace") if hasattr(e, "read") else ""
            last = f"HTTP {e.code} from {url}: {snippet}"
            if e.code not in RETRY_STATUS:
                raise GenerationError(last) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = f"cannot reach {url}: {e}"
        except json.JSONDecodeError:
            raise GenerationError(f"{url} returned a non-JSON body") from None
        if i < attempts - 1:
            sleep(2 ** i)
    raise GenerationError(f"gave up after {attempts} attempts; last error: {last}")


class AnthropicLLM:
    untrusted = True

    def __init__(self, post=post_json, environ=None):
        env = os.environ if environ is None else environ
        self.key = env.get("ANTHROPIC_API_KEY")
        self.model = env.get("ANTHROPIC_MODEL")
        if not self.key:
            raise ProviderConfigError("set ANTHROPIC_API_KEY")
        if not self.model:
            raise ProviderConfigError("set ANTHROPIC_MODEL to a model id from your Anthropic account")
        self.url = env.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        self.max_tokens = int(env.get("ANTHROPIC_MAX_TOKENS", "16000"))
        self.post = post
        self.name = f"anthropic:{self.model}"

    def generate(self, requirement, name, with_abap, attempt=0, previous=None, feedback=None, contract=None):
        body = {"model": self.model, "max_tokens": self.max_tokens, "system": SYSTEM_PROMPT,
                "messages": [{"role": "user",
                              "content": build_prompt(requirement, name, with_abap, previous, feedback, contract)}]}
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        data = self.post(self.url, body, headers)
        if data.get("stop_reason") == "max_tokens":
            raise GenerationError("model output was truncated; raise ANTHROPIC_MAX_TOKENS")
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        return parse_files(text)


class OllamaLLM:
    untrusted = True

    def __init__(self, post=post_json, environ=None):
        env = os.environ if environ is None else environ
        self.model = env.get("OLLAMA_MODEL")
        if not self.model:
            raise ProviderConfigError("set OLLAMA_MODEL to a model you have pulled")
        self.url = env.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/chat"
        self.post = post
        self.name = f"ollama:{self.model}"

    def generate(self, requirement, name, with_abap, attempt=0, previous=None, feedback=None, contract=None):
        body = {"model": self.model, "stream": False, "format": "json", "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(requirement, name, with_abap, previous, feedback, contract)}]}
        data = self.post(self.url, body)
        if data.get("done_reason") == "length":
            raise GenerationError("model output was truncated (context or num_predict too small)")
        return parse_files(data.get("message", {}).get("content", ""))


PROVIDERS = {"anthropic": AnthropicLLM, "ollama": OllamaLLM}


def get_provider(name=None, environ=None):
    env = os.environ if environ is None else environ
    name = name or env.get("CLEANCORE_PROVIDER")
    if not name:
        raise ProviderConfigError(f"choose a provider: --provider or CLEANCORE_PROVIDER ({', '.join(PROVIDERS)})")
    if name not in PROVIDERS:
        raise ProviderConfigError(f"unknown provider '{name}' (use {', '.join(PROVIDERS)})")
    return PROVIDERS[name](environ=environ)
