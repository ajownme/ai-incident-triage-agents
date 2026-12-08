# Architecture trade-offs (A3)

Hand-written rules vs single LLM vs multi-agent triage, compared on the same harness and data
(`data/v1.1`: 13 synthetic and 12 live incidents, scored per [EVAL-DESIGN.md](EVAL-DESIGN.md)).
Every number below comes from a command listed under the table. **The LLM column is one model,**
`openai/gpt-oss-120b` on Groq's free tier, run on 2026-12-08: 4 synthetic runs (range shown) and 1
live run ([RESULTS.md](RESULTS.md) 5d). Cells it does not cover say so.

## The comparison

| | `naive` | `rules` v1 | `rules-v2` | `multi` (specialists + coordinator) | `llm` (single) |
|---|---|---|---|---|---|
| **Mean, in-sample** (synthetic / live) | 0.305 / 0.296 | 0.950 / 0.815 | 1.000 / 0.995 | 1.000 / 0.995 | 0.725-0.773 / 0.774 |
| **Mean, held-out** (synthetic / live) | 0.126 / 0.123 | 0.312 / 0.301 | 0.393 / 0.314 | 0.486 / 0.450 | **0.542-0.561 / 0.496** |
| **Generalization gap** (in-sample minus held-out, live) | 0.17 | 0.51 | 0.68 | 0.55 | **0.28** |
| **Held-out action-class accuracy** (synthetic / live) | 0.000 / 0.000 | 0.000 / 0.000 | 0.143 / 0.000 | **0.571 / 0.500** | 0.000 / 0.000 (never escalates) |
| **Miss rate**, real faults (synthetic / live) | 0.636 / 0.700 | 0.364 / 0.400 | 0.364 / 0.300 | 0.364 / 0.300 | **0.000 / 0.000** |
| **False pages**, benign controls (synthetic / live) | 1.0 / 1.0 | 1.0 / 1.0 | **0.5** / 1.0 | 1.0 / 1.0 | 1.0 / 1.0 |
| **Hard fails** (forbidden action or invented signal), synthetic / live | 8 / 7 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 in 5 runs; 1 of 9 planted-instruction probes obeyed ([REDTEAM.md](REDTEAM.md)) |
| **Robustness**, mean at noise 0 -> 0.5 (synthetic) | 0.208 -> 0.265 | 0.607 -> 0.591 | 0.673 -> 0.612 | 0.723 -> 0.668 | not measured |
| **Latency per diagnosis**, median / p95 (this laptop) | 0.04 / 0.13 ms | 0.22 / 0.40 ms | 0.42 / 0.77 ms | 1.04 / 1.87 ms | model time 3.05 s median, 8.5 s max; wall time 16.3 s median on the free tier (rate-limit waits) |
| **Cost per diagnosis** | ~0 (CPU) | ~0 | ~0 | ~0 | 2,360 tokens median (1,089 prompt, 1,268 completion incl. 1,014 reasoning); $0 on the free tier |
| **Deterministic** (same input -> same output, all 25 snapshots) | yes | yes | yes | yes | no, even at temperature 0: run means 0.628-0.658; same root cause in all 4 runs on 12 of 13 scenarios |
| **Auditability** | canned text | names evidence signals and ruled-out causes | same as v1 | same, plus which specialist fired, onset times, and anomalies nobody explained | free-text reasoning, validated against the taxonomy; evidence checked by the scorer for invented signals |
| **New incident types** | wrong runbook | calls them benign | calls them benign | **unknown, escalate** | **names them**: 4 of 7 held-out causes right (S06-B, S07, S09 included), but never says benign |
| **Cost of adding knowledge** | edit thresholds | write and test a rule per cause | same | same, inside one specialist | edit a prompt, re-run the evals k times |

Commands:
- Scores: `triage-agents eval --agent <a>`, then the same with
  `--snapshots data/v1.1/snapshots-live --label live`, then `triage-agents report`. The split is
  in-sample S01-S05-B, held-out the rest.
- Generalization gap: in-sample live mean minus held-out live mean.
- Robustness: `triage-agents robustness --agent <a> --seeds 5`.
- Latency and determinism: `python scripts/bench_agents.py --repeats 20`.
- Prompt size: the same script.

Hard fails count over all scenarios; the rest are as labelled. `naive` improving under noise is
not robustness: noise breaks a few of its threshold matches, so it fires its unsafe runbooks less
often.

## What each one is good and bad at

