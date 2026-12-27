"""Export review-ready tables and vector figures from a verified RE-03 v2 build."""

import argparse
from collections import Counter
import csv
from io import StringIO
from pathlib import Path

from backend.research import features
from backend.research.corpus_conference import load_package, read_json, verify_catalog
from backend.services.experiment_outputs import new_run_directory, write_json_once, write_text_once

BLUE, ORANGE, GRAY = "#245B8A", "#AF4C20", "#697783"
REFERENCES = (
    ("SecretBench", "Manually labeled scanner candidates from public GitHub", "97,479 candidates / 818 repositories",
     "Candidate selection and protected access", "https://arxiv.org/abs/2303.06729"),
    ("Comparative Study of Software Secrets Reporting", "Paired evaluation of nine scanners on SecretBench",
     "Uses SecretBench and a false-positive derivative", "Scope and tool version affect comparability",
     "https://doi.org/10.1109/ESEM56168.2023.10304853"),
    ("AssetHarvester", "Database credential and asset pairs", "1,791 pairs / 188 repositories",
     "Static asset linkage; distinct from temporal lifecycle verification", "https://arxiv.org/abs/2403.19072"),
    ("Learning to detect hardcoded secrets", "Supervised source-context classification", "SecretBench derivative",
     "Inherits candidate selection and constrained data access", "https://doi.org/10.1007/s10664-026-10929-w"),
)
LEAKAGE = (
    "Artificial alphabet or repetition", "Artificial normalization or value grammar", "Label-conditioned lengths",
    "Format and chosen numeric IDs", "Case conventions or generator prefixes", "Case conventions or generator prefixes",
    "Delimiters or encoding conventions", "Repeated artificial alphabet and templates",
    "Fixture words within token or template", "Documentation/test words within token or template",
    "Truth-coded directories or repositories", "Class-conditioned encoding provenance",
    "Class-conditioned assignment templates", "Padding or template width",
)
INPUTS = ("candidate",) * 8 + ("candidate + line", "candidate + line", "relative path",
                              "observed representation flag", "surrounding line", "surrounding line")


def save_table(path, columns, records):
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(records)
    write_text_once(path, buffer.getvalue())


def write_tables(out, result, corpora, history, lifecycle):
    manifests, quality, splits = (result[key] for key in ("manifests", "quality", "partition_proposals"))

    def table(number, names, rows):
        save_table(out / f"table-{number:02d}.csv", names, rows)

    purposes = {"SG-Detection": "candidate classification", "SG-History": "Git scope and recall",
                "SG-Lifecycle": "validity and remediation"}
    final_rotation = Counter(item["expected_checkpoint_decisions"][-1] for item in lifecycle)
    positive = {"SG-Detection": "positive", "SG-History": "exposed", "SG-Lifecycle": "complete"}
    negative = {"SG-Detection": "negative", "SG-History": "clean", "SG-Lifecycle": "hold"}
    table(1, ("Corpus", "Purpose", "Rows", "Independent evaluation units", "Expected positive",
              "Expected negative", "Families", "Provenance", "Validation"),
          ((family, purposes[family], item["total_records"], item["externally_independent_evaluation_units"],
            (final_rotation if family == "SG-Lifecycle" else item["labels"])[positive[family]],
            (final_rotation if family == "SG-Lifecycle" else item["labels"])[negative[family]],
            item["generation_families"], "controlled synthetic development", "structural author oracle")
           for family, item in manifests.items()))
    table(2, ("Representation", "Class", "Rows"),
          ((name, label, value) for label, counts in quality["SG-Detection"]["representation_by_role"].items()
           for name, value in counts.items()))
    table(3, ("Negative category", "Rows"), quality["SG-Detection"]["negative_categories"].items())
    detection_labels = {sample["id"]: sample["annotation"]["label"] for sample in corpora["SG-History"]["samples"]}
    histories = {name: Counter(detection_labels[item["id"]] for item in history if item["scenario_family"] == name)
                 for name in quality["SG-History"]["repositories_by_scenario"]}
    table(4, ("Scenario", "Repositories", "Eligible exposures", "Public controls", "Excluded"),
          ((name, count, histories[name]["exposed"], histories[name]["clean"], histories[name]["excluded"])
           for name, count in quality["SG-History"]["repositories_by_scenario"].items()))
    trace_counts = Counter((item["scenario_family"], item["scenario_name"], item["issuer_facts"]["issuer_state"],
                            item["expected_validity_projection"], "/".join(item["expected_checkpoint_decisions"]))
                           for item in lifecycle)
    table(5, ("Scenario code", "Scenario", "Issuer state", "Expected projected validity", "Checkpoint oracle", "Cases"),
          ((*key, count) for key, count in sorted(trace_counts.items())))
    table(6, ("Corpus", "Development role", "Class", "Records", "Partition fraction", "Connected groups"),
          ((family, "rehearsal candidate" if part == "test" else part, label, count,
            data["fraction"], data["components"])
           for family, proposal in splits.items() for part, data in proposal["partitions"].items()
           for label, count in data["labels"].items()))
    table(7, ("Feature", "Definition", "Source", "Data type", "Minimum", "Maximum", "Missing",
              "Leakage risk", "Version"),
          ((field["name"], field["definition"], source, field["type"], field["minimum"], field["maximum"],
            field["missing"], risk, field["version"])
           for field, source, risk in zip(features.registry(), INPUTS, LEAKAGE, strict=True)))
    table(8, ("Corpus", "Excluded", "Exact record duplicates", "Related rows", "Groups with multiple rows",
              "Exact numeric cross-partition groups"),
          ((family, item["total_records"] - item["usable"], item["exact_record_duplicates"],
            item["related_recipe_groups"]["records_in_shared_groups"],
            item["related_recipe_groups"]["non_singleton_groups"],
            quality[family].get("exact_feature_groups_across_proposed_partitions", "n/a"))
           for family, item in manifests.items()))
    table(9, ("Related work", "Unit", "Dataset", "Limitation or distinction", "Verified source"), REFERENCES)


