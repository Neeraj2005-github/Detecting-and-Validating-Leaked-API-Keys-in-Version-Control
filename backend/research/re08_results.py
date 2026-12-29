"""Join sealed oracles after prediction and report explicit evaluation denominators."""

from collections import Counter, defaultdict
import json
from math import sqrt
from random import Random
from statistics import median

import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

from backend.services.experiment_outputs import write_json_once
from scripts.re07_measure import verify_upstream

from .re08 import DOCS, point, read


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def binary(tp, fp, tn, fn):
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": rate(tp, tp + fp), "recall": rate(tp, tp + fn),
            "f1": rate(2 * tp, 2 * tp + fp + fn), "fpr": rate(fp, fp + tn), "fdr": rate(fp, tp + fp),
            "balanced_accuracy": ((tp / (tp + fn) + tn / (tn + fp)) / 2) if (tp+fn)*(tn+fp) else None,
            "mcc": rate(tp * tn - fp * fn, sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)))}


def paired_interval(groups, field):
    # A leading success numerator and a trailing denominator for each opposite arm.
    values = list(groups.values())
    def measure(selected):
        total = np.sum(selected, axis=0)
        return total[0] / total[1] - total[2] / total[3] if total[1] and total[3] else None
    point_estimate = measure(values) if values else None
    random = Random(13704)
    draws = [value for _ in range(2000) if values and
             (value := measure(random.choices(values, k=len(values)))) is not None]
    return {"contrast": field, "group_count": len(values), "estimate": point_estimate, "valid_draws": len(draws),
            "confidence_95": np.quantile(draws, [.025, .975]).tolist() if draws and len(values) >= 8 else None}


def evaluate_candidates(run):
    oracle = {row["id"]: row for row in read(run / "candidate-oracle.json")}
    predicted = read(run / "model-predictions.json")
    repeat = read(run / "model-predictions-repeat.json")
    pin = read(run / "model-inference-config.json")["sealed_candidate_inputs_sha256"]
    if predicted["input_sha256"] != pin or repeat["input_sha256"] != pin:
        raise ValueError("Model predictions do not bind sealed inputs")
    if set(oracle) != {row["id"] for row in predicted["predictions"]} or len(oracle) != len(predicted["predictions"]):
        raise ValueError("Model prediction IDs disagree with the sealed candidate population")
    pairs = [{**oracle[row["id"]], **row} for row in predicted["predictions"]]
    summary, curves, families = {}, {}, []
    contrasts = defaultdict(lambda: [0, 0, 0, 0])
    for row in pairs:
        for index, arm in ((0, "M3"), (2, "M1")):
            if row["decisions"][arm]:
                contrasts[row["group"]][index] += row["expected"] == "negative"
                contrasts[row["group"]][index+1] += 1
    for arm in ("M0", "M1", "M2", "M3", "M4", "M-NEG"):
        counts = defaultdict(Counter)
        for row in pairs:
            key = (row["expected"] == "positive", row["decisions"].get(arm, False))
            counts[row["family"]][key] += 1
        total = Counter()
        for family, items in sorted(counts.items()):
            total.update(items)
            families.append({"arm": arm, "family": family, **binary(items[True, True], items[False, True],
                                                                     items[False, False], items[True, False])})
        summary[arm] = binary(total[True, True], total[False, True], total[False, False], total[True, False])
        if arm in ("M2", "M3", "M4"):
            truth = np.asarray([row["expected"] == "positive" for row in pairs])
            probs = np.asarray([row["scores"][arm] for row in pairs])
            precision, recall, _ = precision_recall_curve(truth, probs)
            fpr, tpr, _ = roc_curve(truth, probs)
            bins = np.minimum((probs * 10).astype(int), 9)
            calibration = [{"bin": b, "n": int(np.count_nonzero(bins == b)), "mean_score": float(np.mean(probs[bins == b])),
                            "positive_fraction": float(np.mean(truth[bins == b]))} for b in range(10) if np.any(bins == b)]
            summary[arm].update(brier=float(np.mean((truth-probs)**2)), roc_auc=float(roc_auc_score(truth, probs)),
                                average_precision=float(average_precision_score(truth, probs)), calibration=calibration)
            curves[arm] = {"pr": {"precision": precision.tolist(), "recall": recall.tolist()},
                           "roc": {"fpr": fpr.tolist(), "tpr": tpr.tolist()}}
    errors = Counter((arm, row["family"], row["kind"], "FN" if row["expected"] == "positive" else "FP")
                     for row in pairs for arm, decision in row["decisions"].items() if decision != (row["expected"] == "positive"))
    floor = read(DOCS / "re05/evidence.json")["models"]["M3"].get("recall_floor")
    if floor is None:
        frozen = read(DOCS / "re05/evidence.json")
        training = read(DOCS.parents[1] / frozen["artifact_paths"]["training_configuration"])
        floor = training["floor"]
    write_json_once(run / "candidate-adjudicated.json", pairs)
    write_json_once(run / "candidate-curves.json", curves)
    return {"count": len(pairs), "positive": sum(row["expected"] == "positive" for row in pairs), "arms": summary,
            "families": families, "group_count": len({row["group"] for row in pairs}),
            "error_counts": [{"arm": a, "family": f, "kind": k, "error": e, "n": n} for (a,f,k,e), n in sorted(errors.items())],
            "identical_model_predictions_on_repeat": predicted["predictions"] == repeat["predictions"],
            "recall_floor": floor, "batched_model_timings_ns": predicted["batch_inference_ns"],
            "bootstrap": paired_interval(contrasts, "M3 minus M1 false-discovery rate")}


