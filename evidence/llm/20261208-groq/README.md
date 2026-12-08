# LLM agent, real model: run of 2026-12-08 (B2)

Model `openai/gpt-oss-120b` on Groq's free tier, through `agents/providers.py` (temperature 0).
Dataset `data/v1.1`. Results are discussed in [docs/RESULTS.md](../../../docs/RESULTS.md) section 5d
and [docs/REDTEAM.md](../../../docs/REDTEAM.md) ("A real model").

| file | command that wrote it |
|---|---|
| `llm-groq.json` | `TRIAGE_PROVIDER=groq triage-agents eval --agent llm --label groq` |
| `llm-groq-live.json` | same, with `--snapshots data/v1.1/snapshots-live --label groq-live` |
| `llm-groq-r2.json` .. `r4.json` | `TRIAGE_LLM_CACHE=off TRIAGE_PROVIDER=groq triage-agents eval --agent llm --label groq-r<k>` (repeat runs, fresh model calls) |
| `hybrid-groq.json`, `hybrid-groq-live.json` | `TRIAGE_PROVIDER=groq triage-agents eval --agent hybrid --label groq` (and `--snapshots ... --label groq-live`); every LLM answer was a cache hit |
| `llm-injection.json` | `TRIAGE_PROVIDER=groq python scripts/llm_injection_probe.py` |
| `cache/` | the response cache of the first run, the live run and the probe: every prompt's model answer, with wall time, attempts and the provider's token usage |

## Replay without a key

The cache holds every answer of the first synthetic run, the live run and the probe, so they
reproduce exactly, offline. The key is never used because no request is sent:

```
GROQ_API_KEY=replay TRIAGE_PROVIDER=groq TRIAGE_LLM_CACHE=evidence/llm/20261208-groq/cache \
  triage-agents eval --agent llm                                          # mean 0.628
GROQ_API_KEY=replay TRIAGE_PROVIDER=groq TRIAGE_LLM_CACHE=evidence/llm/20261208-groq/cache \
  triage-agents eval --agent llm --snapshots data/v1.1/snapshots-live --label live   # mean 0.635
python scripts/llm_usage.py evidence/llm/20261208-groq/cache              # latency and tokens
```

The repeat runs r2-r4 were made with the cache off (that is what makes them repeats), so they are
kept as result files only. A new run against the live API gives different answers: the model is
not deterministic even at temperature 0 (RESULTS.md 5d, spread).
