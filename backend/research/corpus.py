"""Generate, verify, import and document the version-one RE-03 corpora."""

import argparse
from pathlib import Path
import platform
import sqlite3
from time import perf_counter

from backend.services.experiment_outputs import new_run_directory, write_json_once

from .contracts import digest
from .corpus_audit import audit_detection, distribution, propose, summarize
from .corpus_detection import generate_detection
from .corpus_history import SCENARIOS, generate_history, git, materialize_history
from .corpus_identity import ORACLE, SEED, VERSION, identity, source_digest
from .corpus_lifecycle import generate_lifecycle
from .db import ResearchError, connect
from .ingest import import_samples, register, validate
from .partition import require_training_ready

FAMILIES = ("SG-Detection", "SG-History", "SG-Lifecycle")
FILENAMES = dict(zip(FAMILIES, ("sg-detection", "sg-history", "sg-lifecycle"), strict=True))
POLICY = {
    "version": VERSION, "seed": SEED, "source": "synthetic", "purpose": "research",
    "oracle": ORACLE, "external_validation": "none", "approved_scope": "local synthetic fixtures",
    "cases": {"detection_per_family": 200, "history_per_scenario": 10,
              "lifecycle_groups": 50, "lifecycle_per_group": 20},
    "source_storage": "source values transient; replay emits local inert Git fixtures on request",
    "acceptance": "HOLD", "independent_custodian": None,
}


def checked_error(function, expected):
    try:
        function()
    except ResearchError as error:
        if expected not in str(error):
            raise
    else:
        raise ResearchError("Expected research guard did not fire")


def registration(family):
    return {"family": family, "version": VERSION, "source": "synthetic", "purpose": "research",
            "source_id": identity("corpus registration", family), "policy_hash": digest(POLICY)}


def check_ingestion(run, rows):
    with connect(run / "transaction-check.sqlite3") as db:
        register(db, registration(FAMILIES[0]))
        checked_error(lambda: import_samples(db, FAMILIES[0], VERSION, [rows[0], rows[0]]), "duplicate")
        empty = validate(db, FAMILIES[0], VERSION, verify=True)
        tables = ("samples", "repository_groups", "feature_vectors", "annotations", "imports")
        if empty["checksum"] or any(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables):
            raise ResearchError("Duplicate import left partial rows")
        malformed = {**rows[0], "id": "invalid"}
        checked_error(lambda: import_samples(db, FAMILIES[0], VERSION, [rows[0], malformed]), "Invalid Sample")
        if any(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables):
            raise ResearchError("Invalid row import left partial rows")
        import_samples(db, FAMILIES[0], VERSION, rows[:1])
        if validate(db, FAMILIES[0], VERSION, verify=True)["sample_count"] != 1:
            raise ResearchError("Retry after rejected import failed")
    return {"duplicate_rejected": True, "invalid_schema_rejected": True,
            "empty_after_rejections": True, "valid_retry_verified": True, "catalog": "transaction-check.sqlite3"}


