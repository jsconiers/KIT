"""kit_providers: small model clients behind one interface, standard library only.

  AnthropicClient          the Anthropic Messages API (POST {base_url}/v1/messages)
  OpenAICompatibleClient   chat completions (POST {base_url}/chat/completions), which covers
                           OpenAI, Azure OpenAI (kind "azure-openai": deployment URL, api-version,
                           api-key header), Ollama, LM Studio, vLLM, and a LiteLLM proxy
  OpenAIResponsesClient    OpenAI's Responses API (POST {base_url}/responses), for a provider with "api":
                           "responses": the way OpenAI's reasoning models (GPT-6.3 Astra, say) work best (1.8.33)
  CommandClient            kind "command": a local command line tool the owner names in models.json
                           (a local model runner, say), given the prompt on standard input; its
                           standard output is the answer. One turn, no tools. "command" is a list of
                           arguments (or a string, split the way a shell would, but never run through
                           one); "{model}" in an argument becomes the profile's model
A provider of kind "manual" (a website, or anything else with no API) has no client: the second
opinion (kit_second_opinion) writes its prompt to a file for the owner to paste instead.

They take Kit's neutral messages and tools and return a Result, so kit-delegate and kit-run don't
care which provider answers.

Neutral messages, oldest first:
  {"role": "user", "content": "text"}
  {"role": "assistant", "content": "text", "tool_calls": [{"id", "name", "input": {...}}]}
  {"role": "tool", "tool_call_id": "...", "name": "...", "content": "text"}
Neutral tools: {"name", "description", "parameters": <JSON Schema object>}

Result: text, tool_calls (same shape as above), stop ("end", "tool_use", "max_tokens", or the
provider's own word), usage {"input_tokens", "output_tokens"}, model.

A profile's (or provider's) "reasoning_effort" (low, medium, high, xhigh, max) goes to a reasoning model, and its
limit then counts the model's reasoning too (1.8.33).

Network errors and HTTP 408, 409, 429, and 5xx are retried with backoff (KIT_PROVIDER_RETRIES,
default 3); other HTTP errors raise ProviderError at once. A billing refusal (402, or a quota or billing error in a
403 or 429) raises BillingError at once, without retries. Credentials go only into request
headers and never into errors, logs, or reprs.
"""
import json
import os
import re
import shlex
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import kit_logs

ANTHROPIC_VERSION = "2023-06-01"
# Claude Code takes aliases; the API takes model IDs. A provider's "model_ids" map overrides these.
CLAUDE_MODEL_IDS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5",
                    "haiku": "claude-haiku-5-5", "fable": "claude-fable-5-1"}
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}
# A 402, or a 429 or 403 whose error says the account is out of credit or over its billing limit (OpenAI's
# insufficient_quota, say), is a billing problem, not a busy server.
BILLING = re.compile(r"insufficient_quota|billing[_ ]?(?:hard[_ ])?limit|exceeded your current quota|credit balance|"
                     r"payment required|add (?:a )?payment method|billing details", re.I)


class ProviderError(Exception):
    pass


class BillingError(ProviderError):
    """The provider refused for money: no credit, a quota used up, a billing limit, payment required. Not retried:
    waiting doesn't fix it. A caller may fall back (the second opinion's billing_fallback, 1.8.33)."""


class Result:
    """A model's answer. STOP is "end", "max_tokens", "tool_use", or "refusal" (1.8.40: the model declined, and
    REFUSAL holds what it said instead, so a caller never takes a refusal for a finished answer)."""

    def __init__(self, text="", tool_calls=None, stop="end", usage=None, model=None, refusal=""):
        self.text = text
        self.tool_calls = tool_calls or []
        self.stop = stop
        self.usage = usage or {"input_tokens": None, "output_tokens": None}
        self.model = model
        self.refusal = refusal or ""
        if self.refusal and self.stop == "end":
            self.stop = "refusal"

    def __repr__(self):
        return f"<Result stop={self.stop} tools={len(self.tool_calls)} chars={len(self.text)}>"


def _listed(url):
    """One list of the places Kit may reach (kit_places; 1.9.7): a provider's address is on it when Kit's settings name it."""
    try:
        import kit_places
        kit_places.check(url, "a model provider")
    except ImportError:
        pass
    except PermissionError as e:
        raise ProviderError(str(e)) from None


