from __future__ import annotations

import json
from pathlib import Path
import pytest

pytestmark = [pytest.mark.req("FR-7"), pytest.mark.req("NFR-4")]

from backend.ml.dataset_kappa import evaluate_kappa
from backend.ml.xgboost_rigour import run_rigour
from backend.services.rotation_state_machine import rotate


def test_kappa_and_frozen_group_split() -> None:
    report = evaluate_kappa()
    assert report["sample_count"] >= 20
    assert -1 <= report["cohen_kappa"] <= 1
    assert report["frozen_split"]["frozen"] is True
    assert set(report["frozen_split"]["test_groups"]).isdisjoint(report["frozen_split"]["train_groups"])


def test_archived_xgboost_ablation_has_five_folds_and_four_configs_but_is_withdrawn() -> None:
    snapshot = Path("artifacts/xgboost_ablation_report.json")
    original = snapshot.read_bytes()
    report = json.loads(original)
    assert report["cv"]["folds"] == 5
    assert len(report["cv"]["metrics"]) == 5
    assert [item["config"] for item in report["ablations"]] == [
        "A_regex_entropy",
        "B_regex_entropy_lexical",
        "C_regex_entropy_lexical_context",
        "D_full_xgboost",
    ]
    for item in report["ablations"]:
        assert set(item["metrics"]) == {"precision", "recall", "f1", "roc_auc", "false_positive_rate"}
    current = run_rigour()
    assert current["status"] == "INVALIDATED"
    assert current["research_acceptance_eligible"] is False
    assert current["ablations"] == []
    assert snapshot.read_bytes() == original


def test_rotation_success_and_rollback_are_terminal() -> None:
    assert rotate("test-success")["state"] == "VERIFIED_REVOKED"
    assert rotate("test-failure", force_failure=True)["state"] == "VALIDITY_UNKNOWN"
