"""Paired scanner profiling on versioned, fixture-labeled Git workloads."""

import argparse
from collections import defaultdict
import cProfile
import hashlib
import hmac
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import platform
import pstats
import random
from statistics import median, quantiles
import subprocess
import sys

import psutil

from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services import workbench_scan
from scripts.re07_measure import resources, sha, verify_upstream

COMMITS = (10, 50, 100, 500, 1000)
KEY = "re07-only-public-synthetic-measurement-identity"
REPOSITORY = "scale-fixture"


def git(repository, *arguments, payload=None):
    return subprocess.run(["git", "-C", str(repository), *arguments], input=payload, capture_output=True,
                          check=True, timeout=120).stdout


def token(position):
    return "SGScale_" + hashlib.sha256(f"re07-scale-development-{position}".encode()).hexdigest()[:30] + "!"


def fixture(directory, count):
    directory.mkdir()
    git(directory, "init", "-q", "--initial-branch=main")
    data = bytearray()
    payloads = {f"credentials/path-{i:03}.conf": f'api_key="{token(i)}"\n'.encode() for i in range(108)}
    for commit in range(1, count + 1):
        data.extend((f"commit refs/heads/main\nmark :{commit}\n"
                     f"committer SecretGuard <fixtures@example.invalid> {1700000000+commit} +0000\n"
                     "data 9\nRevision\n").encode())
        files = {"revision.txt": f"Synthetic revision number {commit}\n".encode()}
        if commit == 1:
            files.update(payloads)
        if commit == 2:
            data.extend(b"D credentials/path-000.conf\n")
        if commit > 1:
            # Preserve multiple added-line coordinates for the same credential.
            files[f"repeated/copy-{commit:04}.conf"] = payloads["credentials/path-001.conf"]
        for name, content in files.items():
            data.extend(f"M 100644 inline {name}\ndata {len(content)}\n".encode() + content + b"\n")
        data.extend(b"\n")
    git(directory, "fast-import", "--quiet", payload=data)
    commits = git(directory, "rev-list", "--reverse", "HEAD").decode().splitlines()
    return commits


def expected(commits):
    head = commits[-1]
    exposed = set()
    for index in range(108):
        name = f"credentials/path-{index:03}.conf"
        credential = hmac.new(KEY.encode(), token(index).encode(), "sha256").hexdigest()
        ident = workbench_scan.identity(KEY, "finding", REPOSITORY, credential)
        path = workbench_scan.identity(KEY, "path", REPOSITORY, name)
        exposed.add((ident, "HISTORY", commits[0], path, 1))
        if index != 0:
            exposed.add((ident, "CURRENT", head, path, 1))
    credential = hmac.new(KEY.encode(), token(1).encode(), "sha256").hexdigest()
    ident = workbench_scan.identity(KEY, "finding", REPOSITORY, credential)
    for index, commit in enumerate(commits[1:], 2):
        path = workbench_scan.identity(KEY, "path", REPOSITORY, f"repeated/copy-{index:04}.conf")
        exposed.update(((ident, "HISTORY", commit, path, 1), (ident, "CURRENT", head, path, 1)))
    return exposed


def obtain(scanner, repo, workspace):
    with resources() as observed:
        scan = scanner.scan_repository(repo, key=KEY, repository=REPOSITORY, temporary_root=workspace)
    coordinates = sorted((finding["id"], row["surface"], row["commit"], row["path_locator"], row["line"])
                         for finding in scan["findings"] for row in finding["occurrences"])
    return {"status": scan["status"], "detector": scan["detector"], "coverage": scan["coverage"],
            "coordinates": coordinates, "stages_ms": scan["timings"], "unique_findings": len(scan["findings"]), **observed}


def before_module(run):
    detector_path = run / "baseline_hybrid.py"
    if not detector_path.exists():
        with detector_path.open("xb") as output:
            output.write(git(Path.cwd(), "show", "d3ae7bd:backend/ml/hybrid.py"))
    detector_spec = spec_from_file_location("re07_pinned_hybrid", detector_path)
    detector_module = module_from_spec(detector_spec)
    sys.modules[detector_spec.name] = detector_module
    detector_spec.loader.exec_module(detector_module)
    spec = spec_from_file_location("re07_pinned_baseline", run / "baseline_scanner.py")
    baseline = module_from_spec(spec)
    spec.loader.exec_module(baseline)
    baseline.scan_lines = detector_module.scan_lines
    return baseline


def open_worker(run, commits, arm):
    directory = run / f"fixture-{commits}"
    scanner = before_module(run) if arm == "before" else workbench_scan
    print(json.dumps(obtain(scanner, directory, run)))


