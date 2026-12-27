"""Reconcile registered development evidence and seal development-only partitions."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from random import Random
import re

from backend.services.experiment_outputs import new_run_directory, write_json_once

from .contracts import COVERAGE, EXCLUSIONS, digest
from .corpus import checked_error
from .corpus_audit import related_counts
from .corpus_conference import FILENAMES, load_package, project_git, read_json, verify_catalog
from .corpus_detection import benign_value, synthetic_value
from .corpus_detection_v2 import generate_detection_v2
from .corpus_identity import CATEGORIES, identity, rng_for
from .corpus_history import generate_history_v2
from .corpus_lifecycle_v2 import generate_lifecycle_v2
from .db import ResearchError, connect
from .features import VERSION as FEATURES_VERSION, validate_vector
from .ingest import import_samples, register, validate
from .lifecycle_re04 import STATES, coverage, version_three
from .partition import (
    DEVELOPMENT_PARTITIONS, GROUP_FIELDS, _components, freeze, require_training_ready, verify_frozen_split,
)

SEED = 13704
SPLIT_VERSION = 1
REGISTRY = Path(__file__).resolve().parents[2] / "docs/research-evaluation/re03/conference-evidence.json"


def source_registration(family, profile):
    evidence = read_json(REGISTRY)
    reference = evidence["database"] if profile == "expanded" else evidence["pilot"]["catalog"]
    run = Path(evidence["artifact_root"] if profile == "expanded" else evidence["pilot"]["root"])
    summary, corpora = load_package(run)
    for name, receipt in summary["database"]["imports"].items():
        anchor = reference["imports"][name]
        if receipt["checksum"] != anchor["checksum"]:
            raise ResearchError("Source catalog checksum differs from the pinned RE-03 evidence")
    verify_catalog(run / "development" / "research-v2.sqlite3", summary)
    return (corpora if family is None else corpora[family]), summary, run / "development"


def check_provenance(rows, metadata):
    ids = {row["id"] for row in rows}
    entries = {entry["id"]: entry for entry in metadata}
    if len(ids) != len(rows) or len(entries) != len(metadata) or ids != entries.keys():
        raise ResearchError("Rows and provenance must have matching unique identities")
    if any(not entry.get("near_duplicate_group") for entry in entries.values()):
        raise ResearchError("Missing related-group provenance")
    return entries


def reconcile_detection(rows, metadata):
    entries = check_provenance(rows, metadata)
    missing_labels = missing_features = invalid_features = 0
    proof_vectors = Counter()
    for row in rows:
        label = row.get("annotation", {}).get("label")
        missing_labels += label is None
        item = row.get("features")
        if item is None:
            missing_features += 1
            continue
        values = item["values"]
        try:
            validate_vector(values)
        except ResearchError:
            invalid_features += 1
            continue
        entry = entries[row["id"]]
        expected = {"issuer_fixture": "positive", "public_data": "negative"}[entry["source_role"]]
        proof = entry["feature_lineage"]
        if (expected != label or item["schema_version"] != FEATURES_VERSION
                or proof["extractor_hash"] != item["extractor_hash"] or proof["vector_digest"] != digest(values)):
            raise ResearchError("Detection role or feature lineage mismatch")
        proof_vectors[digest(values)] += 1
    if missing_labels or missing_features or invalid_features:
        raise ResearchError("Detection records contain missing or invalid measurements")
    return {"rows": len(rows), "unique_candidate_ids": len(entries),
            "unique_credential_ids": len({row["credential_id"] for row in rows}),
            "repository_groups": len({row["repo_group"] for row in rows}),
            "generation_families": len({row["fixture_family"] for row in rows}),
            "labels": dict(Counter(row["annotation"]["label"] for row in rows)),
            "exact_record_duplicates": len(rows) - len({digest(row) for row in rows}),
            "missing_labels": missing_labels, "missing_features": missing_features,
            "invalid_features": invalid_features,
            "distinct_numeric_vectors": len(proof_vectors),
            "repeated_numeric_vectors": sum(count > 1 for count in proof_vectors.values()),
            "related_recipe_groups": related_counts(entry["near_duplicate_group"] for entry in metadata)}


def reconcile_history(rows, metadata, repositories):
    entries = check_provenance(rows, metadata)
    repo_ids = {repo["repo_group"] for repo in repositories}
    if len(repo_ids) != len(repositories) or repo_ids != {row["repo_group"] for row in rows}:
        raise ResearchError("Git fixture count or identity differs from evidence")
    planted, covered, exclusions = [], [], Counter()
    negative = 0
    for row in rows:
        entry = entries[row["id"]]
        label = row["annotation"]["label"]
        if (row["history"]["commit_oid"] != entry["commit_oid"]
                or row["history"]["line"] != entry["line"] or row["repo_group"] != entry["repo_group"]):
            raise ResearchError("Git occurrence coordinates disagree")
        if label == "clean":
            if entry["expected"] != {"public_control": True} or entry["structural_observation"] != entry["expected"]:
                raise ResearchError("Invalid labeled Git public control")
            negative += 1
            continue
        planted.append(entry)
        if label == "excluded":
            if not entry["exclusion_reason"] or entry["evaluation_eligible"]:
                raise ResearchError("Excluded historical occurrence has missing or contradictory scope")
            exclusions[entry["exclusion_reason"]] += 1
        else:
            if not entry["evaluation_eligible"] or not entry["reachable_history"] or entry["exclusion_reason"]:
                raise ResearchError("Supported historical occurrence lacks verified scope")
            covered.append(entry)
    if len(planted) != sum(repo["planted_occurrences"] for repo in repositories):
        raise ResearchError("Authored Git placement denominator disagrees")
    if negative != sum(repo["known_public_candidates"] for repo in repositories):
        raise ResearchError("Git public control denominator disagrees")

    def counts(items):
        reachable = [entry for entry in items if entry["reachable_history"]]
        current = [entry for entry in items if entry["expected"]["current_source"]]
        current_ids = {entry["credential_id"] for entry in current}
        return {"occurrences": len(items), "repository_groups": len({entry["repo_group"] for entry in items}),
                "unique_credentials": len({entry["credential_id"] for entry in items}),
                "reachable_occurrences": len(reachable),
                "current_source_occurrences": len(current), "current_source_credentials": len(current_ids),
                "reachable_history_only_occurrences": sum(not item["expected"]["current_source"] for item in reachable),
                "reachable_history_only_credentials": len({item["credential_id"] for item in reachable} - current_ids)}

    return {"repository_histories": len(repositories),
            "repositories_by_scenario": dict(Counter(repo["scenario_family"] for repo in repositories)),
            "planted": counts(planted), "supported": counts(covered), "exclusions": dict(exclusions),
            "labeled_public_controls": negative,
            "public_controls": {"source": "generated synthetic public build identifiers",
                                "third_party_inputs": 0, "fixtures_on_authorized_local_workspace": True},
            "unsupported_occurrences": len(planted) - len(covered)}


def template_shape(line, token):
    # Keep operators and delimiters but erase variable names, candidate text and spacing.
    prefix, suffix = line.split(token, 1)
    return re.sub(r"[a-zA-Z_0-9]+", "@", prefix + ":" + suffix).replace(" ", "").rstrip()


def check_cross_corpus(pilot, expanded, history_metadata, repos):
    cohorts = {}
    for profile, expected in (("pilot", pilot), ("expanded", expanded)):
        values, templates = set(), set()

        def observe(value, path, line, encoded):
            values.add(digest(value))
            templates.add(template_shape(line, value))

        rows, oracle = generate_detection_v2(profile, observe=observe)
        if rows != expected:
            raise ResearchError("Detection source replay differs from registered rows")
        cohorts[profile] = (values, templates, {entry["generation_family"] for entry in oracle},
                            {row["id"] for row in rows})
    pilot_values, pilot_templates, pilot_families, pilot_ids = cohorts["pilot"]
    values, shapes, families, ids = cohorts["expanded"]
    history_values, history_shapes = set(), set()
    details = {record["repo_group"]: record for record in repos}
    for entry in history_metadata:
        fixture = details[entry["repo_group"]]
        scenario, variant = fixture["scenario_family"], fixture["variant"]
        if "reachable_history" not in entry:
            value = benign_value(rng_for("history public candidate", scenario, variant), "high_entropy_nonsecret")[0]
            shape = "public_build_identifier=" + value
        else:
            candidates = [index for index in range(2)
                          if identity("history", "credential", (("v2", scenario, variant), index)) == entry["credential_id"]]
            if len(candidates) != 1:
                raise ResearchError("History credential identity cannot be independently resolved")
            value = synthetic_value(rng_for("history value", scenario, variant, candidates[0]),
                                    CATEGORIES[variant % len(CATEGORIES)])[0]
            shape = "value=" + value
        history_values.add(digest(value))
        history_shapes.add(template_shape(shape, value))
    exact = len(values & history_values)
    if exact:
        raise ResearchError("A history value overlaps the detection corpus")
    return {
        "pilot_expanded_sample_overlap": len(pilot_ids & ids),
        "pilot_expanded_exact_value_overlap": len(pilot_values & values),
        "pilot_expanded_recipe_family_overlap": len(pilot_families & families),
        "pilot_expanded_normalized_template_overlap": len(pilot_templates & shapes),
        "detection_history_exact_value_overlap": exact,
        "detection_history_generic_assignment_shape_overlap": len(shapes & history_shapes),
        "detection_history_sample_identity_overlap": len(ids & {entry["id"] for entry in history_metadata}),
        "independent_sample_overlap_status": "HOLD; separate custodian corpus absent",
        "values_or_value_fingerprints_published": False,
    }


def related_groups(rows, metadata):
    entries = check_provenance(rows, metadata)
    return {key: (entry["near_duplicate_group"], entry.get("paired_template")) for key, entry in entries.items()}


def plan_development(family, rows, metadata):
    by_id = check_provenance(rows, metadata)
    normalized = [{**row, "label": row["annotation"]["label"], "issuer_group": row.get("lifecycle", {}).get("issuer_group"),
                   "near_duplicate_group": by_id[row["id"]]["near_duplicate_group"],
                   "paired_template": by_id[row["id"]].get("paired_template"),
                   "numeric_vector": digest(validate_vector(row["features"]["values"])) if "features" in row else None}
                  for row in rows]
    groups = _components(normalized, GROUP_FIELDS + ("near_duplicate_group", "paired_template", "numeric_vector"))
    groups = [[row for row in group if row["label"] not in EXCLUSIONS] for group in groups]
    groups = [group for group in groups if group]
    if family == "SG-Lifecycle":
        required = set(STATES)

        def label(row):
            return by_id[row["id"]]["expected_checkpoint_validity"][-1]
    else:
        required = set(COVERAGE[family])

        def label(row):
            return row["label"]
    states = [{label(row) for row in group} for group in groups]
    rng = Random(SEED)
    preferred = list(range(len(groups)))
    rng.shuffle(preferred)
    selections = {part: [] for part in DEVELOPMENT_PARTITIONS}
    used = set()
    for state in sorted(required, key=lambda value: (sum(value in tags for tags in states), value)):
        for part in DEVELOPMENT_PARTITIONS:
            covered = set().union(*(states[index] for index in selections[part]))
            if state in covered:
                continue
            choices = [index for index in preferred if index not in used and state in states[index]]
            if not choices:
                raise ResearchError(f"Insufficient group-independent {state} coverage")
            chosen = min(choices, key=lambda index: (-len((states[index] & required) - covered), len(groups[index])))
            selections[part].append(chosen)
            used.add(chosen)
    target = sum(map(len, groups)) * 0.18
    size_validation = sum(len(groups[index]) for index in selections["validation"])
    for index in sorted((index for index in preferred if index not in used), key=lambda index: -len(groups[index])):
        proposed = size_validation + len(groups[index])
        if abs(proposed - target) < abs(size_validation - target):
            selections["validation"].append(index)
            size_validation = proposed
        else:
            selections["train"].append(index)
    return {row["id"]: part for part, selected in selections.items() for index in selected for row in groups[index]}


def partition_counts(rows, membership):
    values = {}
    for part in DEVELOPMENT_PARTITIONS:
        subset = [row for row in rows if membership.get(row["id"]) == part]
        values[part] = {"records": len(subset), "labels": dict(Counter(row["annotation"]["label"] for row in subset)),
                        "categories": dict(Counter(row["category"] for row in subset)),
                        "credential_ids": len({row["credential_id"] for row in subset}),
                        "repository_groups": len({row["repo_group"] for row in subset}),
                        "fixture_families": len({row["fixture_family"] for row in subset})}
    return values


def replay_history(run):
    payload, _, package = source_registration("SG-History", "expanded")
    rows, oracle, repositories = generate_history_v2(run)
    for row, entry in zip(rows, oracle, strict=True):
        for field in ("repo_group", "credential_id", "credential_family", "fixture_family", "location_id"):
            entry[field] = row[field]
        entry.update(source_classification="synthetic_development", annotation_status="author_oracle_structural_only")
    if (rows != payload["samples"] or oracle != read_json(package / "sg-history-provenance.json")
            or repositories != read_json(package / "git-fixtures.json")):
        raise ResearchError("Git replay differs from the pinned RE-03 history evidence")
    write_json_once(run / "oracle-replay.json", {
        "rows_checked": len(rows), "matched_authored_oracle_rows": len(oracle),
        "repositories_processed": len(repositories), "repository_digest": digest(repositories),
        "rows_digest": digest(rows), "provenance_digest": digest(oracle),
        "detector_predictions_used": 0, "independent_human_reviews": 0,
    })


def run_re04(run, replay):
    previous = read_json(replay)
    corpora, source, package = source_registration(None, "expanded")
    pilot, pilot_source, pilot_package = source_registration("SG-Detection", "pilot")
    evidence = {family: read_json(package / f"{stem}-provenance.json") for family, stem in FILENAMES.items()}
    samples = {family: payload["samples"] for family, payload in corpora.items()}
    repositories = read_json(package / "git-fixtures.json")
    old_streams = read_json(package / "observed-lifecycle-streams.json")
    if (previous["repository_digest"] != digest(repositories)
            or previous["rows_digest"] != digest(samples["SG-History"])
            or previous["provenance_digest"] != digest(evidence["SG-History"])):
        raise ResearchError("Git structural replay does not match the pinned history corpus")

    original_lifecycle = samples["SG-Lifecycle"]
    legacy_labels = dict(Counter(row["annotation"]["label"] for row in original_lifecycle))
    prior = read_json(package / "sg-lifecycle-proposal.json")
    rehearsal = dict(Counter(row["annotation"]["label"] for row in original_lifecycle if prior[row["id"]] == "test"))
    old_rows, old_metadata, replayed_streams = generate_lifecycle_v2()
    if old_rows != original_lifecycle or replayed_streams != old_streams or any(
            any(item[field] != value for field, value in replayed.items())
            for item, replayed in zip(evidence["SG-Lifecycle"], old_metadata, strict=True)):
        raise ResearchError("RE-03 issuer replay does not match the registered corpus")

    lifecycle, oracle, streams = version_three(original_lifecycle, evidence["SG-Lifecycle"], old_streams)
    ledger = {
        "SG-Detection": {"pilot": reconcile_detection(pilot["samples"], read_json(pilot_package / "sg-detection-provenance.json")),
                         "expanded": reconcile_detection(samples["SG-Detection"], evidence["SG-Detection"]),
                         "pilot_version": pilot["registration"]["version"],
                         "expanded_version": corpora["SG-Detection"]["registration"]["version"],
                         "pilot_separate_catalog": True},
        "SG-History": reconcile_history(samples["SG-History"], evidence["SG-History"], repositories),
        "SG-Lifecycle": {"v2_catalog_labels": legacy_labels, "v2_rehearsal_labels": rehearsal,
                         "v2_checkpoints": sum(len(stream["checkpoints"]) for stream in old_streams),
                         "v3": coverage(lifecycle, oracle)["all"], "v3_streams": len({item["stream_digest"] for item in oracle}),
                         "v3_distinct_originals": len({row["credential_id"] for row in lifecycle}),
                         "old_streams_preserved": True, "issuer_replayed_records": len(old_rows)},
        "cross_corpus": check_cross_corpus(pilot["samples"], samples["SG-Detection"], evidence["SG-History"], repositories),
        "automated_git_replay": previous, "human_annotations": 0,
        "pilot_catalog_checksum": pilot_source["database"]["imports"]["SG-Detection"]["checksum"],
    }
    samples["SG-Lifecycle"], evidence["SG-Lifecycle"] = lifecycle, oracle
    lifecycle_policy = {"scope": "development only", "oracle_digest": digest(oracle), "streams_digest": digest(streams),
                        "source_catalog": source["database"]["imports"]["SG-Lifecycle"]["checksum"]}
    registrations = {family: payload["registration"] for family, payload in corpora.items()}
    registrations["SG-Lifecycle"] = {"family": "SG-Lifecycle", "version": 3, "source": "synthetic",
                                    "source_id": identity("RE04 lifecycle development"), "policy_hash": digest(lifecycle_policy)}
    write_json_once(run / "lifecycle-manifest.json", {"registration": registrations["SG-Lifecycle"], "samples": lifecycle})
    write_json_once(run / "lifecycle-oracle.json", oracle)
    write_json_once(run / "lifecycle-observations.json", streams)
    write_json_once(run / "lifecycle-policy.json", lifecycle_policy)
    db_path = run / "development.sqlite3"
    frozen = {}
    with connect(db_path) as db:
        for family, rows in samples.items():
            reg = registrations[family]
            version = reg["version"]
            register(db, reg)
            receipt = import_samples(db, family, version, rows)
            if version == 2 and receipt["checksum"] != source["database"]["imports"][family]["checksum"]:
                raise ResearchError("Development reimport changed a registered version")
            membership = plan_development(family, rows, evidence[family])
            result = freeze(db, family, version, SPLIT_VERSION, SEED, membership,
                            development_groups=related_groups(rows, evidence[family]))
            parts = partition_counts(rows, membership)
            if family == "SG-Lifecycle":
                states = coverage(rows, evidence[family], membership)
                if any(not set(STATES) <= part["case_final_states"].keys() for part in states.values()):
                    raise ResearchError("Lifecycle freeze lacks a required detailed state")
                ledger["SG-Lifecycle"]["v3_by_partition"] = states
            result.update({"dataset_version": version, "partitions": parts, "approval": "authorized development freeze",
                           "membership_digest": digest(membership), "imported_records": receipt["sample_count"]})
            frozen[family] = result
            write_json_once(run / f"{FILENAMES[family]}-development-membership.json", membership)
        checked_error(lambda: require_training_ready(db, "SG-Detection", 2, SPLIT_VERSION), "authorization is pending")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ResearchError("Development catalog failed integrity checks")
        if db.execute("SELECT count(*) FROM split_members WHERE partition='test'").fetchone()[0]:
            raise ResearchError("Development catalog contains an acceptance partition")
    with connect(db_path) as db:
        for family, lock in frozen.items():
            data = validate(db, family, lock["dataset_version"], verify=True)
            split = verify_frozen_split(db, data, SPLIT_VERSION)
            if split["digest"] != lock["split_hash"]:
                raise ResearchError("Sealed split checksum does not match")
    write_json_once(run / "dataset-reconciliation.json", ledger)
    write_json_once(run / "development-freeze.json",
                    {"families": frozen, "independent_partitions": 0, "registered_experiment_runs": 0,
                     "training_authorized": False, "catalog_bytes": db_path.stat().st_size,
                     "created_utc": datetime.now(timezone.utc).isoformat(), "git_commit": project_git("rev-parse", "HEAD"),
                     "git_dirty": bool(project_git("status", "--porcelain=v1"))})
    print("Verified and sealed development-only partitions", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--git-replay", type=Path)
    mode.add_argument("--verify-git", action="store_true")
    args = parser.parse_args()
    run = new_run_directory("re04-git-oracle" if args.verify_git else "re04-development")
    print(run, flush=True)
    if args.verify_git:
        replay_history(run)
    else:
        run_re04(run, args.git_replay)


if __name__ == "__main__":
    main()
