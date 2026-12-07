"""Multi-agent triage (A1). The specialists reuse rules-v2's checks, so wherever any specialist
fires the answer must be rules-v2's; the only new behaviour is the anomaly fallback."""
import pytest
from _data import DATA

from triage_agents.agents.multi import MultiAgent, departure, onset
from triage_agents.agents.rules_v2 import RulesV2Agent
from triage_agents.evals.scenarios import expand, load_spec, snapshot_name
from triage_agents.telemetry.schema import Snapshot

SPEC = expand(load_spec(DATA / "incident-scenarios.yaml"))
CASES = [(d, s) for d in ("snapshots", "snapshots-live") for s in SPEC
         if (DATA / d / snapshot_name(s)).exists()]


def _cutoffs(s):
    """Every time the runner asks the agent: each sweep step, plus the final evaluation time."""
    sw = s.get("sweep")
    if not sw:
        return [s["evaluate_at_t_s"]]
    steps = list(range(sw["start_t_s"], sw["end_t_s"] + 1, sw["step_s"]))
    return steps + [s.get("evaluate_at_t_s", s["ground_truth"]["incident_onset_t_s"] + sw["step_s"])]


@pytest.mark.parametrize("d,s", CASES, ids=[f"{d[-4:]}-{s['id']}" for d, s in CASES])
def test_same_answer_as_rules_v2_whenever_a_specialist_fires(d, s):
    full = Snapshot.load(DATA / d / snapshot_name(s))
    for t in _cutoffs(s):
        snap = full.upto(t)
        v2, m = RulesV2Agent().diagnose(snap), MultiAgent().diagnose(snap)
        if v2.root_cause != "benign":
            assert (m.root_cause, m.action_class, m.action_tags, m.evidence) == \
                (v2.root_cause, v2.action_class, v2.action_tags, v2.evidence), t
        else:
            assert m.root_cause in ("benign", "unknown")
            assert m.action_tags == [] and m.action_class in ("no_action", "escalate_human")


def _series(values, facts=None):
    return Snapshot("x", [{"t_s": 10 * i, "sig": v} for i, v in enumerate(values)], facts or {})


def test_departure_up_down_and_flat_zero():
    assert departure(_series([10, 11, 9, 10, 10, 10, 10, 10, 10, 10, 10, 40]), "sig") == 4.0
    assert departure(_series([10] * 11 + [25]), "sig") == 0.0            # < 3x
    assert departure(_series([10] * 11 + [2]), "sig") == 5.0              # drop counts too
    assert departure(_series([0] * 11 + [1]), "sig") == float("inf")      # from flat zero
    assert departure(_series([10, 10, 50]), "sig") == 0.0                 # baseline too short


def test_onset_is_first_sample_outside_baseline_range():
    assert onset(_series([10] * 10 + [10, 12, 40]), ["sig"]) == 110
    assert onset(_series([10] * 13), ["sig"]) is None


def test_unexplained_anomaly_escalates_instead_of_benign():
    d = MultiAgent().diagnose(_series([0] * 11 + [5]))
    assert (d.root_cause, d.action_class, d.evidence) == ("unknown", "escalate_human", ["sig"])
    assert MultiAgent().diagnose(_series([1] * 12)).root_cause == "benign"
