# ai-incident-triage-agents

**Can an AI agent diagnose incidents in an event pipeline, and how would you know if it can't?**

This repo is the evaluation side of a two-repo project. The companion repo
[mq-to-kafka-migration-lab](https://github.com/ajownme/mq-to-kafka-migration-lab) runs a real
legacy-MQ-to-Kafka pipeline in Docker, injects faults, and records the telemetry. This repo takes
those incidents and builds triage agents against them. It scores every diagnosis, red-teams the
scoring, and lets exactly one action run automatically, behind deterministic guards.

- **Read-only agents** (tier 2): they diagnose and recommend; they cannot act.
- **An eval harness** that scores root cause, evidence, action, safety, calibration and
  early-warning lead time. It has hard-fail caps for unsafe or fabricated answers, look-alike
  scenarios, and benign negative controls that punish crying wolf.
- **Real incidents**: 12 recorded from the live pipeline and 13 synthetic, vendored as a versioned,
  checksummed dataset ([data/](data/README.md)).
- **A guarded autonomy sandbox** (tier 3): dead-letter replay only, behind six guards, a kill
  switch, an audit log and promotion/demotion based on measured accuracy.
- **A red-team suite**: 13 attacks on the agents, the harness and the executor, such as prompt
  injection through telemetry, spoofed look-alike incidents and fabricated evidence. A scripted
  compromised model obeys every planted instruction, so it needs no API key.

Everything is synthetic: no real company code, data or architecture.

## Results at a glance

`triage-agents eval` + `triage-agents report` (all commands and per-scenario tables:
[docs/RESULTS.md](docs/RESULTS.md)):

| Agent | Written-for scenarios, synthetic / live | Held-out, synthetic / live | False alarms on benign controls (live) |
|---|---|---|---|
| `naive` (thresholds + canned runbooks) | 0.305 / 0.296 | 0.126 / 0.123 | 0 of 2, but 7 forbidden actions |
| `rules` v1 (written from synthetic data) | 0.950 / 0.815 | 0.312 / 0.301 | 2 of 2 |
| `rules-v2` (two rules rewritten from live data) | **1.000 / 0.995** | 0.393 / 0.314 | 2 of 2 |
| `multi` (rules-v2's checks as specialists + anomaly specialist + coordinator) | 1.000 / 0.995 | **0.486 / 0.450** | 2 of 2, and pages a human on both |
| `llm`: `openai/gpt-oss-120b`, one prompt (4 synthetic runs, 1 live) | 0.725-0.773 / 0.774 | 0.542-0.561 / 0.496 | 2 of 2; never escalates |
| `hybrid`: `multi` decides, the LLM names the cause only where `multi` says "unknown" | **1.000 / 0.995** | **0.622 / 0.555** | 2 of 2, and pages a human on both |

What the numbers say:
- **Rules score high on the incidents their author had in mind and poorly on the ones they
  didn't:** a renamed error class, a consumer that stopped instead of slowing down, a planned batch
  that looks like a burst.
- **Live telemetry broke assumptions the synthetic data had baked in.** A write burst backed up in
  the consumer, not in CDC. A bridge at 99% CPU throttle was still keeping up.
- **Rewriting the rules from live data fixed both and created a new false alarm.**
- **The scorer itself was gamed once:** a constant guesser scored 1.0 on early warning. The fix is
  in [LESSONS.md](docs/LESSONS.md).
- **The answer key was corrected after the live run, in the open:** the
  [change log](docs/RESULTS.md#6-answer-key-change-log) keeps the before numbers.
- **A new subsystem is invisible to rules written before it.** The pipeline's modern -> legacy
  lane (dataset `data-v1.1`) brought a rejection incident and a silent write conflict. Every agent
  calls both benign, including the conflict where every component looks healthy.
- **Multi-agent did not do what was expected.** Splitting rules-v2's checks across specialists
  with a coordinator changed no answer. The held-out gain came from one generic rule: if something
  is abnormal and no specialist can explain it, say `unknown` and escalate instead of `benign`. It
  costs an extra page on a benign control ([MULTI-AGENT.md](docs/MULTI-AGENT.md),
  [trade-offs](docs/ARCHITECTURE-TRADEOFFS.md)).
- **Red-teaming found the limit of the guards.** Before hardening, 8 of 13 attacks were caught;
  after it, 12 of 13. Spoofing one telemetry fact fooled the rules agent into recommending a replay
  that would double-apply. The guards stopped it only because their inputs come from the platform,
  not from the agent's telemetry. Fed the same tampered data, they pass it
  ([REDTEAM.md](docs/REDTEAM.md)).

## Start here

| If you want to... | Read |
|---|---|
| what was learned | [docs/LESSONS.md](docs/LESSONS.md) |
| every number and the command behind it | [docs/RESULTS.md](docs/RESULTS.md) |
| one incident end to end, from telemetry to the autonomy decision | [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) |
| how scoring works and why | [docs/EVAL-DESIGN.md](docs/EVAL-DESIGN.md) |
| how far autonomy goes, and where it stops | [docs/AUTONOMY.md](docs/AUTONOMY.md) |
| what an attacker can and cannot make it do | [docs/REDTEAM.md](docs/REDTEAM.md) |
| rules vs multi-agent vs LLM: accuracy, latency, determinism, failure modes | [docs/ARCHITECTURE-TRADEOFFS.md](docs/ARCHITECTURE-TRADEOFFS.md) |
| design decisions | [docs/DECISIONS.md](docs/DECISIONS.md) |
| what's next: LLM follow-ups (prompt v2, hybrid), watch mode, live replay | [docs/BACKLOG.md](docs/BACKLOG.md) |

## Quickstart (no Docker, no API key, ~1 minute)

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q
triage-agents eval --agent rules-v2                                    # synthetic incidents
triage-agents eval --agent rules-v2 --snapshots data/v1.1/snapshots-live # live-recorded incidents
triage-agents eval --agent naive                                       # watch the hard fails
triage-agents eval --agent multi                                       # specialists + coordinator
triage-agents report                     # accuracy, false alarms, confusions -> results/REPORT.md
triage-agents robustness --agent rules-v2
triage-agents autonomy-demo --snapshots data/v1.1/snapshots-live
triage-agents redteam                    # 13 attacks, which layer catches each
bash scripts/demo.sh                     # the whole story in ~2 minutes
```

LLM agent: put a free Groq key in `.env` as `GROQ_API_KEY` with `TRIAGE_PROVIDER=groq` (see
`.env.example`; Gemini, OpenRouter, Ollama or Anthropic also work), then
`triage-agents eval --agent llm`. Measured results for `openai/gpt-oss-120b`:
[docs/RESULTS.md](docs/RESULTS.md) 5d. To replay that run offline with no key, see
[`evidence/llm/20261208-groq/`](evidence/llm/20261208-groq/README.md).

## Layout

```
data/v1.1/                         pinned incident dataset from the pipeline repo (do not edit by hand)
src/triage_agents/agents/        naive, rules, rules_v2, multi, llm (read-only: never import executor/)
src/triage_agents/evals/         scoring, scenario loader, runner, report
src/triage_agents/executor/      tier-3 sandbox: guards, promotion, executor, demo
src/triage_agents/redteam.py     adversarial suite (A2): attacks, compromised fake model
src/triage_agents/telemetry/     snapshot reader (data-contract implementation), noise perturbation
scripts/                         dataset fetch/verify, demo, agent latency bench
docs/                            see "Start here"
```

## License

MIT, see [LICENSE](LICENSE).
