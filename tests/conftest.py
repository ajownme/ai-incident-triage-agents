import pytest
from _data import DATA


@pytest.fixture(scope="session")
def scenarios_path():
    return DATA / "incident-scenarios.yaml"


@pytest.fixture(scope="session")
def snapshots_dir():
    return DATA / "snapshots"
