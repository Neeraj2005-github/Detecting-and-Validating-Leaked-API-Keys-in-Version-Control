from collections import Counter
from copy import deepcopy

import pytest

from backend.research.contracts import digest
from backend.research.corpus_audit import propose
from backend.research.corpus_conference import build, load_package, verify_catalog
from backend.research.corpus_detection import observable
from backend.research.corpus_detection_v2 import generate_detection_v2
from backend.research.corpus_history import EXTENDED_SCENARIOS, generate_history_v2
from backend.research.corpus_lifecycle_v2 import SPECS, generate_lifecycle_v2
from backend.research.db import ResearchError
from backend.services.experiment_outputs import write_json_once


@pytest.fixture(scope="module")
def pilot():
    return generate_detection_v2("pilot")


def test_v2_pilot_identity_and_feature_lineage(pilot):
    rows, entries = pilot
    assert (rows, entries) == generate_detection_v2("pilot")
    assert len(rows) == len({row["id"] for row in rows}) == 2000
    assert Counter(row["annotation"]["label"] for row in rows) == {"positive": 600, "negative": 1400}
    assert len({entry["language"] for entry in entries}) == 16
    parents = {row["id"] for row in rows}
    for row, entry in zip(rows, entries, strict=True):
        assert entry["feature_lineage"]["vector_digest"] == digest(row["features"]["values"])
        if entry["parent_sample_id"]:
            assert entry["parent_sample_id"] in parents
    observed = ("sgsim_local_9Xg0", "config/example.ini", "key=sgsim_local_9Xg0", False)
    contexts = [{"observables": observed, "truth": truth} for truth in ("positive", "negative")]
    assert observable(*contexts[0]["observables"]) == observable(*contexts[1]["observables"])


def test_v2_exact_vectors_and_transitive_recipe_groups_are_isolated(pilot):
    rows, entries = deepcopy(pilot)
    rows[-1]["features"] = deepcopy(rows[0]["features"])
    entries[-2]["near_duplicate_group"] = entries[10]["near_duplicate_group"]
    membership, audit = propose("SG-Detection", rows, entries, enhanced=True)
    for a, b in ((rows[0], rows[-1]), (rows[-2], rows[10])):
        assert membership[a["id"]] == membership[b["id"]]
    assert all(set(part["labels"]) == {"positive", "negative"} for part in audit["partitions"].values())
    with pytest.raises(ResearchError, match="one-to-one"):
        propose("SG-Detection", rows, entries[:-1], enhanced=True)


def test_v2_git_oracle_distinguishes_binary_split_encoded_and_mutations(tmp_path):
    rows, truth, repos = generate_history_v2(tmp_path, smoke=True)
    assert len(repos) == len(EXTENDED_SCENARIOS) == 16
    assert all(repo["tracked_paths"] > 0 for repo in repos)
    joined = {row["id"]: row for row in rows}
    indexed = {scenario: [entry for entry in truth
                         if entry["scenario_family"] == scenario and "reachable_history" in entry]
               for scenario in EXTENDED_SCENARIOS}
    assert not indexed["clean"]
    for scenario in ("binary", "split"):
        entry = indexed[scenario][0]
        assert entry["reachable_history"] and entry["expected"]["current_source"]
        assert joined[entry["id"]]["annotation"]["label"] == "excluded"
    assert indexed["encoded"][0]["coverage"] == "encoded_opt_in"
    assert indexed["encoded"][0]["evaluation_eligible"]
    assert indexed["removed"][0]["removed_from_current_location"]
    moved = indexed["moved"]
    assert len({entry["file_id"] for entry in moved}) == 2
    assert len({entry["credential_id"] for entry in moved}) == 1
    assert indexed["shallow"][0]["structural_observation"]["occurrence_available"] is False
    assert not list(tmp_path.iterdir())


def test_v2_lifecycle_stream_truth_is_separate_and_temporal_cases_are_verified():
    rows, oracle, streams = generate_lifecycle_v2(per_scenario=2)
    assert (rows, oracle, streams) == generate_lifecycle_v2(per_scenario=2)
    assert len(rows) == 2 * len(SPECS)
    by_name = {item["scenario_name"]: item for item in oracle}
    assert by_name["invalid"]["issuer_facts"]["issuer_state"] == "invalid"
    assert by_name["timeout"]["issuer_facts"]["issuer_state"] == "revoked"
    assert by_name["deletion_active"]["issuer_facts"]["issuer_state"] == "active"
    assert by_name["recovery"]["expected_checkpoint_decisions"] == ["hold", "complete"]
    assert by_name["later_unsupported"]["expected_checkpoint_decisions"] == ["complete", "hold"]
    for name, field in (("duplicate", "duplicate_deliveries"), ("stale", "stale_deliveries"),
                        ("out_of_order", "out_of_order"), ("integrity_failure", "integrity_failures"),
                        ("contradictory", "conflicting_recent_original_states")):
        assert by_name[name]["structural_stream_checks"][field]
    for sidecar, observed in zip(oracle, streams, strict=True):
        assert sidecar["stream_digest"] == digest(observed)
        assert set(observed) == {"id", "credential_id", "replacement_id", "stream_id",
                                 "observations_by_arrival", "checkpoints"}
        assert all(set(item) == {"at", "arrival_count"} for item in observed["checkpoints"])


def test_v2_build_reopens_catalog_and_rejects_tampered_membership(tmp_path):
    result = build(tmp_path, "pilot", ("SG-Detection",))
    assert result["database"]["catalog_bytes"] > 0
    assert result["database"]["imports"]["SG-Detection"]["version"] == 2
    assert result["database"]["scored_runs"] == result["database"]["frozen_splits"] == 0
    assert result["quality"]["SG-Detection"]["statistics"]["entropy"]["positive"]["n"] == 600
    verified, _ = load_package(tmp_path)
    verify_catalog(tmp_path / "development" / "research-v2.sqlite3", verified)
    proposal = tmp_path / "development" / "sg-detection-proposal.json"
    with pytest.raises(FileExistsError):
        write_json_once(proposal, {})
    proposal.write_text("{}", encoding="utf-8")
    with pytest.raises(ResearchError, match="proposal checksum"):
        load_package(tmp_path)
