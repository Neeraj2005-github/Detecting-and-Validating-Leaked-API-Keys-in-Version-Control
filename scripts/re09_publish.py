"""Render RE-09 figures and tables from the verified analysis run."""

from argparse import ArgumentParser
from itertools import cycle
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from backend.research.re09 import DOCS, ROOT, checked, read
from backend.research.re09_ablation import ARMS
from scripts.re08_paper import finish, table

COLORS = ("#0072B2", "#D55E00", "#009E73", "#785099")
STYLE = ("-", "--", "-.", ":")


def chart():
    return plt.subplots(figsize=(3.55, 2.35), layout="constrained")


def bars(plots, name, rows, field, ylabel, *, limit=None):
    figure, axis = chart()
    x = range(len(rows))
    values = [row[field] for row in rows]
    axis.bar(x, values, color=[COLORS[i % len(COLORS)] for i in x])
    axis.set(xticks=list(x), xticklabels=[r["label"] for r in rows], ylabel=ylabel)
    axis.set_ylim(bottom=0, top=limit)
    for i, row in enumerate(rows):
        if "annotation" in row:
            axis.annotate(row["annotation"], (i, values[i]), xytext=(0, 3), textcoords="offset points",
                          ha="center", size=7)
    axis.grid(axis="y", alpha=.22)
    axis.set_axisbelow(True)
    finish(figure, plots, name, rows)


def lines(plots, name, rows, x, y, xlabel, ylabel, *, chance=None):
    figure, axis = chart()
    for arm, color, style in zip(dict.fromkeys(r["arm"] for r in rows), cycle(COLORS), cycle(STYLE)):
        points = [r for r in rows if r["arm"] == arm]
        axis.plot([r[x] for r in points], [r[y] for r in points], color=color, linestyle=style, label=arm)
    if isinstance(chance, float):
        axis.axhline(chance, color="0.40", lw=.8, linestyle=":", label=f"Reference {chance:g}")
    elif chance == "diagonal":
        axis.plot([0, 1], [0, 1], color="0.40", lw=.8, linestyle=":", label="Identity")
    axis.set(xlabel=xlabel, ylabel=ylabel, xlim=(0, 1), ylim=(0, 1.03))
    axis.grid(alpha=.20)
    axis.legend(frameon=False, loc="best")
    finish(figure, plots, name, rows)


def diagram(plots, name, nodes, edges):
    figure, axis = plt.subplots(figsize=(5.0, 2.65), layout="constrained")
    axis.set(xlim=(0, 10), ylim=(0, 5.3))
    axis.set_axis_off()
    half_width, half_height = 1.08, .45
    for title, (x, y) in nodes.items():
        axis.add_patch(FancyBboxPatch((x-half_width, y-half_height), 2*half_width, 2*half_height,
                                    boxstyle="round,pad=0.04", facecolor="#F2F7FC",
                                    edgecolor=COLORS[0], linewidth=.8))
        axis.text(x, y, title, size=8, va="center", ha="center")
    directions = {(a,b) for a,b,_ in edges}
    for start, end, label in edges:
        x, y = nodes[start]
        u, v = nodes[end]
        dx, dy = u-x, v-y
        trim = 1/max(abs(dx)/(half_width+.06), abs(dy)/(half_height+.06))
        paired = (end,start) in directions and not dy
        offset = (.18 if dx>0 else -.18) if paired else 0
        axis.annotate("", xy=(u-dx*trim, v-dy*trim+offset), xytext=(x+dx*trim, y+dy*trim+offset),
                      arrowprops={"arrowstyle": "->", "color": "#253548", "shrinkA": 0, "shrinkB": 0})
        label_x, label_y, align = (x+u)/2, (y+v)/2, "center"
        if not dx:
            label_x += -.19 if x>=5 else .19
            align = "right" if x>=5 else "left"
        else:
            label_y += offset + (.19 if dx>0 else -.19)
        axis.text(label_x, label_y, label, fontsize=7.2, ha=align, va="center",
                  bbox={"facecolor":"white","edgecolor":"none","pad":.25})
    finish(figure, plots, name, [{"from": a, "to": b, "meaning": label} for a,b,label in edges])


