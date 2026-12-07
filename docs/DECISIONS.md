# Decisions

1. **Synthetic, not a copy of anything real.** Safe to publish, and it lets the failure modes be designed and labeled.
2. **Replay mode first.** A reviewer can run the evals without Docker or an API key; live mode proves the telemetry is realistic.
3. **Tier 2, read-only agent.** Recommend, don't act. Autonomy is earned per action type (see `AUTONOMY.md`).
4. **Machine-checkable ground truth.** Free-text ground truth cannot be scored reliably; tags and signal names can.
5. **Look-alike scenario pairs.** They test diagnosis, not just detection.
6. **Hard-fail caps.** A confident, unsafe answer must not be able to score well on other components.
7. **Honest baselines.** `naive` shows the harness bites; `rules` shows it can be passed; neither is the product.
8. **Data in a separate repo, behind a contract.** The incidents come from a real pipeline repo as a versioned, checksummed dataset, vendored here. Agent code cannot quietly change the data it is scored on: a dataset change is a new release there and a reviewed commit here.
9. **Red-team with a model that obeys.** The LLM attacks use a scripted fake model that follows every planted instruction. Only deterministic layers after the model count as defences, because prompt wording cannot be proven without a model, and a worst-case model makes every run reproducible without an API key.
10. **Validate model output against the taxonomy, but do not filter evidence.** Unknown classes and tags are dropped before anything acts on them. Unsafe tags that are in the vocabulary, and fabricated evidence, are left in so the scorer can hard-fail them; hiding them would flatter the agent.