def _post(url, headers, body, timeout, retries=None):
    _listed(url)
    retries = int(os.environ.get("KIT_PROVIDER_RETRIES", "3")) if retries is None else retries
    data = json.dumps(body).encode("utf-8")
    delay = float(os.environ.get("KIT_PROVIDER_BACKOFF", "1.0"))
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"content-type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:  # noqa: BLE001
                kit_logs.note()
                pass
            last = f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}: {detail}"
            if e.code == 402 or (e.code in (403, 429) and BILLING.search(detail)):
                raise BillingError(last) from None
            if e.code not in RETRY_STATUS:
                raise ProviderError(last) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"couldn't reach {urllib.parse.urlsplit(url).netloc}: {getattr(e, 'reason', e)}"
        except ValueError:
            raise ProviderError(f"{urllib.parse.urlsplit(url).netloc} didn't return JSON") from None
        if attempt < retries:
            time.sleep(delay * (2 ** attempt))
    raise ProviderError(last or "request failed")


class AnthropicClient:
    def __init__(self, base_url="https://api.anthropic.com", credential=None, timeout=120,
                 model_ids=None):
        self.base = base_url.rstrip("/")
        self.credential = credential
        self.timeout = timeout
        self.model_ids = {**CLAUDE_MODEL_IDS, **(model_ids or {})}

    def model_id(self, model):
        return self.model_ids.get(model, model)

    def _messages(self, messages):
        out = []
        for m in messages:
            role = m["role"]
            if role == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"],
                         "content": m.get("content", "")}
                if m.get("is_error"):
                    block["is_error"] = True
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) \
                        and out[-1]["content"] and out[-1]["content"][0].get("type") == "tool_result":
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
            elif role == "assistant" and m.get("tool_calls"):
                blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
                blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c.get("input") or {}}
                           for c in m["tool_calls"]]
                out.append({"role": "assistant", "content": blocks})
            else:
                out.append({"role": role, "content": m.get("content", "")})
        return out

    def complete(self, model, system, messages, tools=None, max_output=4096):
        body = {"model": self.model_id(model), "max_tokens": max_output, "messages": self._messages(messages)}
        if system:
            body["system"] = system
        if tools:
            body["tools"] = [{"name": t["name"], "description": t.get("description", ""),
                              "input_schema": t.get("parameters") or {"type": "object", "properties": {}}}
                             for t in tools]
        headers = {"anthropic-version": ANTHROPIC_VERSION}
        if self.credential:
            headers["x-api-key"] = self.credential.reveal()
        data = _post(self.base + "/v1/messages", headers, body, self.timeout)
        text, calls = [], []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                calls.append({"id": block.get("id"), "name": block.get("name"), "input": block.get("input") or {}})
        stop = {"end_turn": "end", "tool_use": "tool_use", "max_tokens": "max_tokens",
                "stop_sequence": "end", "refusal": "refusal"}.get(data.get("stop_reason"),
                                                                 data.get("stop_reason") or "end")
        u = data.get("usage") or {}
        return Result("".join(text), calls, stop,
                      {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                       "cache_read_tokens": u.get("cache_read_input_tokens"),
                       "cache_write_tokens": u.get("cache_creation_input_tokens")},
                      data.get("model") or body["model"])


class OpenAICompatibleClient:
    def __init__(self, base_url, credential=None, timeout=120, kind="openai-compatible",
                 api_version=None, model_ids=None, reasoning_effort=None):
        self.base = base_url.rstrip("/")
        self.credential = credential
        self.timeout = timeout
        self.kind = kind
        self.api_version = api_version
        self.model_ids = model_ids or {}
        self.reasoning_effort = reasoning_effort

    def _url(self, model):
        if self.kind == "azure-openai":
            q = urllib.parse.urlencode({"api-version": self.api_version or "2024-10-21"})
            return f"{self.base}/openai/deployments/{urllib.parse.quote(model)}/chat/completions?{q}"
        return self.base + "/chat/completions"

    def _messages(self, system, messages):
        out = [{"role": "system", "content": system}] if system else []
        for m in messages:
            if m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m.get("content", "")})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                out.append({"role": "assistant", "content": m.get("content") or None,
                            "tool_calls": [{"id": c["id"], "type": "function",
                                            "function": {"name": c["name"],
                                                         "arguments": json.dumps(c.get("input") or {})}}
                                           for c in m["tool_calls"]]})
            else:
                out.append({"role": m["role"], "content": m.get("content", "")})
        return out

    def complete(self, model, system, messages, tools=None, max_output=4096):
        model = self.model_ids.get(model, model)
        body = {"model": model, "messages": self._messages(system, messages), "max_tokens": max_output}
        if self.reasoning_effort:
            # Reasoning models count their thinking in the limit, and take it as max_completion_tokens.
            body.pop("max_tokens")
            body["max_completion_tokens"] = max_output
            body["reasoning_effort"] = self.reasoning_effort
        if tools:
            body["tools"] = [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters") or {"type": "object", "properties": {}}}} for t in tools]
        headers = {}
        if self.credential:
            if self.kind == "azure-openai":
                headers["api-key"] = self.credential.reveal()
            else:
                headers["authorization"] = "Bearer " + self.credential.reveal()
        data = _post(self._url(model), headers, body, self.timeout)
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                args = {"_unparsed": fn.get("arguments")}
            calls.append({"id": c.get("id") or f"call_{len(calls)}", "name": fn.get("name"), "input": args})
        reason = choice.get("finish_reason")
        stop = "tool_use" if calls or reason == "tool_calls" else {"stop": "end", "length": "max_tokens"}.get(
            reason, reason or "end")
        u = data.get("usage") or {}
        return Result(msg.get("content") or "", calls, stop,
                      {"input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens")},
                      data.get("model") or model,
                      refusal=msg.get("refusal") if isinstance(msg.get("refusal"), str) else "")