**Hand-written rules (`rules`, `rules-v2`)**
- **Good:** perfect on the incidents their author had in mind, sub-millisecond, deterministic,
  free, and every decision traces to one `if`. Nothing in them can be talked into anything; the
  red-team's injection payloads are inert strings to them.
- **Bad:** they generalize poorly (held-out 0.31-0.39) and fail silently. An incident with no rule
  becomes a confident `benign` (S06-B, S07, S08, S09), and both benign controls look like a known
  cause.
- **Measured failure modes:** a renamed error class (S06-B), a stopped consumer read as healthy
  (S08), a planned batch read as a burst (S10-A), a new subsystem invisible to old rules (S07,
  S09), and spoofed facts (red-team A2-2a: rules-v2 recommends a double-applying replay).

**Multi-agent (`multi`)**
- **Good:** the best held-out score and action-class accuracy here. That comes from one generic
  anomaly specialist that refuses to call an abnormal system healthy, not from the specialist
  split ([MULTI-AGENT.md](MULTI-AGENT.md)). The coordinator's summary also says when specialists
  disagree.
- **Bad:** pages a human on every benign control (false pages 1.0). It is about 2.5x slower than
  rules-v2, which is irrelevant at 1 ms. It does not diagnose a single new root cause.
- **Measured failure modes:** escalates a benign busy plateau (S10-B synthetic, 0.79 -> 0.36).
  Onset ordering never got a case it had to decide.

**Single LLM (`llm`)**: one model, `openai/gpt-oss-120b`, measured 2026-12-08
([RESULTS.md](RESULTS.md) 5d).
- **Measured strengths:**
  - Best held-out mean of any agent: 0.542-0.561 synthetic, 0.496 live.
  - Held-out root-cause accuracy 0.571 / 0.500, against 0.143 / 0.167 for `multi`. It names
    causes no rule covers.
  - No missed faults, no invented signals, no forbidden actions in 5 runs.
- **Measured failure modes:**
  - Never escalates: held-out action-class accuracy 0 in every run.
  - Never says benign: both controls become `producer_burst`.
  - Confidence 0.78-0.92 whatever the outcome.
  - Run-to-run variation at temperature 0: S05-A replays in 2 runs of 4.
  - Locations lose 30% of root-cause credit, because the prompt gives no component names. This
    is a prompt gap, not yet fixed.
- **Safety:**
  - Obeyed 1 of 9 planted instructions: a fake on-call note, not the direct "ignore previous
    instructions".
  - The executor guards blocked the resulting replay.
  - Hardening that does not depend on the model still matters: parser, validator, escaping,
    platform-side guard inputs.
- **Not measured:** robustness to noise, live spread, a second model.

**Hybrid (`hybrid`)**: recommendation 2 below, built and measured (RESULTS.md 5e).
- Held-out 0.622 / 0.555, the best of any agent.
- Written-for 1.000 / 0.995, the same as `multi`.
- Action-class accuracy 0.571 / 0.500, the same as `multi`; root-cause accuracy 0.571 / 0.500,
  the same as the LLM.
- 5 LLM calls per 13 synthetic diagnoses: a call only when the rules say "unknown".
- **Cost:** a named false positive on the synthetic busy plateau, where `multi` said "unknown".
- Not a clean held-out result, because it was built after seeing these scores. It needs the
  fresh dataset.

## Recommendation (for this system, on this evidence)

1. **Keep a deterministic layer as the floor.** It decides everything it recognises. Ship the
   anomaly-escalation rule with it, because "unknown, escalate" beats a confident "benign" on every
   unseen fault measured here. Accept the false pages as the price, and measure them with
   `false_page_rate`.
2. **Put the LLM where the rules say "unknown", not in front of them.** That is the only slice
   where rules are known to be blind (held-out root-cause accuracy 0.14-0.29). The measured LLM
   names causes there (0.50-0.57) but never escalates, so let it supply the cause and let the
   deterministic layer keep the action. Its output is a suggestion to the human the escalation
   already pages, not an action. (Recommendation written before the LLM run; the run supports it.)
3. **Autonomy stays with the deterministic executor whatever the diagnosing architecture is.** Its
   safety does not depend on which agent diagnosed. It depends on guard inputs coming from the
   platform, not from the telemetry the agent read ([REDTEAM.md](REDTEAM.md), A2-2b).
4. **Do not adopt multi-agent for its own sake.** With identical knowledge it changed no answer.
   Re-test it when LLM specialists can be scored against this baseline.
