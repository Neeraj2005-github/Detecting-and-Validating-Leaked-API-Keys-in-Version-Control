from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest

from backend.services.audit_log import append_audit, verify_chain
from backend.services.cp2_campaign import run_campaign
from backend.services.synthetic_credentials import SyntheticCredentialRegistry


def test_registry_rolls_back_if_replacement_already_exists():
    with closing(sqlite3.connect(":memory:")) as connection:
        issuer = SyntheticCredentialRegistry(connection)
        issuer.seed("fixture-original", active=True)
        issuer.seed("fixture-unrelated", active=True)
        with pytest.raises(sqlite3.IntegrityError):
            issuer.rotate("fixture-original", "fixture-unrelated")
        assert issuer.check("fixture-original").validity == "active"
        assert issuer.check_rotation("fixture-original", "fixture-unrelated") == "original_still_active"
        issuer.rotate("fixture-original", "fixture-replacement")
        assert issuer.check_rotation("fixture-original", "fixture-replacement") == "rotation_verified"


def test_audit_rejects_changed_links_truncation_and_missing_file(tmp_path):
    audit = tmp_path / "audit.json"
    append_audit(audit, "test", "detect", "fixture")
    first = json.loads(audit.read_text(encoding="utf-8"))
    final = append_audit(audit, "test", "verify", "fixture")
    assert verify_chain(audit, expected_tail=final["entry_hash"])
    data = json.loads(audit.read_text(encoding="utf-8"))
    data[1]["previous_hash"] = "0" * 64
    audit.write_text(json.dumps(data), encoding="utf-8")
    assert not verify_chain(audit)
    audit.write_text(json.dumps(first), encoding="utf-8")
    assert not verify_chain(audit, expected_tail=final["entry_hash"])
    audit.unlink()
    assert not verify_chain(audit, expected_tail=final["entry_hash"])


def test_cp2_campaign_runs_history_validity_rotation_and_recovery():
    report = run_campaign(trials=1)
    assert report["rehearsal_passed"]
    assert report["current_source_fixture_detected"]
    assert report["formal_acceptance"] == "HOLD"
    trial = report["trials"][0]
    assert trial["target_exposure_observed"]
    cases = {case["id"]: case for case in trial["cases"]}
    assert cases["representative"]["candidate"]["validity"] == "active"
    assert cases["representative"]["post_response_validity"] == "inactive"
    assert cases["representative"]["candidate"]["decision"] == "rotation_verified"
    assert cases["revoked_only"]["candidate"]["decision"] == "replacement_not_confirmed_active"
    assert cases["unlinked"]["candidate"]["decision"] == "replacement_not_linked"
    for i in range(1, 6):
        case = cases[f"NT-{i}"]
        assert case["candidate"] == case["expected"]
        assert case["candidate"]["decision"] != "rotation_verified"
        assert case["recovery"]["decision"] == "rotation_verified"
    assert report["summary"]["kpi4_unsafe_closures"] == 0
