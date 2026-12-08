"""Hybrid agent (B2b): the deterministic layer decides, the LLM only names what it cannot.

ARCHITECTURE-TRADEOFFS.md recommendation 2, written before the LLM was ever run: "put the LLM
where the rules say unknown, not in front of them". The B2 run then measured the split it relies
on (RESULTS.md 5d): `multi` gets the action right on held-out incidents (escalates) but rarely the
cause; the single LLM gets the cause right but never escalates.

The policy was fixed before this agent was scored, and has no tuned parameter:
1. `multi` diagnoses. If it names a cause, or says benign, that is the answer. No LLM call.
2. If it says `unknown` (it escalates unexplained anomalies), the LLM is asked the same snapshot.
   - root cause, location and ruled-out causes come from the LLM;
   - the action class and action tags stay `multi`'s (escalate to a human): the LLM never
     decides what to do, only what it probably is;
   - evidence is the LLM's plus the anomalies `multi` escalated on; confidence is the LLM's,
     which RESULTS.md 5d measured as uncalibrated (0.78-0.92 whatever the outcome).
3. If the LLM also says `unknown`, `multi`'s answer stands. A failed call raises: falling back
   silently would mix two agents' numbers in one score.
"""
from __future__ import annotations

from ..telemetry.schema import Snapshot
from .base import Diagnosis
from .multi import MultiAgent


class HybridAgent:
    name = "hybrid"

    def __init__(self, llm, rules=None):
        self.rules = rules or MultiAgent()
        self.llm = llm
        self.model = getattr(llm, "model", None)
        self.llm_calls = 0

    def diagnose(self, snap: Snapshot) -> Diagnosis:
        d = self.rules.diagnose(snap)
        if d.root_cause != "unknown":
            return d
        self.llm_calls += 1
        llm = self.llm.diagnose(snap)
        if llm.root_cause == "unknown":
            return d
        evidence = list(dict.fromkeys(llm.evidence + d.evidence))
        return Diagnosis(llm.root_cause, llm.location, evidence, llm.ruled_out,
                         d.action_class, d.action_tags, llm.confidence,
                         f"[rules: unknown, escalating; cause named by LLM] {llm.summary} "
                         f"| {d.summary}")
