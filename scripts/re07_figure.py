"""Render the measured development runtime comparison from a versioned run."""

import argparse
import json
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from backend.services.experiment_outputs import new_run_directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan_samples", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.scan_samples.read_text(encoding="utf-8"))
    directory = new_run_directory("re07-paper")
    figure, axes = plt.subplots(figsize=(7.5, 4.2), layout="constrained")
    arms = (("Pre-integration P1 helpers", "reference", "wall_ms", "#57738E", -0.23),
            ("Integrated scanner", "integrated", "total_ms", "#1B746A", 0),
            ("Integrated with database and readback", "integrated", "wall_ms", "#A06D38", 0.23))
    workloads = sorted({row["commits"] for row in rows})
    for name, arm, field, color, offset in arms:
        groups = [[(row["stages"][field] if field == "total_ms" else row[field]) / 1000 for row in rows
                   if row["arm"] == arm and row["commits"] == count] for count in workloads]
        means = [median(group) for group in groups]
        axes.bar([i + offset for i in range(len(workloads))], means, width=.22, label=name, color=color,
                 yerr=[[value - min(group) for value, group in zip(means, groups)],
                       [max(group) - value for value, group in zip(means, groups)]], capsize=2)
    axes.axhline(5, linestyle="--", linewidth=1, color="#7B4650", label="Provisional 5 s target")
    axes.set_xticks(range(len(workloads)), workloads)
    axes.set(xlabel="Reachable commits in the synthetic workload", ylabel="Elapsed time (seconds)",
             title="P1 development runtime across local workloads")
    axes.legend(frameon=False, fontsize=8)
    axes.spines[["top", "right"]].set_visible(False)
    axes.grid(axis="y", alpha=.23)
    axes.set_axisbelow(True)
    for suffix in ("pdf", "svg"):
        figure.savefig(directory / f"runtime-comparison.{suffix}")
    print(directory)


if __name__ == "__main__":
    main()
