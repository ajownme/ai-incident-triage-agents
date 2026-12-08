"""Model providers for the LLM agent: one small interface, three backends, no extra dependencies.

    TRIAGE_PROVIDER=gemini     GEMINI_API_KEY=...      (free tier; default model gemini-4-hydrogen)
                               Free tier measured Dec 2026: 20 requests/day per model, often
                               overloaded (HTTP 503). Enough for a probe, not a full eval.
    TRIAGE_PROVIDER=groq       GROQ_API_KEY=...        (default model openai/gpt-oss-120b; docs list
                               1K requests and 200K tokens/day for it)
    TRIAGE_PROVIDER=openai     TRIAGE_API_KEY=... TRIAGE_BASE_URL=... TRIAGE_MODEL=...
                               (any OpenAI-compatible chat endpoint: Groq, OpenRouter, Ollama, ...)
    TRIAGE_PROVIDER=anthropic  ANTHROPIC_API_KEY=...   (needs the optional `anthropic` package)

Without TRIAGE_PROVIDER, the first provider whose key is set wins (gemini, groq, then anthropic).
TRIAGE_MODEL overrides the default model of any provider.

Responses are cached on disk by (provider, model, system, prompt) hash, so re-running an eval
costs no quota and gives the same answers. TRIAGE_LLM_CACHE sets the directory; "off" disables it.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_DEFAULT_MODEL = "gemini-4-hydrogen"   # best model on the Gemini API free tier, Dec 2026
GROQ_BASE_URL = "https://api.groq.com/openai/v1/"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"     # Groq's flagship open-weight production model
ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-5-5"
RETRY_STATUS = {429, 500, 502, 503, 504}


class Chat(Protocol):
    provider: str
    model: str

    def complete(self, system: str, user: str) -> str: ...


class OpenAICompatChat:
    """POST {base_url}chat/completions. Free tiers rate-limit hard, so 429 and 5xx are retried
    with exponential backoff (honouring Retry-After) before giving up."""

    def __init__(self, base_url: str, api_key: str, model: str, provider: str = "openai",
                 max_tokens: int = 8192, retries: int = 6, backoff_s: float = 2.0,
                 timeout_s: float = 300.0):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key, self.model, self.provider = api_key, model, provider
        self.max_tokens, self.retries, self.backoff_s, self.timeout_s = \
            max_tokens, retries, backoff_s, timeout_s

    def complete(self, system: str, user: str) -> str:
        body = json.dumps({
            "model": self.model, "temperature": 0, "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
        }).encode()
        t0 = time.monotonic()
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(self.url, data=body, method="POST", headers={
                "Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}",
                # Groq's Cloudflare front rejects urllib's default agent (HTTP 403, code 1010)
                "User-Agent": "triage-agents/0.1"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    data = json.loads(resp.read())
                break
            except urllib.error.HTTPError as e:
                raw = e.read().decode(errors="replace")
                daily = _daily_quota(raw)
                if daily:   # retrying cannot help, and failed attempts count against the quota
                    raise QuotaExhausted(f"{self.provider}/{self.model}: {daily}") from None
                if e.code not in RETRY_STATUS or attempt == self.retries:
                    raise RuntimeError(f"{self.provider} HTTP {e.code}: {raw[:300]}") from None
                wait = (_retry_after(e.headers.get("Retry-After")) or _retry_delay(raw)
                        or self.backoff_s * 2 ** attempt)
                time.sleep(min(wait, 120.0))
            except (TimeoutError, urllib.error.URLError) as e:   # overloaded free tier: slow
                if attempt == self.retries:
                    raise RuntimeError(f"{self.provider}: {e}") from None
                time.sleep(self.backoff_s * 2 ** attempt)
        self.last = {"latency_s": round(time.monotonic() - t0, 2), "attempts": attempt + 1,
                     "usage": data.get("usage")}
        choice = (data.get("choices") or [{}])[0]
        return (choice.get("message") or {}).get("content") or ""


class AnthropicChat:
    def __init__(self, client, model: str):
        self.client, self.model, self.provider = client, model, "anthropic"

    def complete(self, system: str, user: str) -> str:
        resp = self.client.messages.create(model=self.model, max_tokens=1024, system=system,
                                           messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


class CachedChat:
    """Wraps a Chat; identical requests are answered from disk."""

    def __init__(self, inner: Chat, directory: Path):
        self.inner, self.dir = inner, directory
        self.provider, self.model = inner.provider, inner.model
        self.hits = self.misses = 0

    def complete(self, system: str, user: str) -> str:
        key = hashlib.sha256(f"{self.provider}\0{self.model}\0{system}\0{user}".encode()).hexdigest()
        path = self.dir / f"{key}.json"
        if path.exists():
            self.hits += 1
            return json.loads(path.read_text(encoding="utf-8"))["text"]
        text = self.inner.complete(system, user)
        self.misses += 1
        self.dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"provider": self.provider, "model": self.model, "text": text,
                                    **getattr(self.inner, "last", {})}), encoding="utf-8")
        return text


class QuotaExhausted(RuntimeError):
    """A per-day quota is used up. Cached answers are kept: re-run after the reset to resume."""


def _error_details(raw: str) -> list[dict]:
    try:
        body = json.loads(raw)
    except ValueError:
        return []
    body = body[0] if isinstance(body, list) and body else body
    return ((body or {}).get("error") or {}).get("details") or [] if isinstance(body, dict) else []


def _daily_quota(raw: str) -> str | None:
    """Gemini's QuotaFailure for a per-day limit, as 'quotaId (limit N)', else None."""
    for d in _error_details(raw):
        for v in d.get("violations") or []:
            qid = v.get("quotaId", "")
            if "PerDay" in qid:
                return f"{qid} (limit {v.get('quotaValue', '?')}); cached answers are kept, re-run after the reset"
    return None


