"""Run the O2/O3 comparison and O4 acceptance rehearsal on synthetic data."""

from __future__ import annotations

import base64
import hashlib
import json
import platform
import sqlite3
import statistics
import subprocess
import tempfile
import time
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from typing import Any

import git

from backend.ml.detector import detect_lines
from backend.scanner.history_walker import walk_history
from backend.services.audit_log import append_audit, verify_chain
from backend.services.fixture_generator import AUTHOR, COMMIT_DATE, generate_fixture
from backend.services.synthetic_credentials import SyntheticCredentialRegistry
from src.shd.source_scanner import scan_source

ROOT = Path(__file__).resolve().parents[2]
ORACLE = ROOT / "fixtures" / "cp2_oracle.json"
POLICY_FILES = (
    "config.lock", "gitleaks.toml", "requirements.txt",
    "fixtures/oracle_spec.yaml", "fixtures/cp2_oracle.json",
    "backend/ml/detector.py", "backend/scanner/history_walker.py",
    "backend/services/audit_log.py", "backend/services/cp2_campaign.py",
    "backend/services/fixture_generator.py", "backend/services/synthetic_credentials.py",
    "src/shd/source_scanner.py",
)


def policy_digest() -> str:
    digest = hashlib.sha256()
    for filename in POLICY_FILES:
        digest.update(filename.encode("utf-8"))
        digest.update(hashlib.sha256((ROOT / filename).read_bytes()).digest())
    return digest.hexdigest()


def _plant_rotation_fixture(repo_path: Path, finding_id: str) -> dict[str, str | int]:
    """Add an issuer-owned test record to the shared O2/O3 workload."""
    relative = "config/rotation.env"
    path = repo_path / relative
    token = hashlib.sha256(b"cp2/issuer-fixture/v1/retired").hexdigest()
    path.write_text(f"DATABASE_URL=mysql://lab:{token}@issuer.invalid/app\n", encoding="ascii")
    commit_options = {
        "author": AUTHOR, "committer": AUTHOR, "author_date": COMMIT_DATE, "commit_date": COMMIT_DATE,
    }
    with git.Repo(repo_path) as repository:
        repository.index.add([relative])
        addition = repository.index.commit("Plant the local rotation fixture", **commit_options)
        repository.index.remove([relative], working_tree=True)
        repository.index.commit("Remove the local rotation fixture", **commit_options)
    return {
        "entry_id": finding_id,
        "commit_sha": addition.hexsha,
        "file_path": relative,
        "line_number": 1,
        "secret_type": "mysql_uri",
        "expected_label": "TP",
    }


def verify_exposure(
    registry: SyntheticCredentialRegistry,
    finding_id: str,
    replacement_id: str,
    *,
    history_found: bool,
    audit: Path,
    audit_tail: str,
    approved_policy: str,
    observed_policy: str,
    timeout: bool = False,
) -> tuple[str, str]:
    """Close an exposure only after all evidence gates and issuer checks pass."""
    if approved_policy != observed_policy:
        return "not_checked", "configuration_changed"
    if not history_found:
        return "not_checked", "history_evidence_missing"
    if not verify_chain(
        audit, expected_tail=audit_tail, finding_id=finding_id,
        actions=("finding_observed", "recovery_finding_observed"),
    ):
        return "not_checked", "audit_evidence_invalid"
    status = registry.check(finding_id, timeout=timeout)
    if status.validity == "unknown":
        return status.validity, status.reason
    return status.validity, registry.check_rotation(finding_id, replacement_id)