def diagrams(plots):
    diagram(plots, "system-architecture", {"Tracked Git":(1.3,4.4),"P1 scanner":(5,4.4),"Operator API\nand workbench":(8.7,4.4),
        "Isolated local\nissuer":(1.3,2.6),"EGLR\nreconciliation":(5,2.6),"Operational\nSQLite journal":(8.7,2.6),
        "Frozen research\ncatalog":(1.3,.8),"Offline scoring\nand analysis":(5,.8)},
        [("Tracked Git","P1 scanner","source / refs"),("P1 scanner","Operator API\nand workbench","masked findings"),
         ("Isolated local\nissuer","EGLR\nreconciliation","issuer facts"),("EGLR\nreconciliation","Operational\nSQLite journal","atomic decision"),
         ("Operational\nSQLite journal","Operator API\nand workbench","audit"),
         ("Frozen research\ncatalog","Offline scoring\nand analysis","sealed inputs")])
    diagram(plots, "eglr-state", {"No decision":(5,4.6),"Ineligible":(2.4,2.85),"Eligible":(7.6,2.85),
        "HOLD / BLOCKED /\nissuer verified":(2.4,.8),"Remediation\nverified":(7.6,.8)},
        [("No decision","Ineligible","initial (false)"),("No decision","Eligible","initial (true)"),
         ("Ineligible","Eligible","recovered"),("Eligible","Ineligible","reopened"),
         ("Ineligible","HOLD / BLOCKED /\nissuer verified","output"),
         ("Eligible","Remediation\nverified","output")])
    diagram(plots, "eglr-workflow", {"Scoped evidence\nprefix":(1.3,4.2),"Verify scope,\nsource and time":(5,4.2),
        "Resolve revisions,\nfreshness, conflicts":(8.7,4.2),"Evaluate\nrequired gates":(8.7,1.8),
        "Compare prior\neligibility":(5,1.8),"Append decision\nand transition":(1.3,1.8)},
        [("Scoped evidence\nprefix","Verify scope,\nsource and time","canonicalize"),
         ("Verify scope,\nsource and time","Resolve revisions,\nfreshness, conflicts","eligible facts"),
         ("Resolve revisions,\nfreshness, conflicts","Evaluate\nrequired gates","resolved facts"),
         ("Evaluate\nrequired gates","Compare prior\neligibility","decision"),
         ("Compare prior\neligibility","Append decision\nand transition","atomic append")])