def _retry_delay(raw: str) -> float | None:
    for d in _error_details(raw):
        if str(d.get("@type", "")).endswith("RetryInfo"):
            try:
                return float(str(d.get("retryDelay", "")).rstrip("s"))
            except ValueError:
                return None
    return None


def _retry_after(v: str | None) -> float | None:
    try:
        return float(v) if v else None
    except ValueError:
        return None


def from_env(model: str | None = None) -> Chat:
    env = os.environ
    provider = env.get("TRIAGE_PROVIDER") or (
        "gemini" if env.get("GEMINI_API_KEY") else "groq" if env.get("GROQ_API_KEY")
        else "anthropic" if env.get("ANTHROPIC_API_KEY") else "")
    model = model or env.get("TRIAGE_MODEL")
    if provider == "gemini":
        if not env.get("GEMINI_API_KEY"):
            raise SystemExit("GEMINI_API_KEY is not set (free key: https://aistudio.google.com/apikey)")
        chat: Chat = OpenAICompatChat(GEMINI_BASE_URL, env["GEMINI_API_KEY"],
                                      model or GEMINI_DEFAULT_MODEL, provider="gemini")
    elif provider == "groq":
        if not env.get("GROQ_API_KEY"):
            raise SystemExit("GROQ_API_KEY is not set (free key: https://console.groq.com/keys)")
        chat = OpenAICompatChat(GROQ_BASE_URL, env["GROQ_API_KEY"], model or GROQ_DEFAULT_MODEL,
                                provider="groq")
    elif provider == "openai":
        missing = [k for k in ("TRIAGE_BASE_URL", "TRIAGE_API_KEY") if not env.get(k)]
        if missing or not model:
            raise SystemExit(f"provider openai needs TRIAGE_BASE_URL, TRIAGE_API_KEY, TRIAGE_MODEL "
                             f"(missing: {missing + ([] if model else ['TRIAGE_MODEL'])})")
        chat = OpenAICompatChat(env["TRIAGE_BASE_URL"], env["TRIAGE_API_KEY"], model)
    elif provider == "anthropic":
        import anthropic  # optional dependency: pip install -e ".[agent]"
        chat = AnthropicChat(anthropic.Anthropic(), model or ANTHROPIC_DEFAULT_MODEL)
    else:
        raise SystemExit("no LLM provider configured: set GEMINI_API_KEY (free), or see "
                         "src/triage_agents/agents/providers.py")
    cache = env.get("TRIAGE_LLM_CACHE", "results/llm-cache")
    return chat if cache.lower() == "off" else CachedChat(chat, Path(cache))


def load_dotenv(path: str | Path = ".env") -> None:
    """Minimal .env reader (KEY=VALUE lines); never overrides variables already set."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                os.environ.setdefault(k.strip(), v)
