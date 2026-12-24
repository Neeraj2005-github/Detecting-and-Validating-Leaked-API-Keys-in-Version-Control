import copy
import json
import sqlite3

import pytest

from backend.research.capacity import measure, oid, records, registration
from backend.research.db import ResearchError, connect
from backend.research.experiments import evidence, finish_run, register_model, start_run
from backend.research.features import extract_vector, registry
from backend.research.ingest import import_samples, register, validate
from backend.research.partition import development_rows, freeze, require_training_ready
from src.shd.cli import main
from src.shd.walker_api import BlobResponse
from src.shd.walker_db import _to_row
from src.shd.models import BlobRecord


def research_registration(family="SG-Detection", version=1):
    return dict(registration(version), purpose="research", family=family)


def research_rows():
    rows = list(records(12))
    for index, row in enumerate(rows):
        row["repo_group"] = oid(index // 2)
        row["fixture_family"] = oid(index // 2)
    return rows


def test_initialization_is_idempotent_and_rejects_operational_database(tmp_path):
    path = tmp_path / "research.sqlite3"
    for _ in range(2):
        with connect(path) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 1
            assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with sqlite3.connect(tmp_path / "app.sqlite3") as app:
        app.execute("CREATE TABLE findings (id INTEGER PRIMARY KEY)")
    before = (tmp_path / "app.sqlite3").read_bytes()
    with pytest.raises(ResearchError, match="Unrecognized"):
        with connect(tmp_path / "app.sqlite3"):
            pytest.fail("Operational schema was accepted")
    assert (tmp_path / "app.sqlite3").read_bytes() == before
    with sqlite3.connect(path) as research:
        research.execute("PRAGMA user_version=999")
    with pytest.raises(ResearchError, match="unsupported"):
        with connect(path):
            pytest.fail("Future schema version was accepted")


def test_import_rollback_validation_and_frozen_evidence(tmp_path):
    with connect(tmp_path / "research.sqlite3") as db:
        with pytest.raises(ResearchError, match="approval"):
            register(db, dict(research_registration(), source="sanitized"))
        assert db.execute("SELECT count(*) FROM datasets").fetchone()[0] == 0
        register(db, research_registration())
        row = research_rows()[0]
        with pytest.raises(ResearchError, match="Duplicate|duplicate"):
            import_samples(db, "SG-Detection", 1, [row, row])
        assert db.execute("SELECT count(*) FROM samples").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM repository_groups").fetchone()[0] == 0
        row["annotation"]["label"] = "active"
        with pytest.raises(ResearchError, match="outside"):
            import_samples(db, "SG-Detection", 1, [row])
        with pytest.raises(ResearchError, match="Invalid Sample"):
            import_samples(db, "SG-Detection", 1, [dict(row, plaintext="synthetic-do-not-store")])
        assert validate(db, "SG-Detection", 1)["status"] == "registered"
        record = import_samples(db, "SG-Detection", 1, research_rows())
        assert record["sample_count"] == 12
        with pytest.raises(ResearchError, match="already imported"):
            import_samples(db, "SG-Detection", 1, research_rows())
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM samples")
        with pytest.raises(sqlite3.IntegrityError, match="sealed"):
            db.execute("INSERT INTO repository_groups VALUES (?,?)", (record["id"], oid(999)))
        with pytest.raises(ResearchError, match="already registered"):
            register(db, research_registration())
        register(db, research_registration(version=2))
        assert validate(db, "SG-Detection", 2)["status"] == "registered"


def test_deterministic_import_and_group_disjoint_split(tmp_path):
    digests = []
    for index, rows in enumerate((research_rows(), research_rows()[::-1])):
        with connect(tmp_path / f"catalog{index}.sqlite3") as db:
            register(db, research_registration())
            imported = import_samples(db, "SG-Detection", 1, rows)
            frozen = freeze(db, "SG-Detection", 1, 1, 42)
            assert all(set(counts) == {"positive", "negative"} for counts in frozen["counts"].values())
            assert frozen["components"] == 6
            digests.append((imported["checksum"], frozen["split_hash"]))
            features, labels = development_rows(db, "SG-Detection", 1, 1, "validation")
            assert len(features) == len(labels) > 0
            assert all(len(row) == 14 for row in features)
            with pytest.raises(ResearchError, match="limited"):
                development_rows(db, "SG-Detection", 1, 1, "test")
    assert digests[0] == digests[1]


@pytest.mark.parametrize("relation", ["repo_group", "credential_id", "credential_family", "fixture_family"])
def test_manual_split_rejects_transitive_leakage(tmp_path, relation):
    rows = research_rows()
    rows[2][relation] = rows[0][relation]
    plan = {row["id"]: ("train", "validation", "test")[index // 4] for index, row in enumerate(rows)}
    plan[rows[2]["id"]] = plan[rows[3]["id"]] = "validation"
    with connect(tmp_path / "catalog.sqlite3") as db:
        register(db, research_registration())
        import_samples(db, "SG-Detection", 1, rows)
        with pytest.raises(ResearchError, match="cross partitions"):
            freeze(db, "SG-Detection", 1, 1, 42, plan)
        assert db.execute("SELECT count(*) FROM splits").fetchone()[0] == 0


@pytest.mark.parametrize("label", ["positive", "negative"])
def test_no_one_class_holdout(tmp_path, label):
    rows = research_rows()
    for row in rows[-4:]:
        row["annotation"]["label"] = label
    assignment = {row["id"]: ("train","validation","test")[i//4] for i,row in enumerate(rows)}
    with connect(tmp_path / "catalog.sqlite3") as db:
        register(db, research_registration())
        import_samples(db, "SG-Detection", 1, rows)
        with pytest.raises(ResearchError, match="test lacks"):
            freeze(db, "SG-Detection", 1, 1, 42, assignment)
        with pytest.raises(ResearchError, match="frozen split"):
            require_training_ready(db, "SG-Detection", 1, 1)


@pytest.mark.parametrize("family", ["SG-History", "SG-Lifecycle"])
def test_other_versioned_contracts(tmp_path, family):
    rows = research_rows()
    for index, row in enumerate(rows):
        row.pop("features")
        if family == "SG-History":
            row["annotation"]["label"] = "exposed" if index%2 else "clean"
            row["history"] = {"commit_oid": "a"*40, "line": index+1,
                              "scope": "deleted" if index%2 else "clean"}
        else:
            row["annotation"]["label"] = "active" if index%2 else "inactive"
            row["lifecycle"] = {"issuer_group": oid(index//2), "expected_rotation": "hold"}
    with connect(tmp_path / "catalog.sqlite3") as db:
        register(db, research_registration(family))
        import_samples(db, family, 1, rows)
        frozen = freeze(db, family, 1, 1, 42)
        assert sum(sum(counts.values()) for counts in frozen["counts"].values()) == 12


def test_feature_extractor_and_label_storage_are_isolated(tmp_path):
    transient = "inert-fixture-only"
    vector = extract_vector(transient, "config.ini", "TOKEN=" + transient)
    assert len(vector) == len(registry()) == 14 and transient not in json.dumps(vector)
    rows = research_rows()
    extracted = {meta["name"]: value for meta,value in zip(registry(),vector,strict=True)}
    rows[0]["features"]["values"] = extracted
    rows[1]["features"]["values"] = copy.deepcopy(extracted)
    with connect(tmp_path / "catalog.sqlite3") as db:
        register(db, research_registration())
        import_samples(db, "SG-Detection", 1, rows)
        stored = db.execute("SELECT DISTINCT vector FROM feature_vectors WHERE sample_id IN (?,?)",
                            (rows[0]["id"], rows[1]["id"])).fetchall()
        assert len(stored) == 1
        assert transient not in stored[0]["vector"]


def test_run_records_scoped_metrics_and_preserves_failure(tmp_path, capsys):
    path = tmp_path / "catalog.sqlite3"
    with connect(path) as db:
        register(db, research_registration())
        import_samples(db, "SG-Detection", 1, research_rows())
        freeze(db, "SG-Detection", 1, 1, 42)
        register_model(db, "SG-Detection", 1, {
            "id": oid(40), "kind": "logistic", "artifact_hash": "c"*64, "split_version": 1,
        })
        run = {"id": oid(41), "split_version": 1, "partition": "test", "task": "classification",
               "scanner_version": "a"*64, "config_hash": "b"*64, "git_commit": "d"*40,
               "git_dirty": False, "seed": 17, "model_id": oid(40)}
        start_run(db, "SG-Detection", 1, run)
        wrong = db.execute("SELECT sample_id FROM split_members WHERE partition='train'").fetchone()[0]
        with pytest.raises(ResearchError, match="off-partition"):
            finish_run(db, run["id"], {"status":"failed","reason":"scanner_error","wall_ms":1,
                                     "predictions":[{"sample_id":wrong,"decision":"positive"}]})
        test = db.execute("SELECT sample_id FROM split_members WHERE partition='test'").fetchall()
        report = finish_run(db, run["id"], {"status":"complete","wall_ms":2,
                             "predictions":[{"sample_id":r[0],"decision":"negative"} for r in test]})
        assert {m["name"]:m["value"] for m in report["metrics"]}["precision"] is None
        with pytest.raises(ResearchError, match="already finalized"):
            finish_run(db, run["id"], {"status":"complete","wall_ms":1})
        run["id"] = oid(42)
        start_run(db, "SG-Detection", 1, run)
        finish_run(db, run["id"], {"status":"timeout","reason":"timeout","wall_ms":5})
        assert evidence(db, run["id"])["status"] == "timeout"

    command = ["research", "--db", str(path), "export", run["id"]]
    exports = []
    for _ in range(2):
        assert main(command) == 0
        from pathlib import Path
        exports.append(Path(json.loads(capsys.readouterr().out)["evidence"]))
    assert exports[0] != exports[1]
    assert exports[0].read_bytes() == exports[1].read_bytes()


def test_capacity_integrity_small(tmp_path):
    result = measure(tmp_path / "capacity.sqlite3", 100)
    assert result["duplicate_rejected"]
    assert result["post_rejection_rows"] == 0
    assert result["integrity"] == "ok"


def test_operational_blob_never_stores_or_displays_source_text():
    record = BlobRecord(commit_hash="a", file_path="a.env", blob_content="PASSWORD=x",
                        commit_timestamp="2026-01-01T00:00:00Z", is_head=True)
    assert _to_row(record, "repo").blob_content == "[REDACTED]"
    assert BlobResponse.hide_legacy_source(record.blob_content) == "[REDACTED]"
