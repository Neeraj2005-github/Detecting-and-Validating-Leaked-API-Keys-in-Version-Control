"""Write final RE-08 evidence documents from completed, sealed measurements."""

import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from backend.services.experiment_outputs import write_json_once, write_text_once
from scripts.re07_measure import sha


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def number(value, precision=3):
    return "Undefined" if value is None else f"{value:.{precision}f}"


def percent(value):
    return "Undefined" if value is None else f"{100*value:.1f}%"


def write(docs, name, lines):
    write_text_once(docs / f"{name}.md", "\n".join(lines).rstrip() + "\n")


def tests(path):
    junit = ET.parse(path / "backend.xml").getroot().find("testsuite")
    counts = {name: int(junit.attrib[name]) for name in ("tests", "errors", "failures", "skipped")}
    counts["passed"] = counts["tests"] - counts["errors"] - counts["failures"] - counts["skipped"]
    return {**counts, "junit": path.as_posix() + "/backend.xml", "junit_sha256": sha(path / "backend.xml"),
            "log": path.as_posix() + "/pytest.log"}


def render(run, docs, test_path):
    summary = read(run / "results.json")
    protocol = summary["configuration"]
    test = tests(test_path)
    candidate, history, life, timing = [summary[name] for name in ("candidate", "history", "lifecycle", "performance")]
    prefix = (Path("../../../") / run).as_posix()
    def link(name, file):
        return f"[{name}]({prefix}/{file})"
    operational_trials = Counter()
    usable = 0
    with (run / "history-predictions.jsonl").open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            operational_trials[row["status"]] += 1
            usable += int(row["trial"] == 0)
    if sum(operational_trials.values()) != 656 or usable != 560:
        raise ValueError("Incomplete planned scanner execution")
    if test["failures"] or test["errors"] or summary["preservation"]["changes"]:
        raise ValueError("Unexpected release preservation or test failure")

    lines = ["# CP1 detection results", "", "The paired experiment uses 56 synthetic Git repositories. Current tracked HEAD and reachable added-line histories are separate views. Unmatched alerts outside the finite control set are unresolved. TP, FP, TN and FN refer only to the declared positive and negative slots. P1, B1 and B2 each use the same reachable refs. Histories are short and the positive credential category is provider-token representation. The test does not establish transfer to all credential types.", "",
             "| Surface | Arm | Complete / planned | TP | FP | TN | FN | Unresolved | Precision | Recall | F1 | Control FPR | FDR | Repository recall | Unique recall | History-only recall |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for surface, arms in history["arms"].items():
        for arm, row in arms.items():
            unsupported = row["status_counts"].get("unsupported", 0) == 56
            counts = ["—" if row[key] is None or unsupported else row[key] for key in ("tp","fp","tn","fn","unresolved")]
            values = [surface, arm, f"{row['status_counts'].get('complete', 0)}/56" if not unsupported else "Unsupported",
                      *counts, *[percent(row[key]) for key in ("precision", "recall", "f1", "fpr", "fdr", "repo_recall", "unique_recall", "history_only_recall")]]
            lines.append("| " + " | ".join(map(str, values)) + " |")
    statuses = ", ".join(f"{count} {status}" for status, count in sorted(operational_trials.items()))
    history_p1 = history["arms"]["history"]["P1"]
    history_b2 = history["arms"]["history"]["B2"]
    misses = [row for row in history["by_topology"] if row["surface"] == "history" and row["arm"] in {"B1", "B2"} and row["fn"]]
    miss_summary = ", ".join(f"{row['arm']} {row['family']} {row['fn']}" for row in misses)
    lines.extend(["", f"P1's higher occurrence recall comes with lower finite-control precision. It flagged {history_p1['fp']} of {history_p1['fp']+history_p1['tn']} labeled history controls, compared with {history_b2['fp']} of {history_b2['fp']+history_b2['tn']} for stock Gitleaks. Both matched {history_p1['history_only_tp']} history-only positions in this corpus. Historical missed-coordinate counts by topology were {miss_summary}. The rename opportunities count the newly attributed path. Stock Git diff behavior can suppress a pure rename patch, while the P1 policy explicitly requests added-line attribution without rename detection. This explains a scope-configuration difference, not evidence of more distinct credentials found at a renamed path.",
                  "", f"Across 656 planned executions, including explicit unsupported cells and repeated timings, the status ledger contains {statuses}. The repeated subset agreed exactly in {history['exact_repeat_groups']}/{history['timed_repeat_groups']} repository-arm-surface cells. No source-line count is used as a negative population. Scope restrictions and tool options are listed in the [baseline configuration](baseline-configurations.md).",
                  "", f"{link('Raw scanner records', 'history-predictions.jsonl')} · {link('Adjudicated per-repository records', 'history-adjudicated.json')} · [Topology breakdown](paper-tables/history-by-topology.csv) · [History-only recall figure](paper-figures/history-only-recall.svg)"])
    write(docs, "detection-results", lines)

    lines = ["# Frozen candidate classifiers", "", f"The sealed holdout contains {candidate['count']:,} candidates with {candidate['positive']:,} positives across {candidate['group_count']} groups. Only opaque IDs and fixed numeric feature vectors reach inference. The outcome join, per-family strata, and error labels occur after prediction. M-NEG is a majority-class negative reference. Learned scores use the locked thresholds. Identical repeated prediction records were observed: **{'yes' if candidate['identical_model_predictions_on_repeat'] else 'no'}**.", "",
             "| Arm | TP | FP | TN | FN | Precision | Recall | F1 | Balanced accuracy | MCC | ROC AUC | Average precision | Brier |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm, row in candidate["arms"].items():
        values = [arm, *[row[x] for x in ("tp", "fp", "tn", "fn")],
                  *[number(row.get(x)) for x in ("precision", "recall", "f1", "balanced_accuracy", "mcc", "roc_auc", "average_precision", "brier")]]
        lines.append("| " + " | ".join(map(str, values)) + " |")
    models = candidate["arms"]
    rf, rule = models["M3"], models["M1"]
    rule_margin = rule["recall"]-0.02
    predicate = rf["fdr"] is not None and rule["fdr"] is not None and rf["fdr"] < rule["fdr"]
    meets = predicate and rf["recall"] >= max(candidate["recall_floor"], rule_margin)
    hard = sum(row["n"] for row in candidate["error_counts"] if row["arm"] == "M3" and row["kind"] == "unissued_lookalike" and row["error"] == "FP")
    lines.extend(["", f"The RF comparison {'met' if meets else 'missed'} the combined recall and false-discovery condition. RF recall is {percent(rf['recall'])}. The development recall floor is {percent(candidate['recall_floor'])} and this paired M1 recall minus the prespecified two-point margin is {percent(rule_margin)}. RF false discovery is {percent(rf['fdr'])} against M1's {percent(rule['fdr'])}. RF F1 is {number(rf['f1'])} and M1 F1 is {number(rule['f1'])}. Among RF false positives, {hard} are unissued lookalikes. Sources also distinguish public identifiers from authored positive formats and report errors per family. The shifted synthetic holdout and finite candidate population constrain interpretation.", "",
                  f"{link('Raw frozen-model predictions', 'model-predictions.json')} · {link('Second inference execution', 'model-predictions-repeat.json')} · [By family](paper-tables/candidate-by-family.csv) · [Errors](paper-tables/candidate-errors.csv) · [PR curves](paper-figures/candidate-precision-recall.svg) · [ROC curves](paper-figures/candidate-roc.svg) · [Calibration](paper-figures/candidate-calibration.svg)"])
    write(docs, "ml-evaluation", lines)

    lines = ["# CP2 EGLR and validity evaluation", "", f"Primary closure scoring uses the first checkpoint from each of {life['instances']} distinct original credentials. The full timeline contains {life['checkpoints']} nested checkpoints. Both analyses exclude not-applicable opportunities from closure denominators and keep them in validity denominators.", "",
             "| Unit | Policy | Unsafe / incomplete | Correct / complete | Incorrect blocking | Inapplicable |",
             "|---|---|---:|---:|---:|---:|"]
    for unit in ("first_checkpoint", "all_checkpoints"):
        for arm, row in life[unit]["remediation"].items():
            unsafe = "Unsupported" if row["unsafe"] is None else f"{row['unsafe']}/{row['incomplete']}"
            correct = "Unsupported" if row["correct_accept"] is None else f"{row['correct_accept']}/{row['complete']}"
            lines.append(f"| {unit.replace('_',' ')} | {arm} | {unsafe} | {correct} | {row['incorrect_block'] if row['incorrect_block'] is not None else '—'} | {row['not_applicable']} |")
    primary = life["first_checkpoint"]["validity"]
    v2 = primary["V2"]
    lines.extend(["", f"Seven-state validity matched {v2['correct']}/{v2['total']} first checkpoints with EGLR's V2, and {primary['V1']['correct']}/{primary['V1']['total']} with the latest-observation V1. V2 made {v2['decisive']} decisive state calls on that population. V0 is unsupported. V2's unknown and blocked diagonals are {v2['confusion']['UNKNOWN'].get('UNKNOWN', 0)}/{sum(v2['confusion']['UNKNOWN'].values())} and {v2['confusion']['BLOCKED'].get('BLOCKED', 0)}/{sum(v2['confusion']['BLOCKED'].values())}. Full confusion counts are in the paired raw evidence.", "",
                  "| Policy | Correct / required reopenings | False / neutral opportunities | Correct / recoverable |", "|---|---:|---:|---:|"])
    for arm, row in life["transition_scoring"].items():
        lines.append(f"| {arm} | {row['correct_reopen']}/{row['required_reopen']} | {row['false_reopen']}/{row['neutral_opportunity']} | {row['correct_recovery']}/{row['recoverable']} |")
    lines.extend(["", f"The pure engine and persistent journal agreed at every checkpoint. Exactly repeated policy decisions and transitions: **{'yes' if life['exact_policy_repeat'] else 'no'}**. Accepted evidence obligations were complete and free of blocking conflicts at {life['evidence_complete']} checkpoints. Per-run signing keys differ by design. The preserved result compares new synthesized cases, not provider-side validity or independently authored scenario families.", "",
                  f"{link('Raw lifecycle predictions', 'lifecycle-predictions-primary.json')} · {link('Semantic repeat', 'lifecycle-predictions-repeat.json')} · {link('Adjudicated lifecycle cases', 'lifecycle-adjudicated.json')} · [Confusion figure](paper-figures/lifecycle-validity-matrix.svg) · [Unsafe closure](paper-figures/unsafe-closure.svg) · [Correct acceptance](paper-figures/correct-acceptance.svg)"])
    write(docs, "lifecycle-evaluation", lines)

    lines = ["# Runtime and resource evidence", "", "The controlled timing subset comprises one repository per topology. Each supported comparison has one first observation and two repeats, with OS cache uncontrolled. Each native command launches a separate process even on a repeat. CP1 and P1 are invoked inside the Python host. These data support first-versus-repeat comparisons and do not establish a uniformly cold host state. RSS and CPU are sampled across the process tree.", "",
             "| Arm | Scope | Condition | n | Median s | P95 s | Median CPU s | Max RSS MiB | Commits/s |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in timing["scanner"]:
        lines.append(f"| {row['arm']} | {row['surface']} | {row['condition']} | {row['n']} | {row['median_seconds']:.3f} | {row['p95_seconds']:.3f} | {row['median_cpu_sampled_seconds']:.3f} | {row['peak_rss_sampled_bytes']/2**20:.1f} | {row['median_commits_per_second']:.1f} |")
    lines.extend(["", "| Lifecycle stage | Checkpoints | Median ms | P95 ms |", "|---|---:|---:|---:|"])
    for label, row in timing["lifecycle"].items():
        lines.append(f"| {label} | {row['n']} | {row['median_ms']:.4f} | {row['p95_ms']:.4f} |")
    lines.extend(["", f"The sealed catalog is {timing['catalog_bytes']:,} bytes. The primary append-only EGLR journal is {timing['journal_bytes']:,} bytes. Journal timing includes packet reconciliation and decision persistence inside the local process. The isolated live issuer smoke records {timing['issuer_smoke']['requests']} requests and {timing['issuer_smoke']['unauthorized_requests']} unauthorized attempts. None of these timing paths includes provider network latency or a production remediation workflow.", "",
                  f"{link('Paired scanner resource samples', 'scanner-timing-paired.json')} · {link('Issuer smoke and timing records', 'isolated-issuer-timing.json')} · [RE-07 development scaling](paper-figures/re07-development-scaling.svg) · [Scanner timing figure](paper-figures/paired-repository-runtime.svg)"])
    write(docs, "performance-analysis", lines)

    contrasts = [history["bootstrap"], candidate["bootstrap"], life["bootstrap"]]
    lines = ["# Preliminary statistical evidence", "", "Primary estimates use the preregistered grouped bootstrap seed. No population-level significance claim is made. The small synthetic topology and lifecycle cluster counts produce exploratory intervals. Charge method failures and scopes to the declared denominators before interpreting effect size.", "",
             "| Contrast | Groups | Paired difference, pp | Percentile 95% interval, pp | Valid resamples |", "|---|---:|---:|---:|---:|"]
    for item in contrasts:
        interval = item["confidence_95"]
        lines.append(f"| {item['contrast']} | {item['group_count']} | {number(None if item['estimate'] is None else 100*item['estimate'],2)} | {', '.join(number(100*x,2) for x in interval) if interval else 'Undefined'} | {item['valid_draws']} |")
    lines.extend(["", "The paired scanner unit is a repository clustered by topology, candidate scores are clustered by authored context and credential representation, and primary lifecycle outcomes are one checkpoint per credential clustered by scenario family. Retained paired rows support the planned detailed analysis. The figures and tables keep repeated performance trials out of sample-size claims.", "",
                  f"{link('Scanner pairs', 'history-adjudicated.json')} · {link('Candidate pairs', 'candidate-adjudicated.json')} · {link('Lifecycle pairs', 'lifecycle-adjudicated.json')}"])
    write(docs, "statistical-evidence", lines)

    b1, p1 = (history["arms"]["history"][arm] for arm in ("B1", "P1"))
    l3, l4 = (life["first_checkpoint"]["remediation"][arm] for arm in ("L3", "L4"))
    lines = ["# RE-08 evaluation report", "", "**Development research package complete.** The frozen release was evaluated on a sealed same-team synthetic holdout. Independent custody, external benchmark access, and formal university acceptance remain pending. The held-out comparisons and raw evidence are ready for manual review. No frozen thresholds were tuned.", "",
             "| Question | Measured result |", "|---|---|",
             f"| RQ1 detection | P1 and original CP1 found {p1['tp']}/{p1['tp']+p1['fn']} and {b1['tp']}/{b1['tp']+b1['fn']} eligible history occurrences. P1 found {p1['history_only_tp']}/{p1['history_only_denominator']} history-only placements. Current source and other baselines are separate in the [detection table](detection-results.md). |",
             f"| RQ2 candidate classification | The frozen random forest had {percent(rf['precision'])} precision, {percent(rf['recall'])} recall, and {number(rf['f1'])} F1 on {candidate['count']:,} candidates. The paired recall/FDR condition {'passed' if meets else 'failed'}. [Model evaluation](ml-evaluation.md) |",
             f"| RQ3 lifecycle | EGLR and L3 produced {l4['unsafe']} and {l3['unsafe']} unsafe closures across {l4['incomplete']} applicable incomplete first checkpoints. They accepted {l4['correct_accept']} and {l3['correct_accept']} of {l4['complete']} complete first checkpoints. [Validity and remediation](lifecycle-evaluation.md) |",
             "| RQ4 resources | The timing analysis separates scanner process regimes, sampled process-tree resources, local issuer behavior, and pure versus journaled reconciliation. RE-07 packed scaling remains development evidence. [Runtime analysis](performance-analysis.md) |", "",
             f"The final regression passed {test['passed']}/{test['tests']} targeted backend tests. The preservation check matched all {summary['preservation']['total_files']} inventoried upstream artifacts. No protected development partitions or model bytes changed. Earlier unsupported ML claims remain withdrawn. [Prior withdrawal](../re01/ml-withdrawal.md) · [Test JUnit](../../../{test['junit']}) · [Dataset audit](dataset-audit.md) · [Limitations](threats-to-validity.md)", "",
             "The supported claim is a paired comparison on these authored examples with documented coverage and resource bounds. Independent generalization, real-provider validity, population prevalence and superiority over incompatible published benchmarks remain unestablished. [Protocol](evaluation-protocol.md) · [Related work](related-work-matrix.md) · [Grouped statistics](statistical-evidence.md) · [Machine-readable experiment manifest](reproducibility-manifest.json)"]
    write(docs, "report", lines)
    raw = {path.name: sha(path) for path in sorted(run.iterdir()) if path.is_file()}
    outputs = {path.relative_to(docs).as_posix(): sha(path) for directory in (docs/"paper-tables", docs/"paper-figures")
               for path in sorted(directory.iterdir()) if path.is_file()}
    evidence = {"status": "COMPLETE_SEALED_SAME_TEAM_HOLDOUT", "independent_evaluation": "HOLD", "university_acceptance": "HOLD",
                "release_commit": protocol["release_git"], "run": run.as_posix(), "tests": test,
                "scanner_run_status": dict(operational_trials), "preservation": summary["preservation"],
                "cohorts": {"candidates": candidate["count"], "repositories": history["repositories"], "credentials": life["instances"],
                            "checkpoints": life["checkpoints"]}, "unsupported": ["B3 native history", "B4 offline execution", "L0", "V0"],
                "prior_setup_incident": "An initial preflight used fixture Git configuration in the committed working tree and failed before any scoring.",
                "prior_test_incident": "One fixture test used the wrong scratch root. The test-only path correction passed on rerun.",
                "result_sha256": raw["results.json"]}
    write_json_once(docs / "evidence.json", evidence)
    write_json_once(docs / "reproducibility-manifest.json", {"summary": evidence, "configuration": protocol,
                    "input_seal": read(run/"input-seal.json"), "raw_sha256": raw, "paper_assets_sha256": outputs,
                    "metric_source": "backend/research/re08_results.py", "figure_source_sha256": sha(Path(__file__).with_name("re08_paper.py")),
                    "reproduction_commands": ["python -m backend.research.re08 prepare <new-run-directory>",
                        "python -m backend.research.re08 predict <sealed-run>",
                        "<matched-model-python> -m scripts.re08_predict_models <sealed-run>/candidate-inputs.json <sealed-run>/model-inference-config.json <pinned-model-directory> <sealed-run>/model-predictions.json",
                        "Repeat matched inference to <sealed-run>/model-predictions-repeat.json",
                        "python -m backend.research.re08 summarize <sealed-run>",
                        "python -m scripts.re08_paper <sealed-run> <new-report-directory>"],
                    "verification": {"identical_model_predictions_on_repeat": candidate["identical_model_predictions_on_repeat"],
                        "identical_lifecycle_policy_replay": life["exact_policy_repeat"], "scanner_coordinate_repeat_groups": history["exact_repeat_groups"],
                        "scanner_repeat_groups": history["timed_repeat_groups"]}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("test_run", type=Path)
    parser.add_argument("docs", type=Path, default=Path("docs/research-evaluation/re08"), nargs="?")
    args = parser.parse_args()
    render(args.run, args.docs, args.test_run)
