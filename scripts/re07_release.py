"""Create and verify the reviewed RE-07 pre-commit release candidate."""

import argparse
from datetime import datetime, timezone
from importlib import metadata
import json
from pathlib import Path
import platform
import sqlite3
import subprocess

import psutil

from backend.services.experiment_outputs import write_json_once
from backend.services.workbench import APPLICATION_ID, ISSUER_ID, POLICY, SCHEMA_VERSION
from backend.services.workbench_scan import DETECTOR, MAX_COMMITS, MAX_GIT_OUTPUT, MAX_HEAD_BYTES, MAX_METADATA_BYTES
from scripts.re07_measure import ROOT, sha, verify_upstream

REPORTS = ROOT / "docs" / "research-evaluation"
MANIFEST = REPORTS / "re07" / "experimental-freeze-manifest.json"
SOURCE_PREFIXES = ("backend/", "src/shd/", "frontend/src/", "tests/", "scripts/re07", "docs/research-evaluation/re07/")
ROOT_FILES = {"frontend/package.json", "frontend/package-lock.json", "frontend/vite.config.js", "frontend/index.html",
              "package.json", "package-lock.json", "requirements.txt", "config.lock", "gitleaks.toml", "pytest.ini",
              "docs/o1_engineering_contract.md", "docs/threat-model.md"}
RESEARCH_FILES = {"re04/frozen-development-partitions.json", "re04/reproducibility-manifest.json",
                  "re04/statistical-analysis-plan.md", "re04/experimental-protocol.md", "re04/lifecycle-comparison-protocol.md",
                  "re02/feature-schema-v1.json", "re05/evidence.json", "re06/evidence.json"}


def git(*arguments):
    return subprocess.check_output(["git", *arguments], cwd=ROOT, stderr=subprocess.DEVNULL,
                                   timeout=45).decode("utf-8", errors="replace").strip()


def version(command):
    try:
        return subprocess.check_output(command, cwd=ROOT, stderr=subprocess.DEVNULL, timeout=5).decode().strip()
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def blob_paths():
    files = git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")
    references = {(REPORTS / relative).relative_to(ROOT).as_posix() for relative in RESEARCH_FILES}
    return sorted({p for p in files if (p.startswith(SOURCE_PREFIXES) or p in ROOT_FILES or p in references)
                   and p != MANIFEST.relative_to(ROOT).as_posix() and (ROOT / p).is_file()})


def worktree_blobs(paths):
    result = subprocess.check_output(["git", "hash-object", "--stdin-paths"], cwd=ROOT,
                                     input=("\n".join(paths) + "\n").encode("utf-8"), timeout=60)
    return dict(zip(paths, result.decode("ascii").splitlines(), strict=True))


def models_and_data():
    evidence = json.loads((REPORTS / "re05" / "evidence.json").read_text(encoding="utf-8"))
    pinned = json.loads((REPORTS / "re04" / "frozen-development-partitions.json").read_text(encoding="utf-8"))
    assets = {pinned["catalog_path"]}
    training = Path(evidence["artifact_paths"]["training_summary"]).parent
    for name in ("M2", "M3", "M4"):
        asset = training / (name + ".joblib")
        if sha(ROOT / asset) != evidence["models"][name]["registry"]["artifact_hash"]:
            raise ValueError(f"Frozen model changed: {name}")
        assets.add(asset.as_posix())
    for key, value in evidence.get("artifact_paths", {}).items():
        if isinstance(value, str) and (ROOT / value).is_file():
            assets.add(value)
    return {name: sha(ROOT / name) for name in sorted(assets)}


