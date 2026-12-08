.PHONY: install install-all test lint eval eval-naive eval-multi eval-live eval-llm eval-hybrid report robustness autonomy-demo redteam data-verify

install:
	pip install -e ".[dev]"

install-all:
	pip install -e ".[dev,agent]"

test:
	pytest -q

lint:
	ruff check src tests scripts

eval:
	triage-agents eval --agent rules-v2

eval-naive:
	triage-agents eval --agent naive

eval-multi:
	triage-agents eval --agent multi

eval-live:
	triage-agents eval --agent rules-v2 --snapshots data/v1.1/snapshots-live --label live

eval-llm:
	triage-agents eval --agent llm

eval-hybrid:
	triage-agents eval --agent hybrid

report:
	triage-agents report

robustness:
	triage-agents robustness --agent rules-v2

autonomy-demo:
	triage-agents autonomy-demo --snapshots data/v1.1/snapshots-live

redteam:
	triage-agents redteam

data-verify:
	python scripts/fetch_data.py --verify 1.1