def build(run):
    custody = run / "custodian-handoff"
    custody.mkdir(mode=0o700)
    write_json_once(run / "generation-policy.json", POLICY)
    started = perf_counter()
    code = source_digest(sorted(Path(__file__).parent.glob("corpus*.py")))
    detection, detection_truth = generate_detection(POLICY["cases"]["detection_per_family"])
    history, history_truth, repos = generate_history(run, POLICY["cases"]["history_per_scenario"])
    lifecycle, lifecycle_truth = generate_lifecycle(POLICY["cases"]["lifecycle_groups"],
                                                    POLICY["cases"]["lifecycle_per_group"])
    corpora = ((detection, detection_truth), (history, history_truth), (lifecycle, lifecycle_truth))
    transaction = check_ingestion(run, detection)
    manifest, distributions, partitions, ingested = {}, {}, {}, {}
    membership = {}
    with connect(custody / "research-v1.sqlite3") as db:
        for family, (rows, evidence) in zip(FAMILIES, corpora, strict=True):
            for row, entry in zip(rows, evidence, strict=True):
                for field in ("repo_group", "credential_id", "credential_family", "fixture_family", "location_id"):
                    entry[field] = row[field]
            manifest[family] = summarize(family, rows, evidence)
            membership[family], partitions[family] = propose(family, rows, evidence)
            mark = perf_counter()
            register(db, registration(family))
            import_samples(db, family, VERSION, rows)
            seconds = round(perf_counter() - mark, 4)
            confirmed = validate(db, family, VERSION, verify=True)
            if confirmed["sample_count"] != len(rows) or confirmed["missing_required_labels"]:
                raise ResearchError("Imported corpus counts or class coverage disagree with input")
            checked_error(lambda: import_samples(db, family, VERSION, rows[:1]), "already imported")
            ingested[family] = {**confirmed, "register_and_import_seconds": seconds, "checksum_verified": True}
        frozen = db.execute("SELECT count(*) FROM splits").fetchone()[0]
        capacity = db.execute("SELECT count(*) FROM datasets WHERE purpose='capacity'").fetchone()[0]
        experiments = db.execute("SELECT count(*) FROM runs").fetchone()[0]
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        checked_error(lambda: require_training_ready(db, FAMILIES[0], VERSION, 1), "frozen split")
        if frozen or capacity or experiments or integrity != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ResearchError("Unexpected corpus catalog state")
    with connect(custody / "research-v1.sqlite3") as db:
        for family in FAMILIES:
            if validate(db, family, VERSION, verify=True)["checksum"] != ingested[family]["checksum"]:
                raise ResearchError("Persisted corpus checksum differs")

    distributions["SG-Detection"] = audit_detection(detection, detection_truth, membership["SG-Detection"])
    distributions["SG-History"] = {
        "repositories_by_scenario": distribution(repos, lambda entry: entry["scenario_family"]),
        "planted_occurrences": sum(item["planted_occurrences"] for item in repos),
        "unique_planted_credentials": len({row["credential_id"] for row in history if row["annotation"]["label"] != "clean"}),
        "unique_reachable_credentials": len({row["credential_id"] for row in history if row["annotation"]["label"] == "exposed"}),
        "scope_counts": distribution(history, lambda row: row["history"]["scope"]),
        "incomplete_repositories": sum(item["shallow"] for item in repos),
        "clean_repositories": sum(item["scenario_family"] == "clean" for item in repos),
        "current_source_planted_occurrences": sum(item["expected"].get("current_source") is True for item in history_truth),
    }
    distributions["SG-Lifecycle"] = {
        field: distribution(lifecycle_truth, lambda entry: str(entry["structural_observation"][field]))
        for field in ("issuer_status", "expected_validation", "expected_rotation", "issuer_rotated",
                      "linked_correctly", "consumers_migrated", "audit_complete", "consumer_count")
    }
    distributions["SG-Lifecycle"]["access"] = distribution(lifecycle_truth, lambda entry: entry["validation_access"])
    distributions["SG-Lifecycle"]["faults"] = distribution(lifecycle_truth, lambda entry: entry["fault"] or "none")
    for family, (rows, evidence) in zip(FAMILIES, corpora, strict=True):
        stem = FILENAMES[family]
        write_json_once(custody / f"{stem}-manifest.json", {"registration": registration(family), "samples": rows})
        write_json_once(custody / f"{stem}-provenance.json", evidence)
        manifest[family].update({"dataset_version": VERSION, "contract_version": 1, "dataset_checksum": ingested[family]["checksum"],
                                 "manifest": f"custodian-handoff/{stem}-manifest.json",
                                 "provenance": f"custodian-handoff/{stem}-provenance.json"})
    write_json_once(custody / "history-repositories.json", repos)
    write_json_once(custody / "partition-membership-proposal.json", membership)
    write_json_once(custody / "handoff-status.json",
                    {"status": "HOLD", "custodian": None, "local_access_isolation_verified": False,
                     "approved_for_development": False, "reviewed_labels": 0, "independent_test_executions": 0,
                     "history_fixture_manifest_digest": digest(repos), "final_split_frozen": False})
    summary = {
        "milestone": "RE-03", "generation_policy_digest": digest(POLICY), "generator_source_digest": code,
        "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                        "git": git(run, "--version").strip()},
        "manifests": manifest, "quality_audit": distributions, "partition_proposals": partitions,
        "database_ingestion": ingested, "transaction_verification": transaction,
        "catalog": {"capacity_datasets": capacity, "frozen_splits": frozen, "registered_experiments": experiments,
                    "sqlite_integrity_check": integrity, "foreign_key_violations": 0, "training_gate_closed": True},
        "oracle": {"review_status": "synthetic author oracle; structural checks passed",
                   "detection_source_rows": len(detection), "git_repositories": len(repos),
                   "lifecycle_instances": len(lifecycle), "independent_reviews": 0, "evaluated_system_predictions": 0},
        "runtime_seconds": round(perf_counter() - started, 3),
    }
    write_json_once(run / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", choices=SCENARIOS, help="Replay one controlled Git fixture locally")
    parser.add_argument("--variant", type=int, choices=range(10), default=0)
    args = parser.parse_args()
    run = new_run_directory("re03-fixture" if args.fixture else "re03-corpus")
    print(f"Evidence directory {run}", flush=True)
    try:
        if args.fixture:
            _, records, fixture = materialize_history(run, args.fixture, args.variant, retain=True)
            write_json_once(run / "expected-and-verified.json", {"fixture": fixture, "occurrences": records})
        else:
            build(run)
    except (ResearchError, OSError, ValueError, sqlite3.Error) as error:
        write_json_once(run / "failure.json", {"type": type(error).__name__})
        raise


if __name__ == "__main__":
    main()
