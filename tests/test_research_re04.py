import sqlite3
from copy import deepcopy

import pytest

from backend.research.contracts import digest
from backend.research.corpus import registration
from backend.research.corpus_detection import generate_detection, observable
from backend.research.corpus_detection_v2 import generate_detection_v2
from backend.research.corpus_history import materialize_history
from backend.research.corpus_identity import identity
from backend.research.corpus_lifecycle_v2 import generate_lifecycle_v2
from backend.research.custody_re04 import check_directory_boundary, verify_public_receipt
from backend.research.db import ResearchError, connect
from backend.research.experiments import start_run
from backend.research.ingest import import_samples, register, validate
from backend.research.lifecycle_re04 import STATES, coverage, validate_lifecycle_oracle, version_three
from backend.research.partition import freeze, require_training_ready, verify_frozen_split
from backend.research.re04 import (
    SEED, check_cross_corpus, plan_development, reconcile_detection, reconcile_history, related_groups,
)


@pytest.fixture(scope="module")
def lifecycle():
    return version_three(*generate_lifecycle_v2(per_scenario=2))


def test_detailed_lifecycle_taxonomy_in_both_partitions(lifecycle):
    rows, oracle, _ = lifecycle
    plan = plan_development("SG-Lifecycle", rows, oracle)
    result = coverage(rows, oracle, plan)
    assert all(set(part["case_final_states"]) == set(STATES) for part in result.values())
    assert all(part["unauthorized_completion_labels"] == 0 for part in result.values())
    families = {part: {item["scenario_family"] for item in oracle if plan[item["id"]] == part}
                for part in result}
    assert not families["train"] & families["validation"]


@pytest.mark.parametrize("scenario", ["unauthorized", "stale", "issuer_observation_absent"])
def test_unresolved_oracle_cannot_label_remediation_complete(lifecycle, scenario):
    rows, oracle, streams = lifecycle
    index = next(i for i, item in enumerate(oracle) if item["scenario_name"] == scenario)
    row, truth, stream = rows[index], oracle[index], streams[index]
    falsified = {**truth, "expected_checkpoint_decisions": ["complete"]}
    with pytest.raises(ResearchError, match="requires a HOLD"):
        validate_lifecycle_oracle(row, falsified, stream)
    assert row["annotation"]["label"] in {"unknown", "blocked"}


def test_history_unsupported_denominator_excludes_only_planted(tmp_path):
    assembled = [[], [], []]
    for scenario in ("current", "deleted", "binary", "split", "shallow"):
        repo = tmp_path / scenario
        repo.mkdir()
        rows, records, manifest = materialize_history(repo, scenario, 0, revision=2)
        assembled[0].extend(rows)
        assembled[1].extend(records)
        assembled[2].append(manifest)
    result = reconcile_history(*assembled)
    assert result["planted"]["occurrences"] == 5
    assert result["unsupported_occurrences"] == 3
    assert result["supported"]["occurrences"] == 2
    assert result["supported"]["reachable_history_only_occurrences"] == 1
    assert result["labeled_public_controls"] == 5


def test_cross_corpus_replay_and_detection_quality(tmp_path):
    pilot, provenance = generate_detection_v2("pilot")
    expanded, _ = generate_detection_v2("expanded")
    measured = reconcile_detection(pilot, provenance)
    assert measured["rows"] == 2000 and measured["exact_record_duplicates"] == 0
    assert measured["missing_features"] == measured["invalid_features"] == 0
    _, history, repo = materialize_history(tmp_path, "current", 0, revision=2)
    separation = check_cross_corpus(pilot, expanded, history, [repo])
    assert separation["pilot_expanded_exact_value_overlap"] == 0
    assert separation["pilot_expanded_recipe_family_overlap"] > 0
    assert separation["detection_history_exact_value_overlap"] == 0
    mutated = deepcopy(pilot)
    mutated[0]["annotation"]["label"] = "negative"
    with pytest.raises(ResearchError, match="role or feature"):
        reconcile_detection(mutated, provenance)
    observed = ("sgsim_local_X9q2", "config/fixture.ini", "value=sgsim_local_X9q2", False)
    contexts = [(observed, label) for label in ("positive", "negative")]
    assert observable(*contexts[0][0]) == observable(*contexts[1][0])


