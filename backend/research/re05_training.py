"""Development-only model comparison on the sealed RE-04 corpus."""

import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path
import shutil
from time import perf_counter

import joblib
import numpy as np
import psutil
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier

from backend.evaluation_rates import confusion_metrics
from backend.ml import detector
from backend.services.experiment_outputs import new_run_directory, write_json_once

from .contracts import digest
from .corpus_conference import project_git, read_json
from .corpus_detection_v2 import generate_detection_v2
from .db import ResearchError, connect
from .experiments import register_model
from .features import FEATURE_NAMES, registry
from .ingest import validate
from .partition import require_training_ready

DOCS = Path(__file__).resolve().parents[2] / "docs/research-evaluation"
FAMILY = "SG-Detection"
SEED = 13704
DEV_VERSION = 2
SPLIT = 1
MODELS = {"M2": "logistic", "M3": "forest", "M4": "xgboost"}
GROUPS = {"entropy": (0, 1), "lexical": tuple(range(2, 8)), "context": (8, 9, 12, 13),
          "representation": (10, 11)}
ABLATIONS = {
    "A0": GROUPS["entropy"], "A1": GROUPS["lexical"], "A2": tuple(range(8)), "A3": GROUPS["context"],
    "A4": tuple(range(10)) + (12, 13), "A5": tuple(range(14)), "A6": tuple(i for i in range(14) if i != 2),
    "A7": tuple(i for i in range(14) if i != 10),
}
POLICY = {"seed": SEED, "cv_folds": 5, "cv_objective": "average_precision",
          "no_filter_recall_margin": 0.02, "rule_recall_margin": 0.02, "historical_floor": 0.90,
          "selection": "lower FDR then higher recall then faster training; strict improvement versus keep-all",
          "review_width": 0.05, "bootstrap_replicates": 2000, "bootstrap_min_groups": 10,
          "workers": 1, "search_budget_seconds": 3600}
GRIDS = {
    "M2": {"C": (0.1, 1, 10), "weighted": (False, True)},
    "M3": {"max_depth": (6, 12), "min_samples_leaf": (2, 8), "weighted": (False, True)},
    "M4": {"max_depth": (2, 4), "learning_rate": (0.05, 0.15), "n_estimators": (100, 200),
           "weighted": (False, True)},
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_rows(db, expected):
    data, split = require_training_ready(db, FAMILY, DEV_VERSION, SPLIT, authorized_development=True)
    if (validate(db, FAMILY, DEV_VERSION, verify=True)["checksum"] != expected["dataset_hash"]
            or split["digest"] != expected["split_hash"]):
        raise ResearchError("Development catalog does not match pinned checksum")
    rows = [dict(row) for row in db.execute(
        """SELECT s.id,s.repo_group,s.credential_id,s.credential_family,s.fixture_family,s.category,
                  a.label,f.vector,f.schema_version,m.partition,m.component
           FROM split_members m JOIN samples s ON (s.dataset_id,s.id)=(m.dataset_id,m.sample_id)
           JOIN annotations a ON (a.dataset_id,a.sample_id)=(m.dataset_id,m.sample_id)
           JOIN feature_vectors f ON (f.dataset_id,f.sample_id)=(m.dataset_id,m.sample_id)
           WHERE m.dataset_id=? AND m.split_version=? ORDER BY m.sample_id""", (data["id"], SPLIT))]
    partitions = {part: [row for row in rows if row["partition"] == part] for part in ("train", "validation")}
    if len(rows) != 10000 or any(row["schema_version"] != 1 for row in rows):
        raise ResearchError("Unexpected RE-05 sample count or feature schema")
    for part, selected in partitions.items():
        if dict(Counter(row["label"] for row in selected)) != expected["counts"][part]:
            raise ResearchError("Frozen development label counts differ")
    for field in ("repo_group", "credential_id", "credential_family", "fixture_family", "component", "vector"):
        if {row[field] for row in partitions["train"]} & {row[field] for row in partitions["validation"]}:
            raise ResearchError("Prohibited development partition overlap")
    return partitions


def rule_matrix(partitions):
    """Replay the approved sources to apply the existing M1 deterministic rules to actual inputs."""
    decisions, vectors = [], []

    def observe(value, path, line, encoded):
        rule = detector._literal_suppression_reason(value, path, line)
        decisions.append(not (rule or detector._heuristic_false_positive(value, path, line)))

    started = perf_counter()
    rows, provenance = generate_detection_v2("expanded", observe=observe)
    source = read_json(DOCS / "re03" / "conference-evidence.json")
    if digest(rows) != source["manifests"]["SG-Detection"]["row_manifest_digest"]:
        raise ResearchError("Observable replay no longer reproduces the pinned detection data")
    indexed = {row["id"]: (row, entry, decision) for row, entry, decision in zip(rows, provenance, decisions, strict=True)}
    for part, frozen in partitions.items():
        selected = set()
        for row in frozen:
            item, _, _ = indexed[row["id"]]
            values = [item["features"]["values"][name] for name in FEATURE_NAMES]
            if values != json.loads(row["vector"]) or item["annotation"]["label"] != row["label"]:
                raise ResearchError("Label or feature mismatch in source replay")
            selected.add(row["id"])
        vectors.append([indexed[key][1] for key in sorted(selected)])
    for field in ("near_duplicate_group", "paired_template", "parent_sample_id"):
        groups = [{item.get(field) for item in section if item.get(field) is not None} for section in vectors]
        if groups[0] & groups[1]:
            raise ResearchError("Related synthetic sources cross the development boundary")
    return indexed, perf_counter() - started


def metrics(truth, kept):
    tp = int(np.sum(truth & kept))
    fp = int(np.sum(~truth & kept))
    fn = int(np.sum(truth & ~kept))
    tn = int(np.sum(~truth & ~kept))
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, **confusion_metrics(tp, fp, fn, tn),
            "total": len(truth), "decision_coverage": 1.0,
            "specificity": tn / (tn + fp) if tn + fp else None,
            "false_negative_rate": fn / (fn + tp) if fn + tp else None}


