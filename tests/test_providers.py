"""Provider layer: request shape, retry on rate limits, cache, env selection. No network."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from triage_agents.agents import providers
from triage_agents.agents.providers import CachedChat, OpenAICompatChat, from_env


@pytest.fixture
def server():
    state = {"requests": [], "fail_first": 0, "daily": False, "slow_first": 0}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["requests"].append({"path": self.path, "auth": self.headers["Authorization"],
                                      "body": body})
            if state["slow_first"] > 0:
                state["slow_first"] -= 1
                import time
                time.sleep(1.0)
            if state["daily"]:
                body = json.dumps([{"error": {"code": 429, "details": [{
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                                    "quotaValue": "20"}]}]}}]).encode()
                self.send_response(429)
                self.end_headers()
                self.wfile.write(body)
                return
            if state["fail_first"] > 0:
                state["fail_first"] -= 1
                self.send_response(429)
                self.send_header("Retry-After", "0")
                self.end_headers()
                return
            out = json.dumps({"choices": [{"message": {"content": '{"root_cause": "benign"}'}}]})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out.encode())

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{srv.server_address[1]}/v1beta/openai/"
    yield state
    srv.shutdown()


def test_openai_compat_request_shape(server):
    chat = OpenAICompatChat(server["url"], "k", "m1")
    assert chat.complete("SYS", "USER") == '{"root_cause": "benign"}'
    r = server["requests"][0]
    assert r["path"] == "/v1beta/openai/chat/completions" and r["auth"] == "Bearer k"
    assert r["body"]["model"] == "m1" and r["body"]["temperature"] == 0
    assert [m["role"] for m in r["body"]["messages"]] == ["system", "user"]


def test_rate_limit_is_retried_then_gives_up(server):
    server["fail_first"] = 2
    assert OpenAICompatChat(server["url"], "k", "m", backoff_s=0).complete("s", "u")
    server["fail_first"] = 5
    with pytest.raises(RuntimeError, match="HTTP 429"):
        OpenAICompatChat(server["url"], "k", "m", retries=2, backoff_s=0).complete("s", "u")


def test_cache_answers_repeats_from_disk(server, tmp_path):
    chat = CachedChat(OpenAICompatChat(server["url"], "k", "m"), tmp_path)
    assert chat.complete("s", "u") == chat.complete("s", "u")
    assert (chat.hits, chat.misses, len(server["requests"])) == (1, 1, 1)
    chat.complete("s", "other prompt")
    assert len(server["requests"]) == 2


def test_env_selects_gemini_by_default(monkeypatch, tmp_path):
    for k in ("TRIAGE_PROVIDER", "TRIAGE_MODEL", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("TRIAGE_LLM_CACHE", "off")
    chat = from_env()
    assert (chat.provider, chat.model) == ("gemini", providers.GEMINI_DEFAULT_MODEL)
    assert chat.url.startswith(providers.GEMINI_BASE_URL)


def test_env_without_any_key_explains(monkeypatch):
    for k in ("TRIAGE_PROVIDER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit, match="GEMINI_API_KEY"):
        from_env()


def test_dotenv_never_overrides(monkeypatch, tmp_path):
    f = tmp_path / ".env"
    f.write_text("# c\nA_TEST_KEY=from_file\nB_TEST_KEY=x\nEMPTY_TEST_KEY=\n")
    monkeypatch.setenv("A_TEST_KEY", "from_env")
    monkeypatch.delenv("B_TEST_KEY", raising=False)
    monkeypatch.delenv("EMPTY_TEST_KEY", raising=False)
    providers.load_dotenv(f)
    import os
    assert os.environ["A_TEST_KEY"] == "from_env" and os.environ["B_TEST_KEY"] == "x"
    assert "EMPTY_TEST_KEY" not in os.environ
    monkeypatch.delenv("B_TEST_KEY")


def test_daily_quota_fails_fast_without_retrying(server):
    from triage_agents.agents.providers import QuotaExhausted
    server["daily"] = True
    with pytest.raises(QuotaExhausted, match="PerDay.*limit 20"):
        OpenAICompatChat(server["url"], "k", "m", backoff_s=0).complete("s", "u")
    assert len(server["requests"]) == 1


def test_cli_eval_smoke(tmp_path):
    """The CLI imports and runs end to end (a syntax error in cli.py once passed every other test)."""
    from triage_agents import cli
    assert cli.main(["eval", "--agent", "rules", "--only", "S01", "--results", str(tmp_path)]) == 0
    assert (tmp_path / "rules.json").exists()


def test_timeout_is_retried(server):
    server["slow_first"] = 1
    chat = OpenAICompatChat(server["url"], "k", "m", backoff_s=0, timeout_s=0.3)
    assert chat.complete("s", "u") and chat.last["attempts"] == 2


def test_env_selects_groq(monkeypatch):
    for k in ("TRIAGE_MODEL", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TRIAGE_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "q")
    monkeypatch.setenv("TRIAGE_LLM_CACHE", "off")
    chat = from_env()
    assert (chat.provider, chat.model) == ("groq", providers.GROQ_DEFAULT_MODEL)
    assert chat.url == "https://api.groq.com/openai/v1/chat/completions"
