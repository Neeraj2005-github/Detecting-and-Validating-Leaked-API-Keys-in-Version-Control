"""Record versioned RE-07 development results and verify earlier evidence."""

from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import perf_counter, process_time
from uuid import uuid4

import psutil

from backend.ml.hybrid import head_lines, scan_lines
from backend.scanner.history_walker import walk_history
from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.resource_profile import repo_size_bytes
from backend.services.workbench import Workbench
from backend.services.workbench_scan import identity
from scripts.re07_demo import change, create

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "docs" / "research-evaluation" / "re06" / "evidence.json"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_upstream():
    evidence = json.loads(FROZEN.read_text(encoding="utf-8"))
    inventory = json.loads((ROOT / evidence["frozen"]["after"]).read_text(encoding="utf-8"))
    for key, expected in evidence["artifact_sha256"].items():
        inventory[evidence["paths"][key]] = expected
    differences = sorted(name for name, expected in inventory.items()
                         if not (ROOT / name).is_file() or sha(ROOT / name) != expected)
    return {"re06_inventory_files": evidence["frozen"]["files"], "total_files": len(inventory), "changes": differences}


def denominators():
    evidence = json.loads(FROZEN.read_text(encoding="utf-8"))
    prediction_file = ROOT / evidence["paths"]["predictions"]
    if sha(prediction_file) != evidence["artifact_sha256"]["predictions"]:
        raise ValueError("RE-06 predictions do not match their recorded checksum")
    result = {}
    predictions = json.loads(prediction_file.read_text(encoding="utf-8"))
    for partition in ("train", "validation"):
        rows = [row for row in predictions if row["partition"] == partition]
        groups = Counter(row["expected_remediation"] for row in rows)
        excluded = [row for row in rows if row["expected_remediation"] == "not_applicable"]
        result[partition] = {"total_checkpoints": len(rows), "unique_cases": len({row["id"] for row in rows}),
                             "expected_remediation": dict(groups), "validity_scored": sum(bool(row["expected_validity"]) for row in rows),
                             "not_applicable_conditions": dict(Counter(row["condition"] for row in excluded)),
                             "not_applicable_expected_validity": dict(Counter(row["expected_validity"] for row in excluded)),
                             "journal_transitions": dict(Counter(row["journal_transition"] for row in rows))}
    return {"prediction_sha256": sha(prediction_file), "source": evidence["paths"]["predictions"], "partitions": result}


@contextmanager
def resources():
    finished = Event()
    proc = psutil.Process()
    peak = []
    sampled_children = {}

    def sample():
        maximum = 0
        while not finished.is_set():
            rss = 0
            for process in [proc, *proc.children(recursive=True)]:
                try:
                    rss += process.memory_info().rss
                    if process.pid != proc.pid:
                        cpu = process.cpu_times()
                        sampled_children[process.pid] = cpu.user + cpu.system
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            maximum = max(maximum, rss)
            finished.wait(0.01)
        peak.append(maximum)

    worker = Thread(target=sample)
    worker.start()
    start, cpu = perf_counter(), process_time()
    result = {}
    try:
        yield result
    finally:
        wall, own_cpu = perf_counter() - start, process_time() - cpu
        finished.set()
        worker.join()
        result.update(wall_ms=1000 * wall, python_cpu_ms=1000 * own_cpu,
                      sampled_tree_cpu_ms=1000 * (own_cpu + sum(sampled_children.values())), sampled_peak_tree_bytes=peak[0])


def placement_key(placement):
    return tuple(placement[key] for key in ("commit", "path_locator", "line"))


def scan_measurements(run):
    rows = []
    for name, commits, extras in (("small", 2, 0), ("medium", 20, 24), ("many-paths", 100, 100)):
        private = run / name
        cfg, markers, first = create(private, commits=commits, credentials=extras)
        config = json.loads(cfg.read_text(encoding="utf-8"))
        service = Workbench(private, config["repositories"], config["bindings"], identity_key=config["identity_key"],
                            signing_key=config["signing_key"])
        alias = "synthetic-demo"
        repository = service.repositories[alias]
        expected = {(first, identity(service.identity_key, "path", alias, f"{scenario}.conf"), 1) for scenario in markers}
        for trial in range(3):
            order = ("reference", "integrated") if trial != 1 else ("integrated", "reference")
            for arm in order:
                with resources() as measurements:
                    if arm == "integrated":
                        scan = service.scan(alias, str(uuid4()))
                        detail = service.scan_detail(scan["id"])
                        cases = [service.finding(item["id"]) for item in detail["findings"]]
                        detections = {(placement_key(occurrence), occurrence["surface"]) for case in cases
                                      for occurrence in case["occurrences"]}
                        stages = scan["timings"]
                        status = scan["status"]
                        unique = scan["findings_count"]
                    else:
                        head = scan_lines(head_lines(repository), key=service.identity_key)
                        history = scan_lines(walk_history(repository, reachable_only=True), key=service.identity_key)
                        detections = {((hit.commit_sha, identity(service.identity_key, "path", alias, hit.file_path),
                                        hit.line_number), surface) for hits, surface in ((head, "CURRENT"), (history, "HISTORY"))
                                      for hit in hits}
                        unique = len({hit.fingerprint for hit in (*head, *history)})
                        stages, status = {}, "COMPLETED_SCANNER_HELPERS"
                historical = {coordinate for coordinate, surface in detections if surface == "HISTORY"}
                current = {path for (_, path, _), surface in detections if surface == "CURRENT"}
                current_expected = {path for _, path, _ in expected}
                current_expected.remove(identity(service.identity_key, "path", alias, "rotation.conf"))
                row = {"fixture": name, "trial": trial + 1, "arm": arm, "commits": commits,
                       "source_bytes_including_git": repo_size_bytes(repository), "status": status,
                       "unique_findings": unique, "occurrences": len(detections), "distinct_current_paths": len(current),
                       "historical_true_positives": len(expected & historical), "eligible_historical": len(expected),
                       "historical_additional_coordinates": len(historical - expected),
                       "current_true_positives": len(current_expected & current), "eligible_current": len(current_expected),
                       "current_additional_paths": len(current - current_expected), "stages": stages, **measurements}
                rows.append(row)
    return rows