def prepare(run):
    verification = verify_upstream()
    write_json_once(run / "preservation-before.json", verification)
    if verification["changes"]:
        raise ValueError("Frozen artifacts differ")
    reference = Path(workbench_scan.__file__)
    with (run / "baseline_scanner.py").open("xb") as output:
        output.write(reference.read_bytes())
    catalog = {}
    for commits in COMMITS:
        catalog[commits] = fixture(run / f"fixture-{commits}", commits)
    write_json_once(run / "fixture-commits.json", catalog)
    profiler = cProfile.Profile()
    sample = profiler.runcall(obtain, before_module(run), run / "fixture-100", run)
    write_json_once(run / "before-profile-scan.json", sample)
    with (run / "before-profile.txt").open("x", encoding="utf-8") as output:
        pstats.Stats(profiler, stream=output).strip_dirs().sort_stats("cumulative").print_stats(40)
    write_json_once(run / "environment.json", {"platform": platform.platform(), "python": platform.python_version(),
        "python_executable": sys.executable, "cpus_logical": psutil.cpu_count(), "cpus_physical": psutil.cpu_count(logical=False),
        "ram_bytes": psutil.virtual_memory().total, "git": git(run, "--version").decode().strip(),
        "seed": 13707, "baseline_sha256": sha(run / "baseline_scanner.py"),
        "cold_definition": "fresh Python worker; filesystem cache not purged", "warm_definition": "repeated in one process"})


def sample(run, commits, arm, temperature, trial, scanner, truth):
    try:
        if temperature == "cold":
            result = subprocess.run([sys.executable, "-m", "scripts.re07_scale", "worker", str(run), "--commits",
                                     str(commits), "--arm", arm], capture_output=True, check=True, timeout=120)
            measured = json.loads(result.stdout)
        else:
            measured = obtain(scanner, run / f"fixture-{commits}", run)
    except scanner.ScanRefused as error:
        measured = {"status": "FAILED", "reason": str(error), "coordinates": []}
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        measured = {"status": "FAILED", "reason": type(error).__name__, "coordinates": []}
    locations = {tuple(point) for point in measured["coordinates"]}
    return {"commits": commits, "arm": arm, "temperature": temperature, "trial": trial,
            "expected": len(truth), "matched": len(locations & truth), "additional": len(locations - truth), **measured}


def benchmark(run, warm, cold):
    fixtures = json.loads((run / "fixture-commits.json").read_text(encoding="utf-8"))
    arms = {"before": before_module(run), "after": workbench_scan}
    metrics = defaultdict(list)
    randomizer = random.Random(13707)
    with (run / "paired-samples.jsonl").open("x", encoding="utf-8") as output:
        for commits in COMMITS:
            truth = expected(fixtures[str(commits)])
            for temperature, trials in (("cold", cold), ("warm", warm)):
                for trial in range(1, trials + 1):
                    order = list(arms)
                    randomizer.shuffle(order)
                    for arm in order:
                        record = sample(run, commits, arm, temperature, trial, arms[arm], truth)
                        key = (commits, arm, temperature)
                        metrics[key].append(record)
                        output.write(json.dumps(record) + "\n")
                        output.flush()
            print(f"Measured {commits} commits", flush=True)
    summaries = []
    for (commits, arm, temperature), records in sorted(metrics.items()):
        successful = [record for record in records if "wall_ms" in record]
        samples = [record["wall_ms"] for record in successful]
        summaries.append({"commits": commits, "arm": arm, "temperature": temperature, "trials": len(records),
            "complete": sum(record["status"] == "COMPLETE" for record in records), "coordinate_exact": sum(
                record["matched"] == record["expected"] and record["additional"] == 0 for record in records),
            "median_ms": median(samples) if samples else None,
            "p95_ms": quantiles(samples, n=100, method="inclusive")[94] if len(samples) > 1 else None,
            "median_commits_per_second": median(commits * 1000 / time for time in samples) if samples else None,
            "max_sampled_peak_tree_bytes": max((record["sampled_peak_tree_bytes"] for record in successful), default=None),
            "median_python_cpu_ms": median(record["python_cpu_ms"] for record in successful) if samples else None,
            "median_sampled_tree_cpu_ms": median(record["sampled_tree_cpu_ms"] for record in successful) if samples else None})
    write_json_once(run / "paired-summary.json", summaries)
    write_json_once(run / "preservation-after.json", verify_upstream())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "benchmark", "worker"))
    parser.add_argument("run", type=Path, nargs="?")
    parser.add_argument("--warm", type=int, default=8)
    parser.add_argument("--cold", type=int, default=5)
    parser.add_argument("--commits", type=int, choices=COMMITS)
    parser.add_argument("--arm", choices=("before", "after"))
    args = parser.parse_args()
    if args.action == "prepare":
        run = args.run or new_run_directory("re07-scaling")
        print(run, flush=True)
        prepare(run.resolve())
    elif args.action == "benchmark":
        benchmark(args.run.resolve(), args.warm, args.cold)
    else:
        open_worker(args.run.resolve(), args.commits, args.arm)


if __name__ == "__main__":
    main()
