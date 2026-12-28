"""Render RE-06 manuscript tables and vector figures from actual development results."""

import argparse
from collections import Counter
import csv
from io import StringIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from backend.research.corpus_conference import read_json
from backend.services.experiment_outputs import new_run_directory, write_json_once, write_text_once
from backend.services.lifecycle_evidence import SOURCES
from backend.research.re06 import ABLATIONS, STATES

COLUMNS=("applicable","complete","incomplete","correct_acceptance","unsafe","incorrect_rejection",
         "hold","unsupported","recovered","reopened")
IDS=("L0","L1","L2","L3","L4")
POLICIES=("Detection only","Deletion","Inactive original","Inactive and linked active successor","Full evidence gate")
BLUE,ORANGE,GRAY="#245B8A","#AF4C20","#687684"


def table(out,number,header,rows):
    stream=StringIO()
    writer=csv.writer(stream,lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    write_text_once(out/f"table-{number:02d}.csv",stream.getvalue())


def figure(out,number,fig):
    for extension in ("pdf","svg"):
        with (out/f"figure-{number:02d}.{extension}").open("xb") as file:
            fig.savefig(file,format=extension,bbox_inches="tight")
    plt.close(fig)


def render(out,run):
    data=read_json(run/"summary.json")
    rows=read_json(run/"predictions.json")
    supplemental=read_json(run/"supplemental-failures.json")
    parts=("train","validation")
    table(out,1,("Partition","Original credentials","Scenario families","Checkpoints","Repeated deliveries in prefixes"),
          ((part,*(data[part][k] for k in ("credential_instances","families","checkpoints","repeated_deliveries_at_checkpoints"))) for part in parts))
    table(out,2,("Authoritative laboratory source","Permitted evidence"),((name,"; ".join(sorted(types))) for name,types in SOURCES.items()))
    table(out,3,("Arm","Decision scope"),zip(IDS,POLICIES,strict=True))
    table(out,4,("Partition","Arm","Checkpoints","Correct","Incorrect","Accuracy","Decisive coverage","Unknown","Blocked","Unsupported","Unscored"),
          ((part,arm,*(result[k] for k in ("checkpoints","correct","incorrect","accuracy","operational_decisive_coverage",
                                           "unknown","blocked","unsupported","unscored")))
           for part in parts for arm,result in data[part]["validity"].items()))
    table(out,5,("Partition","Validity policy","Oracle state","Observed state","Checkpoints"),
          ((part,arm,expected,predicted,n) for part in parts for arm,value in data[part]["validity"].items()
           for expected,counts in value["confusion"].items() for predicted,n in counts.items()))
    table(out,6,("Partition","Arm",*COLUMNS),((part,arm,*(result[k] for k in COLUMNS)) for part in parts
           for arm,result in data[part]["lifecycle"].items()))
    table(out,7,("Partition","Arm","Unsafe acceptance rate","Incorrect rejection","Applicable opportunities","Acceptance coverage"),
          ((part,arm,res["unsafe_rate"],res["incorrect_rejection_rate"],res["applicable"],res["decision_coverage"])
           for part in parts for arm,res in data[part]["lifecycle"].items()))
    table(out,8,("Partition","Ablation",*COLUMNS),((part,arm,*(result[k] for k in COLUMNS)) for part in parts
           for arm,result in data[part]["ablation"].items()))
    table(out,9,("Partition","Condition",*COLUMNS),((part,condition,*(result[k] for k in COLUMNS)) for part in parts
           for condition,result in data[part]["by_condition"].items()))
    table(out,10,("Supplemental case","Clock","Expected","Actual","Pass"),(
        (x["case"],x["clock"],x["expected"],x["actual"],x["passed"]) for x in supplemental["checks"]))
    table(out,11,("Scope","Invariant evidence","Count"),
          (("validation","observed L4 unsafe acceptances",data["validation"]["lifecycle"]["L4"]["unsafe"]),
           ("train","observed L4 unsafe acceptances",data["train"]["lifecycle"]["L4"]["unsafe"]),
           ("local issuer","unauthorized requests returning something other than BLOCKED",
            data["issuer_lab"]["unauthorized_results_other_than_blocked"]),
           ("supplemental","authored state-transition checks passed",data["supplemental_checks"]["passed"])))
    table(out,12,("Partition","Stage","Samples","Median ns","p95 ns","Bytes"),
          [(part,stage,val["n"],val["median"],val["p95"],"")
           for part in parts for stage,val in data[part]["latency_ns"].items()]
          + [("all","peak process working set","","","",data["process_peak_working_set_bytes"]),
             ("all","catalog growth","","","",data["catalog_bytes"]-data["initial_catalog_bytes"])] )
    table(out,13,("Threat","Consequence","Boundary"),
          (("Fixture design","Correlation by scenario family","Separate training and validation"),
           ("Synthetic proof","Key custody and issuer behavior simulated","External validity remains pending"),
           ("Unbalanced fault placement","Validation lacks recovery transitions and major unsafe cases","No validation advantage claimed"),
           ("Journal trust","Operator can rewrite unanchored storage","Externally retain chain anchors"),
           ("Performance","Local engine and journal only","Provider latency unmeasured")))

    plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,
                         "pdf.fonttype":42,"svg.fonttype":"none"})
    def panel(title, ylabel="", size=(7,3.9)):
        f,ax=plt.subplots(figsize=size,layout="constrained")
        ax.set(title=title,ylabel=ylabel)
        if ylabel:
            ax.grid(axis="y",alpha=.2); ax.set_axisbelow(True)
        return f,ax
    flow={
        1:("Offline lifecycle architecture",["Owner-controlled SQLite","Authorized observation","EGLR gate","Append-only journal"]),
        2:("Separate state dimensions",["Exposure: Git","Validity: issuer","Remediation: evidence obligations"]),
        3:("Evidence reconciliation",["Bind and authenticate","Coalesce and order","Check freshness","Verify applicable gates"]),
        4:("Verified decision lifecycle",["HOLD / issuer-only","RECOVERED","REMEDIATION_VERIFIED","REOPENED on loss"]),
        5:("Requirements for complete rotation",["Inactive original","Linked active successor","Owner and migration","Bound receipt"]),
    }
    for number,(title,labels) in flow.items():
        f,ax=panel(title,size=(8.6,1.6)); ax.axis("off")
        for i,label in enumerate(labels):
            x=(i+.5)/len(labels)
            ax.text(x,.46,label,ha="center",va="center",transform=ax.transAxes,
                    bbox={"facecolor":"#EEF4F9","edgecolor":BLUE,"boxstyle":"round,pad=.45"})
            if i and number != 2:
                ax.annotate("",(x-.105,.46),(x-1/len(labels)+.105,.46),xycoords="axes fraction",arrowprops={"arrowstyle":"->","color":GRAY})
        figure(out,number,f)
    f,axes=plt.subplots(1,2,figsize=(10.5,4.3),layout="constrained")
    for ax,part in zip(axes,parts,strict=True):
        conf=data[part]["validity"]["V2"]["confusion"]
        numbers=np.array([[conf[a].get(b,0) for b in STATES] for a in STATES])
        ax.imshow(numbers,cmap="Blues")
        for i,j in np.ndindex(numbers.shape):
            ax.text(j,i,str(numbers[i,j]),ha="center",va="center",color="white" if numbers[i,j]>numbers.max()*.5 else "black",fontsize=8)
        ax.set(xticks=range(7),yticks=range(7),xticklabels=STATES,yticklabels=STATES,title=part.capitalize(),xlabel="Observed state")
        ax.tick_params(axis="x",labelrotation=60)
    axes[0].set_ylabel("Authored observable state")
    figure(out,6,f)
    for number,metric,title in ((7,"unsafe_rate","Unsafe acceptance / incomplete checkpoints"),
                                (8,"incorrect_rejection_rate","Incorrect refusal / complete checkpoints")):
        f,ax=panel(title,"Rate")
        x=np.arange(len(IDS)-1)
        for i,part in enumerate(parts):
            ax.bar(x+(i-.5)*.35,[data[part]["lifecycle"][arm][metric] for arm in IDS[1:]],.34,label=part.capitalize(),
                   color=(BLUE,ORANGE)[i])
        ax.set_xticks(x,list(IDS[1:])); ax.set_ylim(0,1.01); ax.legend()
        figure(out,number,f)
    f,ax=panel("Evidence ablation · unsafe acceptances","Checkpoint count")
    x=np.arange(len(ABLATIONS))
    for i,part in enumerate(parts):
        ax.bar(x+(i-.5)*.35,[data[part]["ablation"][arm]["unsafe"] for arm in ABLATIONS],.34,label=part.capitalize(),color=(BLUE,ORANGE)[i])
    ax.set_xticks(x,list(ABLATIONS)); ax.legend()
    figure(out,9,f)
    f,ax=panel("Verified development transitions","Checkpoint count")
    labels=("Recovered closure","Reopened closure","Supplemental checks passed")
    ax.bar(labels,[data["train"]["lifecycle"]["L4"]["recovered"],data["train"]["lifecycle"]["L4"]["reopened"],
                   data["supplemental_checks"]["passed"]],color=[BLUE,ORANGE,GRAY])
    figure(out,10,f)
    f,(ax,memory)=plt.subplots(1,2,figsize=(8.4,3.4),layout="constrained")
    stages=("v1_ns","l03_combined_ns","l4_ns","journal_ns")
    ax.bar(["V1","L0–L3 combined","L4 pure","L4 journal"],[data["validation"]["latency_ns"][stage]["median"]/1e6 for stage in stages],color=BLUE)
    ax.set(title="Validation median latency",ylabel="Milliseconds")
    ax.tick_params(axis="x",labelrotation=25)
    memory.bar(["Process peak","Catalog growth"],[data["process_peak_working_set_bytes"]/1e6,
               (data["catalog_bytes"]-data["initial_catalog_bytes"])/1e6],color=(BLUE,ORANGE))
    memory.set(title="Development process and storage",ylabel="MB")
    figure(out,11,f)
    f,ax=panel("Authority withdrawal · matched temporal trace","L4 acceptance")
    incident=next(row["id"] for row in rows if row["condition"]=="later_unsupported")
    trace=[row for row in rows if row["id"]==incident]
    first=trace[0]["clock"]; x=[row["clock"]-first for row in trace]
    ax.step(x,[int(row["lifecycle"]["L4"]=="ACCEPT") for row in trace],where="post",marker="o",color=BLUE)
    ax.set(yticks=[0,1],yticklabels=["Held","Accepted"],xlabel="Relative checkpoint time (seconds)",ylim=(-.1,1.1))
    for at,row in zip(x,trace,strict=True):
        ax.annotate(row["validity"]["V2"],(at,int(row["lifecycle"]["L4"]=="ACCEPT")),xytext=(5,5),textcoords="offset points")
    figure(out,12,f)
    write_json_once(out/"paper-index.json",{"input":run.as_posix(),"tables":13,"figures":12,
                     "outputs":sorted(p.name for p in out.iterdir()),"scope":"controlled development only"})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    args=parser.parse_args()
    output=new_run_directory("re06-paper")
    print(output,flush=True)
    render(output,args.run)


if __name__=="__main__":
    main()
