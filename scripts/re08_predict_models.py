"""Inference-only runner for the checksum-pinned RE-05 packages."""

import argparse
import hashlib
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
from time import perf_counter_ns

from backend.services.experiment_outputs import write_json_once

PACKAGES = ("joblib", "numpy", "scikit-learn", "xgboost")
ARMS = ("M2", "M3", "M4")


def run(packet, manifest, models):
    import joblib
    import numpy as np
    from threadpoolctl import threadpool_limits

    versions = {name: version(name) for name in PACKAGES}
    if versions != manifest["ml_versions"]:
        raise ValueError("Frozen RE-05 library versions are required")
    if hashlib.sha256(packet).hexdigest() != manifest["sealed_candidate_inputs_sha256"]:
        raise ValueError("Candidate inference input differs from the seal")
    entries = json.loads(packet)
    if any(set(item) != {"id", "vector", "rule_retained"} or len(item["vector"]) != 14 for item in entries):
        raise ValueError("Unexpected feature payload")
    matrix = np.asarray([item["vector"] for item in entries], dtype=float)
    if not np.isfinite(matrix).all():
        raise ValueError("Nonfinite feature vector")
    results = [{"id": item["id"], "decisions": {"M0": True, "M1": item["rule_retained"]}, "scores": {}} for item in entries]
    timings = {}
    with threadpool_limits(limits=1):
        for arm in ARMS:
            model_config = manifest["ml_models"][arm]
            payload = (models / f"{arm}.joblib").read_bytes()
            if hashlib.sha256(payload).hexdigest() != model_config["sha256"]:
                raise ValueError(f"Frozen model artifact differs for {arm}")
            model = joblib.load(BytesIO(payload))
            stages = []
            for _ in range(5):
                start = perf_counter_ns()
                scores = model.predict_proba(matrix)[:, 1]
                stages.append(perf_counter_ns() - start)
            if not np.isfinite(scores).all() or not np.all((0 <= scores) & (scores <= 1)):
                raise ValueError("Invalid score")
            for result, score in zip(results, scores, strict=True):
                result["scores"][arm] = float(score)
                result["decisions"][arm] = bool(score >= model_config["threshold"])
            timings[arm] = stages
    return {"predictions": results, "versions": versions, "batch_inference_ns": timings,
            "input_sha256": manifest["sealed_candidate_inputs_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("model_manifest", type=Path)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prediction = run(args.inputs.read_bytes(), json.loads(args.model_manifest.read_text(encoding="utf-8")), args.artifacts)
    write_json_once(args.output, prediction)


if __name__ == "__main__":
    main()
