"""Seal and evaluate the RE-08 same-team holdout without changing the release."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from random import Random
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import psutil

from backend.ml.hybrid import head_lines
from backend.scanner.history_walker import walk_history
from backend.services import lifecycle_journal
from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.lifecycle_evidence import Incident, Policy, issue, reconcile
from backend.services.workbench_scan import identity as point_identity, scan_repository
from scripts.re07_measure import sha, verify_upstream
from scripts.re07_release import git as release_git, verify as verify_release

from . import re08_corpus as corpus
from .contracts import digest
from .corpus_history import git
from .corpus_identity import identity
from .db import connect, ResearchError
from .features import registry
from .ingest import import_samples, register, validate
from .re05_history import archived_detector, measured
from .re06 import baselines, lab_keys, live_repetitions, simple_validity

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs/research-evaluation"
SEED = 13708
POLICY = Policy()
KEY = "re08-coordinate-domain-for-inert-fixtures"
RELEASE = "35f6e45c9b4b0e5493088f86aa6b535d90897d9c"
VERSIONS = {"SG-Detection": 4, "SG-History": 4, "SG-Lifecycle": 5}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def preflight(run):
    if verify_release("HEAD") != 0 or release_git("rev-parse", "HEAD") != RELEASE:
        raise ResearchError("RE-08 requires the verified RE-07 release commit")
    preservation = verify_upstream()
    if preservation["changes"]:
        raise ResearchError("Frozen upstream evidence differs")
    configuration = {}
    for arm, tool, expected, arguments in (("B2", "gitleaks", "8.18.4", ["version"]),
                                            ("B3", "detect-secrets", "1.5.0", ["--version"])):
        path = shutil.which(tool)
        observed = subprocess.check_output([path, *arguments], text=True, timeout=10).strip() if path else None
        configuration[arm] = {"tool": tool, "version": observed, "binary": path, "sha256": sha(Path(path)) if path else None,
                              "available": observed == expected}
    configuration["B4"] = {"tool": "trufflehog", "available": False, "reason": "No qualified offline executable and egress attestation"}
    frozen = read(DOCS / "re05/evidence.json")
    sources = sorted([*ROOT.glob("backend/research/re08*.py"), *ROOT.glob("scripts/re08*.py"),
                      DOCS / "re08/evaluation-protocol.md", DOCS / "re07/experimental-freeze-manifest.json"])
    config = {"phase": "RE-08", "protocol_revision": 1, "release_git": RELEASE, "seed": SEED,
              "mode": "sealed_same_team_synthetic_holdout", "dataset_versions": VERSIONS, "independent_custody": False,
              "external_data": False, "tool_config": configuration,
              "ml_versions": {pkg: frozen["library_versions"][pkg] for pkg in ("joblib", "numpy", "scikit-learn", "xgboost")},
              "ml_models": {arm: {"threshold": frozen["models"][arm]["threshold"],
                                  "sha256": frozen["models"][arm]["registry"]["artifact_hash"]} for arm in ("M2", "M3", "M4")},
              "sources": {str(path.relative_to(ROOT).as_posix()): sha(path) for path in sources},
              "feature_registry": registry(), "eglr_policy": POLICY.model_dump(), "eglr_policy_hash": POLICY.checksum,
              "legacy_reference": read(DOCS / "re01/historical-comparison.json")["reference_commit"],
              "max_native_seconds": 30, "history_repositories_each_family": 7, "scanner_timing_repetitions": 3,
              "environment": {"platform": platform.platform(), "processor": platform.processor(),
                              "python": platform.python_version(), "git": release_git("--version"),
                              "logical_cpus": psutil.cpu_count(), "ram_bytes": psutil.virtual_memory().total,
                              "numpy": version("numpy"), "scikit-learn": version("scikit-learn")},
              "upstream_preservation": preservation, "working_tree": release_git("status", "--short").splitlines()}
    write_json_once(run / "configuration.json", config)
    return config


def prepare(run):
    config = preflight(run)
    candidate_rows, candidate_inputs, candidate_truth, candidate_audit = corpus.candidate_packet()
    source = run / "git-fixtures"
    source.mkdir()
    history_rows, history_inputs, history_truth = [], [], []
    for family in corpus.HISTORY_FAMILIES:
        for index in range(7):
            rows, observable, annotated = corpus.history_fixture(source, family, index)
            history_rows.extend(rows)
            history_inputs.append(observable)
            history_truth.append(annotated)
        print(f"Sealed Git recipes constructed for {family}", flush=True)
    lifecycle_rows, lifecycle_inputs, lifecycle_truth = corpus.lifecycle_packet()
    register_data = {}
    with connect(run / "sealed-catalog.sqlite3") as db:
        for family, rows in (("SG-Detection", candidate_rows), ("SG-History", history_rows), ("SG-Lifecycle", lifecycle_rows)):
            serial = VERSIONS[family]
            register(db, {"family": family, "version": serial, "source": "synthetic", "source_id": identity("re08 seal", family),
                          "policy_hash": digest(config)})
            import_samples(db, family, serial, rows)
            register_data[family] = validate(db, family, serial, verify=True)
    for filename, payload in (("candidate-inputs.json", candidate_inputs), ("repository-inputs.json", history_inputs),
                              ("lifecycle-inputs.json", lifecycle_inputs), ("candidate-oracle.json", candidate_truth),
                              ("history-oracle.json", history_truth), ("lifecycle-oracle.json", lifecycle_truth),
                              ("dataset-audit.json", {"contracts": register_data, "candidate": candidate_audit,
                               "history_repositories": len(history_inputs), "history_slots": len(history_rows),
                               "history_topologies": dict(Counter(row["family"] for row in history_truth)),
                               "lifecycle_instances": len(lifecycle_truth), "lifecycle_families": len(corpus.LIFECYCLE_FAMILIES),
                               "lifecycle_checkpoints": sum(len(row["checkpoints"]) for row in lifecycle_truth),
                               "split": config["mode"], "authorization": "locally generated inert inputs only"})):
        write_json_once(run / filename, payload)
    names = ("configuration.json", "sealed-catalog.sqlite3", "candidate-inputs.json", "repository-inputs.json",
             "lifecycle-inputs.json", "candidate-oracle.json", "history-oracle.json", "lifecycle-oracle.json", "dataset-audit.json")
    write_json_once(run / "input-seal.json", {name: sha(run / name) for name in names})
    write_json_once(run / "model-inference-config.json", {"ml_versions": config["ml_versions"], "ml_models": config["ml_models"],
                    "sealed_candidate_inputs_sha256": sha(run / "candidate-inputs.json")})


def validate_seal(run):
    config = read(run / "configuration.json")
    for name, expected in config["sources"].items():
        if sha(ROOT / name) != expected:
            raise ResearchError("Preregistered evaluation source has changed")
    for name, expected in read(run / "input-seal.json").items():
        if sha(run / name) != expected:
            raise ResearchError("Sealed input has changed")
    return config


def point(repository, surface, commit, path, line):
    return [surface, commit, point_identity(KEY, "path", repository, path.replace("\\", "/")), int(line)]


def scan_path(repo, value):
    path = Path(value)
    return (path.relative_to(repo) if path.is_absolute() else path).as_posix()


def native(arm, tool, repository, mode, scratch):
    repo = scratch / "git-fixtures" / repository["path"]
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("GIT_", "GITLEAKS_", "DETECT_SECRETS"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    with TemporaryDirectory(prefix="native-", dir=scratch) as directory:
        output = Path(directory) / "redacted.json"
        if arm == "B2":
            command = [tool, "detect", "--source", str(repo), "--report-format=json", "--report-path", str(output),
                       "--redact", "--no-banner", "--exit-code=0", "--no-git" if mode == "current" else "--log-opts=--all HEAD"]
        else:
            command = [tool, "scan", "--no-verify"]
        result = subprocess.run(command, cwd=repo, env=env, capture_output=True, timeout=30, check=False)
        if result.returncode != 0:
            raise ResearchError(f"Native tool exited with status {result.returncode}")
        if arm == "B2":
            rows = read(output) or [] if output.exists() else []
            return [point(repository["id"], mode, row["Commit"] if mode == "history" else repository["head"],
                          scan_path(repo, row["File"]), row["StartLine"]) for row in rows]
        return [point(repository["id"], "current", repository["head"], scan_path(repo, path), alert["line_number"])
                for path, alerts in json.loads(result.stdout)["results"].items() for alert in alerts]


def scanner_sample(run, repository, arm, mode, config, legacy):
    repo = run / "git-fixtures" / repository["path"]
    support = arm not in config["tool_config"] or config["tool_config"][arm]["available"]
    if not support or (arm == "B3" and mode == "history"):
        return {"status": "unsupported", "coordinates": [], "multiplicity": 0,
                "reason": "tool unavailable" if not support else "native snapshot only"}

    def operation():
        if arm == "P1":
            scan = scan_repository(repo, key=KEY, repository=repository["id"], temporary_root=run, history=mode == "history")
            coords = [[mode, item["commit"], item["path_locator"], item["line"]] for finding in scan["findings"]
                      for item in finding["occurrences"] if item["surface"].lower() == mode]
            return coords, {"status": scan["status"], "coverage": scan["coverage"], "scan_timings": scan["timings"]}
        if arm == "B1":
            lines = head_lines(repo) if mode == "current" else walk_history(repo)
            findings = legacy.detect_lines(lines)
            return [point(repository["id"], mode, item.commit_sha, item.file_path, item.line_number)
                    for item in findings if not item.is_false_positive], {}
        return native(arm, config["tool_config"][arm]["binary"], repository, mode, run), {}

    started = perf_counter_ns()
    try:
        (coordinates, extra), timings = measured(operation)
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "coordinates": [], "multiplicity": 0, "reason": "native wall limit",
                "wall_seconds": (perf_counter_ns()-started)/1e9}
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        return {"status": "failed", "coordinates": [], "multiplicity": 0, "reason": type(exc).__name__,
                "wall_seconds": (perf_counter_ns()-started)/1e9}
    return {"status": "complete", "multiplicity": len(coordinates),
            "coordinates": sorted({tuple(item) for item in coordinates}), **timings, "scope": extra}


def history(run, config):
    legacy = archived_detector(read(DOCS / "re01/historical-comparison.json"))
    assert_binary_pins(config)
    repositories = read(run / "repository-inputs.json")
    sample_set = {repositories[index]["id"] for index in range(0, len(repositories), 7)}
    Random(SEED).shuffle(repositories)
    with (run / "history-predictions.jsonl").open("x", encoding="utf-8") as stream:
        for num, repo in enumerate(repositories, 1):
            check_repo(run, repo)
            choices = [(arm, mode) for arm in ("B1", "B2", "B3", "B4", "P1") for mode in ("current", "history")]
            Random(digest(repo["id"])).shuffle(choices)
            for arm, mode in choices:
                repeated = config["scanner_timing_repetitions"] if repo["id"] in sample_set and arm in {"B1", "B2", "P1"} else 1
                for trial in range(repeated):
                    data = scanner_sample(run, repo, arm, mode, config, legacy)
                    stream.write(json.dumps({"repository": repo["id"], "arm": arm, "surface": mode, "trial": trial, **data}) + "\n")
                    stream.flush()
            if num % 7 == 0:
                print(f"Audited scanner runs {num}/{len(repositories)}", flush=True)


def assert_binary_pins(config):
    for tool in config["tool_config"].values():
        if tool["available"] and sha(Path(tool["binary"])) != tool["sha256"]:
            raise ResearchError("Pinned native scanner binary changed")


def check_repo(run, row):
    repo = run / "git-fixtures" / row["path"]
    actual = sorted(set(git(repo, "rev-list", "--all", "HEAD").splitlines()))
    if actual != row["commits"] or git(repo, "rev-parse", "HEAD").strip() != row["head"]:
        raise ResearchError("Sealed Git state differs")
    files = {path.relative_to(repo).as_posix(): digest(path.read_bytes().hex()) for path in repo.rglob("*")
             if path.is_file() and ".git" not in path.relative_to(repo).parts}
    if files != row["files"]:
        raise ResearchError("Sealed HEAD source differs")


def lifecycle(run, tag):
    keys = lab_keys()
    rows = []
    file = run / f"lifecycle-journal-{tag}.sqlite3"
    with connect(file) as db:
        lifecycle_journal.install(db)
        for stream in read(run / "lifecycle-inputs.json"):
            incident = Incident.model_validate(stream["incident"])
            delivered = []
            tail = lifecycle_journal.ZERO
            for index, checkpoint in enumerate(stream["checkpoints"]):
                incoming = [issue(incident, POLICY, keys[entry["source"]], **entry) for entry in checkpoint["incoming"]]
                delivered.extend(incoming)
                at = checkpoint["at"]
                started = perf_counter_ns()
                plain = baselines(incident, delivered)
                baseline_time = perf_counter_ns() - started
                started = perf_counter_ns()
                decision = reconcile(incident, delivered, POLICY, at, keys)
                eglr_time = perf_counter_ns() - started
                started = perf_counter_ns()
                saved = lifecycle_journal.record(db, incident, POLICY, at, incoming, keys, trusted_tail=tail)
                journal_time = perf_counter_ns() - started
                tail = lifecycle_journal.verify_chain(db, incident.finding)
                if (saved["validity"], saved["accepted"]) != (decision.validity, decision.accepted):
                    raise ResearchError("Journal and pure reconciliation differ")
                rows.append({"id": incident.finding, "checkpoint": index, "validity": {"V0": "NOT_SUPPORTED",
                                                                                       "V1": simple_validity(delivered),
                                                                                       "V2": decision.validity},
                             "arms": {**plain, "L4": "ACCEPT" if decision.accepted else "HOLD"},
                             "audit_transition": saved["transition"], "evidence": asdict(decision), "anchor": tail,
                             "baseline_ns": baseline_time, "eglr_ns": eglr_time, "journal_ns": journal_time,
                             "events": len(delivered)})
    write_json_once(run / f"lifecycle-predictions-{tag}.json", rows)
    return rows


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "predict", "summarize"))
    parser.add_argument("run", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "prepare":
        run = args.run or new_run_directory("re08-holdout")
        print(run, flush=True)
        prepare(run.resolve())
    elif args.action == "predict":
        run = args.run.resolve()
        config = validate_seal(run)
        lifecycle(run, "primary")
        lifecycle(run, "repeat")
        write_json_once(run / "isolated-issuer-timing.json", live_repetitions(lab_keys()))
        history(run, config)
    else:
        from .re08_results import summarize

        summarize(args.run.resolve(), validate_seal(args.run.resolve()))


if __name__ == "__main__":
    main()
