"""Render measured RE-08 tables and editable figures from final experiment evidence."""

import argparse
import csv
from collections.abc import Mapping
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from backend.services.experiment_outputs import write_json_once

COLORS = ("#145060", "#9c3729", "#478c7b", "#664f82", "#455b77", "#a16a34")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def table(directory, name, rows):
    keys = list(dict.fromkeys(key for line in rows for key in line))
    with (directory / f"{name}.csv").open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, sort_keys=True) if isinstance(value, (Mapping, list)) else value
                             for key, value in row.items()})
    write_json_once(directory / f"{name}.json", rows)


def finish(figure, directory, name, rows):
    table(directory, name, rows)
    for suffix in ("pdf", "svg"):
        with (directory / f"{name}.{suffix}").open("xb") as destination:
            figure.savefig(destination, format=suffix, bbox_inches="tight")
    plt.close(figure)


def lines(directory, name, data, x, y, xlabel, ylabel):
    figure, axis = plt.subplots(figsize=(3.5, 2.35), layout="constrained")
    rows = []
    for color, (arm, points) in zip(COLORS, data.items()):
        axis.plot(points[x], points[y], label=arm, color=color)
        rows.extend({"arm": arm, x: horizontal, y: vertical} for horizontal, vertical in zip(points[x], points[y], strict=True))
    axis.set(xlabel=xlabel, ylabel=ylabel, xlim=(0, 1), ylim=(0, 1.02))
    axis.legend(frameon=False)
    axis.grid(alpha=.20)
    finish(figure, directory, name, rows)


def bars(directory, name, rows, metric, ylabel):
    plotted = [row for row in rows if row.get(metric) is not None]
    figure, axis = plt.subplots(figsize=(3.55, 2.45), layout="constrained")
    labels = [f"{row['arm']} {row.get('surface','')} {row.get('condition','') }".strip() for row in plotted]
    axis.bar(range(len(plotted)), [row[metric] for row in plotted], color=[COLORS[i % len(COLORS)] for i in range(len(plotted))])
    axis.set_xticks(range(len(labels)), labels, rotation=40, ha="right")
    axis.set_ylabel(ylabel)
    axis.grid(axis="y", alpha=.2)
    axis.set_axisbelow(True)
    finish(figure, directory, name, rows)


def matrix(directory, confusion):
    states = ("ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN", "UNSUPPORTED", "BLOCKED")
    data = [[confusion.get(given, {}).get(predicted, 0) for predicted in states] for given in states]
    figure, axis = plt.subplots(figsize=(3.7, 3.1), layout="constrained")
    axis.imshow(data, vmin=0, cmap="Blues")
    label = ("ACT", "REV", "EXP", "INV", "UNK", "UNSUP", "BLK")
    axis.set_xticks(range(len(states)), label, rotation=35, ha="right")
    axis.set_yticks(range(len(states)), label)
    axis.set(xlabel="Observed by EGLR", ylabel="Authored reference")
    for i, line in enumerate(data):
        for j, n in enumerate(line):
            axis.text(j, i, str(n), ha="center", va="center", color="white" if n > 65 else "#172943")
    finish(figure, directory, "lifecycle-validity-matrix", [{"expected": given, "observed": predicted, "count": data[i][j]}
           for i, given in enumerate(states) for j, predicted in enumerate(states)])


def render(run, docs):
    result = read(run / "results.json")
    plots, tables = docs / "paper-figures", docs / "paper-tables"
    plots.mkdir(exist_ok=True)
    tables.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 7, "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none",
                         "pdf.fonttype": 42})
    detection = [{"surface": surface, "arm": arm, **row} for surface, arms in result["history"]["arms"].items() for arm, row in arms.items()]
    candidate = [{"arm": arm, **row} for arm, row in result["candidate"]["arms"].items()]
    lifecycle = [{"unit": unit, "arm": arm, **row} for unit in ("first_checkpoint", "all_checkpoints")
                 for arm, row in result["lifecycle"][unit]["remediation"].items()]
    table(tables, "detection", detection)
    table(tables, "history-by-topology", result["history"]["by_topology"])
    table(tables, "candidate-models", candidate)
    table(tables, "candidate-by-family", result["candidate"]["families"])
    table(tables, "candidate-errors", result["candidate"]["error_counts"])
    table(tables, "lifecycle", lifecycle)
    table(tables, "lifecycle-transitions", [{"arm": arm, **row} for arm, row in result["lifecycle"]["transition_scoring"].items()])
    table(tables, "scanner-resources", result["performance"]["scanner"])
    table(tables, "dataset-composition", [{"family": name, "version": result["configuration"]["dataset_versions"][name],
          "scope": result["configuration"]["mode"], **counts} for name, counts in result["dataset"]["contracts"].items()])
    table(tables, "tool-configuration", [{"arm": arm, **row} for arm, row in result["configuration"]["tool_config"].items()])
    bars(plots, "detection-recall", detection, "recall", "Eligible occurrence recall")
    bars(plots, "history-only-recall", [row for row in detection if row["surface"] == "history"], "history_only_recall", "History-only recall")
    curves = read(run / "candidate-curves.json")
    lines(plots, "candidate-precision-recall", {arm: row["pr"] for arm, row in curves.items()}, "recall", "precision", "Recall", "Precision")
    lines(plots, "candidate-roc", {arm: row["roc"] for arm, row in curves.items()}, "fpr", "tpr", "False-positive rate", "True-positive rate")
    matrix(plots, result["lifecycle"]["first_checkpoint"]["validity"]["V2"]["confusion"])
    main = [row for row in lifecycle if row["unit"] == "first_checkpoint"]
    bars(plots, "unsafe-closure", main, "unsafe_rate", "Unsafe closures per incomplete case")
    bars(plots, "correct-acceptance", main, "correct_accept_rate", "Correct acceptances per complete case")
    bars(plots, "paired-repository-runtime", [row for row in result["performance"]["scanner"] if row["condition"] == "first"],
         "median_seconds", "Median wall time (seconds)")
    calibrated = {row["arm"]: {"mean": [p["mean_score"] for p in row["calibration"]],
                               "fraction": [p["positive_fraction"] for p in row["calibration"]]}
                  for row in candidate if "calibration" in row}
    calibrated["Perfect"] = {"mean": [0, 1], "fraction": [0, 1]}
    lines(plots, "candidate-calibration", calibrated, "mean", "fraction", "Mean predicted probability", "Observed positive fraction")
    release = read(docs.parent / "re07/evidence.json")["performance"]["summary"]
    scaling_bytes = Path(release["path"]).read_bytes()
    if hashlib.sha256(scaling_bytes).hexdigest() != release["sha256"]:
        raise ValueError("RE-07 developed scaling evidence differs from its release digest")
    scaling = json.loads(scaling_bytes)["arms"]
    figure, axis = plt.subplots(figsize=(3.5, 2.35), layout="constrained")
    for color, arm in zip(COLORS, ("before", "after")):
        cells = [row for row in scaling if row["arm"] == arm and row["temperature"] == "warm"]
        axis.plot([row["commits"] for row in cells], [row["median_ms"] / 1000 for row in cells], marker="o",
                  color=color, label=arm.title())
    axis.set(xlabel="Commits in packed fixture", ylabel="Median seconds", title="RE-07 development scaling")
    axis.legend(frameon=False)
    axis.grid(alpha=.2)
    finish(figure, plots, "re07-development-scaling", scaling)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("docs", type=Path, default=Path("docs/research-evaluation/re08"), nargs="?")
    options = parser.parse_args()
    render(options.run, options.docs)
