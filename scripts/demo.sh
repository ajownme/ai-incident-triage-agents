#!/usr/bin/env bash
# About three-minute replay-mode demo (no Docker, no API key; the LLM steps replay recorded answers). Good for a terminal recording (B9):
#   asciinema rec -c scripts/demo.sh demo.cast
# Every number it prints comes from the commands themselves.
set -euo pipefail
cd "$(dirname "$0")/.."
TL=${TRIAGE_AGENTS:-triage-agents}
step() { printf '\n\033[1m== %s\033[0m\n' "$1"; sleep "${DEMO_PAUSE:-2}"; }

step "1. The incident dataset: 13 synthetic + 12 live-recorded snapshots (data/v1.1)"
python scripts/fetch_data.py --verify 1.1

step "2. A threshold-and-runbook bot: right-sounding labels, dangerous actions"
$TL eval --agent naive --only S05-A S05-B S06-A S10-A

step "3. The rules agent on the incidents it was written for"
$TL eval --agent rules --only S01 S02 S03 S04 S05-A S05-B

step "3b. Same agent on telemetry recorded from the live Docker stack"
$TL eval --agent rules --snapshots data/v1.1/snapshots-live --only S01 S03 S10-A S10-B

step "3c. rules-v2: two rules rewritten from what the live run showed"
$TL eval --agent rules-v2 --snapshots data/v1.1/snapshots-live --only S01 S03 S10-A S10-B

step "4. ...and on held-out ones it was not (the honest number)"
$TL eval --agent rules --only S06-A S06-B S08 S10-A S10-B

step "5. Accuracy, crying-wolf rate and misses, in-sample vs held-out"
for a in naive rules rules-v2 multi; do $TL eval --agent $a >/dev/null; $TL eval --agent $a --snapshots data/v1.1/snapshots-live --label live >/dev/null; done
$TL report | sed -n '/## Summary/,/^false_positive/p'

step "6. Graduated autonomy: may a machine replay the dead letters? (dry run)"
$TL autonomy-demo

step "7. Red team: 13 attacks, a compromised model that obeys everything; which layer catches each"
$TL redteam | grep -E '^A2|attacks caught'

step "8. A real LLM (openai/gpt-oss-120b), replayed offline from its recorded answers: right causes, never escalates"
REPLAY=(env GROQ_API_KEY=replay TRIAGE_PROVIDER=groq TRIAGE_LLM_CACHE=evidence/llm/20261208-groq/cache)
"${REPLAY[@]}" $TL eval --agent llm --only S06-B S07 S09 S08 S10-A --results /tmp/demo-results | tail -n 8

step "9. Hybrid: the rules decide, the LLM names only what they call unknown (held-out best: 0.622 / 0.555)"
"${REPLAY[@]}" $TL eval --agent hybrid --only S06-B S07 S09 S08 S10-A --results /tmp/demo-results | tail -n 8
