"""Run measured scanner comparisons on the frozen synthetic SG-History workflow."""

import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
from time import perf_counter
from types import ModuleType

import numpy as np
import psutil

from backend.evaluation_rates import confusion_metrics
from backend.ml import detector, hybrid
from backend.scanner.history_walker import walk_history
from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.resource_profile import profile_child_process

from .contracts import digest
from .corpus_conference import read_json
from .corpus_history import materialize_history
from .db import ResearchError
from .re05_training import DOCS, metrics, sha

ROOT = DOCS.parents[1]


def archived_detector(reference):
    commit = reference["reference_commit"]
    content = subprocess.check_output(["git", "show", f"{commit}:backend/ml/detector.py"], cwd=ROOT)
    expected = reference["comparisons"]["structural_controls"]["frozen_cp1"]
    # RE-01 measured a Windows checkout whose Python source had CRLF line separators.
    crlf = content.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if (expected["detector_sha256"] not in {hashlib.sha256(blob).hexdigest() for blob in (content, crlf)}
            or sha(detector.MODEL_PATH) != expected["model_sha256"]):
        raise ResearchError("Frozen CP1 detector or model differs from archived evidence")
    historic = ModuleType("_secretguard_re01_detector")
    historic.__file__ = str(detector.__file__)
    sys.modules[historic.__name__] = historic
    exec(compile(content, historic.__file__, "exec"), historic.__dict__)
    historic.ensure_model()
    return historic


def measured(operation):
    process = psutil.Process()
    completed = threading.Event()
    high = [0]
    sampled_cpu = {}

    def sample_tree():
        while not completed.is_set():
            rss = 0
            for child in [process, *process.children(recursive=True)]:
                try:
                    rss += child.memory_info().rss
                    cpu = child.cpu_times()
                    sampled_cpu[child.pid] = max(sampled_cpu.get(child.pid, 0), cpu.user + cpu.system)
                except (psutil.NoSuchProcess, psutil.AccessDenied, ProcessLookupError):
                    continue
            high[0] = max(high[0], rss)
            completed.wait(.008)

    sampler = threading.Thread(target=sample_tree, daemon=True)
    cpu = process.cpu_times()
    before = cpu.user + cpu.system
    sampler.start()
    started = perf_counter()
    try:
        result = operation()
    finally:
        elapsed = perf_counter() - started
        completed.set()
        sampler.join()
    cpu = process.cpu_times()
    return result, {"wall_seconds": elapsed, "peak_process_tree_rss_bytes_sampled": high[0],
                    "cpu_seconds_sampled": max(0.0, cpu.user + cpu.system - before)
                    + sum(value for pid, value in sampled_cpu.items() if pid != process.pid)}


def key(commit, path, line):
    return (str(commit), str(path).replace("\\", "/"), int(line))


def locations(findings, all_candidates=False):
    return {key(item.commit_sha, item.file_path, item.line_number) for item in findings
            if all_candidates or not item.is_false_positive}


def native(arm, binary, repository, scratch, head):
    if arm == "B1":
        output = scratch / "native-redacted.json"
        argv = [binary, "detect", "--source", str(repository), "--log-opts=--all", "--report-format=json",
                "--report-path", str(output), "--redact", "--no-banner"]
    else:
        argv = [binary, "scan", "--no-verify"]
    result = profile_child_process(argv, repository, timeout_seconds=30)
    if arm == "B1" and result["returncode"] in (0, 1) and output.exists():
        rows = json.loads(output.read_text(encoding="utf-8")) or []
        return {key(row["Commit"], row["File"], row["StartLine"]) for row in rows}
    if arm == "B3" and result["returncode"] == 0:
        data = json.loads(result["stdout"])
        return {key(head, path, alert["line_number"]) for path, alerts in data["results"].items() for alert in alerts}
    raise ResearchError("Native tool returned an unscorable response")


