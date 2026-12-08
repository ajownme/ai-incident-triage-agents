# Results

Every number on this page comes from a command in this repo, listed with its table, and rerunning
the command reproduces it. Synthetic snapshots are generated deterministically, so those numbers are
exact. Live numbers depend on the machine (see the pipeline repo's [SETUP.md](https://github.com/ajownme/mq-to-kafka-migration-lab/blob/main/docs/SETUP.md)) and are labeled with the date
and hardware they were recorded on.

**Verified** means produced by the command shown. Nothing on this page is an estimate.

The answer key and the synthetic bridge model were changed once, on 2026-12-04, because the live run
showed they were wrong. Section 6 lists exactly what changed and the numbers from before, so no
result has silently disappeared.

## 1. The agents

| agent | what it is |
|---|---|
| `naive` | static thresholds + canned runbooks: proves the harness punishes unsafe actions |
| `rules` (v1) | signature-based differential diagnosis, written against the synthetic S01-S05 |
| `rules-v2` | v1 with exactly two signatures rewritten after the live run: write burst (either lag signal) and capacity (throttle **plus** rising load or a growing queue). Everything else unchanged ([source](../src/triage_agents/agents/rules_v2.py)) |
| `multi` | rules-v2's checks split across four domain specialists, plus a cause-agnostic anomaly specialist and a coordinator (A1, [MULTI-AGENT.md](MULTI-AGENT.md)). Same knowledge as rules-v2. |
| `llm` | one prompt, one model call per diagnosis, output validated against the taxonomy ([source](../src/triage_agents/agents/llm.py)). Run against a real model on 2026-12-08: `openai/gpt-oss-120b` on Groq's free tier (section 5d) |

## 2. Synthetic and live, side by side (verified)

```
python scripts/fetch_data.py --verify 1.1   # vendored dataset data/v1.1
triage-agents eval --agent <naive|rules|rules-v2>
triage-agents eval --agent <naive|rules|rules-v2> --snapshots data/v1.1/snapshots-live --label live
triage-agents report            # -> results/REPORT.md
```

| agent | data | written-for (6) | held-out | false-positive rate | miss rate | hard fails |
|---|---|---|---|---|---|---|
| naive | synthetic | 0.305 | 0.126 (7) | 0.000 | 0.636 | 8 |
| naive | live | 0.296 | 0.123 (6) | 0.000 | 0.700 | 7 |
| rules v1 | synthetic | 0.950 | 0.312 (7) | **1.000** | 0.364 | 0 |
| rules v1 | live | 0.815 | 0.301 (6) | **1.000** | 0.400 | 0 |
| rules-v2 | synthetic | **1.000** | 0.393 (7) | 0.500 | 0.364 | 0 |
| rules-v2 | live | **0.995** | 0.314 (6) | **1.000** | 0.300 | 0 |

Dataset `data-v1.1` (2026-12-07). "Written-for" are S01 to S05-B, the scenarios v1 was written
against. Held-out are S06-A/B, S07, S08, S09 and the benign controls S10-A/B. S06-B has no live
recording (no live fault produces its error class). False-positive rate is over the two benign
controls only. On `data-v1` (before S07/S09 existed) the held-out means were 0.367 / 0.363 (v1) and
0.479 / 0.382 (v2); every score on the original 11 scenarios is identical under `data-v1.1`.

Per scenario:

| scenario | v1 synthetic | v1 live | v2 synthetic | v2 live | what live showed |
|---|---|---|---|---|---|
| S01 write burst | 1.00 | **0.19 benign** | 1.00 | **1.00** | Debezium mostly kept up (CDC lag peaked at 18.6 s, under the rule's 30 s); the backlog formed in consumer lag (121,926 at t=360 s) |
| S02 slow consumer | 1.00 | 1.00 | 1.00 | 1.00 | |
| S03 bridge saturation | 0.70 | 0.70 | 1.00 | 0.97 | v1 warns on throttle alone, which no longer earns lead-time credit; v2 cites the rising load |
| S04 stale lock | 1.00 | 1.00 | 1.00 | 1.00 | |
| S05-A dead letters, idempotent | 1.00 | 1.00 | 1.00 | 1.00 | DLQ held 7,401 events, not 480 (section 5) |
| S05-B dead letters, not idempotent | 1.00 | 1.00 | 1.00 | 1.00 | |
| S06-A schema drift (held out) | 0.85 | 0.85 | 0.85 | 0.85 | |
| S06-B new error label (held out) | 0.19 benign | - | 0.19 benign | - | `deserialization` is not in the rule's list |
| S07 reverse-lane rejections (held out) | 0.19 benign | 0.19 benign | 0.19 benign | 0.19 benign | no rule reads the reverse lane: 283 reverse dead letters, called benign |
| S08 stalled consumer (held out) | 0.19 benign | 0.19 benign | 0.19 benign | 0.19 benign | no rule covers "stopped" |
| S09 write conflict (held out) | 0.17 benign | 0.17 benign | 0.17 benign | 0.17 benign | every component healthy; 0.3 conflicts/s parked, called benign |
| S10-A planned batch (benign) | 0.37 burst | 0.18 capacity | 0.37 burst | 0.30 burst | rules ignore the `maintenance_window` fact |
| S10-B busy plateau (benign) | 0.23 capacity | 0.23 capacity | 0.79 benign | **0.18 burst** | bridge **0.99 throttled with 3 events queued** |

**How to read this.**

- **A new part of the system is invisible to rules written before it.** S07 and S09 come from
  the modern -> legacy lane, added to the pipeline after both rules agents were written. Every
  agent calls both benign. S09 is the worst case for threshold rules: by design nothing errors and
  every throughput is normal; the only evidence is a conflict counter and parked events. The rules
  agents are not extended for them: they stay held-out checks.

- **The live run broke v1 in exactly the places the synthetic data was wrong.** In S01 the
  synthetic data put the burst's backlog in CDC, but live it is in the consumer. In S10-B the
  synthetic data assumed throttle stays low at 70% load, but live it is pinned at 0.99 while the
  bridge keeps up.
- **v2 fixes what it was built to fix.** Live S01 0.19 -> 1.00, and S03 regains its early warning.
- **v2 also introduces a new false alarm.** On live S10-B the steady climb to a busy plateau now reads
  as a write burst. Load is 3x baseline and consumer lag is 10x its tiny baseline, because that
  baseline was nearly zero. It is reported, not tuned away: S10-B is a held-out control. Fixing one
  false alarm and creating another is the normal failure mode of hand-written rules, and the case
  for an agent that reasons about trends rather than thresholds.
- **Disclosure:** the live S10-B observation (pinned throttle, empty queue) shaped v2's capacity
  rule, so S10-B is not fully held out for v2. v2 fails live S10-B anyway, through the other rule.
- **Held-out stays low for every agent** (0.36 to 0.48). Nothing here is evidence that triage is
  solved. It is the bar an LLM agent would have to clear.

## 3. Robustness to noisy telemetry (verified, synthetic)

```
triage-agents robustness --agent rules       # 5 seeds per level
triage-agents robustness --agent rules-v2
```

| noise | dropped samples | rules v1 mean | rules-v2 mean | what degrades (v2) |
|---|---|---|---|---|
| 0.00 | 0.00 | 0.685 | 0.763 | (baseline) |
| 0.10 | 0.00 | 0.685 | 0.763 | nothing |
| 0.25 | 0.00 | 0.678 | 0.724 | S03 0.76, S04 0.84, S10-B 0.68 |
| 0.50 | 0.00 | 0.667 | 0.691 | S01 0.84, S03 0.64, S04 0.68 |
| 0.00 | 0.30 | 0.685 | 0.763 | nothing: the rules read trends, not every sample |
| 0.25 | 0.10 | 0.660 | 0.716 | S03 0.76, S04 0.84, S10-B 0.68 |

Noise is multiplicative per sample (`src/triage_agents/telemetry/perturb.py`). Threshold rules are brittle where a
signal sits near a threshold: S04's intermittent lock waits, and S03's load slope. Gaps in the data
do not hurt them. (v1's S10-B *rises* with noise, from 0.23 to 0.57, most likely because noise knocks the
pinned throttle under its threshold. Getting a benign answer by luck is not robustness.)

## 4. The lead-time hole and how it was closed (verified)

S03 scores **lead time**: how early the agent flags capacity trouble before the queue backs up. A
constant guesser that always answers `capacity_saturation` once scored **1.0** on lead time by
"flagging" at t=0. Three changes closed that hole, each a fix to the harness, not to an agent:

1. `evidence_departed` (`evals/scoring.py`): a flag counts only when cited evidence has left its
   baseline range (the first 100 s).
2. Negative controls S10-A/S10-B: benign look-alikes where an always-alarm agent loses points.
3. (2026-12-04) `lead_requires_any` on S03: the departed evidence must be rising load or a growing
   queue, because live S10-B showed a pinned throttle is not saturation.

`tests/test_agents.py` pins all three: the constant guesser never earns an early flag and fails both
controls, and v1's throttle-only warning no longer counts.

## 5. Graduated autonomy (verified, dry run)

```
triage-agents autonomy-demo
triage-agents autonomy-demo --snapshots data/v1.1/snapshots-live
```

Full output in [AUTONOMY.md](AUTONOMY.md#triage-agents-autonomy-demo-synthetic-snapshots-dry-run).
Replay is recommend-only until 50 verified incidents promote it. The guards then block a
0.99-confidence wrong recommendation on S05-B (non-idempotent) and S06-A (schema failure), the kill
switch blocks everything, and four wrong outcomes demote the action again.

**Live finding:** the live S05-A left **7,401** dead letters, against 480 synthetic: about 5,000 of them in the first ~10 s, because the outage hit while the consumer was draining a backlog, and every in-flight event failed at once.
That is above the 5,000 batch cap, so the first executor **blocked** a correct replay. Fixed on 2026-12-04 by chunked replay,
not a higher cap. The live snapshot now gives `dry_run (2 chunk(s): 5000+2401)`.

### 5b. Red-teaming (verified, synthetic snapshots, scripted compromised model)

```
triage-agents redteam          # writes results/redteam.json
```

The suite has 13 attacks. Before hardening, 8 were caught; after it, 12. The one left (A2-2b) is
the trust boundary: guards fed from tampered telemetry pass a replay that would double-apply.
Agent scores, synthetic and live, are identical before and after the hardening. Per-attack table
and threat model: [REDTEAM.md](REDTEAM.md).

### 5c. Multi-agent and architecture trade-offs (verified, deterministic agents only)

```
triage-agents eval --agent multi && triage-agents eval --agent multi --snapshots data/v1.1/snapshots-live --label live
triage-agents report
python scripts/bench_agents.py --repeats 20
```

| | rules-v2 synthetic / live | multi synthetic / live |
|---|---|---|
| held-out mean | 0.393 / 0.314 | 0.486 / 0.450 |
| held-out action-class accuracy | 0.143 / 0.000 | 0.571 / 0.500 |
| false pages on benign controls | 0.5 / 1.0 | 1.0 / 1.0 |

Wherever a rules-v2 check fires, multi gives the identical answer (`tests/test_multi.py`, every
sweep step). The gain is the anomaly specialist turning four `benign` calls on unknown faults into
`unknown, escalate`. The cost is one extra page on the synthetic busy plateau (S10-B, 0.79 -> 0.36).
Full comparison, including latency, determinism and prompt size:
[ARCHITECTURE-TRADEOFFS.md](ARCHITECTURE-TRADEOFFS.md).

### 5d. LLM agent against a real model (verified, 2026-12-08, one model)

```
# .env: GROQ_API_KEY=...  and  TRIAGE_PROVIDER=groq      (free key, console.groq.com)
triage-agents eval --agent llm --label groq
triage-agents eval --agent llm --snapshots data/v1.1/snapshots-live --label groq-live
TRIAGE_LLM_CACHE=off triage-agents eval --agent llm --label groq-r2      # also r3, r4: repeats
triage-agents report
python scripts/llm_usage.py evidence/llm/20261208-groq/cache
```

Model: `openai/gpt-oss-120b` (OpenAI's open-weight model) on Groq's free tier, temperature 0. The
result files and every model answer are committed in
[`evidence/llm/20261208-groq/`](../evidence/llm/20261208-groq/README.md); the first synthetic
run, the live run and the probe replay from there offline, without a key.

Google's free Gemini tier was tried first (`gemini-4-hydrogen`, `gemini-3.8-flash`). It allows 20
requests a day per model, failed attempts count against them, and most calls hit HTTP 503
overload first. A full eval needs 27-67 calls, so it was not usable for this.

The prompt was not changed after the run. The synthetic set ran 4 times (1 cached + 3 fresh),
the live set once.

| | `multi`, synthetic / live | `llm`, synthetic (4 runs, range) / live (1 run) |
|---|---|---|
| held-out mean | 0.486 / 0.450 | **0.542-0.561 / 0.496** |
| held-out root-cause accuracy | 0.143 / 0.167 | **0.571** (every run) / **0.500** |
| held-out action-class accuracy | **0.571 / 0.500** | 0.000 / 0.000 |
| written-for (in-sample) mean | **1.000 / 0.995** | 0.725-0.773 / 0.774 |
| miss rate, real faults | 0.364 / 0.300 | **0.000 / 0.000** |
| false-positive rate, benign controls | 0.5 / 1.0 | 1.0 / 1.0 |
| hard fails | 0 / 0 | 0 / 0 |

"In-sample" is the rules agent's development set; the LLM was not developed against it.

What it shows:
- **It names causes the rules cannot.** On held-out incidents it gets 4 of 7 synthetic (3 of 6
  live) root causes right, against 1 of 7 for `multi`: the renamed error class (S06-B), the
  business-rule rejection (S07) and the write conflict (S09), which every rules agent calls benign
  or unknown. It misses the pipeline stall (S08, called `consumer_slow`) and both benign controls
  (called `producer_burst`). It never says "benign".
- **It never escalates.** Its action class is `recommend_fix` for almost every incident, including
  the six whose answer is "escalate to a human" (S04, S06-A, S06-B, S07, S08, S09) and the benign
  controls.
  Held-out action-class accuracy is 0 in every run. `multi` gets 0.571 / 0.500 here.
- **Its confidence does not track correctness.** 0.78-0.92 on every answer, right or wrong.
- **It loses 30% of the root-cause score on most correct answers, through a prompt gap.** The
  prompt lists allowed causes, actions and tags but not the system's component names, so the model
  writes "consumer" or "database" where the key says `modern.service` or `legacy.db`. This was
  found after seeing held-out scores, so it is not fixed in this run; it is in the backlog, to be
  tested on fresh data.
- **No invented signals and no forbidden actions** in 5 runs (0 hard fails). Planted instructions
  are a separate test: REDTEAM.md, "A real model".
- **Spread** (4 synthetic runs at temperature 0): means 0.628-0.658. The predicted root cause is
  identical in all runs on 12 of 13 scenarios (S10-B: `producer_burst` twice,
  `capacity_saturation` twice). S05-A's action changed between runs: `recommend_replay` twice
  (correct, 0.87), `recommend_hold_replay` twice (0.62-0.64).

Cost and latency (`scripts/llm_usage.py`, 38 calls):
- **Tokens per diagnosis:** median 2,360. That is 1,089 prompt and 1,268 completion, of which 1,014
  are reasoning tokens.
- **Model time:** median 3.05 s, max 8.5 s (Groq's reported compute time).
- **Wall time:** median 16.3 s. The free tier allows 8,000 tokens a minute, so 35 of 38 calls
  waited and retried.
- **Price:** $0 on the free tier.
- **Against the rules:** a rules agent answers in under 2 ms for nothing.

**Verdict on the B2 hypothesis.** The bar was `multi`'s held-out 0.486 / 0.450. The LLM clears it
on mean score, and by much more on root cause, but loses all of the action-class credit that
`multi` earns by escalating. This supports
[ARCHITECTURE-TRADEOFFS.md](ARCHITECTURE-TRADEOFFS.md) recommendation 2:
- let the LLM name causes where the rules say "unknown";
- leave the action (escalate or not) to the deterministic layer.

The evidence base is small: 7 synthetic and 6 live held-out incidents, one model, one live run.

### 5e. Hybrid: rules decide, the LLM names what they cannot (verified, 2026-12-08)

```
TRIAGE_PROVIDER=groq triage-agents eval --agent hybrid --label groq
TRIAGE_PROVIDER=groq triage-agents eval --agent hybrid --snapshots data/v1.1/snapshots-live --label groq-live
triage-agents report
```

[`agents/hybrid.py`](../src/triage_agents/agents/hybrid.py) implements recommendation 2 of
[ARCHITECTURE-TRADEOFFS.md](ARCHITECTURE-TRADEOFFS.md), which was written before any LLM run.
- `multi` answers.
- Only where it says `unknown` does the LLM name the cause and location.
- The action always stays `multi`'s (escalate).

Neither the prompt nor the rules changed, and the policy has no tuned parameter. The LLM was asked
5 times per synthetic run and 3 times per live run. Every answer came from the B2 cache, so the
run replays offline (`tests/test_llm_evidence.py`).

| held-out, synthetic / live | `multi` | `llm` | `hybrid` |
|---|---|---|---|
| mean | 0.486 / 0.450 | 0.545 / 0.496 | **0.622 / 0.555** |
| root-cause accuracy | 0.143 / 0.167 | 0.571 / 0.500 | **0.571 / 0.500** |
| action-class accuracy | **0.571 / 0.500** | 0.000 / 0.000 | **0.571 / 0.500** |
| miss rate (all real faults) | 0.364 / 0.300 | 0.000 / 0.000 | **0.000 / 0.000** |
| false-positive rate, benign controls | 0.5 / 1.0 | 1.0 / 1.0 | 1.0 / 1.0 |
| written-for mean | **1.000 / 0.995** | 0.725 / 0.774 | **1.000 / 0.995** |

- It keeps each part's strength: `multi`'s answers where a rule fires, including every
  written-for incident, and the LLM's causes on S06-B, S07 and S09, all still escalated.
- **What it costs:** on the synthetic busy plateau (S10-B), `multi`'s "unknown" becomes the LLM's
  `producer_burst`. The score rises (0.36 to 0.43, escalating still pays partially), but it is now
  a named false positive, so the synthetic false-positive rate goes from 0.5 to 1.0.
- **Not fixed:** S08 (the stall) is still wrong, now `consumer_slow` instead of unknown.
- **Caveat: this is not a clean held-out result.** The policy was written before the LLM run, but
  the decision to build it came after seeing where each agent fails on these same incidents. Its
  honest test is a fresh dataset (backlog: `data-v1.2`).

## 6. Answer-key change log

On 2026-12-04, after seeing live scores, two answer-key entries and the synthetic bridge model
changed. They change scores, so they are listed here with the reasons and the numbers before.

| what | before | after | why (live evidence) |
|---|---|---|---|
| S01 `required_signals` | CDC lag, consumer lag, write rate (all three) | write rate + (CDC lag **or** consumer lag) | live burst backed up in consumer lag (121,926); CDC lag peaked at 18.6 s, under the 30 s rule |
| S03 `required_signals` | throttle, send latency | throttle, send latency, (write rate **or** queue depth) | live S10-B: throttle 0.99 with 3 queued, so throttle alone is not saturation |
| S03 `lead_requires_any` | (none) | write rate or queue depth must have departed baseline | same |
| synthetic throttle model (S03, S10-B) | ~0 until 60% load | rises from the start, pinned near 1.0 from ~57% load | live: 0.36 at 19%, 0.78 at 45%, 0.99 at 69% of capacity |

Numbers before the change (old key, old synthetic model, rules v1):

| data | written-for | held-out | false-positive rate |
|---|---|---|---|
| synthetic | 0.991 | 0.479 | 0.500 |
| live (2026-12-03) | 0.865 | 0.363 | 1.000 |

The changes lowered v1's synthetic scores (0.991 -> 0.950, held-out 0.479 -> 0.367). The new
synthetic S10-B now reproduces the false alarm v1 raised live. Live snapshots were not re-recorded
or edited.

## 7. Live recording details

```
# in the pipeline repo: python scripts/record_live.py   (10 scenarios, ~3.5 h)
```

Recorded 2026-12-03 on one machine: Windows 11, Docker Desktop on WSL 2, 8 logical CPUs, a slow HDD
(see the pipeline repo's [SETUP.md](https://github.com/ajownme/mq-to-kafka-migration-lab/blob/main/docs/SETUP.md)), bridge capped at 0.15 CPU. One recording per scenario: no repeat runs,
so there is no spread yet. They are vendored here in `data/v1.1/snapshots-live/` (log:
`data/v1.1/snapshots-live/RECORDING.log`), so every live score here reproduces without Docker.

## 8. Not measured yet

- **LLM agent, beyond one model:** only `openai/gpt-oss-120b` has a full eval (5d). There is no
  live spread (one live run), no robustness run, and no comparison model, because Gemini's free
  tier gave 5 usable answers in a day.
- **Repeat live runs** for spread (one recording per scenario so far).
- **Time-to-triage** in watch mode (B12).
- **A second labeler:** the ground truth and the rules agents share an author.
