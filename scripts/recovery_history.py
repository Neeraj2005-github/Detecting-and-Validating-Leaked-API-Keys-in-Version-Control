"""Compare the frozen CP1 detector with CP2 on one shared synthetic Git repository."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CP1 = "c1a6f45"


def probe(repository: Path, expected: Path, rules_only: bool = False) -> dict:
    import git

    from backend.ml.detector import MODEL_PATH, detect_lines
    from backend.scanner.history_walker import walk_history

    def location(row):
        return row["commit_sha"], row["file_path"], row["line_number"]

    def candidate_location(row):
        return row.commit_sha, row.file_path, row.line_number

    manifest = json.loads(expected.read_text(encoding="utf-8"))
    before_model = None if rules_only else hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest()
    lines = {candidate_location(item): item for item in walk_history(repository)}
    candidates = detect_lines(lines.values(), rules_only=True) if rules_only else detect_lines(lines.values())
    kept = [item for item in candidates if not item.is_false_positive]
    locations = {candidate_location(item) for item in kept}
    rows = []
    with git.Repo(repository) as repo:
        refs = set(repo.git.rev_list("--all").splitlines())
        reflogs = set(repo.git.rev_list("--all", "--reflog").splitlines())
        if repo.git.rev_parse("--is-shallow-repository") != "false":
            raise RuntimeError("Comparison fixture is shallow")
        for item in manifest["entries"]:
            key = location(item)
            line = lines.get(key)
            source_line = repo.commit(key[0]).tree[key[1]].data_stream.read().decode("utf-8").splitlines()[key[2] - 1]
            candidates_here = [result for result in candidates if candidate_location(result) == key]
            kept_here = sum(not result.is_false_positive for result in candidates_here)
            rows.append({
                **item,
                "ref_reachable": key[0] in refs,
                "reflog_visible": key[0] in reflogs,
                "walk_lifecycle": line.git_lifecycle_state if line else None,
                "oracle_location_verified": line is not None and line.added_line == source_line,
                "candidates": [
                    {"type": result.secret_type, "kept": not result.is_false_positive,
                     "feature_count": len(result.feature_vector),
                     "suppression_reason": result.suppression_reason}
                    for result in candidates_here
                ],
                "eligible_before_location_dedupe": kept_here,
                "deduped_location_count": int(key in locations),
                "ground_truth_matched": key in locations,
                "detected": key in locations,
            })
    positives = sum(row["expected_label"] == "TP" for row in rows)
    negatives = len(rows) - positives
    tp = sum(row["detected"] and row["expected_label"] == "TP" for row in rows)
    fp = sum(row["detected"] and row["expected_label"] != "TP" for row in rows)
    labeled = {location(row) for row in rows}
    return {
        "model_sha256": before_model,
        "mode": "deterministic_rules_only" if rules_only else "frozen_demo_model",
        "detector_sha256": hashlib.sha256(Path("backend/ml/detector.py").read_bytes()).hexdigest(),
        "confusion_matrix_labeled_locations": {"tp": tp, "fn": positives - tp, "fp": fp, "tn": negatives - fp},
        "unlabeled_detected_locations": len(locations - labeled),
        "candidate_rows": rows,
    }


def main() -> None:
    import os

    import yaml

    sys.path.insert(0, str(ROOT))
    from backend.detection.gitleaks_runner import run_gitleaks
    from backend.detection.normalizer import normalize
    from backend.evaluation_rates import confusion_metrics
    from backend.services.cp2_campaign import _plant_rotation_fixture, policy_digest
    from backend.services.experiment_outputs import new_run_directory, write_json_once
    from backend.services.fixture_generator import generate_fixture

    run = new_run_directory("re01-history")
    policy = policy_digest()
    os.environ.setdefault("SHD_HMAC_KEY", "synthetic-re01-local-evidence")
    with tempfile.TemporaryDirectory(dir=run) as scratch:
        work = Path(scratch)
        archive = work / "cp1.zip"
        subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), CP1, "backend"],
                       cwd=ROOT, check=True)
        baseline = work / "cp1"
        with zipfile.ZipFile(archive) as sources:
            sources.extractall(baseline)
        corrected_spec = work / "oracle-re01-structural.yaml"
        document = yaml.safe_load((ROOT / "fixtures" / "oracle_spec.yaml").read_text(encoding="utf-8"))
        document["version"] = "re01-structural-v1"
        for entry in document["entries"]:
            kind = entry["secret_type"]
            tag = hashlib.sha256(("re01-inert/" + entry["id"]).encode("ascii")).hexdigest()
            if kind == "mysql_uri":
                entry["value"] = f"mysql://lab:{tag[:32]}@issuer.invalid/app"
            if kind == "generic_token":
                entry["value"] = f"sg_{tag[:32]}"
        corrected_spec.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

        comparisons = {}
        for name, spec in (("original", None), ("structural_controls", corrected_spec)):
            repo = work / name
            oracle = generate_fixture(repo, work / f"{name}-generated.json", oracle_spec=spec)
            oracle["entries"].append(_plant_rotation_fixture(repo, "cp2-db-deleted"))
            expected = work / f"{name}-oracle.json"
            write_json_once(expected, {"entries": oracle["entries"]})
            frozen = subprocess.check_output(
                [sys.executable, "-c",
                 "import json, runpy, sys; from pathlib import Path; "
                 "fn = runpy.run_path(sys.argv[1])['probe']; "
                 "print(json.dumps(fn(Path(sys.argv[2]), Path(sys.argv[3]))))",
                 str(Path(__file__).resolve()), str(repo), str(expected)],
                cwd=baseline, text=True,
            )
            versions = {"frozen_cp1": json.loads(frozen), "corrected": probe(repo, expected, rules_only=True)}
            report = {**versions, "oracle_sha256": hashlib.sha256(expected.read_bytes()).hexdigest()}
            raw = run_gitleaks(str(repo))
            native = normalize(raw)
            normalized = {(r.commit_sha, r.file.replace("\\", "/"), r.line) for r in native}
            native_count = 0
            for row in versions["corrected"]["candidate_rows"]:
                key = (row["commit_sha"], row["file_path"], row["line_number"])
                row["gitleaks_raw_location_count"] = sum(
                    (r["Commit"], r["File"].replace("\\", "/"), r["StartLine"]) == key for r in raw
                )
                row["gitleaks_normalized_location_match"] = key in normalized
                if row["expected_label"] == "TP" and row["entry_id"] not in {"oracle-aws-head", "oracle-base64"}:
                    native_count += int(key in normalized)
            for arm in versions.values():
                arm["labeled_occurrence_rates"] = confusion_metrics(**arm["confusion_matrix_labeled_locations"])
                arm["historical_matches"] = sum(
                    row["detected"] for row in arm["candidate_rows"]
                    if row["expected_label"] == "TP" and row["entry_id"] not in {"oracle-aws-head", "oracle-base64"}
                )
            report["gitleaks"] = {
                "native_reports": len(raw),
                "normalized_occurrence_locations": len(normalized),
                "historical_matches": native_count,
                "historical_planted": 5,
            }
            comparisons[name] = report

        if policy_digest() != policy:
            raise RuntimeError("Policy changed during comparison")
    report = {
        "schema_version": 2,
        "experiment_id": run.name,
        "reference_commit": subprocess.check_output(["git", "rev-parse", CP1], cwd=ROOT, text=True).strip(),
        "policy_sha256": policy,
        "gitleaks_version": subprocess.check_output(["gitleaks", "version"], text=True).strip(),
        "gitleaks_config_sha256": hashlib.sha256((ROOT / "gitleaks.toml").read_bytes()).hexdigest(),
        "comparisons": comparisons,
    }
    write_json_once(run / "historical-comparison.json", report)
    print(run / "historical-comparison.json")


if __name__ == "__main__":
    main()