def make_fixtures(run, training):
    recorded = read_json(DOCS / "re03" / "conference-evidence.json")
    pack = Path(recorded["artifact_root"]) / "development"
    manifest = read_json(pack / "git-fixtures.json")
    oracle = read_json(pack / "sg-history-provenance.json")
    source_freeze = read_json(DOCS / "re04" / "frozen-development-partitions.json")
    member_file = Path(source_freeze["row_membership_paths"]["sg-history-development-membership.json"])
    membership = read_json(member_file)
    assert digest(membership) == source_freeze["families"]["SG-History"]["membership_digest"]
    expected = {}
    for row in oracle:
        expected.setdefault(row["repo_group"], []).append(row)
    frozen = read_json(DOCS / "re01" / "historical-comparison.json")
    legacy = archived_detector(frozen)
    binaries = {"B1": shutil.which("gitleaks"), "B3": shutil.which("detect-secrets")}
    if binaries["B1"] and subprocess.check_output([binaries["B1"], "version"], text=True).strip() != "8.18.4":
        binaries["B1"] = None
    config = {
        "B0": "P1 architecture on tracked HEAD only", "B1": "8.18.4 stock, --all, redacted JSON",
        "B2": "unavailable; no TruffleHog executable", "B3": "detect-secrets 1.5.0 tracked HEAD, --no-verify",
        "B4": "frozen regex with 3.2 literal-side entropy comparison", "B5": frozen["reference_commit"],
        "B6": "RE-01 rules-only corrected detector and legacy walker", "P1": "enhanced reachable-only deterministic",
        "P2": "identical P1 candidate vectors with the selected classifier and review band",
        "history_freeze": source_freeze["families"]["SG-History"]["split_hash"],
        "stock_binary_hashes": {arm: sha(path) for arm, path in binaries.items() if path},
        "seconds_limit_native": 30, "sampling_interval_seconds": .008,
    }
    write_json_once(run / "scanner-config.json", config)
    ordered = list(manifest)
    Random(13704).shuffle(ordered)
    results = []
    for fixture in ordered:
        entries = expected[fixture["repo_group"]]
        sections = {membership[row["id"]] for row in entries if row["id"] in membership}
        if len(sections) != 1:
            raise ResearchError("Fixture cannot cross frozen development partitions")
        with TemporaryDirectory(prefix="fixture-", dir=run) as disposable:
            scratch = Path(disposable)
            _, generated, actual = materialize_history(scratch, fixture["scenario_family"], fixture["variant"],
                                                       retain=True, revision=2)
            if actual["head"] != fixture["head"] or {r["id"] for r in generated} != {r["id"] for r in entries}:
                raise ResearchError("Replayed Git fixture differs from the frozen manifest")
            repo = scratch / actual["fixture_directory"]
            current, current_profile = measured(lambda: list(hybrid.head_lines(repo)))
            old, old_profile = measured(lambda: list(walk_history(repo)))
            reachable, reachable_profile = measured(lambda: list(walk_history(repo, reachable_only=True)))
            arm_results = {}
            stage = {}
            p1, p1_sample = measured(lambda: hybrid.scan_lines(reachable, timings=stage))
            p0, p0_sample = measured(lambda: hybrid.scan_lines(current))
            b5, b5_sample = measured(lambda: legacy.detect_lines(old))
            b6, b6_sample = measured(lambda: detector.detect_lines(old, rules_only=True))
            regex, b4_sample = measured(lambda: {
                key(row.commit_sha, row.file_path, row.line_number) for row in old
                if any(pattern.search(row.added_line) for _, pattern in detector.PATTERNS)
                or detector.shannon_entropy(row.added_line.split("=", 1)[-1]) >= 3.2})
            for arm, hits, resources, enumeration in (
                ("B0", locations(p0), p0_sample, current_profile),
                ("B4", regex, b4_sample, old_profile), ("B5", locations(b5), b5_sample, old_profile),
                ("B6", locations(b6), b6_sample, old_profile), ("P1", locations(p1), p1_sample, reachable_profile),
            ):
                arm_results[arm] = {"status": "complete", "locations": sorted(hits),
                                    "runtime": resources, "enumeration": enumeration}
            arm_results["B2"] = {"status": "unavailable"}
            for arm, binary in binaries.items():
                if binary is None:
                    arm_results[arm] = {"status": "unavailable"}
                    continue
                try:
                    hits, resources = measured(lambda: native(arm, binary, repo, scratch, actual["head"]))
                    arm_results[arm] = {"status": "complete", "locations": sorted(hits), "runtime": resources}
                except (ResearchError, RuntimeError, ValueError, KeyError, OSError) as error:
                    arm_results[arm] = {"status": "failed", "reason": type(error).__name__}
            actual_scope = {key(row.commit_sha, row.file_path, row.line_number) for row in reachable}
            positive = []
            for row in entries:
                k = key(row["commit_oid"], row["path"], row["line"])
                positive.append({"id": row["id"], "credential": row["credential_id"], "location": k,
                                 "head": actual["head"], "control": "reachable_history" not in row,
                                 "supported": row["evaluation_eligible"],
                                 "reason": row["exclusion_reason"], "scope": row["coverage"],
                                 "category": row["category"], "expected_in_head": row["expected"].get("current_source", True),
                                 "enumerated": k in actual_scope,
                                 "legacy_candidate": k in locations(b6, True),
                                 "legacy_pass": k in locations(b6),
                                 "p1_candidate": k in locations(p1, True)})
            result = {"fixture": fixture["fixture_id"], "family": fixture["scenario_family"], "partition": sections.pop(),
                      "arms": arm_results, "stages": stage, "oracle": positive,
                      "p1": [{"location": key(item.commit_sha, item.file_path, item.line_number),
                              "fingerprint": item.fingerprint, "kind": item.secret_type,
                              "vector": item.feature_vector, "decision": item.decision,
                              "rule_keep": item.legacy_rules_keep} for item in p1],
                      "counts": {"legacy_lines": len(old), "reachable_lines": len(reachable), "current_lines": len(current)}}
            results.append(result)
            write_json_once(run / "fixtures" / (fixture["fixture_id"] + ".json"), result)
    finish(run, training, results)