def render(run, docs):
    result = read(run / "statistical-results.json")
    data = result["recalculated"]
    source = ROOT / read(run / "analysis-configuration.json")["source_run"]
    plots, tables = docs / "paper-figures", docs / "paper-tables"
    plots.mkdir(parents=True, exist_ok=True)
    tables.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "svg.fonttype": "none"})
    diagrams(plots)

    history = data["history"]["arms"]["history"]
    hrows = [{"label": arm, "detected": row["tp"], "positive": row["tp"]+row["fn"],
              "flagged_clean": row["fp"], "clean": row["fp"]+row["tn"], "recall": row["recall"],
              "alarm": row["fpr"], "annotation": f"{row['tp']}/{row['tp']+row['fn']}"}
             for arm,row in history.items() if row["tp"] is not None]
    bars(plots, "historical-detection", hrows, "detected", "Matched historical occurrences", limit=63)
    figure, axis = chart()
    for i, row in enumerate(hrows):
        axis.scatter(row["alarm"], row["recall"], color=COLORS[i], marker=("o","s","^")[i], label=row["label"], s=35)
    axis.set(xlim=(0,1.02), ylim=(0,1.04), xlabel="Flagged clean history controls (n=70)",
             ylabel="Historical recall (n=56)")
    axis.grid(alpha=.22)
    axis.legend(frameon=False, loc="lower right")
    finish(figure, plots, "recall-versus-clean-controls", hrows)
    table(tables, "detection-by-topology", data["history"]["by_topology"])
    table(tables, "detection-opportunities", result["detection"]["opportunities"])

    ml = data["candidate"]["arms"]
    figure, axes = plt.subplots(1, 4, figsize=(6.9, 2.05), layout="constrained")
    matrows = []
    for axis, arm in zip(axes, ("M1","M2","M3","M4"), strict=True):
        row = ml[arm]
        counts = [[row["tp"], row["fn"]], [row["fp"], row["tn"]]]
        axis.imshow(counts, vmin=0, vmax=1344, cmap="Blues")
        axis.set(title=arm, xticks=[0,1], xticklabels=["Alert","Suppress"],
                 yticks=[0,1], yticklabels=["Positive","Negative"] if arm=="M1" else [])
        for i, label in enumerate(("Positive","Negative")):
            for j, decision in enumerate(("Alert","Suppress")):
                value = counts[i][j]
                axis.text(j,i,str(value),ha="center",va="center",color="white" if value>730 else "#16273B")
                matrows.append({"arm":arm,"expected":label,"decision":decision,"count":value})
    finish(figure, plots, "ml-confusion-matrices", matrows)
    curves = read(source / "candidate-curves.json")
    for key, x, y, xlabel, ylabel, reference in (
        ("pr","recall","precision","Recall","Precision",.40), ("roc","fpr","tpr","False-positive rate","True-positive rate","diagonal"),
    ):
        rows = [{"arm":arm,x:a,y:b} for arm,value in curves.items() for a,b in zip(value[key][x],value[key][y],strict=True)]
        lines(plots, "ml-"+key, rows, x, y, xlabel, ylabel, chance=reference)
    calibration = [{"arm":arm,**point} for arm, row in ml.items() for point in row.get("calibration",[])]
    lines(plots, "ml-calibration", calibration, "mean_score","positive_fraction","Mean model score",
          "Observed positive fraction", chance="diagonal")
    thresholds = result["ml_analysis"]["exploratory_thresholds"]
    lines(plots, "ml-threshold-recall", thresholds, "threshold","recall","Score threshold (exploratory)",
          "Recall", chance=.98)
    lines(plots, "ml-threshold-f1", thresholds, "threshold","f1","Score threshold (exploratory)","F1")
    for name, rows in (("ml-family",data["candidate"]["families"]),("ml-errors",data["candidate"]["error_counts"]),
                       ("feature-shift",result["ml_analysis"]["feature_shift"]),
                       ("feature-correlations",result["ml_analysis"]["rank_correlations"])):
        table(tables, name, rows)

    for name, field, total, label in (("lifecycle-unsafe","unsafe","incomplete","Unsafe closures"),
                                       ("lifecycle-acceptance","correct_accept","complete","Correct acceptances")):
        policies = data["lifecycle"]["first_checkpoint"]["remediation"]
        rows = [{"label":arm, "rate":row[field]/row[total], "count":row[field], "denominator":row[total],
                 "annotation":f"{row[field]}/{row[total]}"} for arm,row in policies.items() if row[field] is not None]
        bars(plots, name, rows, "rate", label+" (fraction)", limit=1.15)
    ablation = [{"label":arm,"gate":ARMS[arm],**row,"median_ms":row["median_ns"]/10**6,
                 "unsafe_denominator":result["ablation"]["eligible_incomplete"],
                 "accept_denominator":result["ablation"]["eligible_complete"],"reopen_denominator":result["ablation"]["reopen_opportunities"]}
                for arm,row in result["ablation"]["arms"].items()]
    bars(plots, "ablation-unsafe", ablation, "unsafe", "Unsafe checkpoints (n=88)", limit=18)
    bars(plots, "ablation-reopen", ablation, "correct_reopen", "Correct reopening (n=8)", limit=9)
    bars(plots, "ablation-decision-time", ablation, "median_ms", "Median per checkpoint (ms)")

    history_runtime = [{"label":p["arm"]+"\n"+p["condition"], **p,
                        "sampled_rss_mib":p["peak_rss_sampled_bytes"]/2**20}
                       for p in data["performance"]["scanner"] if p["surface"]=="history"]
    bars(plots, "scanner-runtime", history_runtime, "median_seconds", "Median history scan (s)")
    bars(plots, "scanner-memory", history_runtime, "sampled_rss_mib", "Sampled peak process tree (MiB)")
    perf = [{"label":arm,"scope":arm,**row} for arm,row in data["performance"]["lifecycle"].items()]
    bars(plots, "lifecycle-runtime", perf, "median_ms", "Median per checkpoint (ms)")
    release = read(DOCS / "re07/evidence.json")["performance"]["summary"]
    record = Path(release["path"])
    checked(record.parent, {record.name:release["sha256"]})
    scaling = read(record)["arms"]
    figure, axis = chart()
    for arm,color,style in zip(("before","after"),COLORS,STYLE):
        selected = sorted((r for r in scaling if r["arm"]==arm and r["temperature"]=="warm"),key=lambda r:r["commits"])
        axis.plot([r["commits"] for r in selected], [r["median_ms"]/1000 for r in selected],
                  linestyle=style, marker="o", color=color, label=arm.title())
    axis.set(xlabel="Commits (RE-07 packed development)", ylabel="Median warm scan (s)", ylim=(0,None))
    axis.grid(alpha=.22)
    axis.legend(frameon=False)
    finish(figure, plots, "development-scaling", scaling)

    figure, axis = chart()
    effects = []
    for key,label in (("history","P1 − B1 recall"),("candidate","M3 − M1 FDR"),("lifecycle","L4 − L3 unsafe")):
        row = data[key]["bootstrap"]
        effects.append({"label":label,"effect_pp":100*row["estimate"],"low_pp":100*row["confidence_95"][0],
                        "high_pp":100*row["confidence_95"][1],"clusters":row["group_count"],"draws":row["valid_draws"]})
    for y, row in enumerate(effects):
        mid = row["effect_pp"]
        axis.errorbar(mid,y,xerr=[[mid-row["low_pp"]],[row["high_pp"]-mid]],fmt="o",capsize=3,color=COLORS[y])
    axis.axvline(0,color="0.35",lw=.8)
    axis.set(yticks=range(3),yticklabels=[r["label"] for r in effects], xlabel="Paired difference (percentage points)")
    axis.invert_yaxis()
    finish(figure, plots, "paired-effect-sizes", effects)
    table(tables, "paired-runtime", [{"baseline":r["baseline"],"surface":r["surface"],"condition":r["condition"],**p}
          for r in result["paired_runtime"] for p in r["pairs"]])
    table(tables, "cluster-sensitivity", [{"contrast":k,**v}
          for group in (result["detection"]["contrasts"],result["outcome_contrasts"]) for k,v in group.items()])
    table(tables, "lifecycle-outcomes", [{"unit":unit,"arm":arm,**row} for unit in ("first_checkpoint","all_checkpoints")
          for arm,row in data["lifecycle"][unit]["remediation"].items()])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("docs", type=Path, default=DOCS / "re09", nargs="?")
    options = parser.parse_args()
    render(options.run, options.docs)