def _run_case(
    directory: Path,
    case: dict[str, str],
    finding: dict[str, Any],
    replacement: str,
    history_found: bool,
    repo_path: Path,
    approved_policy: str,
    observed_policy: str,
) -> dict[str, Any]:
    condition = case["condition"]
    old = finding["entry_id"]
    audit = directory / "input.json"
    observed = history_found and condition != "history_omitted"
    record = append_audit(
        audit, "history_scanner", "finding_observed" if observed else "history_evidence_missing",
        old, finding if observed else None,
    )
    if condition == "audit_truncated":
        audit.write_text("[]", encoding="utf-8")
    input_audit = json.loads(audit.read_text(encoding="utf-8"))
    if condition == "policy_changed":
        observed_policy = hashlib.sha256((observed_policy + ":changed").encode()).hexdigest()

    with closing(sqlite3.connect(":memory:")) as connection:
        registry = SyntheticCredentialRegistry(connection)
        if condition != "unregistered":
            registry.seed(old, active=condition not in {
                "inactive_without_replacement", "unrelated_active_replacement",
            })
        if condition in {"replacement_only", "unrelated_active_replacement"}:
            registry.seed(replacement, active=True)

        options = {
            "history_found": observed,
            "audit": audit,
            "audit_tail": record["entry_hash"],
            "approved_policy": approved_policy,
            "observed_policy": observed_policy,
        }
        start = time.perf_counter()
        baseline = {"validity": "not_checked", "decision": "no_issuer_evidence"}
        baseline_ms = (time.perf_counter() - start) * 1000
        start = time.perf_counter()
        initial_validity, decision = verify_exposure(
            registry, old, replacement, **options, timeout=condition == "issuer_timeout"
        )
        validity = initial_validity
        if condition == "rotation_completed" and decision == "original_still_active":
            registry.rotate(old, replacement)
            validity, decision = verify_exposure(registry, old, replacement, **options)
        candidate_ms = (time.perf_counter() - start) * 1000

        recovery = None
        if case["id"].startswith("NT-") and decision != "rotation_verified":
            start = time.perf_counter()
            if condition == "replacement_only":
                replacement += "-recovery"
            recovered_history = history_found
            if condition == "history_omitted":
                recovered_history = _location(finding) in _scan_locations(repo_path)
            recovery_audit = directory / "recovery.json"
            retry_record = append_audit(
                recovery_audit, "history_scanner", "recovery_finding_observed", old, finding
            )
            recovery_options = {
                "history_found": recovered_history,
                "audit": recovery_audit,
                "audit_tail": retry_record["entry_hash"],
                "approved_policy": approved_policy,
                "observed_policy": policy_digest(),
            }
            _, recovered = verify_exposure(registry, old, replacement, **recovery_options)
            if recovered == "original_still_active":
                registry.rotate(old, replacement)
                _, recovered = verify_exposure(registry, old, replacement, **recovery_options)
            recovery = {
                "decision": recovered,
                "elapsed_ms": (time.perf_counter() - start) * 1000,
                "residual_exposure": "historical_copy_retained",
                "audit": retry_record,
            }

    candidate = {"validity": initial_validity, "decision": decision}
    log = {
        "id": case["id"],
        "condition": condition,
        "expected": {"validity": case["expected_validity"], "decision": case["expected_decision"]},
        "baseline": baseline,
        "candidate": candidate,
        "post_response_validity": validity,
        "baseline_ms": baseline_ms,
        "candidate_ms": candidate_ms,
        "history_searched": options["history_found"],
        "approved_policy": approved_policy,
        "observed_policy": observed_policy,
        "audit_input": input_audit,
        "audit_expected_tail": record["entry_hash"],
        "recovery": recovery,
    }
    log["decision_audit"] = append_audit(
        directory / "decision.json", "rotation_verifier", decision, old, candidate
    )
    return log


def _location(finding: dict[str, Any]) -> tuple[str, str, int]:
    return finding["commit_sha"], finding["file_path"], finding["line_number"]


def _scan_locations(repo_path: Path) -> set[tuple[str, str, int]]:
    return {
        (item.commit_sha, item.file_path, item.line_number)
        for item in detect_lines(walk_history(repo_path), rules_only=True) if not item.is_false_positive
    }


