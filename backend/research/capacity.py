"""Capacity-only measurements using inert identifiers and numeric values."""

import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter

from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.resource_profile import profile_child_process

from .db import ResearchError, connect
from .features import FEATURE_NAMES
from .ingest import import_samples, register, validate


def oid(number):
    return f"id_{number:032x}"


def registration(version):
    return {"family": "SG-Detection", "version": version, "purpose": "capacity",
            "source": "synthetic", "source_id": oid(1), "policy_hash": "a" * 64}


def records(count):
    for index in range(count):
        yield {
            "id": oid(index), "repo_group": oid(index // 25), "credential_id": oid(index),
            "credential_family": oid(index), "fixture_family": oid(index // 25),
            "location_id": oid(index), "category": "generic",
            "annotation": {"reviewer_id": oid(1), "label": "positive" if index % 2 else "negative"},
            "features": {"schema_version": 1, "extractor_hash": "b" * 64,
                         "values": dict.fromkeys(FEATURE_NAMES, 1)},
        }


def measure(path, count):
    with connect(path) as db:
        register(db, registration(1))
        register(db, registration(2))
    rows = list(records(count))
    started = perf_counter()
    with connect(path) as db:
        imported = import_samples(db, "SG-Detection", 1, rows)
    import_seconds = perf_counter() - started
    with connect(path) as db:
        samples = []
        for index in range(21):
            started = perf_counter()
            result = db.execute(
                "SELECT a.label, f.vector FROM annotations a JOIN feature_vectors f "
                "ON (f.dataset_id,f.sample_id)=(a.dataset_id,a.sample_id) "
                "WHERE a.dataset_id=? AND a.sample_id=?",
                (imported["id"], rows[index % count]["id"]),
            ).fetchone()
            if result is None:
                raise RuntimeError("Capacity lookup did not return the imported row")
            samples.append((perf_counter()-started)*1000)
        try:
            import_samples(db, "SG-Detection", 2, [rows[0], rows[0]])
        except ResearchError as error:
            if "duplicate" not in str(error):
                raise
        else:
            raise RuntimeError("Duplicate was accepted")
        counts = {table: db.execute(f"SELECT count(*) FROM {table} WHERE dataset_id=?",
                                    (imported["id"],)).fetchone()[0]
                  for table in ("samples", "annotations", "feature_vectors")}
        duplicate_rows = db.execute("SELECT count(*) FROM samples WHERE dataset_id<>?",
                                    (imported["id"],)).fetchone()[0]
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_errors = db.execute("PRAGMA foreign_key_check").fetchall()
        validate(db, "SG-Detection", 1, verify=True)
    if set(counts.values()) != {count} or duplicate_rows or integrity != "ok" or foreign_errors:
        raise RuntimeError("Capacity integrity check failed")
    return {"records": count, "import_seconds": import_seconds, "database_bytes": path.stat().st_size,
            "median_indexed_query_ms": median(samples), "query_repetitions": len(samples),
            "duplicate_rejected": True, "post_rejection_rows": duplicate_rows,
            "integrity": integrity, "row_counts": counts, "checksum": imported["checksum"],
            "checksum_verified": True}


def process_peak_bytes():
    if os.name == "nt":
        import psutil
        return psutil.Process().memory_info().peak_wset
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, metavar=("DATABASE", "COUNT"))
    args = parser.parse_args()
    if args.worker:
        database, count = args.worker
        print(json.dumps({**measure(Path(database), int(count)), "worker_peak_rss_bytes": process_peak_bytes()}))
        return
    run = new_run_directory("re02-capacity")
    print(run, flush=True)
    results = []
    failed = False
    for count in (2000, 10000, 25000):
        profile = profile_child_process(
            [sys.executable, "-m", "backend.research.capacity", "--worker",
             str(run / f"capacity-{count}.sqlite3"), str(count)],
            Path(__file__).resolve().parents[2],
        )
        if profile["returncode"]:
            failed = True
            result = {"records": count, "status": "failed", "exit_code": profile["returncode"]}
        else:
            result = {**json.loads(profile["stdout"]), "status": "complete"}
        results.append(result)
    write_json_once(run / "capacity.json", {
        "purpose": "capacity_only_not_a_training_or_evaluation_corpus",
        "method": "one isolated SQLite database and child process per size",
        "results": results,
    })
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
