# Incident dataset (vendored)

`v1.1/` is release `data-v1.1` of the incident dataset from
[mq-to-kafka-migration-lab](https://github.com/ajownme/mq-to-kafka-migration-lab/releases/tag/data-v1.1):
a legacy MQ + modern Kafka pipeline run in Docker, with faults injected and telemetry recorded.

| path | content |
|---|---|
| `v1.1/incident-scenarios.yaml` | taxonomy, 13 scenarios, machine-checkable ground truth |
| `v1.1/snapshots/` | synthetic snapshots (deterministic generators in the pipeline repo) |
| `v1.1/snapshots-live/` | snapshots recorded from the live stack, 2026-12-03 and (S07, S09) 2026-12-07, one run each |
| `v1.1/MANIFEST.json` | contract version, source commit, SHA-256 of every file |

Format: [DATA-CONTRACT.md](https://github.com/ajownme/mq-to-kafka-migration-lab/blob/main/docs/DATA-CONTRACT.md)
in the pipeline repo. It is vendored, not downloaded at test time, so results are reproducible
offline and a dataset change is a reviewed commit here.

```
python scripts/fetch_data.py --verify 1.1   # check the vendored copy against its manifest
python scripts/fetch_data.py 1.1            # re-download the release
```

`data-v1.1` is a superset of `data-v1`: all 21 snapshot files are byte-identical, and the
scenario file only gains S07 and S09 plus their taxonomy values. Every score on the original 11
scenarios reproduces exactly; `data-v1` stays available as a release in the pipeline repo.
