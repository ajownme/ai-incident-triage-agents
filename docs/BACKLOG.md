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
      determinism from `scripts/bench_agents.py`. LLM column filled by B2 (2026-12-08).

## Next
- [x] **B2. LLM agent, real run** (2026-12-08). `openai/gpt-oss-120b` on Groq's free tier
      (Gemini's free tier, 20 requests/day per model, could not carry a full eval). Held-out
      0.542-0.561 / 0.496 beats `multi`'s 0.486 / 0.450 on mean and root cause; action class 0
      (never escalates). Obeyed 1 of 9 planted instructions, replayed 0. RESULTS.md 5d,
      REDTEAM.md "A real model", evidence/llm/.
- [ ] **B2b. LLM follow-ups.**
      - Prompt v2: give the component names (the location gap) and the escalation rule. Found
        after seeing held-out scores, so score v2 on a fresh dataset, not on v1.1.
      - [x] Hybrid (2026-12-08): rules decide, the LLM names the cause only where the rules
        say "unknown". Held-out 0.622 / 0.555, best of all; RESULTS.md 5e. Built after seeing
        v1.1 scores, so re-test on `data-v1.2`.
      - Spread: k >= 5 live runs; probe obey rate over k runs; a second model (Gemini when its
        quota allows, or another provider).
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
