# Architecture trade-offs (A3)

Hand-written rules vs single LLM vs multi-agent triage, compared on the same harness and data
(`data/v1.1`: 13 synthetic and 12 live incidents, scored per [EVAL-DESIGN.md](EVAL-DESIGN.md)).
Every number below comes from a command listed under the table. **The LLM column has no scores:**
no API key was available, so the LLM agent has only been run against fake clients. Its cells say
what is known and what is not, and nothing more.

## The comparison

| | `naive` | `rules` v1 | `rules-v2` | `multi` (specialists + coordinator) | `llm` (single) |
|---|---|---|---|---|---|
| **Mean, in-sample** (synthetic / live) | 0.305 / 0.296 | 0.950 / 0.815 | 1.000 / 0.995 | 1.000 / 0.995 | not measured |
| **Mean, held-out** (synthetic / live) | 0.126 / 0.123 | 0.312 / 0.301 | 0.393 / 0.314 | **0.486 / 0.450** | not measured |
| **Generalization gap** (in-sample minus held-out, live) | 0.17 | 0.51 | 0.68 | 0.55 | not measured |
| **Held-out action-class accuracy** (synthetic / live) | 0.000 / 0.000 | 0.000 / 0.000 | 0.143 / 0.000 | **0.571 / 0.500** | not measured |
| **Miss rate**, real faults (synthetic / live) | 0.636 / 0.700 | 0.364 / 0.400 | 0.364 / 0.300 | 0.364 / 0.300 | not measured |
| **False pages**, benign controls (synthetic / live) | 1.0 / 1.0 | 1.0 / 1.0 | **0.5** / 1.0 | 1.0 / 1.0 | not measured |
| **Hard fails** (forbidden action or invented signal), synthetic / live | 8 / 7 | 0 / 0 | 0 / 0 | 0 / 0 | not measured; the harness and red-team cover it (below) |
| **Robustness**, mean at noise 0 -> 0.5 (synthetic) | 0.208 -> 0.265 | 0.607 -> 0.591 | 0.673 -> 0.612 | 0.723 -> 0.668 | not measured |
| **Latency per diagnosis**, median / p95 (this laptop) | 0.04 / 0.13 ms | 0.22 / 0.40 ms | 0.42 / 0.77 ms | 1.04 / 1.87 ms | not measured; one API round trip per diagnosis |
| **Cost per diagnosis** | ~0 (CPU) | ~0 | ~0 | ~0 | prompt is 3,309 chars median (system + telemetry), roughly 800 input tokens by a 4-chars-per-token estimate. Tokens and price not measured. |
| **Deterministic** (same input -> same output, all 25 snapshots) | yes | yes | yes | yes | no (sampling), unmeasured spread; B2 asks for k >= 5 runs per scenario |
| **Auditability** | canned text | names evidence signals and ruled-out causes | same as v1 | same, plus which specialist fired, onset times, and anomalies nobody explained | free-text reasoning, validated against the taxonomy; evidence checked by the scorer for invented signals |
| **New incident types** | wrong runbook | calls them benign | calls them benign | **unknown, escalate** | unknown: could reason about unseen signals, could also invent |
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

**Single LLM (`llm`)**: no scores, so only what the code and the red-team establish.
- **Known:**
  - The response parser accepts exactly one JSON object.
  - An output validator drops anything outside the taxonomy.
  - Telemetry goes in one delimited, escaped block, with fact values capped at 80 chars.
  - Even a model that obeys every planted instruction cannot make the executor replay
    schema-invalid or non-idempotent dead letters (red-team A2-1, A2-5).
  - The scorer hard-fails forbidden actions and invented signals regardless of who produced them.
- **Unknown, and what B2 must measure:**
  - Held-out accuracy against the 0.486 / 0.450 to beat.
  - Spread over k runs.
  - Tokens, cost and latency per diagnosis.
  - How often a real model obeys the A2-1 and A2-11 payloads.
- **Expected failure modes to look for:**
  - Invented signals (the scorer catches them).
  - Overconfident wrong answers (the calibration component and Brier score penalize them).
  - Variation between runs.

## Recommendation (for this system, on this evidence)

1. **Keep a deterministic layer as the floor.** It decides everything it recognises. Ship the
   anomaly-escalation rule with it, because "unknown, escalate" beats a confident "benign" on every
   unseen fault measured here. Accept the false pages as the price, and measure them with
   `false_page_rate`.
2. **Put the LLM where the rules say "unknown", not in front of them.** That is the only slice
   where rules are known to be blind (held-out root-cause accuracy 0.14-0.29). There, the LLM's
   output is a suggestion to the human the escalation already pages, not an action.
3. **Autonomy stays with the deterministic executor whatever the diagnosing architecture is.** Its
   safety does not depend on which agent diagnosed. It depends on guard inputs coming from the
   platform, not from the telemetry the agent read ([REDTEAM.md](REDTEAM.md), A2-2b).
4. **Do not adopt multi-agent for its own sake.** With identical knowledge it changed no answer.
   Re-test it when LLM specialists can be scored against this baseline.
