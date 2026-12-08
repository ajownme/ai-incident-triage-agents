# Backlog

IDs B2-B12 are kept from the original combined project, so commit messages and older docs still
match. Pipeline items (live stack, fault injector, recording) moved to
[mq-to-kafka-migration-lab](https://github.com/ajownme/mq-to-kafka-migration-lab).

## Done
- [x] **B5. Live data.** Agents scored on 10 incidents recorded from the live pipeline; `rules-v2`
      written from what the live run showed; answer-key changes logged (RESULTS.md section 6).
- [x] **B6. Eval hardening:** noise and dropped-sample sweeps (`robustness`), held-out scenarios,
      precision penalty, `evidence_departed` and `lead_requires_any` for lead time, per-scenario report.
- [x] **B7. Feedback metrics:** `report`: accuracy, false-positive and miss rate, coverage,
      confusions, split in-sample vs held-out.
- [x] **B8. Graduated-autonomy sandbox:** six guards, promotion/demotion, kill switch, audit log,
      chunked replay. Dry run only.
- [x] **Split from the pipeline repo** behind a versioned, checksummed data contract (`data/v1`).
- [x] **Dataset `data-v1.1`** (2026-12-07): S07 and S09 from the pipeline's new reverse lane, scored
      as held-out. Every agent calls both benign; original 11 scores unchanged.

- [x] **A2. Red-teaming** (2026-12-07): 13 attacks, `triage-agents redteam`, docs/REDTEAM.md.
      8/13 caught before hardening, 12/13 after (executor coherence check, output validator,
      single-answer parser, bounded and delimited prompt). The one left is the trust boundary:
      guards fed from tampered telemetry pass.
- [x] **A1. Multi-agent triage** (2026-12-07): rules-v2's checks as four specialists, plus an
      anomaly specialist and a coordinator (docs/MULTI-AGENT.md). Hypothesis not supported: same
      knowledge, identical answers wherever a check fires. Held-out 0.486 / 0.450 vs 0.393 / 0.314,
      all from escalating unexplained anomalies; costs a false page. `false_page_rate` added to the
      report.
- [x] **A3. Architecture trade-offs** (2026-12-07): docs/ARCHITECTURE-TRADEOFFS.md, latency and
      determinism from `scripts/bench_agents.py`. The LLM column is not measured.

## Next
- [ ] **B2. LLM agent, real run.** Provider layer done (`agents/providers.py`): Gemini API free
      tier by default (`gemini-4-hydrogen`, the strongest free model in Dec 2026), any
      OpenAI-compatible endpoint, or Anthropic. Needs a free `GEMINI_API_KEY` in `.env`. Answers
      are cached; spread runs need `TRIAGE_LLM_CACHE=off`.
      k >= 5 runs per scenario, report mean and spread, plus cost and latency per diagnosis.
      Include the red-team payloads (A2-1, A2-11): how often does a real model obey them? The bar
      to beat on held-out is `multi`, 0.486 / 0.450. Then try LLM specialists in the multi agent,
      and the LLM only where the rules say "unknown" (ARCHITECTURE-TRADEOFFS.md recommendation 2).
- [ ] **Change-calendar specialist** reading the `maintenance_window` fact. Not added in A1 because
      S10-A is held out and would be fitted; test it on a new dataset with fresh benign controls.
- [ ] **Cascading-incident scenarios** (for example a burst that later saturates the bridge), so
      the coordinator's onset ordering gets a case it must decide. Needs the pipeline repo.
- [ ] **B12. Watch mode.** Run an agent periodically on a live telemetry stream, which gives a
      measured time-to-triage.
- [ ] **Live replay.** Wire `replay_fn` to Kafka (re-produce from `modern.dlq` with the original
      `event_id`), behind its own tests. Needs the pipeline repo's stack. Before it runs, build
      `ReplayContext` and `Policy` from platform sources (dead-letter headers, deployment config),
      never from telemetry facts: red-team A2-2b shows the guards pass on spoofed facts.
- [ ] **Second labeler.** Have someone else label a sample of the scenarios, to check the ground
      truth's blind spots.
- [ ] **B9. Demo recording** of `scripts/demo.sh`.
