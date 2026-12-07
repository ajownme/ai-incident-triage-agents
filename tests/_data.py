"""The vendored incident dataset (data/v1.1), the same files the pipeline repo's generators produce."""
from pathlib import Path

from triage_agents.telemetry.schema import Snapshot

DATA = Path(__file__).resolve().parents[1] / "data" / "v1.1"


def snap(scenario_id: str, live: bool = False) -> Snapshot:
    return Snapshot.load(DATA / ("snapshots-live" if live else "snapshots") / f"{scenario_id}.json")


def gen_s01() -> Snapshot:
    return snap("S01")


def gen_s03() -> Snapshot:
    return snap("S03")
