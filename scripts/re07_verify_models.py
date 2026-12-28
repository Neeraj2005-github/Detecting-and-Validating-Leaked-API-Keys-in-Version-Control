"""Verify only the checksum-pinned RE-05 serialized development models."""

import argparse
from contextlib import closing
import hashlib
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
import json
from pathlib import Path
import sqlite3

from backend.services.experiment_outputs import write_json_once

ROOT = Path(__file__).resolve().parents[1]
MODEL_PACKAGES = ("joblib", "numpy", "scikit-learn", "xgboost")


def installed(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def validation_pair(evidence, inputs=None):
    research = ROOT / "docs/research-evaluation"
    approved = json.loads((research / "re04/frozen-development-partitions.json").read_text(encoding="utf-8"))
    seal = json.loads((research / "re04/reproducibility-manifest.json").read_text(encoding="utf-8"))
    catalog = inputs / "development.sqlite3" if inputs else ROOT / approved["catalog_path"]
    catalog_hash = hashlib.sha256(catalog.read_bytes()).hexdigest()
    reference_path = inputs / "validation-predictions.json" if inputs else ROOT / evidence["artifact_paths"]["validation_predictions"]
    predictions = reference_path.read_bytes()
    reference_hash = hashlib.sha256(predictions).hexdigest()
    if (approved["independent_partitions"] or catalog_hash != seal["development_database_sha256"]
            or reference_hash != evidence["artifact_hashes"]["validation_predictions"]):
        raise ValueError("Frozen development catalog or prediction digest differs")
    with closing(sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        rows = db.execute("""SELECT m.sample_id, f.vector FROM split_members m
            JOIN datasets d ON d.id=m.dataset_id
            JOIN feature_vectors f ON (f.dataset_id,f.sample_id)=(m.dataset_id,m.sample_id)
            WHERE d.family='SG-Detection' AND d.version=2 AND m.split_version=1
            AND m.partition='validation' AND f.schema_version=1 ORDER BY m.sample_id""").fetchall()
    reference = json.loads(predictions)
    if len(rows) != 1750 or [key for key, _ in rows] != [row["id"] for row in reference]:
        raise ValueError("Frozen model validation population differs")
    return [json.loads(vector) for _, vector in rows], reference, {"dataset_sha256": catalog_hash,
                                                                  "predictions_sha256": reference_hash, "rows": len(rows)}


def verify(reference=False, frozen_inputs=None):
    report = ROOT / "docs/research-evaluation/re05/evidence.json"
    evidence = json.loads(report.read_text(encoding="utf-8"))
    directory = frozen_inputs or (ROOT / evidence["artifact_paths"]["training_summary"]).parent
    required = {name: evidence["library_versions"][name] for name in MODEL_PACKAGES}
    versions = {name: installed(name) for name in MODEL_PACKAGES}
    comparison = validation_pair(evidence, frozen_inputs) if reference and required == versions else None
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
                inputs = comparison[0] if comparison else [[0.0] * 14, [0.5] * 14, [1.0] * 14]
                from threadpoolctl import threadpool_limits

                with threadpool_limits(limits=1):
                    scores = model.predict_proba(np.array(inputs))
                valid = (scores.shape == (len(inputs), 2) and bool(np.isfinite(scores).all())
                         and bool(np.allclose(scores.sum(1), 1)))
                row["status"] = "PASS" if valid else "INVALID_PROBABILITIES"
                if valid and comparison:
                    positive = scores[:, 1]
                    recorded = np.array([entry["scores"][name] for entry in comparison[1]])
                    decisions = np.array([entry["decisions"][name] for entry in comparison[1]])
                    threshold = evidence["models"][name]["threshold"]
                    maximum = float(np.max(np.abs(positive - recorded)))
                    disagreements = int(np.count_nonzero((positive >= threshold) != decisions))
                    row.update(status="PASS" if maximum <= 1e-12 and disagreements == 0 else "REFERENCE_MISMATCH",
                               matched_decisions=int(len(decisions) - disagreements),
                               exactly_equal_probabilities=int(np.count_nonzero(positive == recorded)),
                               max_absolute_probability_delta=maximum, probability_tolerance=1e-12)
                elif valid:
                    row["probe_probabilities"] = scores.tolist()
        rows.append(row)
    return {"required_re05": required, "observed": versions, "reference": comparison[2] if comparison else None,
            "models": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference", action="store_true", help="compare against frozen development-validation predictions")
    parser.add_argument("--frozen-inputs", type=Path, help="directory containing checksum-identical copies of frozen inputs")
    args = parser.parse_args()
    result = verify(args.reference, args.frozen_inputs)
    write_json_once(args.output, result)
    print(json.dumps(result, indent=2))
    accepted = {"PASS"} if args.reference else {"PASS", "NOT_SUPPORTED_VERSION_MISMATCH"}
    return int(any(row["status"] not in accepted for row in result["models"]))


if __name__ == "__main__":
    raise SystemExit(main())