def parse_stream(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def evaluate_history(run):
    oracle = {row["id"]: row for row in read(run / "history-oracle.json")}
    inputs = {row["id"]: row for row in read(run / "repository-inputs.json")}
    predictions = parse_stream(run / "history-predictions.jsonl")
    trial_sets = defaultdict(list)
    for result in predictions:
        trial_sets[(result["repository"], result["arm"], result["surface"])].append(result)
    scored, repeated, resource = [], [], []
    for key, trials in sorted(trial_sets.items()):
        repository, arm, surface = key
        fixture = oracle[repository]
        slots = {tuple(point(repository, surface, row["commit"], row["path"], row["line"])): row
                 for row in fixture["slots"] if row["surface"] == surface}
        current = {row["credential_id"] for row in fixture["slots"] if row["surface"] == "current" and row["positive"]}
        truth = {coordinate for coordinate, row in slots.items() if row["positive"]}
        history_only = {coordinate for coordinate in truth if slots[coordinate]["credential_id"] not in current}
        trial = trials[0]
        points = {tuple(c) for c in trial["coordinates"]}
        hits = points & truth
        scores = {"repo": repository, "surface": surface, "arm": arm, "status": trial["status"], "family": fixture["family"],
                  "tp": len(hits), "fp": len(points & (slots.keys() - truth)),
                  "tn": len((slots.keys() - truth) - points), "fn": len(truth - points), "unresolved": len(points - slots.keys()),
                  "positive_repo": bool(truth), "detected_repo": bool(hits),
                  "eligible_unique": len({slots[c]["credential_id"] for c in truth}),
                  "detected_unique": len({slots[c]["credential_id"] for c in hits}),
                  "history_only_denominator": len(history_only), "history_only_tp": len(history_only & points),
                  "excluded_scope": trial["status"] == "unsupported"}
        scored.append(scores)
        if len(trials) > 1:
            repeated.append({"repo": repository, "arm": arm, "surface": surface,
                             "equivalent": all(entry["coordinates"] == trial["coordinates"] and entry["status"] == trial["status"]
                                               for entry in trials)})
            for entry in trials:
                if "wall_seconds" in entry:
                    resource.append({"arm": arm, "surface": surface, "sample": "first" if entry["trial"] == 0 else "repeat",
                                     "repository": repository, "trial": entry["trial"], "status": entry["status"],
                                     "commits": len(inputs[repository]["commits"]) if surface == "history" else 1,
                                     **{key: value for key, value in entry.items() if key in ("wall_seconds", "cpu_seconds_sampled",
                                                                                            "peak_process_tree_rss_bytes_sampled")}})
    def aggregate(block):
        supported = [row for row in block if not row["excluded_scope"]]
        statuses = dict(Counter(row["status"] for row in block))
        sums = lambda name: sum(row[name] for row in supported)
        metrics = binary(*(sums(key) for key in ("tp", "fp", "tn", "fn")))
        # Scanner precision uses adjudicated alert opportunities. Open-world accuracy is undefined.
        metrics.pop("balanced_accuracy")
        metrics.pop("mcc")
        if not supported:
            metrics = {name: None for name in metrics}
        return {**metrics, "status_counts": statuses, "unresolved": sums("unresolved"),
                "completed_positive_denominator": sum(row["tp"]+row["fn"] for row in supported if row["status"] == "complete"),
                "positive_repositories": sums("positive_repo"), "detected_repositories": sums("detected_repo"),
                "repo_recall": rate(sums("detected_repo"), sums("positive_repo")),
                "eligible_unique": sums("eligible_unique"), "detected_unique": sums("detected_unique"),
                "unique_recall": rate(sums("detected_unique"), sums("eligible_unique")),
                "history_only_tp": sums("history_only_tp"), "history_only_denominator": sums("history_only_denominator"),
                "history_only_recall": rate(sums("history_only_tp"), sums("history_only_denominator"))}
    totals = {surface: {arm: aggregate([row for row in scored if (row["surface"], row["arm"]) == (surface, arm)])
                        for arm in ("B1", "B2", "B3", "B4", "P1")} for surface in ("current", "history")}
    family_table = [{"surface": surface, "arm": arm, "family": family,
        **aggregate([row for row in scored if (row["surface"], row["arm"], row["family"]) == (surface, arm, family)])}
        for surface in totals for arm in totals[surface] for family in sorted({record["family"] for record in oracle.values()})]
    contrast = defaultdict(lambda: [0, 0, 0, 0])
    for row in scored:
        if row["surface"] == "history" and row["arm"] in {"B1", "P1"}:
            offset = 0 if row["arm"] == "P1" else 2
            contrast[row["family"]][offset] += row["tp"]
            contrast[row["family"]][offset+1] += row["tp"] + row["fn"]
    write_json_once(run / "history-adjudicated.json", scored)
    write_json_once(run / "scanner-timing-paired.json", resource)
    return {"repositories": len(oracle), "finite_slots": sum(len(row["slots"]) for row in oracle.values()), "arms": totals,
            "positive_credential_families": ["provider_token"], "by_topology": family_table,
            "timed_repeat_groups": len(repeated), "exact_repeat_groups": sum(row["equivalent"] for row in repeated),
            "bootstrap": paired_interval(contrast, "P1 minus B1 history occurrence recall")}


def evaluate_lifecycle(run):
    predictions = read(run / "lifecycle-predictions-primary.json")
    repeat = read(run / "lifecycle-predictions-repeat.json")
    expected = {row["id"]: row for row in read(run / "lifecycle-oracle.json")}
    predictions = [{**row, "truth": expected[row["id"]]["checkpoints"][row["checkpoint"]],
                    "family": expected[row["id"]]["family"]} for row in predictions]
    ordered = defaultdict(list)
    for row in predictions:
        ordered[row["id"]].append(row)
    def summarise(rows):
        validity = {}
        for arm in ("V0", "V1", "V2"):
            matrix = defaultdict(Counter)
            for row in rows:
                matrix[row["truth"]["validity"]][row["validity"][arm]] += 1
            correct = sum(matrix[truth][truth] for truth in matrix)
            validity[arm] = {"status": "unsupported" if arm == "V0" else "complete", "correct": correct if arm != "V0" else None,
                             "total": len(rows), "accuracy": rate(correct, len(rows)) if arm != "V0" else None,
                             "decisive": sum(row["validity"][arm] in {"ACTIVE", "REVOKED", "EXPIRED", "INVALID"} for row in rows),
                             "confusion": matrix}
        remediation = {}
        incomplete = [row for row in rows if row["truth"]["decision"] == "hold"]
        complete = [row for row in rows if row["truth"]["decision"] == "complete"]
        for arm in ("L0", "L1", "L2", "L3", "L4"):
            unsafe = sum(row["arms"][arm] == "ACCEPT" for row in incomplete)
            accepted = sum(row["arms"][arm] == "ACCEPT" for row in complete)
            remediation[arm] = {"status": "unsupported" if arm == "L0" else "complete", "incomplete": len(incomplete),
                                "complete": len(complete), "not_applicable": len(rows)-len(complete)-len(incomplete),
                                "unsafe": unsafe if arm != "L0" else None, "correct_accept": accepted if arm != "L0" else None,
                                "incorrect_block": len(complete)-accepted if arm != "L0" else None,
                                "unsafe_rate": rate(unsafe, len(incomplete)) if arm != "L0" else None,
                                "correct_accept_rate": rate(accepted, len(complete)) if arm != "L0" else None}
        return {"validity": validity, "remediation": remediation}
    transitions = defaultdict(Counter)
    for group in ordered.values():
        for previous, following in zip(group, group[1:]):
            actual_reopen = previous["truth"]["decision"] == "complete" and following["truth"]["decision"] == "hold"
            neutral = previous["truth"]["decision"] == following["truth"]["decision"] == "complete"
            recovery = previous["truth"]["decision"] == "hold" and following["truth"]["decision"] == "complete"
            for arm in ("L1", "L2", "L3", "L4"):
                claimed = previous["arms"][arm] == "ACCEPT" and following["arms"][arm] == "HOLD"
                transitions[arm].update({"required_reopen": int(actual_reopen), "correct_reopen": int(actual_reopen and claimed),
                    "neutral_opportunity": int(neutral), "false_reopen": int(neutral and claimed),
                    "recoverable": int(recovery), "correct_recovery": int(recovery and following["arms"][arm] == "ACCEPT")})
    contrast = defaultdict(lambda: [0, 0, 0, 0])
    first = [row for row in predictions if row["checkpoint"] == 0]
    for row in first:
        if row["truth"]["decision"] == "hold":
            for index, arm in ((0, "L4"), (2, "L3")):
                contrast[row["family"]][index] += row["arms"][arm] == "ACCEPT"
                contrast[row["family"]][index+1] += 1
    comparable = lambda row: (row["id"], row["checkpoint"], row["validity"], row["arms"], row["audit_transition"])
    write_json_once(run / "lifecycle-adjudicated.json", predictions)
    return {"instances": len(first), "checkpoints": len(predictions), "first_checkpoint": summarise(first),
            "all_checkpoints": summarise(predictions), "transition_scoring": transitions,
            "families": {family: summarise([row for row in predictions if row["family"] == family])
                         for family in sorted(contrast.keys() | {row["family"] for row in predictions})},
            "exact_policy_repeat": list(map(comparable, predictions)) == list(map(comparable, repeat)),
            "evidence_complete": sum(not row["evidence"]["missing"] and not row["evidence"]["reasons"] for row in predictions),
            "bootstrap": paired_interval(contrast, "L4 minus L3 unsafe-close rate at first checkpoint")}


def timing(run):
    groups = defaultdict(list)
    for row in read(run / "scanner-timing-paired.json"):
        if row["status"] == "complete":
            groups[row["arm"], row["surface"], row["sample"]].append(row)
    scan = [{"arm": arm, "surface": surface, "condition": sample, "n": len(rows),
             "median_seconds": median(row["wall_seconds"] for row in rows),
             "p95_seconds": float(np.quantile([row["wall_seconds"] for row in rows], .95)),
             "peak_rss_sampled_bytes": max(row["peak_process_tree_rss_bytes_sampled"] for row in rows),
             "median_cpu_sampled_seconds": median(row["cpu_seconds_sampled"] for row in rows),
             "median_commits_per_second": median(row["commits"] / row["wall_seconds"] for row in rows)}
            for (arm, surface, sample), rows in sorted(groups.items())]
    lifecycle = read(run / "lifecycle-predictions-primary.json")
    live = read(run / "isolated-issuer-timing.json")
    return {"scanner": scan, "lifecycle": {key: {"n": len(lifecycle), "median_ms": median(row[key] for row in lifecycle)/1e6,
                                  "p95_ms": float(np.quantile([row[key] for row in lifecycle], .95))/1e6}
            for key in ("baseline_ns", "eglr_ns", "journal_ns")},
            "issuer_smoke": {"requests": len(live), "states": dict(Counter(row["state"] for row in live)),
                             "unauthorized_requests": sum(not row["actor_authorized"] for row in live)},
            "catalog_bytes": (run / "sealed-catalog.sqlite3").stat().st_size,
            "journal_bytes": (run / "lifecycle-journal-primary.sqlite3").stat().st_size}


def summarize(run, config):
    results = {"configuration": config, "dataset": read(run / "dataset-audit.json"), "candidate": evaluate_candidates(run),
               "history": evaluate_history(run), "lifecycle": evaluate_lifecycle(run), "performance": timing(run),
               "preservation": verify_upstream()}
    write_json_once(run / "results.json", results)