def prepare(evidence_path):
    upstream = verify_upstream()
    if upstream["changes"]:
        raise ValueError("Upstream evidence changed")
    files = {name: {"sha256_worktree": sha(ROOT / name), "git_blob": blob}
             for name, blob in worktree_blobs(blob_paths()).items()}
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    write_json_once(MANIFEST, {
        "format": 1, "release_identity": "UNCOMMITTED_REVIEW_CANDIDATE", "base_commit": git("rev-parse", "HEAD"),
        "candidate_created_utc": datetime.now(timezone.utc).isoformat(),
        "working_tree_before_manifest": git("status", "--short").splitlines(),
        "files": files, "runtime_research_files": models_and_data(), "preserved_upstream": upstream,
        "detector": DETECTOR, "filter": "rules-only-review", "baselines": {"detection": ["B5", "B6"],
            "lifecycle": ["L0", "L1", "L2", "L3", "L4"], "validity": ["V0", "V1", "V2"],
            "ablations": [f"A{i}" for i in range(10)]},
        "policy": POLICY.model_dump(), "policy_sha256": POLICY.checksum, "evidence_schema": 1,
        "authorization": "loopback, server allowlist and assessor capability bound to a repository finding",
        "database": {"operational_id": APPLICATION_ID, "issuer_id": ISSUER_ID, "schema_version": SCHEMA_VERSION,
                     "research": "RE-04 sealed catalog and RE-06 lab schema"},
        "scanner_limits": {"reachable_commits": MAX_COMMITS, "git_output_bytes": MAX_GIT_OUTPUT,
                           "head_bytes": MAX_HEAD_BYTES, "metadata_bytes": MAX_METADATA_BYTES},
        "versions": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                     "node": version(["node", "--version"]), "git": version(["git", "--version"]),
                     "gitleaks_baseline": version(["gitleaks", "version"]),
                     "manifest_generator_python_environment": {item.metadata["Name"]: item.version for item in metadata.distributions()}},
        "hardware": {"platform": platform.platform(), "architecture": platform.machine(), "processor": platform.processor(),
                     "logical_cpus": psutil.cpu_count(), "physical_cpus": psutil.cpu_count(logical=False),
                     "ram_bytes": psutil.virtual_memory().total},
        "commands": {
            "create_environment": "py -3.12 -m venv .venv",
            "bootstrap_pip": "python -m pip install pip==26.2",
            "install_python": "python -m pip install -r requirements.txt -c docs/research-evaluation/re07/python-workbench-win-py312.lock.txt",
            "install_frontend": "cd frontend && npm ci",
            "initialize_database": "python -m scripts.re07_demo create",
            "configuration_variable": "SECRETGUARD_WORKBENCH_CONFIG",
            "start_backend": "python -m uvicorn backend.workbench_api:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log",
            "start_frontend": "cd frontend && npm run dev -- --host 127.0.0.1",
            "test_backend": "python -m pytest -q -p no:cacheprovider --junitxml=<new-report.xml>",
            "live_smoke": "python -m scripts.re07_clean_smoke",
            "test_frontend": "cd frontend && npm test && npm run build",
            "benchmark": "python -m scripts.re07_scale benchmark <fresh-copy-of-prepared-run> --warm 10 --cold 5",
            "benchmark_resume": "python -m scripts.re07_resume_scale <interrupted-run>",
            "model_check": "python -m scripts.re07_verify_models <new-model-check.json> --reference",
            "release_check": "python -m scripts.re07_release verify --commit <reviewed-commit>",
        },
        "dependency_locks": {name: files[name]["sha256_worktree"] for name in (
            "requirements.txt", "package-lock.json", "frontend/package-lock.json",
            "docs/research-evaluation/re07/python-workbench-win-py312.lock.txt",
            "docs/research-evaluation/re07/python-research-models-win-py312.lock.txt",
        )},
        "experiment_runner": "scripts.re07_scale:v1 and scripts.re07_measure:v1",
        "metric_contract": "docs/research-evaluation/re04/statistical-analysis-plan.md",
        "development_partitions": "docs/research-evaluation/re04/frozen-development-partitions.json",
        "known_exclusions": ["dirty or untracked worktree", "unreachable and reflog-only history", "real provider validation",
                             "binary, split and multiline credentials", "multi-tenant operation"],
        "evidence_receipt": evidence_path.resolve().relative_to(ROOT).as_posix(), "verification": evidence,
    })


def verify(commit):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    failures = []
    if commit:
        actual = {}
        for entry in git("ls-tree", "-r", "-z", commit).rstrip("\0").split("\0"):
            info, name = entry.split("\t", 1)
            actual[name] = info.split()[2]
    else:
        actual = worktree_blobs([name for name in manifest["files"] if (ROOT / name).is_file()])
    for name, expected in manifest["files"].items():
        if actual.get(name) != expected["git_blob"]:
            failures.append(name)
    if commit:
        path = MANIFEST.relative_to(ROOT).as_posix()
        if actual.get(path) != worktree_blobs([path])[path]:
            failures.append(path)
        if git("merge-base", manifest["base_commit"], commit) != manifest["base_commit"]:
            failures.append("release base ancestry")
    for name, expected in manifest["runtime_research_files"].items():
        if not (ROOT / name).is_file() or sha(ROOT / name) != expected:
            failures.append(name)
    failures.extend(verify_upstream()["changes"])
    print(json.dumps({"commit": git("rev-parse", commit) if commit else None, "files_checked": len(manifest["files"]),
                      "failures": sorted(set(failures)), "status": "FAIL" if failures else "PASS"}, indent=2))
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify"))
    parser.add_argument("--commit", help="verify a manually committed candidate")
    parser.add_argument("--evidence", type=Path, default=MANIFEST.with_name("evidence.json"))
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.evidence)
        return 0
    return verify(args.commit)


if __name__ == "__main__":
    raise SystemExit(main())
