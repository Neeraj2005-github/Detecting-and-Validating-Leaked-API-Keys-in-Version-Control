"""Withdrawal notice for the former label-conditioned XGBoost ablation."""

from __future__ import annotations

from pathlib import Path

from backend.ml.dataset_kappa import DEFAULT_CSV, DEFAULT_SPLIT


def run_rigour(csv_path: str | Path = DEFAULT_CSV, split_path: str | Path = DEFAULT_SPLIT) -> dict:
    """Keep the legacy entry point available without fitting or reporting invalid scores."""
    return {
        "status": "INVALIDATED",
        "research_acceptance_eligible": False,
        "reason": "The historical experiment constructed feature inputs from ground-truth labels.",
        "evidence": "artifacts/xgboost_ablation_report.json",
        "ablations": [],
    }
