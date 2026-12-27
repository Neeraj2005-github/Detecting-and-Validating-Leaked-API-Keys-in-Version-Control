"""Build and verify the version-two RE-03 development corpus, with no scoring."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sqlite3
from statistics import correlation, mean, median, pstdev, quantiles
import subprocess
from time import perf_counter

from backend.services.experiment_outputs import new_run_directory, write_json_once

from .contracts import digest
from .corpus import FAMILIES, FILENAMES, checked_error
from .corpus_audit import audit_detection, distribution, propose, summarize
from .corpus_detection_v2 import ALL_NEGATIVES, CREDENTIALS, V2_SYNTAX, generate_detection_v2
from .corpus_history import EXTENDED_SCENARIOS, generate_history_v2, git, materialize_history
from .corpus_identity import ORACLE, SEED, identity, source_digest
from .corpus_lifecycle_v2 import FRESH_SECONDS, SPECS, generate_lifecycle_v2
from .db import ResearchError, connect
from .features import FEATURE_NAMES
from .ingest import import_samples, register, validate
from .partition import require_training_ready

VERSION = 2
REPO = Path(__file__).resolve().parents[2]
POLICY = {
    "milestone": "RE-03", "generator_version": VERSION, "dataset_version": VERSION, "seed": SEED,
    "source": "synthetic", "purpose": "research", "cohort": "development", "contract": 1, "oracle": ORACLE,
    "credential_representations": CREDENTIALS, "syntax": tuple((name, ext) for name, ext, _ in V2_SYNTAX),
    "negative_kinds": ALL_NEGATIVES, "history_scenarios": EXTENDED_SCENARIOS,
    "lifecycle_scenarios": tuple(spec[0] for spec in SPECS), "freshness_window_seconds": FRESH_SECONDS,
    "expected_development_counts": {"pilot_candidates": 2000, "expanded_candidates": 10000,
                                    "history_repositories": 100, "lifecycle_instances": 1000},
    "independent_acceptance": "HOLD", "proposed_custodian": "Kanajam Sai Varshith",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def project_git(*arguments):
    return subprocess.check_output(["git", "--no-optional-locks", *arguments], cwd=REPO, text=True).strip()


def stats_detection(rows, evidence, membership):
    report = audit_detection(rows, evidence, membership)
    report["representation_by_role"] = {
        label: distribution((entry for row, entry in zip(rows, evidence, strict=True)
                             if row["annotation"]["label"] == label),
                            lambda entry: entry["credential_representation"] or "benign_only")
        for label in ("positive", "negative")
    }
    labels = [int(row["annotation"]["label"] == "positive") for row in rows]
    statistics = {}
    for field in FEATURE_NAMES:
        values = [row["features"]["values"][field] for row in rows]
        statistics[field] = {"point_biserial": correlation(values, labels) if min(values) != max(values) else None}
        for target, name in ((0, "negative"), (1, "positive")):
            cohort = [value for value, label in zip(values, labels, strict=True) if label == target]
            first, _, third = quantiles(cohort, n=4, method="inclusive")
            statistics[field][name] = {
                "n": len(cohort), "mean": mean(cohort), "median": median(cohort), "population_sd": pstdev(cohort),
                "q1": first, "q3": third, "min": min(cohort), "max": max(cohort),
                "missing": 0, "invalid": 0,
            }
    report.update({"statistics": statistics, "complete_annotations": len(rows), "missing_feature_values": 0,
                   "invalid_feature_values": 0, "feature_schema": 1,
                   "repository_records": distribution(Counter(row["repo_group"] for row in rows).values(), str)})
    if report["exact_feature_groups_across_proposed_partitions"] != 0:
        raise ResearchError("Exact observable vectors cross a development proposal boundary")
    return report


def eligibility_statistics(rows, evidence, repositories, streams):
    if repositories is not None:
        output = {
            "repositories_by_scenario": distribution(repositories, lambda item: item["scenario_family"]),
            "workload_strata": distribution(repositories, lambda item: item["workload_stratum"]),
            "planted_occurrences": sum(item["planted_occurrences"] for item in repositories),
            "unique_planted_credentials": len({row["credential_id"] for row in rows if row["annotation"]["label"] != "clean"}),
            "unique_eligible_credentials": len({row["credential_id"] for row in rows if row["annotation"]["label"] == "exposed"}),
            "reachable_planted_occurrences": sum(item.get("reachable_history", False) for item in evidence),
            "current_source_placements": sum(item["expected"].get("current_source", False) for item in evidence),
            "excluded_by_surface": distribution((item for item in evidence if item["exclusion_reason"]),
                                                lambda item: item["exclusion_reason"]),
            "clean_repository_controls": sum(item["scenario_family"] == "clean" for item in repositories),
            "eligible_public_controls": sum(row["annotation"]["label"] == "clean" for row in rows),
        }
        for key in ("reachable_commit_count", "tracked_paths", "checkout_bytes"):
            values = [item[key] for item in repositories]
            output[key] = {"min": min(values), "median": median(values), "max": max(values)}
        return output
    return {
        "lifecycle_scenarios": distribution(evidence, lambda item: item["scenario_family"] + " " + item["scenario_name"]),
        "issuer_states": distribution(evidence, lambda item: item["issuer_facts"]["issuer_state"]),
        "validation_access": distribution(evidence, lambda item: item["access"]),
        "unique_traces": len({item["stream_digest"] for item in evidence}),
        "trace_profiles": len({digest([(event["producer"], event["evidence_type"], event["value"])
                                       for event in stream["observations_by_arrival"]]) for stream in streams}),
        "evidence_deliveries": sum(len(stream["observations_by_arrival"]) for stream in streams),
        "checkpoint_expectations": distribution(
            (value for item in evidence for value in item["expected_checkpoint_decisions"]), str),
        "checkpoint_count": sum(len(item["expected_checkpoint_decisions"]) for item in evidence),
        "recovery_sequences": sum(item["expected_checkpoint_decisions"] == ["hold", "complete"] for item in evidence),
        "withdrawal_sequences": sum(item["expected_checkpoint_decisions"] == ["complete", "hold"] for item in evidence),
        "repeated_executions": 0,
    }


def registration(family, profile):
    return {"family": family, "version": VERSION, "source": "synthetic", "purpose": "research",
            "source_id": identity("RE03 development v2", profile, family), "policy_hash": digest([POLICY, profile])}


def create_catalog(path, corpora):
    values = {}
    with connect(path) as db:
        for family, payload in corpora.items():
            reg, rows = payload["registration"], payload["samples"]
            start = perf_counter()
            register(db, reg)
            import_samples(db, family, VERSION, rows)
            confirmation = validate(db, family, VERSION, verify=True)
            values[family] = {**confirmation, "stage_seconds": round(perf_counter() - start, 4)}
        for table in ("runs", "splits"):
            if db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]:
                raise ResearchError("Development package contains scored runs or frozen splits")
        if db.execute("SELECT count(*) FROM datasets WHERE purpose='capacity'").fetchone()[0]:
            raise ResearchError("Unexpected capacity registration")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ResearchError("Development catalog integrity failed")
        if "SG-Detection" in corpora:
            checked_error(lambda: require_training_ready(db, "SG-Detection", VERSION, 1), "frozen split")
    with connect(path) as db:
        for family, value in values.items():
            if validate(db, family, VERSION, verify=True)["checksum"] != value["checksum"]:
                raise ResearchError("Persisted checksum verification failed")
    return {"catalog_bytes": path.stat().st_size, "imports": values, "sqlite_integrity": "ok",
            "external_datasets": 0, "capacity_datasets": 0, "scored_runs": 0, "frozen_splits": 0}


def build(run, profile, selected):
    package = run / "development"
    package.mkdir(mode=0o700)
    start = perf_counter()
    metadata = {
        "policy": POLICY, "profile": profile, "configuration_hash": digest([POLICY, profile, selected]),
        "git_commit": project_git("rev-parse", "HEAD"),
        "git_dirty": bool(project_git("status", "--porcelain=v1")),
        "generator_source_digest": source_digest(sorted(REPO.glob("backend/research/corpus*.py"))),
        "generated_utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
        "git": git(run, "--version").strip(), "sqlite": sqlite3.sqlite_version, "families": selected,
    }
    write_json_once(run / "generation.json", metadata)
    audit, splits, manifests, corpora, hashes = {}, {}, {}, {}, {}
    for family in selected:
        repos = streams = None
        if family == "SG-Detection":
            rows, evidence = generate_detection_v2(profile)
        elif family == "SG-History":
            rows, evidence, repos = generate_history_v2(run)
            write_json_once(package / "git-fixtures.json", repos)
            hashes["git-fixtures.json"] = digest(repos)
        else:
            rows, evidence, streams = generate_lifecycle_v2()
            write_json_once(package / "observed-lifecycle-streams.json", streams)
            hashes["observed-lifecycle-streams.json"] = digest(streams)
        for row, entry in zip(rows, evidence, strict=True):
            for field in ("repo_group", "credential_id", "credential_family", "fixture_family", "location_id"):
                entry[field] = row[field]
            entry.update({"source_classification": "synthetic_development", "annotation_status": "author_oracle_structural_only"})
        membership, splits[family] = propose(family, rows, evidence, enhanced=True)
        splits[family]["test_meaning"] = "development rehearsal candidate; independent reserve absent"
        if family == "SG-Detection":
            audit[family] = stats_detection(rows, evidence, membership)
            export = [{"id": row["id"], "feature_schema": row["features"]["schema_version"],
                       "values": row["features"]["values"]} for row in rows]
            write_json_once(package / "numeric-features.json", export)
            hashes["numeric-features.json"] = digest(export)
        else:
            audit[family] = eligibility_statistics(rows, evidence, repos, streams)
        payload = {"registration": registration(family, profile), "samples": rows}
        corpora[family] = payload
        files = {f"{FILENAMES[family]}-manifest.json": payload, f"{FILENAMES[family]}-provenance.json": evidence,
                 f"{FILENAMES[family]}-proposal.json": membership}
        for leaf, content in files.items():
            write_json_once(package / leaf, content)
            hashes[leaf] = digest(content)
        manifests[family] = {**summarize(family, rows, evidence), "files": list(files)}
    database = create_catalog(package / "research-v2.sqlite3", corpora)
    result = {"generation": metadata, "manifests": manifests, "partition_proposals": splits, "quality": audit,
              "database": database, "artifact_checksums": hashes, "wall_seconds": round(perf_counter() - start, 3),
              "independent_label_reviews": 0, "independent_evaluations": 0}
    write_json_once(run / "summary.json", result)
    return result


def load_package(run):
    result = read_json(run / "summary.json")
    package = run / "development"
    corpora = {}
    for family, manifest in result["manifests"].items():
        filenames = [f"{FILENAMES[family]}-{part}.json" for part in ("manifest", "provenance", "proposal")]
        payload, evidence, stored = [read_json(package / name) for name in filenames]
        if payload["registration"] != registration(family, result["generation"]["profile"]):
            raise ResearchError("Unexpected development registration or corpus policy")
        rows = payload["samples"]
        if digest(rows) != manifest["row_manifest_digest"] or digest(evidence) != manifest["provenance_digest"]:
            raise ResearchError("Development provenance or manifest mismatch")
        recomputed, _ = propose(family, rows, evidence, enhanced=True)
        if stored != recomputed:
            raise ResearchError("Development proposal checksum or grouping failed")
        corpora[family] = payload
    for name, checksum in result["artifact_checksums"].items():
        if Path(name).name != name or digest(read_json(package / name)) != checksum:
            raise ResearchError("Development output checksum mismatch")
    return result, corpora


def verify_catalog(path, result):
    if not path.is_file():
        raise ResearchError("Development catalog is missing")
    with connect(path) as db:
        for family, import_record in result["database"]["imports"].items():
            if validate(db, family, VERSION, verify=True)["checksum"] != import_record["checksum"]:
                raise ResearchError("Catalog import hash differs from build evidence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    generate = operations.add_parser("build", help="Generate, audit and register development datasets")
    generate.add_argument("--profile", choices=("pilot", "expanded"), default="expanded")
    generate.add_argument("--family", choices=FAMILIES, action="append")
    for name in ("inventory", "validate", "import-approved"):
        operations.add_parser(name).add_argument("run", type=Path)
    fixture = operations.add_parser("fixture")
    fixture.add_argument("scenario", choices=EXTENDED_SCENARIOS)
    fixture.add_argument("variant", type=int, choices=range(7))
    args = parser.parse_args()
    if args.operation == "inventory":
        summary = read_json(args.run / "summary.json")
        print(json.dumps({"manifests": summary["manifests"], "database": summary["database"],
                          "independent_evaluations": summary["independent_evaluations"]}, indent=2))
        return
    if args.operation == "validate":
        summary, _ = load_package(args.run)
        verify_catalog(args.run / "development" / "research-v2.sqlite3", summary)
        print("Development manifest, checksums, partition grouping and catalog verified")
        return
    run = new_run_directory("re03-conference-" + args.operation)
    print(f"Evidence directory {run}", flush=True)
    if args.operation == "import-approved":
        summary, corpora = load_package(args.run)
        result = create_catalog(run / "research-v2.sqlite3", corpora)
        if any(item["checksum"] != summary["database"]["imports"][family]["checksum"]
               for family, item in result["imports"].items()):
            raise ResearchError("Reimport did not reproduce approved development checksums")
        write_json_once(run / "reimport.json", result)
    elif args.operation == "fixture":
        _, rows, repo = materialize_history(run, args.scenario, args.variant, retain=True, revision=2)
        write_json_once(run / "fixture.json", {"repository": repo, "ground_truth": rows})
    else:
        defaults = FAMILIES if args.profile == "expanded" else ("SG-Detection",)
        build(run, args.profile, tuple(dict.fromkeys(args.family or defaults)))


if __name__ == "__main__":
    main()