def test_frozen_development_seals_membership_and_preserves_closed_gates(tmp_path):
    rows, metadata = generate_detection(10)
    excluded = deepcopy(rows[0])
    excluded.update(id=identity("re04 test exclusion"), location_id=identity("re04 test exclusion location"))
    excluded["annotation"]["label"] = "excluded"
    rows.append(excluded)
    metadata.append({**metadata[0], "id": excluded["id"]})
    plan = plan_development("SG-Detection", rows, metadata)
    related = related_groups(rows, metadata)
    with connect(tmp_path / "research.sqlite3") as db:
        register(db, registration("SG-Detection"))
        import_samples(db, "SG-Detection", 1, rows)
        # Moving just one linked row is rejected even if the two partitions retain both labels.
        crossing = {**plan, rows[0]["id"]: "validation" if plan[rows[0]["id"]] == "train" else "train"}
        with pytest.raises(ResearchError, match="groups cross"):
            freeze(db, "SG-Detection", 1, 1, SEED, crossing, development_groups=related)
        lock = freeze(db, "SG-Detection", 1, 1, SEED, plan, development_groups=related)
        data = validate(db, "SG-Detection", 1, verify=True)
        assert lock["split_hash"] == verify_frozen_split(db, data, 1)["digest"]
        assert set(lock["counts"]) == {"train", "validation"} and lock["excluded"] == 1
        with pytest.raises(sqlite3.IntegrityError, match="sealed"):
            db.execute("INSERT INTO split_members VALUES (?,?,?,?,?)",
                       (data["id"], 1, excluded["id"], digest("new member"), "train"))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE split_members SET partition='test' WHERE dataset_id=?", (data["id"],))
        with pytest.raises(ResearchError, match="already frozen"):
            freeze(db, "SG-Detection", 1, 1, SEED, plan, development_groups=related)
        with pytest.raises(ResearchError, match="authorization"):
            require_training_ready(db, "SG-Detection", 1, 1)
        with pytest.raises(ResearchError, match="does not authorize"):
            start_run(db, "SG-Detection", 1, {"id": identity("re04 scoring test"), "split_version": 1,
                      "partition": "test", "task": "classification", "scanner_version": "0" * 64,
                      "config_hash": "1" * 64, "seed": 2, "git_commit": "2" * 40, "git_dirty": False})


def test_group_checks_refuse_a_one_class_partition():
    rows, metadata = generate_detection(5)
    positives = [(row, entry) for row, entry in zip(rows, metadata, strict=True) if row["annotation"]["label"] == "positive"]
    a, b = zip(*positives, strict=True)
    with pytest.raises(ResearchError, match="negative coverage"):
        plan_development("SG-Detection", a, b)


def test_custody_preflight_rejects_shared_paths_and_sensitive_receipt_fields(tmp_path):
    shared = tmp_path / "workspace"
    private = tmp_path / "custodian"
    shared.mkdir()
    private.mkdir(mode=0o700)
    nested = shared / "test"
    nested.mkdir()
    with pytest.raises(ResearchError, match="separate"):
        check_directory_boundary(shared, nested)
    assert check_directory_boundary(shared, private)["effective_access_independently_verified"] is False
    public = {"schema_version": 1, "release_id": identity("release"), "workload_commitment": digest("commitment"),
              "protocol_digest": digest("protocol"), "access_attestation_id": identity("access reference")}
    assert verify_public_receipt(public) == public
    with pytest.raises(ResearchError, match="Invalid PublicCustodyReceipt"):
        verify_public_receipt({**public, "reserved_seed": "test seed"})