def threshold_for(truth, scores, floor):
    # Prefix sums over tied score groups produce the exact validation PR frontier.
    order = np.argsort(-scores, kind="stable")
    sorted_scores = scores[order]
    last = np.r_[np.flatnonzero(sorted_scores[:-1] != sorted_scores[1:]), len(truth) - 1]
    tp = truth[order].cumsum()[last]
    count = last + 1
    eligible = np.flatnonzero(tp / truth.sum() >= floor)
    best = min(eligible, key=lambda i: ((count[i] - tp[i]) / count[i], -tp[i], -sorted_scores[last[i]]))
    return float(sorted_scores[last[best]])


def estimator(arm, parameters, y):
    cfg = dict(parameters)
    weighted = cfg.pop("weighted")
    class_weight = "balanced" if weighted else None
    if arm == "M2":
        return make_pipeline(StandardScaler(), LogisticRegression(**cfg, class_weight=class_weight,
                                                                   max_iter=500, random_state=SEED))
    if arm == "M3":
        return RandomForestClassifier(**cfg, n_estimators=200, class_weight=class_weight, n_jobs=1, random_state=SEED)
    return XGBClassifier(**cfg, n_jobs=1, random_state=SEED, tree_method="hist",
                         scale_pos_weight=int((~y).sum()) / int(y.sum()) if weighted else 1)


def train_fit(arm, params, x, y):
    started = perf_counter()
    model = estimator(arm, params, y)
    model.fit(x, y.astype(np.int8))
    return model, perf_counter() - started


def scores_for(model, x):
    started = perf_counter()
    scores = model.predict_proba(x)[:, 1]
    elapsed = perf_counter() - started
    individual = []
    for index in np.linspace(0, len(x) - 1, 24, dtype=int):
        start = perf_counter()
        model.predict_proba(x[index:index+1])
        individual.append(perf_counter() - start)
    return scores, elapsed, {"median": float(np.median(individual)), "p95": float(np.percentile(individual, 95))}


def bootstrap(y, reference, candidate, groups):
    unique = sorted(set(groups))
    if len(unique) < POLICY["bootstrap_min_groups"]:
        return {"groups": len(unique), "status": "descriptive only"}
    counts = np.array([[np.sum(y[g] & reference[g]), np.sum(~y[g] & reference[g]),
                        np.sum(y[g] & candidate[g]), np.sum(~y[g] & candidate[g]), y[g].sum()]
                       for group in unique for g in [groups == group]])
    rng = np.random.default_rng(SEED)
    sample = counts[rng.integers(len(unique), size=(POLICY["bootstrap_replicates"], len(unique)))].sum(axis=1)
    returns = {"recall": (sample[:, 2] - sample[:, 0]) / sample[:, 4],
               "false_discovery_rate": sample[:, 3] / (sample[:, 2] + sample[:, 3])
               - sample[:, 1] / (sample[:, 0] + sample[:, 1])}
    return {"groups": len(unique), "resamples": POLICY["bootstrap_replicates"],
            "seed": SEED, "interval_95": {k: np.percentile(v, [2.5, 97.5]).tolist() for k, v in returns.items()}}


def strata(rows, entries, y, kept):
    result = {}
    for field, values in {"category": [row["category"] for row in rows],
                          "context": [entries[row["id"]][1]["scenario_family"] for row in rows]}.items():
        result[field] = {}
        for member in sorted(set(values)):
            mask = np.asarray(values) == member
            group_count = len({row["component"] for row, item in zip(rows, values, strict=True) if item == member})
            result[field][member] = {"groups": group_count, **metrics(y[mask], kept[mask])}
    return result


