"""Multi-agent triage (A1): domain specialists plus a coordinator that reconciles their findings.

The experiment holds the knowledge fixed and changes only the architecture:
- The four cause specialists reuse rules-v2's checks unchanged (`rules._stale_lock`, `rules._dlq`,
  `rules._consumer_slow`, `rules_v2._producer_burst_v2`, `rules_v2._capacity_v2`). No check was
  added or retuned after seeing the held-out scenarios, so any score difference from rules-v2
  comes from coordination, not from new rules.
- One new specialist knows no causes: the anomaly specialist only reports which signals have
  left their own baseline. Its threshold was fixed before the first run and not tuned afterwards:
  a signal departs when its latest value is outside the baseline window's range (t < 100 s) and
  more than 3x away from the baseline median, up or down (3x is the factor the rules already use).
- The coordinator:
  1. If several cause specialists fire, picks the one whose evidence departed first (a cause comes
     before its effects) and names the others as probable downstream symptoms.
  2. If none fires but signals have departed, says "unknown" and escalates to a human, citing the
     three largest departures, instead of calling the incident benign.
  3. If one fires and departed signals remain that its evidence does not cover, says so in the
     summary (a disagreement between specialists is reported, not hidden).

Read-only like every agent: it gets a Snapshot and returns a Diagnosis.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar

from ..telemetry.schema import Snapshot
from .base import Diagnosis
from .rules import Match, _consumer_slow, _dlq, _stale_lock
from .rules_v2 import _capacity_v2, _producer_burst_v2

BASELINE_UNTIL_S = 100.0
DEPART_FACTOR = 3.0
MAX_ANOMALY_EVIDENCE = 3


@dataclass
class Finding:
    specialist: str
    cause: str
    match: Match
    onset_t: float | None          # first time any of its evidence signals left its baseline


def departure(snap: Snapshot, name: str) -> float:
    """How far the latest value has left the signal's own baseline: 0 if it has not departed,
    otherwise the ratio to the baseline median (inf when the baseline was flat at zero)."""
    base = [v for t, v in snap.series(name) if t < BASELINE_UNTIL_S]
    if len(base) < 3:
        return 0.0
    med, last = snap.baseline(name, BASELINE_UNTIL_S), snap.last(name)
    if last > max(base) and (med <= 0 or last > DEPART_FACTOR * med):
        return math.inf if med <= 0 else last / med
    if med > 0 and last < min(base) and last < med / DEPART_FACTOR:
        return med / max(last, 1e-9)
    return 0.0


def onset(snap: Snapshot, signals: list[str]) -> float | None:
    """First time any of the signals went outside its baseline range (facts have no onset)."""
    first = None
    for name in signals:
        base = [v for t, v in snap.series(name) if t < BASELINE_UNTIL_S]
        if len(base) < 3:
            continue
        lo, hi = min(base), max(base)
        t = next((t for t, v in snap.series(name) if t >= BASELINE_UNTIL_S and not lo <= v <= hi), None)
        if t is not None and (first is None or t < first):
            first = t
    return first


class Specialist:
    """One domain, its own causes. `checks` maps each cause it owns to a check function."""
    name = "specialist"
    checks: ClassVar[dict] = {}

    def examine(self, snap: Snapshot) -> tuple[list[Finding], list[str]]:
        found, checked = [], []
        for cause, fn in self.checks.items():
            checked.append(cause)
            m = fn(snap)
            if m.matched:
                found.append(Finding(self.name, cause, m, onset(snap, m.evidence)))
        return found, checked


class DatabaseSpecialist(Specialist):
    name = "database"
    checks: ClassVar[dict] = {"stale_lock": _stale_lock}


class DeadLetterSpecialist(Specialist):
    name = "dead_letters"
    checks: ClassVar[dict] = {"transient_downstream_outage": lambda s: _dlq(s)[0],
              "schema_mismatch": lambda s: _dlq(s)[1]}


class CapacitySpecialist(Specialist):
    name = "capacity"
    checks: ClassVar[dict] = {"capacity_saturation": _capacity_v2}


class FlowSpecialist(Specialist):
    name = "pipeline_flow"
    checks: ClassVar[dict] = {"consumer_slow": _consumer_slow, "producer_burst": _producer_burst_v2}


class AnomalySpecialist:
    """Knows no causes: which signals have left their own baseline, largest first."""
    name = "anomaly"

    def examine(self, snap: Snapshot) -> list[tuple[str, float]]:
        d = [(n, departure(snap, n)) for n in sorted(snap.signal_names())]
        return sorted([x for x in d if x[1] > 0], key=lambda x: -x[1])


# Same order as RulesAgent.checks, so a single firing specialist gives rules-v2's answer.
SPECIALISTS = (DatabaseSpecialist(), DeadLetterSpecialist(), CapacitySpecialist(), FlowSpecialist())


class MultiAgent:
    name = "multi"

    def __init__(self, specialists=SPECIALISTS, anomaly: AnomalySpecialist | None = None):
        self.specialists, self.anomaly = specialists, anomaly or AnomalySpecialist()

    def diagnose(self, snap: Snapshot) -> Diagnosis:
        findings, checked = [], []
        for sp in self.specialists:
            f, c = sp.examine(snap)
            findings += f
            checked += c
        departed = self.anomaly.examine(snap)
        fired = {f.cause for f in findings}
        ruled_out = [c for c in checked if c not in fired]

        if not findings:
            if not departed:
                return Diagnosis("benign", "none", [], ruled_out, "no_action", [], 0.5,
                                 "No specialist found a failure and no signal left its baseline.")
            top = [n for n, _ in departed[:MAX_ANOMALY_EVIDENCE]]
            return Diagnosis("unknown", "unknown", top, ruled_out, "escalate_human", [], 0.3,
                             f"No specialist recognises this, but {len(departed)} signal(s) left their "
                             f"baseline ({', '.join(top)}). Escalating instead of calling it benign.")

        # Earliest onset first; a finding with no measurable onset goes last; ties keep specialist order.
        order = sorted(range(len(findings)), key=lambda i: (findings[i].onset_t is None,
                                                            findings[i].onset_t or 0.0, i))
        primary = findings[order[0]]
        notes = [primary.match.summary]
        others = [findings[i] for i in order[1:]]
        if others:
            notes.append("Also fired, later: " + "; ".join(
                f"{f.specialist} -> {f.cause} (onset t={f.onset_t:.0f}s)" if f.onset_t is not None
                else f"{f.specialist} -> {f.cause} (no onset)" for f in others)
                + f". Treated as downstream of {primary.cause} (onset "
                + (f"t={primary.onset_t:.0f}s)." if primary.onset_t is not None else "unknown)."))
        covered = set().union(*(f.match.evidence for f in findings))
        unexplained = [n for n, _ in departed if n not in covered]
        if unexplained:
            notes.append(f"Anomaly specialist disagrees: {', '.join(unexplained[:MAX_ANOMALY_EVIDENCE])} "
                         "also left baseline and no finding explains it.")
        conf = 0.9 if len(findings) == 1 else 0.6
        return Diagnosis(primary.cause, primary.match.location, primary.match.evidence, ruled_out,
                         primary.match.action_class, primary.match.tags, conf, " ".join(notes))
