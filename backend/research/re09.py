"""Recalculate and analyze the sealed RE-08 evidence without rerunning holdout arms."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import platform
from random import Random
import shutil
import sqlite3
from statistics import median

import numpy as np
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score

from backend.ml.detector import FEATURE_NAMES
from backend.ml.workbench_p1 import _candidates_for_surface, _configuration_path
from backend.services.experiment_outputs import new_run_directory, write_json_once
from scripts.re07_measure import sha, verify_upstream
from scripts.re07_release import git, worktree_blobs

from . import re08_results, re09_ablation
from .corpus_history import git as fixture_git
from .re08 import point

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs/research-evaluation"
SEED = 13704
N_BOOT = 2000


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def checked(root, mapping):
    for file, expected in mapping.items():
        if sha(root / file) != expected:
            raise ValueError(f"Frozen input differs: {file}")


def preflight():
    paper = DOCS / "re08"
    manifest = read(paper / "reproducibility-manifest.json")
    source = ROOT / manifest["summary"]["run"]
    for directory, entries in ((source, manifest["raw_sha256"]), (source, manifest["input_seal"]),
                               (paper, manifest["paper_assets_sha256"]), (ROOT, manifest["configuration"]["sources"])):
        checked(directory, entries)
    release = read(DOCS / "re07/experimental-freeze-manifest.json")
    actual = worktree_blobs(list(release["files"]))
    changed = [path for path, record in release["files"].items() if actual.get(path) != record["git_blob"]]
    if changed:
        raise ValueError(f"RE-07 frozen files differ: {changed}")
    checked(ROOT, release["runtime_research_files"])
    upstream = verify_upstream()
    if upstream["changes"]:
        raise ValueError("Upstream preservation check failed")
    dirty = git("status", "--short", "--", "backend/research/re08*", "scripts/re08*", "tests/test_re08_evaluation.py", "docs/research-evaluation/re08")
    return source, manifest, {"git_head": git("rev-parse", "HEAD"), "re08_worktree_status": dirty.splitlines(),
        "re08_manually_committed": not dirty, "frozen_files": upstream, "release_files_checked": len(release["files"]),
        "re08_raw_files_checked": len(manifest["raw_sha256"]), "re08_paper_files_checked": len(manifest["paper_assets_sha256"]),
        "independent_custody": "HOLD; no signed release or approved derivative in project custody record", "python": platform.python_version()}


def recalculate(source, run, config):
    # Historical scoring stages are reused in a new directory. No predictions are regenerated.
    names = ("dataset-audit.json", "candidate-oracle.json", "model-predictions.json", "model-predictions-repeat.json",
             "model-inference-config.json", "history-oracle.json", "repository-inputs.json", "history-predictions.jsonl",
             "lifecycle-oracle.json", "lifecycle-predictions-primary.json", "lifecycle-predictions-repeat.json",
             "isolated-issuer-timing.json", "sealed-catalog.sqlite3", "lifecycle-journal-primary.sqlite3")
    scratch = run / "recalculation"
    scratch.mkdir()
    for name in names:
        shutil.copyfile(source / name, scratch / name)
    re08_results.summarize(scratch, config)
    expected = read(source / "results.json")
    observed = read(scratch / "results.json")
    if expected != observed:
        raise ValueError(f"Metric discrepancies: {[key for key in observed if observed[key] != expected.get(key)]}")
    return observed


def paired(groups):
    if not groups:
        raise ValueError("At least one paired cluster is required")
    matrix = np.asarray(list(groups.values()), dtype=float)
    rng = Random(SEED)
    def estimate(values):
        n1,d1,n0,d0 = values.sum(axis=0)
        return n1/d1-n0/d0 if d1 and d0 else None
    samples = [v for _ in range(N_BOOT) if (v := estimate(matrix[rng.choices(range(len(matrix)),k=len(matrix))])) is not None]
    sensitivity = [v for index in range(len(matrix)) if (v := estimate(np.delete(matrix,index,axis=0))) is not None]
    return {"effect": estimate(matrix), "groups": len(matrix), "valid_draws": len(samples),
            "interval_95": np.quantile(samples,[.025,.975]).tolist() if len(matrix)>=8 and samples else None,
            "leave_one_group_out": [min(sensitivity), max(sensitivity)] if sensitivity else None}


def diagnostics(source):
    raw = re08_results.parse_stream(source / "history-predictions.jsonl")
    lookup = {(r["repository"],r["surface"],r["arm"]): {tuple(c) for c in r["coordinates"]} for r in raw if r["trial"]==0}
    repos = {r["id"]:r for r in read(source / "repository-inputs.json")}
    opportunities, contrasts = [], defaultdict(lambda: defaultdict(lambda: [0,0,0,0]))
    fixtures = read(source / "history-oracle.json")
    for fixture in fixtures:
        rid, family = fixture["id"], fixture["family"]
        for slot in fixture["slots"]:
            surface = slot["surface"]
            location = tuple(point(rid,surface,slot["commit"],slot["path"],slot["line"]))
            flags = {a:location in lookup[rid,surface,a] for a in ("P1","B1","B2")}
            categories = []
            if flags["P1"]:
                path = source / "git-fixtures" / repos[rid]["path"]
                line = fixture_git(path,"show",f"{slot['commit']}:{slot['path']}").splitlines()[slot["line"]-1]
                categories = sorted({kind for kind,_,_ in _candidates_for_surface(line,_configuration_path(slot["path"]))})
            opportunities.append({"fixture":rid,"family":family,"positive":slot["positive"],"coordinate":location,
                                  "credential":slot["credential_id"],"decision":flags,"p1_rule_types":categories})
            if surface == "history":
                for arm in ("B1","B2"):
                    cell = contrasts[("recall" if slot["positive"] else "clean_control_alarm",arm)][family]
                    cell[0] += flags["P1"]; cell[1] += 1; cell[2] += flags[arm]; cell[3] += 1
    families = sorted({fixture["family"] for fixture in fixtures})
    return {"opportunities": opportunities, "p1_history_false_alarm_types": dict(Counter(
        "+".join(row["p1_rule_types"]) for row in opportunities if row["coordinate"][0]=="history" and not row["positive"] and row["decision"]["P1"])),
        "raw_duplicate_alerts": {f"{arm}_{mode}": sum(row["multiplicity"]-len(row["coordinates"]) for row in raw
         if row["arm"]==arm and row["surface"]==mode and row["trial"]==0) for arm in ("P1","B1","B2","B3") for mode in ("current","history")},
        "contrasts": {metric+"_P1_minus_"+arm:paired({family:groups[family] for family in families})
                      for (metric,arm),groups in contrasts.items()}}


def outcome_contrasts(source):
    estimates = {}
    candidates = read(source / "candidate-adjudicated.json")
    for arm in ("M2", "M3", "M4"):
        for metric in ("recall", "fdr"):
            for grouping in ("group", "family", "template_digest"):
                groups = defaultdict(lambda: [0, 0, 0, 0])
                for row in candidates:
                    positive = row["expected"] == "positive"
                    for index, model in ((0,arm), (2,"M1")):
                        flag = row["decisions"][model]
                        if metric == "recall":
                            groups[row[grouping]][index] += positive and flag
                            groups[row[grouping]][index+1] += positive
                        else:
                            groups[row[grouping]][index] += not positive and flag
                            groups[row[grouping]][index+1] += flag
                estimates[f"{arm}_minus_M1_{metric}_by_{grouping}"] = paired(groups)
    lifecycle = read(source / "lifecycle-adjudicated.json")
    for outcome, truth in (("complete","complete"), ("incomplete","hold")):
        for unit in ("initial", "all_checkpoints"):
            groups = defaultdict(lambda: [0, 0, 0, 0])
            for row in lifecycle:
                if row["truth"]["decision"] != truth or (unit=="initial" and row["checkpoint"]):
                    continue
                groups[row["family"]][0] += row["arms"]["L4"] == "ACCEPT"
                groups[row["family"]][1] += 1
                groups[row["family"]][2] += row["arms"]["L3"] == "ACCEPT"
                groups[row["family"]][3] += 1
            estimates[f"L4_minus_L3_{outcome}_{unit}"] = paired(groups)
    return estimates


def candidate(source, recalculated):
    observed = read(source / "candidate-inputs.json")
    score_rows = {row["id"]:row for row in read(source / "candidate-adjudicated.json")}
    matrix = np.array([row["vector"] for row in observed])
    truth = np.array([score_rows[row["id"]]["expected"] == "positive" for row in observed])
    dev = read(DOCS / "re05/evidence.json")
    earlier = read(ROOT / dev["artifact_paths"]["validation_predictions"])
    before = np.array([row["expected"]=="positive" for row in earlier])
    frozen = read(DOCS / "re04/frozen-development-partitions.json")
    db_path = ROOT / frozen["catalog_path"]
    with closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        features = {key:json.loads(vector) for key,vector in db.execute("""SELECT f.sample_id,f.vector FROM feature_vectors f
            JOIN datasets d ON d.id=f.dataset_id WHERE d.family='SG-Detection' AND d.version=2""")}
    previous = np.array([features[r["id"]] for r in earlier])
    shift = []
    for index, name in enumerate(FEATURE_NAMES):
        old, new = previous[:,index], matrix[:,index]
        variance = np.sqrt((old.var()+new.var())/2)
        shift.append({"feature":name,"development_mean":float(old.mean()),"holdout_mean":float(new.mean()),
            "standardized_shift": float((new.mean()-old.mean())/variance) if variance else None,
            "univariate_holdout_auc":float(roc_auc_score(truth,new))})
    ranked = np.column_stack([rankdata(matrix[:,j]) for j in range(matrix.shape[1])])
    varying = [i for i in range(matrix.shape[1]) if ranked[:,i].std() > 0]
    correlations = np.corrcoef(ranked[:,varying],rowvar=False)
    correlation_rows = [{"first": FEATURE_NAMES[i],"second": FEATURE_NAMES[j],"spearman":float(correlations[a,b])}
                        for a,i in enumerate(varying) for b,j in enumerate(varying) if a<b]
    thresholds, calibration = [], []
    for arm in ("M2","M3","M4"):
        score = np.array([score_rows[r["id"]]["scores"][arm] for r in observed])
        for threshold in np.linspace(0,1,51):
            keep = score >= threshold
            metrics = re08_results.binary(*(int(x.sum()) for x in (truth&keep,~truth&keep,~truth&~keep,truth&~keep)))
            thresholds.append({"arm":arm,"threshold":float(threshold),**metrics})
        bins = recalculated["candidate"]["arms"][arm]["calibration"]
        calibration.append({"arm":arm,"ece_10":sum(row["n"]*abs(row["mean_score"]-row["positive_fraction"]) for row in bins)/len(score),
                            "n_within_five_points_of_frozen_threshold":int(np.count_nonzero(abs(score-dev["models"][arm]["threshold"])<=.05))})
    return {"development_n":len(before),"development_prevalence":float(before.mean()),"holdout_n":len(truth),
            "holdout_prevalence":float(truth.mean()),"development_models":{a:dev["models"][a] for a in ("M1","M2","M3","M4")},
            "feature_shift":shift,"rank_correlations":correlation_rows,"calibration":calibration,"exploratory_thresholds":thresholds}


def performance(source):
    rows = read(source / "scanner-timing-paired.json")
    groups = defaultdict(list)
    for row in rows:
        if row["status"]=="complete":
            groups[(row["arm"],row["surface"],row["sample"],row["repository"])].append(row)
    comparisons = []
    for base in ("B1","B2"):
        for surface in ("current","history"):
            for condition in ("first","repeat"):
                pairs = []
                for arm, view, sample, repo in groups:
                    var = groups.get((base,surface,condition,repo))
                    if (arm,view,sample)==("P1",surface,condition) and var:
                        p1 = groups[(arm,view,sample,repo)]
                        a = median(x["wall_seconds"] for x in p1)
                        b = median(x["wall_seconds"] for x in var)
                        pairs.append({"repo":repo,"P1_seconds":a,"baseline_seconds":b,"delta_seconds":a-b,
                                      "P1_peak_bytes":max(x["peak_process_tree_rss_bytes_sampled"] for x in p1),
                                      "baseline_peak_bytes":max(x["peak_process_tree_rss_bytes_sampled"] for x in var)})
                rng = Random(SEED)
                shifts = [p["delta_seconds"] for p in pairs]
                draws = [median(rng.choices(shifts,k=len(shifts))) for _ in range(N_BOOT)] if shifts else []
                comparisons.append({"baseline":base,"surface":surface,"condition":condition,"pairs":pairs,
                    "median_delta_seconds":median(shifts) if shifts else None,"interval_95":np.quantile(draws,[.025,.975]).tolist() if len(shifts)>=8 else None})
    return comparisons


def analyze(run):
    source, manifest, pre = preflight()
    write_json_once(run / "preflight.json", pre)
    sources = {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(ROOT.glob("backend/research/re09*.py"))}
    write_json_once(run / "analysis-configuration.json", {"sources":sources,"seed":SEED,"resamples":N_BOOT,"source_run":source.relative_to(ROOT).as_posix()})
    baseline = recalculate(source,run,manifest["configuration"])
    detection = diagnostics(source)
    ml = candidate(source,baseline)
    results = {"re08_metrics_exactly_reproduced":True,"preflight":pre,"recalculated":baseline,
               "detection":detection,"ml_analysis":ml,"outcome_contrasts":outcome_contrasts(source),
               "paired_runtime":performance(source),"ablation":re09_ablation.execute(run),
               "preservation_after":verify_upstream()}
    if results["preservation_after"]["changes"]:
        raise ValueError("Upstream evidence changed")
    write_json_once(run / "statistical-results.json",results)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path,nargs="?")
    args = parser.parse_args()
    run = args.run or new_run_directory("re09-validation")
    print(run,flush=True)
    analyze(run)
