"""Hybrid policy: rules decide; the LLM only names the cause where the rules say unknown."""
import pytest

from triage_agents.agents.base import Diagnosis
from triage_agents.agents.hybrid import HybridAgent
from triage_agents.agents.multi import MultiAgent
from triage_agents.telemetry.schema import Snapshot


class FakeLLM:
    model = "fake/llm"

    def __init__(self, answer: Diagnosis):
        self.answer, self.calls = answer, 0

    def diagnose(self, snap):
        self.calls += 1
        return self.answer


NAMED = Diagnosis("write_conflict", "legacy.sync", ["version_conflict_rate_per_s"], ["benign"],
                  "recommend_fix", ["replay_dlq"], 0.86, "two writers")


def _snap(snapshots_dir, sid, t):
    return Snapshot.load(snapshots_dir / f"{sid}.json").upto(t)


def test_rules_answer_stands_without_an_llm_call(snapshots_dir):
    llm = FakeLLM(NAMED)
    snap = _snap(snapshots_dir, "S01", 360)
    assert HybridAgent(llm).diagnose(snap) == MultiAgent().diagnose(snap)
    assert llm.calls == 0


@pytest.mark.parametrize("sid,t", [("S09", 600), ("S07", 600), ("S08", 600)])
def test_unknown_gets_the_llm_cause_but_keeps_the_rules_action(snapshots_dir, sid, t):
    snap = _snap(snapshots_dir, sid, t)
    rules = MultiAgent().diagnose(snap)
    if rules.root_cause != "unknown":
        pytest.skip(f"multi names {sid} at t={t}")
    d = HybridAgent(FakeLLM(NAMED)).diagnose(snap)
    assert (d.root_cause, d.location) == ("write_conflict", "legacy.sync")
    assert (d.action_class, d.action_tags) == (rules.action_class, rules.action_tags)
    assert "replay_dlq" not in d.action_tags          # the LLM never chooses the action
    assert set(rules.evidence) <= set(d.evidence)


def test_llm_unknown_keeps_the_rules_answer(snapshots_dir):
    snap = _snap(snapshots_dir, "S09", 600)
    rules = MultiAgent().diagnose(snap)
    assert HybridAgent(FakeLLM(Diagnosis("unknown"))).diagnose(snap) == rules