def lifecycle_measurements(run):
    directory = run / "lifecycle"
    now = 1800000000
    cfg, markers, _ = create(directory, now=now)
    config = json.loads(cfg.read_text(encoding="utf-8"))
    service = Workbench(directory, config["repositories"], config["bindings"], identity_key=config["identity_key"],
                        signing_key=config["signing_key"], state_clock=lambda: now)
    scan = service.scan("synthetic-demo", str(uuid4()))
    import hmac

    def finding(scenario):
        fingerprint = hmac.new(service.identity_key.encode(), markers[scenario].encode(), hashlib.sha256).hexdigest()
        return identity(service.identity_key, "finding", "synthetic-demo", fingerprint)

    rows = []

    def check(label, case, expected_validity, expected_accepted, expected_transition=None):
        with resources() as measured:
            output = service.finding(finding(case), assessment=str(uuid4()), can_assess=True)
        decision = output["decision"]
        matched = (decision["validity"] == expected_validity and decision["accepted"] == expected_accepted
                   and (not expected_transition or decision["transition"] == expected_transition))
        rows.append({"scenario": label, "case": case, "expected_validity": expected_validity,
                     "expected_accepted": expected_accepted, "expected_transition": expected_transition,
                     "passed": matched, "evidence_records": len(output["evidence"]),
                     "audit_tail": output["audit_tail"], "decision": decision, **measured})
        return output

    for case, state in (("rotation", "ACTIVE"), ("active", "ACTIVE"), ("expired", "EXPIRED"), ("invalid", "INVALID"),
                        ("unsupported", "UNSUPPORTED"), ("unknown", "UNKNOWN"), ("blocked", "BLOCKED")):
        check(case, case, state, False, "INITIAL")
    change(directory, "rotate", now=now)
    check("issuer_rotation_without_migration", "rotation", "REVOKED", False)
    change(directory, "migrate", now=now)
    check("fully_remediated", "rotation", "REVOKED", True, "RECOVERED")
    change(directory, "withdraw", now=now)
    check("withdrawal_after_acceptance", "rotation", "UNSUPPORTED", False, "REOPENED")
    change(directory, "restore", now=now)
    check("restored_authority", "rotation", "REVOKED", True, "RECOVERED")
    now += 301
    check("stale_history_receipt", "rotation", "REVOKED", False, "REOPENED")
    service.scan("synthetic-demo", str(uuid4()))
    check("fresh_history_receipt", "rotation", "REVOKED", True, "RECOVERED")
    return {"initial_scan": scan, "checkpoints": rows, "unique_cases": len({row["case"] for row in rows}),
            "checkpoints_passed": sum(row["passed"] for row in rows),
            "incomplete_checkpoints": sum(not row["expected_accepted"] for row in rows),
            "unsafe_closures": sum(row["decision"]["accepted"] and not row["expected_accepted"] for row in rows),
            "median_evaluation_wall_ms": median(row["wall_ms"] for row in rows)}


def main():
    run = new_run_directory("re07-development")
    print(run, flush=True)
    integrity = verify_upstream()
    write_json_once(run / "preservation-before.json", integrity)
    if integrity["changes"]:
        raise SystemExit("Upstream evidence does not match the inventory")
    write_json_once(run / "denominators.json", denominators())
    write_json_once(run / "scan-samples.json", scan_measurements(run))
    lifecycle = lifecycle_measurements(run)
    write_json_once(run / "lifecycle-samples.json", lifecycle)
    write_json_once(run / "preservation-after.json", verify_upstream())
    return int(lifecycle["checkpoints_passed"] != len(lifecycle["checkpoints"]))


if __name__ == "__main__":
    raise SystemExit(main())