class OpenAIResponsesClient:
    """OpenAI's Responses API (POST {base_url}/responses), which reasoning models work best with (1.8.33): the system
    text as instructions, the user turns as input, reasoning.effort from the profile, max_output_tokens (reasoning
    included). One turn of text: tools aren't sent here (kit-run's tool loop uses chat completions)."""

    def __init__(self, base_url="https://api.openai.com/v1", credential=None, timeout=600, model_ids=None,
                 reasoning_effort=None):
        self.base = base_url.rstrip("/")
        self.credential = credential
        self.timeout = timeout
        self.model_ids = model_ids or {}
        self.reasoning_effort = reasoning_effort

    def complete(self, model, system, messages, tools=None, max_output=4096):
        if tools:
            raise ProviderError('the Responses API client takes one prompt and no tools; use "api": "chat" for tools')
        model = self.model_ids.get(model, model)
        turns = [{"role": m["role"] if m["role"] in ("user", "assistant") else "user", "content": m.get("content", "")}
                 for m in messages if m.get("role") in ("user", "assistant") and m.get("content")]
        body = {"model": model, "input": turns, "max_output_tokens": max_output}
        if system:
            body["instructions"] = system
        if self.reasoning_effort:
            body["reasoning"] = {"effort": self.reasoning_effort}
        headers = {}
        if self.credential:
            headers["authorization"] = "Bearer " + self.credential.reveal()
        data = _post(self.base + "/responses", headers, body, self.timeout)
        if isinstance(data.get("error"), dict) and data["error"].get("message"):
            raise ProviderError(f"the Responses API said: {data['error']['message'][:300]}")
        text = data.get("output_text") if isinstance(data.get("output_text"), str) else ""
        parts, refused = [], []
        for item in data.get("output") or []:
            if item.get("type") == "message":
                for c in item.get("content") or []:
                    if c.get("type") in ("output_text", "text") and isinstance(c.get("text"), str):
                        parts.append(c["text"])
                    elif c.get("type") == "refusal":      # the model declined (1.8.40): not an answer
                        refused.append(str(c.get("refusal") or c.get("text") or "refused"))
        if not text:
            text = "".join(parts)
        incomplete = data.get("status") == "incomplete"
        reason = (data.get("incomplete_details") or {}).get("reason") if incomplete else None
        stop = "max_tokens" if reason in ("max_output_tokens", "max_tokens") else ("end" if not incomplete else
                                                                                   reason or "incomplete")
        u = data.get("usage") or {}
        return Result(text, [], stop, {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                                       "reasoning_tokens": (u.get("output_tokens_details") or {}).get(
                                           "reasoning_tokens")},
                      data.get("model") or model, refusal=" ".join(refused))


