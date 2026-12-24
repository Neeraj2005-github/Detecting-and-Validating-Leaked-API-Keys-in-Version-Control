"""Isolate test databases, temporary checkout paths, and failure evidence."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.services.experiment_outputs import new_run_directory

TEST_RUN = new_run_directory("pytest")
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_RUN / 'test.sqlite3').as_posix()}"
os.environ["SHD_HMAC_KEY"] = "cp1-test-only-hmac-key"
os.environ["SHD_EXPERIMENT_ROOT"] = str(TEST_RUN / "evidence")


def pytest_configure(config: pytest.Config) -> None:
    if config.option.basetemp is None:
        config.option.basetemp = str(TEST_RUN / "tmp")


@pytest.fixture(scope="session")
def seeded_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from testdata import seed_repo

    directory = tmp_path_factory.mktemp("seed")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(seed_repo, "SEED_DIR", directory / "repository")
        patch.setattr(seed_repo, "GROUND_TRUTH_PATH", directory / "ground_truth.yaml")
        patch.setattr(seed_repo, "RAW_DEBUG_PATH", directory / "_raw_debug.yaml")
        seed_repo.random.seed(42)
        seed_repo._make_repo()
        return seed_repo.SEED_DIR


def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[object]) -> None:
    if call.excinfo is None or call.excinfo.errisinstance(pytest.skip.Exception):
        return
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "test": item.nodeid,
        "phase": call.when,
        "exception": call.excinfo.type.__name__,
        "errno": getattr(call.excinfo.value, "errno", None),
    }
    with (TEST_RUN / "failures.jsonl").open("a", encoding="utf-8") as output:
        output.write(json.dumps(record) + "\n")
