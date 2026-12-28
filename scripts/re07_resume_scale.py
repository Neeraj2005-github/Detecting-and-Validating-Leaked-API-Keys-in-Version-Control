"""Verify and complete an interrupted RE-07 paired benchmark without editing it."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import platform
import random
from statistics import median, quantiles
import sys

from backend.services.experiment_outputs import new_run_directory, write_json_once
from scripts.re07_measure import sha, verify_upstream
from scripts import re07_scale as scale

ROOT = Path(__file__).resolve().parents[1]
SCANNER_INPUTS = ("backend/services/workbench_scan.py", "backend/ml/hybrid.py",
                  "backend/scanner/history_walker.py", "scripts/re07_scale.py", "scripts/re07_measure.py")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def verify_run(run, raw):
    environment = json.loads((run / "environment.json").read_text(encoding="utf-8"))
    if (environment["baseline_sha256"] != sha(run / "baseline_scanner.py")
            or environment["seed"] != 13707 or environment["python"] != platform.python_version()
            or Path(environment["python_executable"]).resolve() != Path(sys.executable).resolve()
            or environment["git"] != scale.git(run, "--version").decode().strip()
            or scale.git(ROOT, "show", "d3ae7bd:backend/ml/hybrid.py") != (run / "baseline_hybrid.py").read_bytes()):
        raise ValueError("Interrupted benchmark executable or baseline differs")
    created = getattr(raw.stat(), "st_birthtime", None)
    if created is None or any((ROOT / name).stat().st_mtime > created for name in SCANNER_INPUTS):
        raise ValueError("Cannot establish that measured scanner sources predate the sample stream")
    fixtures = json.loads((run / "fixture-commits.json").read_text(encoding="utf-8"))
    workload_digests = {}
    for commits in scale.COMMITS:
        repo = run / f"fixture-{commits}"
        actual = scale.git(repo, "rev-list", "--reverse", "HEAD").decode().splitlines()
        if actual != fixtures[str(commits)] or len(actual) != commits:
            raise ValueError("Interrupted benchmark HEAD or fixture history differs")
        scale.git(repo, "fsck", "--full", "--no-reflogs")
        workload_digests[str(commits)] = digest(actual)
    lock = {"source_sha256": {name: sha(ROOT / name) for name in SCANNER_INPUTS},
            "baseline_sha256": environment["baseline_sha256"], "fixture_commits_sha256": workload_digests,
            "baseline_hybrid_sha256": sha(run / "baseline_hybrid.py"), "imported_stream_sha256": sha(raw),
            "runner_environment": environment, "candidate_revision": scale.git(ROOT, "rev-parse", "HEAD").decode().strip()}
    return fixtures, lock


def trial_key(row):
    return row["commits"], row["temperature"], row["trial"], row["arm"]


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["commits"], row["temperature"], row["arm"])].append(row)
    summary = []
    for (commits, temperature, arm), block in sorted(groups.items()):
        measured = [row for row in block if "wall_ms" in row]
        wall = [row["wall_ms"] for row in measured]
        summary.append({"commits": commits, "temperature": temperature, "arm": arm, "trials": len(block),
            "complete": sum(row["status"] == "COMPLETE" for row in block),
            "exact": sum(row["expected"] == row["matched"] and not row["additional"] for row in block),
            "expected_occurrences": block[0]["expected"], "median_ms": median(wall) if wall else None,
            "p95_ms": quantiles(wall, n=100, method="inclusive")[94] if len(wall) > 1 else None,
            "median_commits_per_second": median(commits * 1000 / time for time in wall) if wall else None,
            "max_sampled_tree_bytes": max((row["sampled_peak_tree_bytes"] for row in measured), default=None),
            "median_sampled_tree_cpu_ms": median(row["sampled_tree_cpu_ms"] for row in measured) if measured else None,
            "coverage_signatures": sorted({digest(row["coverage"]) for row in measured}),
            "coordinate_signatures": sorted({digest(row["coordinates"]) for row in measured})})
    pairs = []
    for index in range(0, len(summary), 2):
        after, before = summary[index:index+2]
        old, new = before["median_ms"], after["median_ms"]
        pairs.append({"commits": before["commits"], "temperature": before["temperature"],
                      "median_improvement_percent": (old - new) / old * 100 if old and new else None,
                      "coverage_equivalent": before["coverage_signatures"] == after["coverage_signatures"] and bool(old and new),
                      "commit_attribution_equivalent": before["coordinate_signatures"] == after["coordinate_signatures"] and bool(old and new)})
    return {"arms": summary, "comparisons": pairs}


def resume(run, out):
    raw = run / "paired-samples.jsonl"
    fixtures, lock = verify_run(run, raw)
    truth = {int(commits): scale.expected(positions) for commits, positions in fixtures.items()}
    expected = []
    randomizer = random.Random(13707)
    scanners = {"before": scale.before_module(run), "after": scale.workbench_scan}
    for commits in scale.COMMITS:
        for temperature, trials in (("cold", 5), ("warm", 10)):
            for trial in range(1, trials + 1):
                order = list(scanners)
                randomizer.shuffle(order)
                expected.extend((commits, temperature, trial, arm) for arm in order)
    recovered = {}
    with raw.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                break
            key = trial_key(row)
            coordinates = {tuple(point) for point in row["coordinates"]}
            if (key in recovered or key not in expected or row["expected"] != len(truth[key[0]])
                    or row["matched"] != len(coordinates & truth[key[0]]) or row["additional"] != len(coordinates - truth[key[0]])):
                raise ValueError("Interrupted sample does not match its declared workload")
            recovered[key] = row
    write_json_once(out / "resume-configuration.json", {**lock, "recovered_trials": len(recovered),
                                                          "planned_trials": len(expected), "source_run": str(run)})
    rows = []
    with (out / "paired-samples.jsonl").open("x", encoding="utf-8") as output:
        for key in expected:
            commits, temperature, trial, arm = key
            row = recovered.get(key)
            if row is None:
                row = scale.sample(run, commits, arm, temperature, trial, scanners[arm], truth[commits])
            row = {**row, "resumed_trial": key not in recovered}
            output.write(json.dumps(row) + "\n")
            output.flush()
            rows.append(row)
    write_json_once(out / "paired-summary.json", {"recovered_trials": len(recovered), "new_trials": len(rows) - len(recovered),
                                                   **summarize(rows)})
    preservation = verify_upstream()
    write_json_once(out / "preservation-after.json", preservation)
    return int(bool(preservation["changes"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interrupted_run", type=Path)
    args = parser.parse_args()
    out = new_run_directory("re07-scale-resumed")
    print(out, flush=True)
    return resume(args.interrupted_run.resolve(), out)


if __name__ == "__main__":
    raise SystemExit(main())
