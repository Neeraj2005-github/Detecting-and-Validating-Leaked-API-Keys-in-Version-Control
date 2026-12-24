from collections import Counter
from contextlib import closing
import sqlite3

import pytest

from backend.research import features
from backend.research.contracts import digest
from backend.research.corpus import check_ingestion, registration
from backend.research.corpus_audit import audit_detection, propose
from backend.research.corpus_detection import generate_detection, observable, synthetic_value
from backend.research.corpus_history import SCENARIOS, generate_history, materialize_history, verify_history
from backend.research.corpus_identity import CATEGORIES, rng_for
from backend.research.corpus_lifecycle import SCHEMA, generate_lifecycle, structural_check
from backend.research.db import ResearchError, connect
from backend.research.ingest import import_samples, register, validate
from backend.research.partition import development_rows
from backend.services.experiment_outputs import new_run_directory, write_json_once


@pytest.fixture(scope="module")
def detection():
    return generate_detection(20)


def test_detection_generation_is_deterministic_and_has_overlapping_contexts(detection):
    rows, metadata = detection
    assert digest(detection) == digest(generate_detection(20))
    assert Counter(row["annotation"]["label"] for row in rows) == {"positive": 300, "negative": 700}
    assert len({row["credential_id"] for row in rows}) == len(rows)
    audit = audit_detection(rows, metadata)
    assert audit["negative_categories"]["unissued_lookalike"] == 300
    for key in ("language", "path", "prefix_bucket", "token_length"):
        assert audit["observables"][key]["positive_mirrored_distribution_overlap"] == 1


def test_detection_extractor_boundary_sees_observables_only(monkeypatch):
    reference = features.extract_vector
    calls = []

    def capture(token, path, line, *, encoded=False):
        calls.append((token, path, line, encoded))
        return reference(token, path, line, encoded=encoded)

    monkeypatch.setattr(features, "extract_vector", capture)
    rows, metadata = generate_detection(10)
    for row, entry, (token, path, line, encoded) in zip(rows, metadata, list(calls), strict=True):
        assert token in line and path == entry["path"]
        assert set(row["features"]["values"]) == set(features.FEATURE_NAMES)
        altered = {**row, "annotation": {"label": "arbitrary alternate oracle"}}
        assert row["features"] == altered["features"]
        assert altered["features"]["values"] == observable(token, path, line, encoded)
        assert token not in str(row) and token not in str(entry)
    assert len(calls) == 2 * len(rows)


def test_synthetic_values_use_inert_namespaces():
    values = {category: synthetic_value(rng_for("test inert", category), category) for category in CATEGORIES}
    assert values["provider_token"][0].startswith("sgsim_")
    assert ".invalid/" in values["database"][0]
    assert values["key_material"][1]
    assert values["generic"][0].startswith(("sgsim-", "fixture.", "local_"))


def test_roundoff_is_corrected_at_extraction_but_invalid_input_is_rejected(monkeypatch):
    original = features.extract_14_features
    monkeypatch.setattr(features, "extract_14_features", lambda *a, **kw: {
        **original(*a, **kw), "normalized_entropy": 1.0000000000000002,
    })
    result = observable("abcdefgh", "config/a", "value=abcdefgh", False)
    assert result["normalized_entropy"] == 1
    with pytest.raises(ResearchError, match="invalid numeric value"):
        features.validate_vector({**result, "normalized_entropy": 1.01})


def test_history_manifest_validates_all_authored_coverage_conditions(tmp_path):
    rows, evidence, repos = generate_history(tmp_path, per_scenario=1)
    assert {item["scenario_family"] for item in repos} == set(SCENARIOS)
    assert len({row["repo_group"] for row in rows}) == len(SCENARIOS)
    assert not list(tmp_path.iterdir())
    exposed = [x for x in evidence if "reachable_history" in x]
    by_scenario = {scenario: [x for x in exposed if x["scenario_family"] == scenario] for scenario in SCENARIOS}
    assert by_scenario["branch"][0]["expected"]["branch_reachable"]
    tag = by_scenario["tag"][0]["expected"]
    assert tag["tag_reachable"] and not tag["main_reachable"] and not tag["branch_reachable"]
    assert by_scenario["shallow"][0]["coverage"] == "shallow_boundary"
    assert not by_scenario["shallow"][0]["structural_observation"]["occurrence_available"]
    assert len({x["credential_id"] for x in by_scenario["rename"]}) == 1
    assert len({x["credential_id"] for x in by_scenario["repeated"]}) == 1
    assert len({x["credential_id"] for x in by_scenario["multiple"]}) == 2
    assert by_scenario["clean"] == []