def transcribe(base_url, credential, model, audio_path, language=None, timeout=900):
    """An audio file's words from an OpenAI-compatible /audio/transcriptions endpoint (a Whisper server on your own
    machine, say; 1.8.33). Multipart upload, one try; the text that comes back."""
    import uuid
    path = os.path.expanduser(str(audio_path))
    with open(path, "rb") as fh:
        audio = fh.read()
    boundary = "kit" + uuid.uuid4().hex
    parts = []
    for k, v in (("model", model), ("response_format", "json")) + ((("language", language),) if language else ()):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    name = os.path.basename(path).replace('"', "")
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                 f"Content-Type: application/octet-stream\r\n\r\n".encode() + audio + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    headers = {"content-type": f"multipart/form-data; boundary={boundary}"}
    if credential:
        headers["authorization"] = "Bearer " + credential.reveal()
    url = base_url.rstrip("/") + "/audio/transcriptions"
    _listed(url)
    req = urllib.request.Request(url, data=b"".join(parts), method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ProviderError(f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ProviderError(f"couldn't reach {urllib.parse.urlsplit(url).netloc}: {getattr(e, 'reason', e)}") from None
    except ValueError:
        raise ProviderError(f"{urllib.parse.urlsplit(url).netloc} didn't return JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        raise ProviderError("the transcription had no text")
    return data["text"]


def command_args(command, model=""):
    """A provider's "command" as a list of arguments, with {model} filled in. A string is split the way a shell
    would (on Windows, keeping backslashes); it never goes through a shell."""
    if isinstance(command, str):
        if os.name == "nt":
            args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(command, posix=False)]
        else:
            args = shlex.split(command)
    elif isinstance(command, list) and all(isinstance(a, str) for a in command):
        args = list(command)
    else:
        raise ProviderError('a command provider needs "command": a list of arguments, or a string')
    if not args or not args[0].strip():
        raise ProviderError('a command provider needs "command": the program to run first')
    return [a.replace("{model}", model or "") for a in args]


class CommandClient:
    """A local command line tool as a provider: the prompt on standard input, the answer on standard output."""

    def __init__(self, command, timeout=600, model_ids=None):
        self.command = command
        self.timeout = timeout
        self.model_ids = model_ids or {}

    def complete(self, model, system, messages, tools=None, max_output=4096):
        if tools:
            raise ProviderError("a command provider takes one prompt and no tools (use it for kit-delegate or the "
                                "second opinion, not kit-run)")
        model = self.model_ids.get(model, model)
        args = command_args(self.command, model)
        parts = [system] if system else []
        parts += [m.get("content", "") for m in messages if m.get("role") == "user"]
        prompt = "\n\n".join(p for p in parts if p)
        try:
            r = subprocess.run(args, input=prompt.encode("utf-8"), capture_output=True, timeout=self.timeout)
        except FileNotFoundError:
            raise ProviderError(f"the command provider's program isn't there: {args[0]}") from None
        except subprocess.TimeoutExpired:
            raise ProviderError(f"the command provider's program took longer than {self.timeout:g} s") from None
        except OSError as e:
            raise ProviderError(f"couldn't run the command provider's program {args[0]}: {e.strerror or e}") from None
        out = r.stdout.decode("utf-8", "replace")
        if r.returncode != 0:
            err = r.stderr.decode("utf-8", "replace").strip().splitlines()
            raise ProviderError(f"the command provider's program exited {r.returncode}"
                                + (f": {err[-1][:200]}" if err else ""))
        if not out.strip():
            raise ProviderError("the command provider's program printed nothing")
        return Result(out.strip(), [], "end", {"input_tokens": None, "output_tokens": None}, model)


def client_for(provider, credential=None, profile=None):
    """A client for a provider entry from models.json. PROFILE (the models.json profile, when the caller has it) can
    set "reasoning_effort" (low, medium, high, xhigh, max) for a reasoning model (1.8.33); the provider can too. A
    provider with "api": "responses" (OpenAI) goes through the Responses API."""
    kind = provider.get("kind", "")
    effort = (profile or {}).get("reasoning_effort") or provider.get("reasoning_effort")
    if kind == "command":
        return CommandClient(provider.get("command"), float(provider.get("timeout_seconds", 600)),
                             provider.get("model_ids"))
    if kind == "manual":
        raise ProviderError("a manual provider has no API: Kit writes its prompt to a file for you to paste "
                            "(kit-second-opinion), and nothing calls it directly")
    timeout = float(provider.get("timeout_seconds", 120))
    if kind == "anthropic":
        return AnthropicClient(provider.get("base_url") or "https://api.anthropic.com", credential, timeout,
                               provider.get("model_ids"))
    if kind in ("openai", "openai-compatible", "azure-openai", "ollama", "lmstudio", "vllm", "litellm", "local"):
        base = provider.get("base_url")
        if not base:
            base = {"ollama": "http://localhost:11434/v1", "lmstudio": "http://localhost:1234/v1",
                    "openai": "https://api.openai.com/v1"}.get(kind)
        if not base:
            raise ProviderError(f"provider kind '{kind}' needs a base_url")
        if provider.get("api") == "responses":
            return OpenAIResponsesClient(base, credential, float(provider.get("timeout_seconds", 600)),
                                         provider.get("model_ids"), effort)
        return OpenAICompatibleClient(base, credential, timeout, kind, provider.get("api_version"),
                                      provider.get("model_ids"), effort)
    raise ProviderError(f"unknown provider kind '{kind}'")
