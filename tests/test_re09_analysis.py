"""Regression checks for grouped estimates and the isolated diagnostic controls."""

import pytest

from backend.research import re09, re09_ablation
from backend.services import lifecycle_evidence as engine


def test_paired_uses_denominator_weighted_rates_and_keeps_empty_groups():
    result = re09.paired({"one": [1, 1, 0, 1], "two": [0, 9, 2, 9], "empty": [0, 0, 0, 0]})

    assert result["groups"] == 3
    assert result["effect"] == pytest.approx(-0.1)
    assert result["interval_95"] is None
    assert result["leave_one_group_out"] == pytest.approx([-2 / 9, 1])
    assert 0 < result["valid_draws"] < re09.N_BOOT


def test_evidence_verifier_rejects_changed_input(tmp_path):
    evidence = tmp_path / "sample.json"
    evidence.write_bytes(b"{}")
    digest = re09.sha(evidence)
    re09.checked(tmp_path, {"sample.json": digest})

    evidence.write_bytes(b"[]")
    with pytest.raises(ValueError, match="Frozen input differs: sample.json"):
        re09.checked(tmp_path, {"sample.json": digest})


def test_ablation_reconciles_controls_and_only_removes_the_declared_gate(tmp_path):
    original = engine._decide
    data = re09_ablation.execute(tmp_path)
    arms = data["arms"]

    assert engine._decide is original
    assert (data["instances"], data["checkpoints"], data["eligible_incomplete"]) == (112, 128, 88)
    assert arms["A0"]["unsafe"] == 0
    assert arms["A0"]["correct_accept"] == data["eligible_complete"] == 40
    assert arms["A0"]["correct_reopen"] == data["reopen_opportunities"] == 8
    assert arms["A1"]["unsafe_by_family"] == {"active": 8, "withdrawal": 8}
    assert arms["A4"]["unsafe_by_family"] == {"wrong-owner": 8}
    assert arms["A6"]["unsafe_by_family"] == {"no-receipt": 8, "stale-receipt": 8}
    assert arms["A7a"]["unsafe_by_family"] == {"stale-receipt": 8}
    assert arms["A7b"]["unsafe_by_family"] == {"exposure-conflict": 8}
    assert arms["A7c"]["unsafe_by_family"] == {"invalid-receipt-attestation": 8}
    assert (arms["A8"]["unsafe"], arms["A8"]["correct_reopen"]) == (0, 0)
    assert all(arm["incorrect_block"] == 0 and arm["false_reopen"] == 0 for arm in arms.values())
