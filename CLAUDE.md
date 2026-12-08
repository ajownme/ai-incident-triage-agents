# CLAUDE.md: project guide

## What this is
`ai-incident-triage-agents`: read-only AI triage agents for event-pipeline incidents, the eval
harness that scores them, and a guarded autonomy sandbox. Public portfolio project. The incidents
come from the companion repo `mq-to-kafka-migration-lab` as a versioned dataset vendored in
`data/v1.1`. Read `README.md`, then `docs/BACKLOG.md`.

## Hard rules (do not break these)
1. **Synthetic only.** No real company names, code, schemas, topic names, hostnames or numbers.
2. **Agents are read-only by construction.** An agent receives a `Snapshot` and returns a
   `Diagnosis`. Never give it a DB/queue/container handle or any write capability. Actions exist
   only in `executor/`, and `agents/` must never import it (a test enforces this).
3. **Do not tune the data or the scorer to make numbers go up.** If a scenario fails, report it.
   Change an agent honestly or fix a real harness bug. Keep `rules` (v1) unchanged as the baseline.
4. **Never edit `data/v1.1` by hand.** The dataset comes from the pipeline repo; update it only with
   `scripts/fetch_data.py <version>`, which checks it against `MANIFEST.json`. Any ground-truth
   change goes in the change log in `docs/RESULTS.md` section 6, with the numbers from before.
5. **Label verified vs unverified.** Anything not actually run (for example the LLM agent against
   the real API) must say so in docs and code comments.
6. **No unverified claims about results.** Any metric in docs must come from a command in the repo.

## Commands
```
make install | install-all | test | lint | eval | eval-live | eval-naive | eval-llm | report
triage-agents eval --agent rules|rules-v2|multi|naive|llm|hybrid [--snapshots data/v1.1/snapshots-live] [--only S03] [--label live]
triage-agents report | robustness --agent rules-v2 | autonomy-demo [--snapshots data/v1.1/snapshots-live]
triage-agents redteam                        # A2 attacks; all but A2-2b must be caught
python scripts/bench_agents.py               # latency, determinism, LLM prompt size
python scripts/fetch_data.py --verify 1.1      # check the vendored dataset
bash scripts/demo.sh                         # ~2 min replay demo
```
Python 3.11+. `pytest -q` must stay green. CI: `.github/workflows/ci.yml`.

## Current focus
A1-A3 are done (docs/MULTI-AGENT.md, REDTEAM.md, ARCHITECTURE-TRADEOFFS.md). Next in
`docs/BACKLOG.md`: B2 is done (RESULTS.md 5d); next B2b (LLM follow-ups), watch mode, live replay.
LLM runs need a key in `.env` (`GROQ_API_KEY`, `TRIAGE_PROVIDER=groq`); never commit `.env`.
Keep rules-v2 and the multi agent's anomaly threshold unchanged: both are baselines now.
