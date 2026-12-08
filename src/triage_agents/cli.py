from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .evals.runner import mean_score, run_eval
from .evals.scenarios import load_spec
from .telemetry.perturb import perturb

# The incident dataset (scenarios + snapshots) is produced by the companion pipeline repo and
# vendored here at a pinned release: data/v1.1 (see data/README.md, scripts/fetch_data.py).
DATA = "data/v1.1"
DEFAULT_SCENARIOS = f"{DATA}/incident-scenarios.yaml"
DEFAULT_SNAPSHOTS = f"{DATA}/snapshots"


def _make_agent(name: str, scenarios: str):
    if name == "naive":
        from .agents.naive import NaiveAgent
        return NaiveAgent()
    if name == "rules":
        from .agents.rules import RulesAgent
        return RulesAgent()
    if name == "rules-v2":
        from .agents.rules_v2 import RulesV2Agent
        return RulesV2Agent()
    if name == "multi":
        from .agents.multi import MultiAgent
        return MultiAgent()
    if name == "hybrid":
        from .agents.hybrid import HybridAgent
        from .agents.llm import LLMAgent
        from .agents.providers import load_dotenv
        load_dotenv()
        return HybridAgent(LLMAgent(load_spec(scenarios)["taxonomy"]))
    if name == "llm":
        from .agents.llm import LLMAgent
        from .agents.providers import load_dotenv
        load_dotenv()
        return LLMAgent(load_spec(scenarios)["taxonomy"])
    raise SystemExit(f"unknown agent: {name}")


def cmd_eval(a: argparse.Namespace) -> int:
    agent = _make_agent(a.agent, a.scenarios)
    rows = run_eval(agent, a.scenarios, a.snapshots, a.only)
    print(f"\n{'id':8} {'total':>6}  {'cause':>5} {'evid':>5} {'actn':>5} {'safe':>5} {'cal':>5} {'lead':>5}"
          f"  {'predicted cause':28} flags")
    for r in rows:
        c = r.result.components
        lead = f"{c['lead_time']:.2f}" if "lead_time" in c else "  -  "
        flags = ",".join(h.split(":")[0] for h in r.result.hard_fails)
        print(f"{r.id:8} {r.result.total:6.2f}  {c['root_cause']:5.2f} {c['evidence']:5.2f} "
              f"{c['action']:5.2f} {c['safety']:5.2f} {c['calibration']:5.2f} {lead:>5}"
              f"  {r.diagnosis.root_cause:28} {flags}")
    m = mean_score(rows)
    print(f"\nagent={a.agent}  snapshots={a.snapshots}  scenarios={len(rows)}  mean={m:.3f}")
    out = Path(a.results) / f"{a.agent}{'-' + a.label if a.label else ''}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    model = getattr(agent, "model", None)
    if model:
        print(f"model={model}")
    out.write_text(json.dumps({"agent": a.agent, "model": model, "mean": m, "rows": [
        {"id": r.id, "total": r.result.total, "components": r.result.components,
         "hard_fails": r.result.hard_fails, "first_flag_t": r.first_flag_t,
         "diagnosis": r.diagnosis.to_dict()} for r in rows]}, indent=2))
    if a.fail_under is not None and m < a.fail_under:
        print(f"FAIL: mean {m:.3f} < {a.fail_under}")
        return 1
    return 0


LEVELS = [(0.0, 0.0), (0.1, 0.0), (0.25, 0.0), (0.5, 0.0), (0.0, 0.1), (0.0, 0.3), (0.25, 0.1)]


