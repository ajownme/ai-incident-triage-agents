"""Per-diagnosis latency, determinism and (for the LLM agent) prompt size, for docs/ARCHITECTURE-TRADEOFFS.md.

    python scripts/bench_agents.py [--repeats 20]

- Latency: wall time of agent.diagnose() over every synthetic and live snapshot, at the
  scenario's evaluation time, repeated --repeats times. Median and p95 per agent. This machine only.
- Determinism: every agent is run twice on every snapshot; any difference in the diagnosis is
  reported.
- LLM prompt size: characters of system prompt + user prompt per snapshot. Tokens are NOT
  measured (no API key); chars/4 is printed as a rough estimate and labelled as one.
"""
from __future__ import annotations

import argparse
import statistics
import time
from pathlib import Path

from triage_agents.agents.llm import SYSTEM, build_prompt
from triage_agents.agents.multi import MultiAgent
from triage_agents.agents.naive import NaiveAgent
from triage_agents.agents.rules import RulesAgent
from triage_agents.agents.rules_v2 import RulesV2Agent
from triage_agents.evals.scenarios import expand, load_spec, snapshot_name
from triage_agents.telemetry.schema import Snapshot

DATA = Path(__file__).resolve().parents[1] / "data" / "v1.1"


def snapshots() -> list[Snapshot]:
    spec = expand(load_spec(DATA / "incident-scenarios.yaml"))
    out = []
    for d in ("snapshots", "snapshots-live"):
        for s in spec:
            p = DATA / d / snapshot_name(s)
            if p.exists():
                t = s.get("evaluate_at_t_s", s["ground_truth"].get("incident_onset_t_s", 0)
                          + s.get("sweep", {}).get("step_s", 0))
                out.append(Snapshot.load(p).upto(t))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=20)
    a = ap.parse_args()
    snaps = snapshots()
    taxonomy = load_spec(DATA / "incident-scenarios.yaml")["taxonomy"]
    print(f"{len(snaps)} snapshots (synthetic + live), {a.repeats} repeats\n")
    print(f"{'agent':9} {'median_ms':>9} {'p95_ms':>8}  deterministic")
    for agent in (NaiveAgent(), RulesAgent(), RulesV2Agent(), MultiAgent()):
        times = []
        for _ in range(a.repeats):
            for s in snaps:
                t0 = time.perf_counter()
                agent.diagnose(s)
                times.append((time.perf_counter() - t0) * 1000)
        same = all(agent.diagnose(s) == agent.diagnose(s) for s in snaps)
        times.sort()
        print(f"{agent.name:9} {statistics.median(times):9.3f} {times[int(0.95 * len(times))]:8.3f}  {same}")
    sizes = sorted(len(SYSTEM) + len(build_prompt(s, taxonomy)) for s in snaps)
    print(f"\nllm prompt chars: median {statistics.median(sizes):.0f}, max {sizes[-1]} "
          f"(rough token estimate at 4 chars/token: ~{statistics.median(sizes) / 4:.0f}; not measured)")


if __name__ == "__main__":
    main()