def score_report(y, scores, kept, threshold, run_seconds, individual):
    levels = np.linspace(0, 1, 101)
    thresholds = [{"threshold": float(level), **metrics(y, scores >= level),
                   "review_fraction": float(np.mean((scores < level) & (scores >= level - POLICY["review_width"])))}
                  for level in levels]
    bins = []
    for low in np.linspace(0, .9, 10):
        mask = (scores >= low) & ((scores < low + .1) if low < .89 else (scores <= 1))
        if mask.any():
            bins.append({"n": int(mask.sum()), "mean_score": float(scores[mask].mean()), "event_rate": float(y[mask].mean())})
    return {"metrics": metrics(y, kept), "threshold": threshold, "batch_inference_seconds": run_seconds,
            "individual_inference_seconds": individual, "average_precision": average_precision_score(y, scores),
            "roc_auc": roc_auc_score(y, scores), "brier": float(np.mean((scores-y)**2)),
            "calibration_bins": bins, "threshold_sensitivity": thresholds,
            "review_fraction": float(np.mean((scores < threshold) & (scores >= threshold - POLICY["review_width"])))}


def make_training_run(run):
    approved = read_json(DOCS / "re04" / "frozen-development-partitions.json")
    evidence = read_json(DOCS / "re04" / "reproducibility-manifest.json")
    original = Path(approved["catalog_path"])
    if sha(original) != evidence["development_database_sha256"] or approved["independent_partitions"]:
        raise ResearchError("Pinned catalog bytes or development scope changed")
    catalog = run / "registry.sqlite3"
    shutil.copyfile(original, catalog)
    with connect(catalog) as db:
        parts = load_rows(db, approved["families"][FAMILY])
    replay, extraction_time = rule_matrix(parts)
    train, val = (parts[k] for k in ("train", "validation"))
    x, v = (np.array([json.loads(row["vector"]) for row in section]) for section in (train, val))
    y, vy = (np.array([row["label"] == "positive" for row in section]) for section in (train, val))
    g, vg = (np.array([row["component"] for row in section]) for section in (train, val))
    rules = np.array([replay[row["id"]][2] for row in val])
    reference = metrics(vy, np.ones(len(val), dtype=bool))
    rule_metrics = metrics(vy, rules)
    floor = max(POLICY["historical_floor"], reference["recall"] - POLICY["no_filter_recall_margin"],
                rule_metrics["recall"] - POLICY["rule_recall_margin"])
    folds = list(StratifiedGroupKFold(n_splits=POLICY["cv_folds"], shuffle=True, random_state=SEED).split(x, y, g))
    if any(len(set(y[a])) != 2 or len(set(y[b])) != 2 or set(g[a]) & set(g[b]) for a, b in folds):
        raise ResearchError("Group-aware training fold lacks class coverage or crosses a group")
    config = {**POLICY, "floor": floor, "feature_schema": registry(), "grids": GRIDS, "ablation_columns": ABLATIONS,
              "git_commit": project_git("rev-parse", "HEAD"), "fold_membership_digest": digest(
                  [[train[int(index)]["id"] for index in b] for _, b in folds]),
              "frozen_dataset": approved["families"][FAMILY]}
    write_json_once(run / "configuration.json", config)
    comparison = {"M0": {"metrics": reference}, "M1": {"metrics": rule_metrics}}
    predictions = {"M0": np.ones(len(val), dtype=bool), "M1": rules}
    scored, search, fitted = {}, {}, {}
    started = perf_counter()
    with threadpool_limits(limits=1):
        for arm, grid in GRIDS.items():
            outcomes = []
            for vals in itertools.product(*grid.values()):
                if perf_counter() - started >= POLICY["search_budget_seconds"]:
                    raise ResearchError("Preregistered search budget expired")
                params = dict(zip(grid, vals, strict=True))
                fold_scores, durations = [], []
                for fit, test in folds:
                    model, seconds = train_fit(arm, params, x[fit], y[fit])
                    fold_scores.append(average_precision_score(y[test], model.predict_proba(x[test])[:, 1]))
                    durations.append(seconds)
                outcomes.append({"parameters": params, "fold_average_precision": fold_scores,
                                 "mean_average_precision": float(np.mean(fold_scores)), "fit_seconds": durations})
            search[arm] = outcomes
            best = min(outcomes, key=lambda item: (-item["mean_average_precision"], digest(item["parameters"])))
            model, duration = train_fit(arm, best["parameters"], x, y)
            score, infer, single = scores_for(model, v)
            threshold = threshold_for(vy, score, floor)
            keep = score >= threshold
            artifact = run / (arm + ".joblib")
            with artifact.open("xb") as stream:
                joblib.dump(model, stream, compress=3)
            artifact_hash = sha(artifact)
            key = "id_" + digest([arm, config["frozen_dataset"]["split_hash"], artifact_hash])[:32]
            with connect(catalog) as db:
                registered = register_model(db, FAMILY, DEV_VERSION,
                                            {"id": key, "kind": MODELS[arm], "artifact_hash": artifact_hash,
                                             "split_version": SPLIT}, authorized_development=True)
            report = score_report(vy, score, keep, threshold, infer, single)
            comparison[arm] = {**report, "training_seconds": duration, "selected_parameters": best["parameters"],
                               "artifact": artifact.name, "artifact_bytes": artifact.stat().st_size,
                               "registry": registered, "feature_schema_digest": digest(registry())}
            predictions[arm], scored[arm], fitted[arm] = keep, score, model
        eligible = [a for a in MODELS if comparison[a]["metrics"]["false_discovery_rate"] < reference["false_discovery_rate"]
                    and comparison[a]["metrics"]["recall"] >= floor]
        winner = min(eligible, key=lambda a: (comparison[a]["metrics"]["false_discovery_rate"],
                      -comparison[a]["metrics"]["recall"], comparison[a]["training_seconds"], a), default="M0")
        ablation_arm = winner if winner in MODELS else "M2"
        params = comparison[ablation_arm]["selected_parameters"]
        ablations = {}
        for arm, cols in ABLATIONS.items():
            model, duration = train_fit(ablation_arm, params, x[:, cols], y)
            score, infer, single = scores_for(model, v[:, cols])
            cutoff = threshold_for(vy, score, floor)
            ablations[arm] = {**score_report(vy, score, score >= cutoff, cutoff, infer, single),
                              "feature_count": len(cols), "training_seconds": duration,
                              "features": [FEATURE_NAMES[i] for i in cols]}
    for arm, keep in predictions.items():
        comparison[arm]["strata"] = strata(val, replay, vy, keep)
        comparison[arm]["paired_vs_rule"] = bootstrap(vy, rules, keep, vg)
        comparison[arm]["paired_vs_no_filter"] = bootstrap(vy, predictions["M0"], keep, vg)
    write_json_once(run / "validation-predictions.json", [
        {"id": row["id"], "component": row["component"], "expected": row["label"], "category": row["category"],
         "decisions": {arm: bool(keep[i]) for arm, keep in predictions.items()},
         "scores": {arm: float(values[i]) for arm, values in scored.items()}}
        for i, row in enumerate(val)])
    coefficients = fitted["M2"].steps[-1][1].coef_[0]
    explanation = {"M2_standardized_coefficients": dict(zip(FEATURE_NAMES, coefficients.tolist(), strict=True))}
    for arm in ("M3", "M4"):
        explanation[f"{arm}_feature_importance"] = dict(zip(FEATURE_NAMES, fitted[arm].feature_importances_.tolist(), strict=True))
    process = psutil.Process()
    if winner == "M4":
        import xgboost as xgb
        chosen = fitted[winner]
        attributions = chosen.get_booster().predict(xgb.DMatrix(v), pred_contribs=True)
        explanation["M4_tree_shap_mean_abs"] = dict(zip(FEATURE_NAMES, np.mean(np.abs(attributions[:, :-1]), axis=0).tolist(), strict=True))
        explanation["M4_examples"] = {kind: {"id": val[int(index)]["id"],
            "strongest": sorted(zip(FEATURE_NAMES, attributions[index, :-1].tolist(), strict=True), key=lambda r: -abs(r[1]))[:3]}
            for kind, mask in {"tp": vy & predictions[winner], "tn": ~vy & ~predictions[winner],
                               "fp": ~vy & predictions[winner], "fn": vy & ~predictions[winner],
                               "review": (scored[winner] < comparison[winner]["threshold"]) &
                               (scored[winner] >= comparison[winner]["threshold"] - POLICY["review_width"])}.items()
            for index in np.flatnonzero(mask)[:1]}
    write_json_once(run / "search.json", search)
    write_json_once(run / "training-summary.json", {
        "comparison": comparison, "ablation": ablations, "ablation_family": ablation_arm, "candidate_winner": winner,
        "score_floor": floor, "explainability": explanation,
        "feature_source_replay_seconds": extraction_time, "cv_and_fit_seconds": perf_counter() - started,
        "process_rss_bytes_at_end": process.memory_info().rss,
        "process_peak_working_set_bytes": getattr(process.memory_info(), "peak_wset", None),
        "training_components": len(set(g)), "validation_components": len(set(vg)),
        "critical_selection_pending": "historical same-candidate transfer gate", "configuration_digest": digest(config)})


if __name__ == "__main__":
    run = new_run_directory("re05-training")
    print(run, flush=True)
    make_training_run(run)