def test_history_replay_and_negative_structural_check(tmp_path):
    run_a, run_b = tmp_path / "a", tmp_path / "b"
    run_a.mkdir()
    run_b.mkdir()
    actual = materialize_history(run_a, "tag", 3, retain=True)
    assert actual == materialize_history(run_b, "tag", 3, retain=True)
    fixture = actual[2]
    source = run_a / fixture["fixture_directory"]
    with pytest.raises(ResearchError, match="shallow boundary"):
        verify_history(source, source, "shallow", [], [], {}, 1)


def test_lifecycle_separate_issuer_status_access_and_remediation():
    rows, metadata = generate_lifecycle(groups=5, per_group=20)
    assert digest((rows, metadata)) == digest(generate_lifecycle(groups=5, per_group=20))
    assert len({row["credential_id"] for row in rows}) == len(rows)
    for entry in metadata:
        observed = entry["structural_observation"]
        assert all(observed[k] == value for k, value in entry["expected"].items())
        scenario = entry["scenario_family"]
        if scenario == "unavailable":
            assert observed["issuer_status"] == "active" and observed["expected_validation"] == "unknown"
        if scenario == "unauthorized":
            assert observed["issuer_status"] == "revoked" and observed["expected_validation"] == "blocked"
        if scenario in {"missing_audit", "missing_migration"}:
            assert observed["issuer_rotated"] and observed["expected_rotation"] == "hold"
        if scenario == "complete":
            assert observed["issuer_rotated"] and observed["expected_rotation"] == "complete"


def test_lifecycle_structural_oracle_blocks_wrong_owner_and_lineage():
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO credential VALUES (?,?,?,?,?,?)", [
            ("old", "alice", "system", 10, 30, 15),
            ("next", "bob", "other", 11, 30, None),
        ])
        db.execute("INSERT INTO replacement VALUES ('old','next')")
        db.execute("INSERT INTO consumer VALUES ('old','frontend','next')")
        db.executemany("INSERT INTO audit VALUES ('old',?,'next')",
                       [(name,) for name in ("revoked", "issued", "migration_verified")])
        result = structural_check(db, "old", 20, "available", True)
        assert result["expected_validation"] == "inactive"
        assert not result["linked_correctly"] and result["expected_rotation"] == "hold"
        db.execute("UPDATE credential SET owner='alice',lifecycle='system' WHERE id='next'")
        assert structural_check(db, "old", 20, "unavailable", True)["expected_rotation"] == "hold"
        assert structural_check(db, "old", 20, "available", True)["expected_rotation"] == "complete"


def test_all_families_import_through_contract_and_training_gate_stays_closed(tmp_path, detection):
    history = generate_history(tmp_path, per_scenario=1)[:2]
    lifecycle = generate_lifecycle(groups=5, per_group=20)
    with connect(tmp_path / "corpora.sqlite3") as db:
        for family, (rows, evidence) in zip(("SG-Detection", "SG-History", "SG-Lifecycle"),
                                          (detection, history, lifecycle), strict=True):
            register(db, registration(family))
            import_samples(db, family, 1, rows)
            assert validate(db, family, 1, verify=True)["sample_count"] == len(rows)
            membership, plan = propose(family, rows, evidence)
            assert plan["group_leaks"] == 0
            for key in ("repo_group", "credential_id", "credential_family", "fixture_family"):
                grouped = {}
                for row in rows:
                    if row["id"] in membership:
                        group = grouped.setdefault(row[key], membership[row["id"]])
                        assert group == membership[row["id"]]
            assert len(membership) == len(rows) - plan["excluded"]
        assert db.execute("SELECT count(*) FROM splits").fetchone()[0] == 0
        with pytest.raises(ResearchError, match="frozen split"):
            development_rows(db, "SG-Detection", 1, 1, "train")
        with pytest.raises(ResearchError, match="limited to train and validation"):
            development_rows(db, "SG-Detection", 1, 1, "test")


def test_import_transaction_rejects_duplicate_and_malformed_rows(tmp_path, detection):
    result = check_ingestion(tmp_path, detection[0])
    assert result["duplicate_rejected"] and result["empty_after_rejections"] and result["valid_retry_verified"]


def test_research_evidence_paths_and_manifests_are_write_once(tmp_path, monkeypatch):
    monkeypatch.setenv("SHD_EXPERIMENT_ROOT", str(tmp_path))
    old = new_run_directory("re03-corpus")
    before = old / "summary.json"
    write_json_once(before, {"label": "initial evidence"})
    first_bytes = before.read_bytes()
    new = new_run_directory("re03-corpus")
    write_json_once(new / "summary.json", {"label": "separate run"})
    assert old != new and old.parent == new.parent == tmp_path / "v1"
    with pytest.raises(FileExistsError):
        write_json_once(before, {"label": "attempted overwrite"})
    assert before.read_bytes() == first_bytes