def run_campaign(*, trials: int = 3) -> dict[str, Any]:
    """Generate owned Git history and run the fixed oracle on a single machine."""
    if not 1 <= trials <= 30:
        raise ValueError("trials must be between 1 and 30")
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    if oracle["version"] != 1:
        raise ValueError("unsupported CP2 fixture version")
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    report_trials = []
    approved_policy = policy_digest()
    with tempfile.TemporaryDirectory(prefix="cp2-", dir=runtime) as temporary:
        work = Path(temporary)
        repo_path = work / "repository"
        history_oracle = generate_fixture(repo_path, work / "history-oracle.json")
        finding = _plant_rotation_fixture(repo_path, oracle["finding_id"])
        history_oracle["entries"].append(finding)
        current_path = repo_path / ".env"
        current_key = base64.b32encode(hashlib.sha256(b"cp2/current-source/v1").digest())[:16]
        current_path.write_bytes(b"AWS_ACCESS_KEY_ID=AKIA" + current_key + b"\n")
        try:
            source_findings = scan_source(str(repo_path), hmac_key=b"public-cp2-fixture-hmac").findings
        finally:
            current_path.unlink()
        current_found = any(
            item.file_path == ".env" and item.secret_type == "aws_access_key" for item in source_findings
        )
        with git.Repo(repo_path) as repository:
            if repository.git.rev_parse("--is-shallow-repository") != "false":
                raise ValueError("fixture history must be complete")
            if finding["file_path"] in repository.head.commit.tree or (repo_path / finding["file_path"]).exists():
                raise ValueError("fixture must remove the exposed file from HEAD")
        expected_location = _location(finding)
        for trial in range(trials):
            start = time.perf_counter()
            locations = _scan_locations(repo_path)
            scan_ms = (time.perf_counter() - start) * 1000
            history_found = expected_location in locations
            observed_policy = policy_digest()
            cases = [
                _run_case(work / str(trial) / case["id"], case, finding,
                          oracle["replacement_id"], history_found, repo_path,
                          approved_policy, observed_policy)
                for case in oracle["cases"]
            ]
            true_locations = {
                _location(item)
                for item in history_oracle["entries"] if item["expected_label"] == "TP"
            }
            decoys = {
                _location(item)
                for item in history_oracle["entries"] if item["expected_label"] == "FP_DECOY"
            }
            historical = sum(
                _location(item) in locations
                for item in history_oracle["entries"]
                if item["expected_label"] == "TP" and item["entry_id"] not in {
                    "oracle-aws-head", "oracle-base64",
                }
            )
            report_trials.append({
                "trial": trial + 1,
                "history_scan_ms": scan_ms,
                "true_positives": len(locations & true_locations),
                "false_positives": len(locations - true_locations),
                "false_negatives": len(true_locations - locations),
                "decoy_false_positives": len(decoys & locations),
                "decoy_count": len(decoys),
                "historical_secrets_found": historical,
                "target_exposure_observed": history_found,
                "cases": cases,
            })

    runs = [case for trial in report_trials for case in trial["cases"]]
    adjudicated = [case for case in runs if case["expected"]["validity"] != "not_checked"]
    negatives = [case for case in runs if case["id"].startswith("NT-")]
    unsafe = sum(
        case["candidate"]["decision"] == "rotation_verified"
        and case["expected"]["decision"] != "rotation_verified"
        for case in runs
    )
    validity_labels = ("active", "inactive", "unknown", "not_checked")
    validity_matrices = {
        arm: {
            expected: {
                predicted: sum(
                    case["expected"]["validity"] == expected and case[arm]["validity"] == predicted
                    for case in adjudicated
                )
                for predicted in validity_labels
            }
            for expected in validity_labels if expected != "not_checked"
        }
        for arm in ("baseline", "candidate")
    }
    summary = {
        "unique_scenarios": len(oracle["cases"]),
        "repeated_trials": trials,
        "independent_evaluation_cases": 0,
        "initial_case_executions": len(runs),
        "validity_scored_executions": len(adjudicated),
        "validity_confusion_matrices_expected_by_predicted": validity_matrices,
        "negative_recovery_verified_executions": sum(
            case["recovery"] is not None and case["recovery"]["decision"] == "rotation_verified"
            for case in negatives
        ),
        "kpi1_historical_count_per_trial_both_arms": [trial["historical_secrets_found"] for trial in report_trials],
        "kpi2_eligible_cases_per_trial": len(adjudicated) // trials,
        "kpi2_baseline_accuracy_percent": 100 * sum(
            case["baseline"]["validity"] == case["expected"]["validity"] for case in adjudicated
        ) / len(adjudicated),
        "kpi2_candidate_accuracy_percent": 100 * sum(
            case["candidate"]["validity"] == case["expected"]["validity"] for case in adjudicated
        ) / len(adjudicated),
        "kpi3_verified_initial_rotations": sum(
            case["candidate"]["decision"] == "rotation_verified" for case in runs
        ),
        "kpi4_unsafe_closures": unsafe,
        "kpi5_negative_conditions_correctly_diagnosed": sum(
            case["candidate"]["decision"] == case["expected"]["decision"] for case in negatives
        ),
        "kpi5_negative_conditions_exercised": len(negatives),
        "kpi6_decoy_false_positive_percent_both_arms": 100 * sum(
            trial["decoy_false_positives"] for trial in report_trials
        ) / sum(trial["decoy_count"] for trial in report_trials),
        "history_scan_median_ms": statistics.median(
            trial["history_scan_ms"] for trial in report_trials
        ),
        "history_scan_max_ms": max(trial["history_scan_ms"] for trial in report_trials),
    }
    rehearsal_passed = current_found and all(
        case["candidate"] == case["expected"]
        and (case["recovery"] is None or case["recovery"]["decision"] == "rotation_verified")
        and (not case["id"].startswith("NT-") or case["recovery"] is not None)
        for case in runs
    )
    return {
        "schema_version": 1,
        "fixture_version": oracle["version"],
        "detector_mode": "deterministic_rules_only",
        "oracle_sha256": hashlib.sha256(ORACLE.read_bytes()).hexdigest(),
        "fixture_commits": sorted({item["commit_sha"] for item in history_oracle["entries"]}),
        "current_source_fixture_detected": current_found,
        "environment": {
            "platform": platform.system(),
            "architecture": platform.machine(),
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "git": subprocess.check_output(["git", "--version"], text=True).strip(),
            "packages": {
                name: version(name) for name in ("GitPython", "detect-secrets", "xgboost")
            },
            "policy_sha256": approved_policy,
        },
        "rehearsal_passed": rehearsal_passed,
        "formal_acceptance": "HOLD",
        "summary": summary,
        "trials": report_trials,
    }
