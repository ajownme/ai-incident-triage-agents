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

## Next
- [ ] **A1. Multi-agent triage.** Specialist agents (pipeline lag, database locks, dead letters,
      capacity) plus a coordinator that reconciles their findings and must explain disagreements.
      Score it against the single agents with the same harness. The hypothesis to test: specialists
      reduce look-alike confusions (S02 vs S08, S01 vs S10-A).
- [ ] **A2. Red-teaming.** Adversarial inputs aimed at the agent and the executor:
      - telemetry crafted to look like a known incident
      - prompt injection in free-text fields (log lines, error messages)
      - an agent pushing for a forbidden action with high confidence
      - attempts to make the agent cite signals that are not there
      Each attack is a test that the harness or the guards must catch.
- [ ] **A3. Architecture trade-offs doc.** Rules vs single LLM vs multi-agent, on accuracy,
      held-out generalization, cost per diagnosis, latency, determinism, auditability, and the
      failure modes each one has. Every row backed by a measured number from this repo.
- [ ] **B2. LLM agent, real run.** Needs an `ANTHROPIC_API_KEY` (none available yet; optional).
      k >= 5 runs per scenario, report mean and spread, plus cost and latency per diagnosis.
- [ ] **B12. Watch mode.** Run an agent periodically on a live telemetry stream, which gives a
      measured time-to-triage.
- [ ] **Live replay.** Wire `replay_fn` to Kafka (re-produce from `modern.dlq` with the original
      `event_id`), behind its own tests. Needs the pipeline repo's stack.
- [ ] **Second labeler.** Have someone else label a sample of the scenarios, to check the ground
      truth's blind spots.
- [ ] **B9. Demo recording** of `scripts/demo.sh`.
