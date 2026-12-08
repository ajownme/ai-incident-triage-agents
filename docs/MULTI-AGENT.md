# Multi-agent triage (A1)

**Hypothesis (from the backlog):** domain specialists plus a coordinator reduce look-alike
confusions such as S02 vs S08 and S01 vs S10-A.

**Result:** not supported. With the same knowledge, coordination never changed an answer. The
multi agent scores higher on held-out incidents, but the whole gain comes from one generic rule:
"if something is abnormal and nobody can explain it, escalate instead of saying benign". That rule
also pages a human on a benign control.

Code: [`src/triage_agents/agents/multi.py`](../src/triage_agents/agents/multi.py). Tests:
`tests/test_multi.py`.

## Design: change the architecture, hold the knowledge fixed

A comparison is only fair if the knowledge is the same, so that any difference comes from the
architecture. The agents in this repo are deterministic, and when this was built no API key was
available for LLM specialists (backlog B2). That made the controlled version possible.

| Agent | Role | Knowledge |
|---|---|---|
| `database` | stale locks | rules-v2's check, unchanged |
| `dead_letters` | transient outage vs schema failure | rules-v2's checks, unchanged |
| `capacity` | bridge saturation | rules-v2's check, unchanged |
| `pipeline_flow` | slow consumer vs producer burst | rules-v2's checks, unchanged |
| `anomaly` (new) | which signals have left their own baseline; knows no causes | departs = latest value outside the baseline range (t < 100 s) and more than 3x from the baseline median, up or down. **Fixed before the first run, not tuned afterwards.** |
| coordinator | 1. several findings: the earliest onset wins, the others are named as downstream. 2. none, but anomalies: `unknown`, escalate to a human, cite the top 3. 3. anomalies no finding explains: say so in the summary | none of its own |

No check was added or retuned after seeing the held-out scenarios. One obvious candidate was
deliberately left out. The taxonomy has a `maintenance_window` fact that no agent reads, and S10-A
(a held-out benign control) is a planned batch inside a maintenance window. A change-calendar
specialist would fix S10-A. Adding it after looking would be fitting to the held-out set, so it is
left for a future dataset to test.

`tests/test_multi.py` checks this on all 25 snapshots, at every sweep step: wherever any rules-v2
check fires, the multi agent returns rules-v2's exact root cause, action class, tags and evidence.

## Results

`triage-agents eval --agent multi [--snapshots data/v1.1/snapshots-live --label live]`, then
`triage-agents report`:

| | rules-v2 synthetic / live | multi synthetic / live |
|---|---|---|
| mean, all scenarios | 0.673 / 0.654 | **0.723 / 0.722** |
| mean, in-sample | 1.000 / 0.995 | 1.000 / 0.995 |
| mean, held-out | 0.393 / 0.314 | **0.486 / 0.450** |
| held-out action-class accuracy | 0.143 / 0.000 | **0.571 / 0.500** |
| held-out root-cause accuracy | 0.286 / 0.167 | 0.143 / 0.167 |
| miss rate (real faults called benign or unknown) | 0.800 / 0.750 | 0.800 / 0.750 |
| false positives (benign controls given a named cause) | 0.500 / 1.000 | 0.500 / 1.000 |
| **false pages** (benign controls given any action beyond watching) | 0.500 / 1.000 | **1.000 / 1.000** |
| robustness mean, noise 0 -> 0.5 (`robustness --seeds 5`) | 0.673 -> 0.612 | 0.723 -> 0.668 |
| median latency per diagnosis (`scripts/bench_agents.py`) | 0.42 ms | 1.04 ms |

Per scenario, the changes against rules-v2 are:
- **S06-B, S07, S08, S09** (real faults no specialist knows) go from `benign` / `no_action`
  (0.17-0.19) to `unknown` / `escalate_human` (0.43-0.48). The scorer gives credit for the right
  action class (all four expect a human) and for evidence, such as `reverse_dlq_depth` and
  `records_diverged` on S07. The root cause is still not diagnosed, so the miss rate is unchanged.
- **S10-B synthetic** (benign) goes from 0.79 to 0.36. The busy plateau has a write rate, a
  CPU throttle and a consumer lag more than 3x their baseline; the anomaly specialist flags them and the coordinator
  escalates. This is crying wolf. The existing false-positive metric could not see it, because
  `unknown` is not a named cause. So `false_page_rate` was added to the report, and it shows the
  cost.
- **Everything else is identical.** Only one snapshot (live S03) ever had two specialists firing
  at once, and their onsets tied at t=100 s. Specialist order decided it, as in rules-v2.

## What this says

1. **The hypothesis was wrong.** Look-alike confusions such as S01 vs S10-A, or calling S08
   benign, are knowledge gaps, not coordination failures. Splitting the same rules across
   specialists cannot close them.
2. **Most of the gain came from one generic rule, not from coordination:** refuse to call an
   abnormal system healthy. For an on-call team, an `unknown, escalate` on four real faults the
   system has never seen is worth more than a confident `benign`, which is what action-class
   accuracy and the held-out score measure. The cost is one extra page on a benign control. `tests/test_multi.py`
   pins this ablation: wherever a rules-v2 check fires, the answers are identical.
3. **Onset ordering is untested, not disproved.** On this dataset it never had to decide. With 10 s
   samples and a 100 s baseline window, many signals leave their range in the same sample, so
   ties are likely. It would need scenarios with real cascades, such as a burst that later
   saturates the bridge.
4. **Where multi-agent could still win: LLM specialists** with narrower prompts and the coordinator
   as a reviewer. A single LLM now has scores (RESULTS.md 5d: better causes, no escalation),
   so LLM specialists are testable; they have to beat this deterministic version on fresh data.