def aggregate(records, arm, mode):
    positive, predicted, groups, details = [], [], [], []
    unresolved, duplicates = 0, 0
    found, known, found_repos, positive_repos = set(), set(), set(), set()
    by_category = {}
    for fixture in records:
        data = fixture["arms"].get(arm) or {"status": "unavailable"}
        if data["status"] != "complete":
            continue
        observed = {tuple(item) for item in data["locations"]}
        matched_universe = set()
        for row in fixture["oracle"]:
            included = row["supported"] and (mode != "common_history" or row["scope"] != "encoded_opt_in")
            if not included or (mode == "current" and not row["expected_in_head"]):
                continue
            k = tuple(row["location"])
            if mode == "current":
                k = (row["head"], *k[1:])
            matched_universe.add(k)
            truth = not row["control"]
            hit = k in observed
            positive.append(truth)
            predicted.append(hit)
            groups.append(fixture["family"])
            if truth:
                known.add((fixture["fixture"], row["credential"]))
                positive_repos.add(fixture["fixture"])
                if hit:
                    found.add((fixture["fixture"], row["credential"]))
                    found_repos.add(fixture["fixture"])
            by_category.setdefault(row["category"], []).append((truth, hit, fixture["family"]))
            details.append({"id": row["id"], "positive": truth, "detected": hit,
                            "family": fixture["family"], "category": row["category"]})
        unresolved += len(observed - matched_universe)
        duplicates += int(data.get("duplicate_coordinate_candidates", 0))
    y, pred = np.asarray(positive, dtype=bool), np.asarray(predicted, dtype=bool)
    status = Counter((fixture["arms"].get(arm) or {"status": "unavailable"})["status"] for fixture in records)
    return {"metrics": metrics(y, pred), "unique_credentials_at_matched_coordinates": len(found),
            "unique_eligible_credentials": len(known), "positive_repositories_found": len(found_repos),
            "positive_repositories_eligible": len(positive_repos), "unresolved_coordinates": unresolved,
            "duplicate_coordinate_candidates": duplicates, "run_status": dict(status), "details": details,
            "by_category": {cat: {"groups": len({t[2] for t in rows}),
              **metrics(np.array([t[0] for t in rows], dtype=bool), np.array([t[1] for t in rows], dtype=bool))}
                for cat, rows in by_category.items()}}


