"""Verify only the checksum-pinned RE-05 serialized development models."""

import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
import json
from pathlib import Path

from backend.services.experiment_outputs import write_json_once

ROOT = Path(__file__).resolve().parents[1]
MODEL_PACKAGES = ("joblib", "numpy", "scikit-learn", "xgboost")


def installed(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def verify():
    report = ROOT / "docs/research-evaluation/re05/evidence.json"
    evidence = json.loads(report.read_text(encoding="utf-8"))
    directory = (ROOT / evidence["artifact_paths"]["training_summary"]).parent
    required = {name: evidence["library_versions"][name] for name in MODEL_PACKAGES}
    versions = {name: installed(name) for name in MODEL_PACKAGES}
    rows = []
    for name in ("M2", "M3", "M4"):
        checksum = evidence["models"][name]["registry"]["artifact_hash"]
        try:
            content = (directory / (name + ".joblib")).read_bytes()
        except OSError:
            rows.append({"model": name, "sha256": checksum, "status": "ARTIFACT_UNAVAILABLE"})
            continue
        actual = hashlib.sha256(content).hexdigest()
        row = {"model": name, "sha256": actual, "status": "INTEGRITY_FAILURE"}
        if actual == checksum:
            row["status"] = "NOT_SUPPORTED_VERSION_MISMATCH"
            if required == versions:
                import joblib
                import numpy as np

                model = joblib.load(BytesIO(content))
                probes = np.array([[0.0] * 14, [0.5] * 14, [1.0] * 14])
                scores = model.predict_proba(probes)
                valid = scores.shape == (3, 2) and bool(np.isfinite(scores).all()) and bool(np.allclose(scores.sum(1), 1))
                row.update(status="PASS" if valid else "INVALID_PROBABILITIES", probe_probabilities=scores.tolist())
        rows.append(row)
    return {"required_re05": required, "observed": versions, "models": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = verify()
    write_json_once(args.output, result)
    print(json.dumps(result, indent=2))
    return int(any(row["status"] not in {"PASS", "NOT_SUPPORTED_VERSION_MISMATCH"} for row in result["models"]))


if __name__ == "__main__":
    raise SystemExit(main())