def document_figures(out, result):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch
    from matplotlib.ticker import MaxNLocator

    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "svg.fonttype": "none", "axes.labelcolor": "#1D2932",
                         "savefig.bbox": "tight"})
    manifests, quality, splits = (result[key] for key in ("manifests", "quality", "partition_proposals"))

    def export(figure, number):
        for ext in ("pdf", "svg"):
            with (out / f"figure-{number:02d}.{ext}").open("xb") as stream:
                figure.savefig(stream, format=ext)
        plt.close(figure)

    def diagram(number, title, boxes, connections, *, boundary=False):
        figure, ax = plt.subplots(figsize=(9, 2.6))
        ax.set_axis_off()
        ax.set_title(title, loc="left", weight="bold")
        if boundary:
            ax.axvline(.5, ymin=.11, ymax=.93, color=GRAY, linestyle=":", linewidth=1.2)
            ax.text(.25, .82, "Shared development area", ha="center", transform=ax.transAxes)
            ax.text(.75, .82, "Custodian-controlled area", ha="center", transform=ax.transAxes)
        nodes = [ax.text(*coordinates, label, ha="center", va="center", transform=ax.transAxes,
                         bbox={"boxstyle": "round,pad=0.55",
                               "facecolor": "#FFF2E9" if highlight else "#EEF4F9",
                               "edgecolor": ORANGE if highlight else BLUE})
                 for coordinates, label, highlight in boxes]
        figure.canvas.draw()
        for start, end in connections:
            ax.add_patch(FancyArrowPatch(boxes[start][0], boxes[end][0], transform=ax.transAxes,
                                        patchA=nodes[start].get_bbox_patch(), patchB=nodes[end].get_bbox_patch(),
                                        arrowstyle="->", color=GRAY, mutation_scale=10, shrinkA=4, shrinkB=4,
                                        zorder=0))
        export(figure, number)

    def bars(number, title, heading, pairs, size=(7.3, 4)):
        figure, ax = plt.subplots(figsize=size, layout="constrained")
        labels, values = zip(*pairs, strict=True)
        chart = ax.barh(labels, values, color=BLUE, alpha=.92)
        ax.bar_label(chart, padding=3, fontsize=8)
        ax.set_xlim(0, max(values) * 1.15)
        ax.set_xlabel(heading)
        ax.set_title(title, loc="left", weight="bold")
        ax.invert_yaxis()
        ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=6))
        ax.set_axisbelow(True)
        ax.grid(axis="x", alpha=.18)
        export(figure, number)

    boxes = [f"{family.removeprefix('SG-')}\n{value['total_records']:,} rows" for family, value in manifests.items()]
    architecture = [((.24, y), label, False) for y, label in zip((.80, .50, .20), boxes, strict=True)]
    architecture.append(((.73, .50), f"RE-02 SQLite\n{len(boxes)} registrations", True))
    diagram(1, "Development dataset architecture", architecture, ((0, 3), (1, 3), (2, 3)))
    total = sum(item["total_records"] for item in manifests.values())
    eligible = sum(item["usable"] for item in manifests.values())
    construction = [f"Synthetic sources\n{total:,} rows", "Authored oracle\nStructural checks",
                    f"Versioned import\n{total:,} registered", f"Proposed eligibility\n{eligible:,} rows"]
    diagram(2, "Corpus construction and verification",
            [((.125 + index * .25, .50), label, index == 3) for index, label in enumerate(construction)],
            ((0, 1), (1, 2), (2, 3)))
    counters = manifests["SG-Detection"]["labels"]
    hard = quality["SG-Detection"]["negative_categories"]["unissued_lookalike"]
    bars(3, "Candidate classes and hard negatives", "Development candidates",
         [("Positive credential role", counters["positive"]), ("Unissued lookalikes", hard),
          ("Other benign candidates", counters["negative"] - hard)], (6.4, 2.65))

    detection = quality["SG-Detection"]
    figure, axes = plt.subplots(4, 4, figsize=(10.4, 8.1), layout="constrained")
    for ax, name in zip(axes.flat, features.FEATURE_NAMES):
        observation = detection["observables"][name]["counts"]
        for label, color, style in (("negative", BLUE, "--"), ("positive", ORANGE, "-")):
            data = {float(key): count for key, count in observation[label].items()}
            x = sorted(data)
            ax.plot(x, [data[value] / counters[label] for value in x], style, color=color, marker=".", ms=2.5,
                    linewidth=1.1, label=label.capitalize())
        ax.set_title(name.replace("_", " "), fontsize=8)
        ax.tick_params(labelsize=7)
        ax.xaxis.set_major_locator(MaxNLocator(4))
    for ax in axes.flat[len(features.FEATURE_NAMES):]:
        ax.axis("off")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    axes.flat[-1].legend(handles, labels, loc="center", frameon=False)
    figure.suptitle("Class-conditional feature distributions", fontweight="bold")
    figure.supylabel("Fraction of class in each feature bin")
    export(figure, 4)
    bars(5, "Candidate counts within detection repository groups", "Repository groups",
         [(str(size) + " records", n) for size, n in sorted(
             detection["repository_records"].items(), key=lambda item: int(item[0]))], (7, 4.8))
    bars(6, "Git fixtures by history scenario", "Development repositories",
         [(name.replace("_", " "), n) for name, n in quality["SG-History"]["repositories_by_scenario"].items()],
         (7.1, 6))
    bars(7, "Lifecycle instances by scenario", "Synthetic original credentials",
         [(name.replace("_", " "), n) for name, n in quality["SG-Lifecycle"]["lifecycle_scenarios"].items()],
         (7.3, 9))
    reserve = sum(item["partitions"]["test"]["records"] for item in splits.values())
    diagram(8, "Independent evaluation boundary",
            [((.12, .46), "Local development\nTrain/validation proposal", False),
             ((.38, .46), f"Local rehearsal\n{reserve:,} proposed rows", False),
             ((.62, .46), "Separate custody\nPending", True),
             ((.87, .46), f"Independent evaluation\n{result['independent_evaluations']} runs", True)],
            ((0, 1), (2, 3)), boundary=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    result, corpora = load_package(args.run)
    verify_catalog(args.run / "development" / "research-v2.sqlite3", result)
    if set(corpora) != {"SG-Detection", "SG-History", "SG-Lifecycle"}:
        parser.error("Use a complete three-family development build")
    out = new_run_directory("re03-conference-paper")
    print(f"Paper artifacts {out}", flush=True)
    package = args.run / "development"
    write_tables(out, result, corpora, read_json(package / "sg-history-provenance.json"),
                 read_json(package / "sg-lifecycle-provenance.json"))
    document_figures(out, result)
    write_json_once(out / "paper-index.json",
                    {"source": str(args.run), "inputs": result["artifact_checksums"],
                     "outputs": sorted(path.name for path in out.iterdir())})


if __name__ == "__main__":
    main()
