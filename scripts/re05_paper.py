"""Export RE-05 paper tables and figures directly from development results."""

import argparse
from collections import Counter
import csv
from io import StringIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import precision_recall_curve, roc_curve

from backend.research.corpus_conference import read_json
from backend.research.re05_training import GROUPS
from backend.services.experiment_outputs import new_run_directory, write_json_once, write_text_once

COLUMNS = ("tp", "fp", "tn", "fn", "precision", "recall", "f1", "false_positive_rate", "false_discovery_rate")


def metric_row(result):
    return [result[key] for key in COLUMNS]


def table(output, number, headers, rows):
    stream = StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    write_text_once(output / f"table-{number:02}.csv", stream.getvalue())


def figure(output, number, image):
    for extension in ("pdf", "svg"):
        with (output / f"figure-{number:02}.{extension}").open("xb") as stream:
            image.savefig(stream, format=extension, bbox_inches="tight")
    plt.close(image)


def paper(output, training, historical):
    model = read_json(training / "training-summary.json")
    comparison = model["comparison"]
    config = read_json(training / "configuration.json")
    predictions = read_json(training / "validation-predictions.json")
    result = read_json(historical / "scanner-results.json")
    benchmark = result["comparisons"]["validation"]
    resources = read_json(historical / "scanner-measurements.json")
    stages = [row for row in resources if row["partition"] == "validation"]
    ablation = model["ablation"]
    chosen = model["candidate_winner"]
    shap = read_json(training / "forest-tree-shap.json")
    taxonomy = Counter((row["partition"], row["cause"]) for row in read_json(historical / "error-taxonomy.json"))
    timing = {}
    for arm in benchmark:
        measured = [row["arm_measurements"].get(arm, {}) for row in stages]
        times = [item["runtime"]["wall_seconds"] + item.get("enumeration", {}).get("wall_seconds", 0)
                 for item in measured if "runtime" in item]
        memory = [max(item["runtime"]["peak_process_tree_rss_bytes_sampled"], item.get(
                  "enumeration", {}).get("peak_process_tree_rss_bytes_sampled", 0))
                  for item in measured if "runtime" in item]
        if times:
            timing[arm] = (len(times), np.median(times), np.percentile(times, 95), np.median(memory), max(memory))
    table(output, 1, ("partition","records","positive","negative","repository_groups","fixture_families"),
          ((key,val["records"],val["labels"]["positive"],val["labels"]["negative"],
            val["repository_groups"],val["fixture_families"]) for key,val in config["frozen_dataset"]["partitions"].items()))
    families = {number: name for name,ids in GROUPS.items() for number in ids}
    table(output, 2, ("feature","family","definition","valid_min","valid_max","missing"),
          ((x["name"],families[i],x["definition"],x["minimum"],x["maximum"],x["missing"])
           for i,x in enumerate(config["feature_schema"])))
    table(output, 3, ("model","parameters","fit_seconds","model_bytes","batch_inference_seconds","single_p95_seconds"),
          ((key,val.get("selected_parameters"),val.get("training_seconds"),val.get("artifact_bytes"),
            val.get("batch_inference_seconds"),val.get("individual_inference_seconds",{}).get("p95"))
           for key,val in comparison.items()))
    table(output, 4, ("arm",*COLUMNS,"accuracy","balanced_accuracy"), (
        (key,*metric_row(v["metrics"]),(v["metrics"]["tp"]+v["metrics"]["tn"])/v["metrics"]["total"],
         (v["metrics"]["recall"]+v["metrics"]["specificity"])/2) for key,v in comparison.items()))
    same = benchmark.get("same_candidate",{})
    table(output, 5, ("arm",*COLUMNS), ((key,*metric_row(item)) for key,item in same.items() if key!="population"))
    table(output, 6, ("arm","scope",*COLUMNS,"unresolved_coordinates","completed","state"),
          ((k,"native HEAD" if k in {"B0","B3","P1_HEAD"} else "opt-in" if k.endswith("_opt_in") else
            "history-only" if k.endswith("history_only") else "matched development history",
            *metric_row(v["metrics"]),v["unresolved_coordinates"],v["run_status"].get("complete",0),v["run_status"])
           for k,v in benchmark.items() if "metrics" in v))
    table(output, 7, ("arm","observed","predicted_positive","predicted_negative"),
          (row for k,v in comparison.items() for row in ((k,"positive",v["metrics"]["tp"],v["metrics"]["fn"]),
                                                         (k,"negative",v["metrics"]["fp"],v["metrics"]["tn"]))))
    table(output, 8, ("ablation","features",*COLUMNS,"train_seconds","inference_seconds"),
          ((k,v["feature_count"],*metric_row(v["metrics"]),v["training_seconds"],v["batch_inference_seconds"]) for k,v in ablation.items()))
    table(output, 9, ("model","cutoff",*COLUMNS,"review_fraction"),
          ((k,v["threshold"],*metric_row(v),v["review_fraction"]) for k,arm in comparison.items()
           for v in arm.get("threshold_sensitivity",[])))
    table(output, 10, ("arm","stratum","value","independent_groups",*COLUMNS),
          ((arm,kind,value,num["groups"],*metric_row(num)) for arm,item in comparison.items()
           for kind,group in item["strata"].items() for value,num in group.items()))
    table(output, 11, ("partition","cause","oracle_rows"), ((key[0],key[1],n) for key,n in sorted(taxonomy.items())))
    table(output, 12, ("arm","reps_across_workloads","median_s","p95_s","median_sampled_tree_rss_bytes","max_sampled_tree_rss_bytes"),
          ((key,*values) for key,values in timing.items()))
    table(output, 13, ("evidence_level","chosen_arm","qualification"), (
        ("candidate classification",chosen,"Development validation with group isolation and recall floor"),
        ("integrated development detector",result["selected_operational_development_policy"],"Separate transfer decision using same upstream history candidates"),
        ("external generalization","HOLD","Independent custody and inference pending")))
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "svg.fonttype": "none"})
    blue, orange, gray = "#245B8A", "#AE5725", "#6A7682"

    def panel(title, label):
        fig, ax = plt.subplots(figsize=(7.1, 3.9), layout="constrained")
        ax.set(title=title, ylabel=label)
        ax.grid(axis="y", alpha=.18)
        ax.set_axisbelow(True)
        return fig, ax

    for number,title,labels in (
        (1,"Development detection architecture",["Git refs / HEAD","Bounded candidates","Masked findings / review","Coverage & audit"]),
        (2,"Candidate-classification workflow",["Frozen numeric input","Grouped training folds","Validation threshold","Transfer check"]),
    ):
        fig, ax = plt.subplots(figsize=(8.2,1.5), layout="constrained")
        ax.set_axis_off()
        ax.set_title(title)
        for i,label in enumerate(labels):
            ax.text(.13+i*.245,.49,label,ha="center",va="center",transform=ax.transAxes,
                    bbox={"boxstyle":"round,pad=.45","facecolor":"#EFF4F9","edgecolor":blue})
            if i:
                ax.annotate("", xy=(.13+i*.245-.1,.49),xytext=(.13+(i-1)*.245+.1,.49),
                            xycoords="axes fraction",arrowprops={"arrowstyle":"->","color":gray})
        figure(output,number,fig)
    fig,ax=panel("Candidate validation comparison","Fraction")
    x=np.arange(len(comparison))
    for i,name in enumerate(("precision","recall","f1")):
        ax.bar(x+(i-1)*.25,[r["metrics"][name] for r in comparison.values()],.23,label=name.capitalize())
    ax.set_xticks(x,list(comparison))
    ax.set_ylim(0,1.05)
    ax.legend(ncol=3)
    figure(output,3,fig)
    y = np.array([p["expected"]=="positive" for p in predictions])
    for number, title, ylabel in ((4,"Validation precision–recall","Precision"),(5,"Validation ROC","True positive rate")):
        fig,ax=panel(title,ylabel)
        for model_id in ("M2","M3","M4"):
            scores=[row["scores"][model_id] for row in predictions]
            if number==4:
                a,b,_=precision_recall_curve(y,scores)
                ax.step(b,a,where="post",label=model_id)
                ax.set_xlabel("Recall")
            else:
                a,b,_=roc_curve(y,scores)
                ax.plot(a,b,label=model_id)
                ax.set_xlabel("False positive rate")
        ax.set(xlim=(0,1),ylim=(0,1.01))
        ax.legend()
        figure(output,number,fig)
    fig,axes=plt.subplots(1,3,figsize=(8,3),layout="constrained")
    for ax,arm in zip(axes,("M2","M3","M4"),strict=True):
        t=comparison[arm]["metrics"]
        z=[[t["tp"],t["fn"]],[t["fp"],t["tn"]]]
        ax.imshow(z,cmap="Blues",vmin=0,vmax=max(max(row) for row in z))
        for i,row in enumerate(z):
            for j,value in enumerate(row):
                ax.text(j,i,str(value),ha="center",va="center",color="white" if value>max(max(r) for r in z)/2 else "black")
        ax.set(xticks=[0,1],yticks=[0,1],xticklabels=["Keep","Filter"],yticklabels=["Positive","Negative"],title=arm)
    figure(output,6,fig)
    fig,ax=panel(f"Feature ablation · {model['ablation_family']}","Validation F1")
    ax.bar(list(ablation),[v["metrics"]["f1"] for v in ablation.values()],color=blue)
    ax.set_ylim(0,1)
    figure(output,7,fig)
    target=comparison[chosen]
    fig,ax=panel(f"{chosen} threshold sensitivity","Fraction")
    curve=target["threshold_sensitivity"]
    for label,key in (("Recall","recall"),("False discovery rate","false_discovery_rate"),("Review share","review_fraction")):
        ax.plot([r["threshold"] for r in curve],[r[key] if r[key] is not None else np.nan for r in curve],label=label)
    ax.axvline(target["threshold"],color=gray,linestyle="--",label="Selected cutoff")
    ax.set(xlabel="Classifier score threshold",ylim=(0,1.02))
    ax.legend()
    figure(output,8,fig)
    fig,ax=panel("Selected candidate sensitivity by category","Recall")
    categories=[(k,v) for k,v in target["strata"]["category"].items() if v["recall"] is not None]
    ax.bar([k for k,_ in categories],[v["recall"] for _,v in categories],color=blue)
    ax.set_ylim(0,1.02)
    figure(output,9,fig)
    fig,ax=panel("Common-scope ref scans · exact coordinate recall","Recall")
    arms=("B1","B4","B5","B6","P1","P2")
    x=np.arange(len(arms))
    for index,part in enumerate(("train","validation")):
        values=[result["comparisons"][part][arm]["metrics"]["recall"] for arm in arms]
        ax.bar(x+(index-.5)*.35, values, .34, label="Development " + part)
    ax.set_xticks(x,arms)
    ax.set_xlabel("The validation cohort has no history-only positive placements")
    ax.legend()
    ax.set_ylim(0,1.02)
    figure(output,10,fig)
    fig, axes=plt.subplots(1,2,figsize=(8.1,3.3),layout="constrained")
    vals=list(timing.values())
    for ax,index,title,divide in ((axes[0],1,"Median wall time (s)",1),(axes[1],3,"Median sampled RSS (MB)",1e6)):
        ax.bar(list(timing),[x[index]/divide for x in vals],color=blue)
        ax.set_title(title)
        ax.tick_params(axis="x",labelrotation=35)
    figure(output,11,fig)
    fig,ax=plt.subplots(figsize=(7,4.4),layout="constrained")
    impacts=sorted(shap["mean_absolute_contribution"].items(),key=lambda x:x[1])
    ax.barh([k.replace("_"," ") for k,_ in impacts],[v for _,v in impacts],color=blue)
    ax.set(xlabel="Mean absolute probability contribution",title="Random forest · TreeSHAP diagnostic")
    figure(output,12,fig)
    fig,ax=panel("Selective risk across review bands","Error among decided candidates")
    scores=np.array([row["scores"][chosen] for row in predictions])
    cutoff=target["threshold"]
    points=[]
    for margin in np.linspace(0,.4,41):
        decided=np.abs(scores-cutoff)>=margin
        if decided.any():
            points.append((float(np.mean(decided)),float(np.mean((scores[decided]>=cutoff)!=y[decided]))))
    ax.plot(*zip(*points,strict=True),color=orange)
    ax.set(xlabel="Share of candidates decided",xlim=(0,1),ylim=(0,1))
    figure(output,13,fig)
    write_json_once(output/"paper-index.json",{"training":str(training),"history":str(historical),
                   "figures":13,"tables":13,"risk_coverage_points":points,"model_validation":True,
                   "files":sorted(path.name for path in output.iterdir())})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training",type=Path)
    parser.add_argument("historical",type=Path)
    args=parser.parse_args()
    out=new_run_directory("re05-paper")
    print(out,flush=True)
    paper(out,args.training,args.historical)


if __name__=="__main__":
    main()