def finish(run, training, records):
    model_summary = read_json(training / "training-summary.json")
    winner = model_summary["candidate_winner"]
    trial = model_summary["comparison"].get(winner, {})
    policy = None
    if winner in {"M2", "M3", "M4"}:
        policy = hybrid.model_policy(training / trial["artifact"], trial["registry"]["artifact_hash"],
                                    detector.FEATURE_NAMES, trial["threshold"])
        if policy is None:
            raise ResearchError("Development candidate artifact could not be loaded")
    errors = []
    for fixture in records:
        if policy:
            items = fixture["p1"]
            start = perf_counter()
            probs = policy[0].predict_proba([row["vector"] for row in items])[:, 1] if items else []
            elapsed = perf_counter() - start
            decisions = [hybrid.classify(float(score), policy[1]) for score in probs]
            kept = {tuple(row["location"]) for row, decision in zip(items, decisions, strict=True) if decision != "suppressed"}
            fixture["arms"]["P2"] = {"status": "complete", "locations": sorted(kept),
                                    "inference_seconds": elapsed, "candidate_count": len(items),
                                    "decisions": [{"location": row["location"], "score": float(score), "decision": decision}
                                                  for row, score, decision in zip(items, probs, decisions, strict=True)]}
        else:
            fixture["arms"]["P2"] = {"status": "unavailable", "reason": "none met candidate criteria"}
        for row in fixture["oracle"]:
            if not row["supported"]:
                cause = row["reason"]
            elif row["control"] and row["p1_candidate"]:
                cause = "benign candidate retained"
            elif not row["control"] and not row["p1_candidate"]:
                cause = "candidate generation miss" if row["enumerated"] else "history-line coverage"
            elif not row["control"] and row["p1_candidate"] and not row["legacy_pass"]:
                cause = "legacy suppression" if row["legacy_candidate"] else "legacy candidate generation or reachability"
            else:
                continue
            errors.append({"id": row["id"], "partition": fixture["partition"], "family": fixture["family"],
                           "category": row["category"], "cause": cause, "expected": "clean" if row["control"] else "exposed",
                           "p1_coordinate_observed": row["p1_candidate"]})
    summaries = {}
    for part in ("train", "validation"):
        subset = [item for item in records if item["partition"] == part]
        scope = {arm: aggregate(subset, arm, "current" if arm in {"B0", "B3"} else "common_history")
                 for arm in ("B0", "B1", "B2", "B3", "B4", "B5", "B6", "P1", "P2")}
        scope["P1_opt_in"] = aggregate(subset, "P1", "all_supported")
        scope["P1_HEAD"] = scope["B0"]
        p1 = scope["P1"]
        scope["P1_history_only"] = aggregate([{**item, "oracle": [r for r in item["oracle"]
                                                                  if r["control"] or not r["expected_in_head"]]}
                                                for item in subset], "P1", "common_history")
        p2 = scope["P2"]
        same = [row for row in p1["details"] if row["detected"]]
        if policy:
            kept = {row["id"]: row["detected"] for row in p2["details"]}
            rule_kept = {}
            for item in subset:
                locations_by_rule = {tuple(row["location"]) for row in item["p1"] if row["rule_keep"]}
                for row in item["oracle"]:
                    rule_kept[row["id"]] = tuple(row["location"]) in locations_by_rule
            scope["same_candidate"] = {
                "population": len(same),
                "P1": metrics(np.array([row["positive"] for row in same], dtype=bool), np.ones(len(same), dtype=bool)),
                "M1": metrics(np.array([row["positive"] for row in same], dtype=bool),
                              np.array([rule_kept[row["id"]] for row in same], dtype=bool)),
                "P2": metrics(np.array([row["positive"] for row in same], dtype=bool),
                              np.array([kept[row["id"]] for row in same], dtype=bool)),
            }
        summaries[part] = scope
    a, b = (summaries["validation"][arm]["metrics"] for arm in ("P1", "P2"))
    qualifies = (policy is not None and b["recall"] is not None and b["recall"] >= max(.90, a["recall"] - .02)
                 and b["false_discovery_rate"] is not None and a["false_discovery_rate"] is not None
                 and b["false_discovery_rate"] < a["false_discovery_rate"])
    write_json_once(run / "scanner-results.json", {"comparisons": summaries, "candidate_winner": winner,
                    "selected_operational_development_policy": "P2" if qualifies else "P1",
                    "fixture_count": len(records), "training_evidence": str(training),
                    "match_scope": "exact coordinates; unique-credential counts aggregate oracle identities at matched coordinates",
                    "uncertainty_note": "sparse held development history families: descriptive comparison"})
    write_json_once(run / "scanner-measurements.json", [
        {"fixture": item["fixture"], "family": item["family"], "partition": item["partition"], "stages": item["stages"],
         "arm_measurements": {arm: {k: v for k, v in data.items() if k in ("status", "enumeration", "runtime", "inference_seconds")}
                              for arm, data in item["arms"].items()}} for item in records])
    write_json_once(run / "promotion-review.json", {"candidate_winner": winner, "historical_gate_met": qualifies,
                    "selected_policy": "P2" if qualifies else "P1", "p1_validation": a, "p2_validation": b})
    write_json_once(run / "p2-predictions.json", [
        {"fixture": item["fixture"], "inference": item["arms"]["P2"]} for item in records])
    write_json_once(run / "error-taxonomy.json", errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training", type=Path, required=True)
    options = parser.parse_args()
    run = new_run_directory("re05-history")
    print(run, flush=True)
    make_fixtures(run, options.training)


if __name__ == "__main__":
    main()
