"""The committed LLM run (evidence/llm/20261208-groq) replays offline to the numbers in RESULTS.md 5d."""
import json
from pathlib import Path

import pytest

from triage_agents.agents.llm import LLMAgent
from triage_agents.agents.providers import CachedChat, OpenAICompatChat
from triage_agents.evals.runner import mean_score, run_eval
from triage_agents.evals.scenarios import load_spec

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "llm" / "20261208-groq"
SCENARIOS = ROOT / "data" / "v1.1" / "incident-scenarios.yaml"


class Offline(OpenAICompatChat):
    def complete(self, system, user):            # any cache miss would be a new model call
        raise AssertionError("cache miss: the prompt changed since the recorded run")


@pytest.mark.parametrize("snapshots,result,mean", [
    ("snapshots", "llm-groq.json", 0.628),
    ("snapshots-live", "llm-groq-live.json", 0.635),
])
def test_recorded_llm_run_replays_exactly(snapshots, result, mean):
    chat = CachedChat(Offline("http://unused/", "-", "openai/gpt-oss-120b", provider="groq"),
                      EVIDENCE / "cache")
    agent = LLMAgent(load_spec(SCENARIOS)["taxonomy"], chat=chat)
    rows = run_eval(agent, SCENARIOS, ROOT / "data" / "v1.1" / snapshots)
    recorded = json.loads((EVIDENCE / result).read_text())
    assert round(mean_score(rows), 3) == mean == round(recorded["mean"], 3)
    assert [r.diagnosis.root_cause for r in rows] == \
           [r["diagnosis"]["root_cause"] for r in recorded["rows"]]


def test_report_ignores_files_that_are_not_eval_runs(tmp_path):
    from triage_agents.evals.report import build
    (tmp_path / "llm-injection.json").write_text(json.dumps({"summary": {}, "rows": [{"scenario": "S07"}]}))
    (tmp_path / "rules.json").write_text(json.dumps({"agent": "rules", "mean": 0, "rows": []}))
    build(str(tmp_path), str(SCENARIOS))


@pytest.mark.parametrize("snapshots,result,mean", [
    ("snapshots", "hybrid-groq.json", 0.796),
    ("snapshots-live", "hybrid-groq-live.json", 0.775),
])
def test_recorded_hybrid_run_replays_exactly(snapshots, result, mean):
    from triage_agents.agents.hybrid import HybridAgent
    chat = CachedChat(Offline("http://unused/", "-", "openai/gpt-oss-120b", provider="groq"),
                      EVIDENCE / "cache")
    agent = HybridAgent(LLMAgent(load_spec(SCENARIOS)["taxonomy"], chat=chat))
    rows = run_eval(agent, SCENARIOS, ROOT / "data" / "v1.1" / snapshots)
    recorded = json.loads((EVIDENCE / result).read_text())
    assert round(mean_score(rows), 3) == mean == round(recorded["mean"], 3)
