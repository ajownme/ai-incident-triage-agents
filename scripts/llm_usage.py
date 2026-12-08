"""Latency and token use of real LLM calls, from the response cache (B2).

    python scripts/llm_usage.py [CACHE_DIR] [--provider groq]

Each cache entry records the wall time of the call including rate-limit waits and retries
(`latency_s`, `attempts`) and the provider's own usage block. Groq also reports its compute time
(`usage.total_time`) and queue time, which separate the model's speed from free-tier throttling.
"""
import argparse
import json
import statistics as st
from pathlib import Path


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cache", nargs="?", default="results/llm-cache")
    ap.add_argument("--provider")
    a = ap.parse_args()
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(a.cache).glob("*.json"))]
    rows = [r for r in rows if r.get("usage") and (not a.provider or r["provider"] == a.provider)]
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(f"{r['provider']}/{r['model']}", []).append(r)
    for model, rs in sorted(by.items()):
        wall = [r["latency_s"] for r in rs]
        tok = [r["usage"]["total_tokens"] for r in rs]
        prompt = [r["usage"]["prompt_tokens"] for r in rs]
        out = [r["usage"]["completion_tokens"] for r in rs]
        reason = [(r["usage"].get("completion_tokens_details") or {}).get("reasoning_tokens", 0) for r in rs]
        print(f"{model}: {len(rs)} calls")
        print(f"  wall time incl. rate-limit waits: median {st.median(wall):.1f} s, p95 {pct(wall, .95):.1f} s, "
              f"max {max(wall):.1f} s; calls retried: {sum(r['attempts'] > 1 for r in rs)}")
        compute = [r["usage"]["total_time"] for r in rs if "total_time" in r["usage"]]
        if compute:
            print(f"  provider compute time: median {st.median(compute):.2f} s, max {max(compute):.2f} s")
        print(f"  tokens per call: median {st.median(tok):.0f} (prompt {st.median(prompt):.0f}, "
              f"completion {st.median(out):.0f} of which reasoning {st.median(reason):.0f}); "
              f"total {sum(tok):,}")


if __name__ == "__main__":
    main()