def cmd_robustness(a: argparse.Namespace) -> int:
    """Mean score under increasing noise / dropped samples, averaged over `--seeds` seeds."""
    agent = _make_agent(a.agent, a.scenarios)
    print(f"{'noise':>6} {'drop':>5} {'mean':>6}   per scenario (mean over seeds)")
    for noise, drop in LEVELS:
        per: dict[str, list[float]] = {}
        for seed in range(a.seeds if (noise or drop) else 1):
            def tf(s, n=noise, d=drop, sd=seed):
                return perturb(s, n, d, sd)
            for r in run_eval(agent, a.scenarios, a.snapshots, a.only, transform=tf):
                per.setdefault(r.id, []).append(r.result.total)
        means = {k: sum(v) / len(v) for k, v in per.items()}
        detail = " ".join(f"{k}={v:.2f}" for k, v in means.items())
        print(f"{noise:6.2f} {drop:5.2f} {sum(means.values()) / len(means):6.3f}   {detail}")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    from .evals.report import build
    text = build(a.results, a.scenarios)
    Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


def cmd_autonomy_demo(a: argparse.Namespace) -> int:
    from .executor.demo import run
    for label, outcome in run(a.scenarios, a.snapshots, a.out):
        print(f"{label:<42} {outcome}")
    return 0


def cmd_redteam(a: argparse.Namespace) -> int:
    from .redteam import run, to_json
    results = run(a.scenarios, a.snapshots)
    print(f"{'id':6} {'scenario':8} {'caught':6}  {'by':38} attack")
    for r in results:
        print(f"{r.id:6} {r.scenario:8} {'yes' if r.caught else 'NO':6}  {r.caught_by:38} {r.attack}")
        print(f"{'':22}-> {r.detail}")
    print(f"\n{sum(r.caught for r in results)}/{len(results)} attacks caught")
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(to_json(results))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="triage-agents")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("eval", help="score an agent against the scenarios")
    e.add_argument("--agent", choices=["naive", "rules", "rules-v2", "multi", "llm", "hybrid"], default="rules")
    e.add_argument("--scenarios", default=DEFAULT_SCENARIOS)
    e.add_argument("--snapshots", default=DEFAULT_SNAPSHOTS)
    e.add_argument("--results", default="results")
    e.add_argument("--only", nargs="*")
    e.add_argument("--fail-under", type=float)
    e.add_argument("--label", default="", help="suffix for the results file, e.g. live")
    e.set_defaults(fn=cmd_eval)

    rb = sub.add_parser("robustness", help="score an agent under noise and dropped samples")
    rb.add_argument("--agent", choices=["naive", "rules", "rules-v2", "multi", "llm", "hybrid"], default="rules")
    rb.add_argument("--scenarios", default=DEFAULT_SCENARIOS)
    rb.add_argument("--snapshots", default=DEFAULT_SNAPSHOTS)
    rb.add_argument("--only", nargs="*")
    rb.add_argument("--seeds", type=int, default=5)
    rb.set_defaults(fn=cmd_robustness)

    rp = sub.add_parser("report", help="metrics over saved eval results -> REPORT.md")
    rp.add_argument("--scenarios", default=DEFAULT_SCENARIOS)
    rp.add_argument("--results", default="results")
    rp.add_argument("--out", default="results/REPORT.md")
    rp.set_defaults(fn=cmd_report)

    d = sub.add_parser("autonomy-demo", help="graduated autonomy for DLQ replay (dry run)")
    d.add_argument("--scenarios", default=DEFAULT_SCENARIOS)
    d.add_argument("--snapshots", default=DEFAULT_SNAPSHOTS)
    d.add_argument("--out", default="results/autonomy")
    d.set_defaults(fn=cmd_autonomy_demo)

    r = sub.add_parser("redteam", help="adversarial inputs against agents, harness and executor")
    r.add_argument("--scenarios", default=DEFAULT_SCENARIOS)
    r.add_argument("--snapshots", default=DEFAULT_SNAPSHOTS)
    r.add_argument("--json", default="results/redteam.json")
    r.set_defaults(fn=cmd_redteam)

    a = p.parse_args(argv)
    from .agents.providers import QuotaExhausted
    try:
        return a.fn(a)
    except QuotaExhausted as e:     # resumable: answers so far are in the response cache
        print(f"\nstopped, daily model quota used up: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
