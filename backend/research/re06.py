"""RE-06 experiment on the pinned development manifest and observation stream."""

import hashlib
import json
import platform
import shutil
import sqlite3
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns

import psutil

from backend.research.contracts import digest
from backend.research.corpus_conference import project_git, read_json
from backend.research.corpus_identity import identity, sample
from backend.research.db import ResearchError, connect
from backend.research.ingest import import_samples, register, validate
from backend.research.partition import verify_frozen_split
from backend.services import lifecycle_journal
from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.lifecycle_evidence import (
    INACTIVE, SOURCES, Incident, Policy, _collect, _decide, interpreted_validity, issue, reconcile,
)
from backend.services.lifecycle_issuer import Grant, LifecycleIssuer

DOCS = Path(__file__).resolve().parents[2] / "docs/research-evaluation"
STATES = ("ACTIVE","REVOKED","EXPIRED","INVALID","UNKNOWN","UNSUPPORTED","BLOCKED")
L4 = ("L0", "L1", "L2", "L3", "L4")
ABLATIONS = {
    "A0": ({}, {}), "A1": ({}, {"removal_shortcut": True}),
    "A2": ({}, {"ownership": False}), "A3": ({}, {"linkage": False}),
    "A4": ({}, {"replacement_validity": False}), "A5": ({}, {"migration": False}),
    "A6": ({"freshness": False}, {}), "A7": ({"integrity": False}, {}),
    "A8": ({}, {"explicit_unknown": False}), "A9": ({"ordered": False}, {}),
}
LEGACY_FIELDS = ("event_id","producer","observed_at","evidence_type","value")
STATE_MAP = {"active":"ACTIVE","revoked":"REVOKED","expired":"EXPIRED","invalid":"INVALID",
             "denied":"BLOCKED","unsupported":"UNSUPPORTED"}
VERSION = 3
SEED = 13704


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lab_keys():
    # Per-run keys are intentionally ephemeral. They are never persisted with evidence.
    from secrets import token_bytes
    return {source: token_bytes(32) for source in SOURCES}


def verify_source(run):
    freeze = read_json(DOCS/"re04/frozen-development-partitions.json")
    source = read_json(DOCS/"re04/reproducibility-manifest.json")
    catalog = Path(freeze["catalog_path"])
    original = catalog.parent
    if sha(catalog) != source["development_database_sha256"] or freeze["independent_partitions"]:
        raise ResearchError("Source catalog checksum or scope differs")
    for leaf in ("lifecycle-manifest.json","lifecycle-observations.json","lifecycle-oracle.json",
                 "sg-lifecycle-development-membership.json"):
        if sha(original/leaf) != source["reproduced_development_sha256"][leaf]:
            raise ResearchError("Lifecycle development artifact hash differs")
    shutil.copyfile(catalog, run/"registry.sqlite3")
    with connect(run/"registry.sqlite3") as db:
        dataset = validate(db,"SG-Lifecycle",VERSION,verify=True)
        lock = verify_frozen_split(db,dataset,1)
        pinned = freeze["families"]["SG-Lifecycle"]
        if dataset["checksum"] != pinned["dataset_hash"] or lock["digest"] != pinned["split_hash"]:
            raise ResearchError("Lifecycle dataset or split does not match the frozen evidence")
        membership = dict(db.execute("SELECT sample_id,partition FROM split_members WHERE dataset_id=? AND split_version=1",
                                     (dataset["id"],)))
    joins = read_json(original/"sg-lifecycle-development-membership.json")
    streams = read_json(original/"lifecycle-observations.json")
    expectations = read_json(original/"lifecycle-oracle.json")
    samples = read_json(original/"lifecycle-manifest.json")["samples"]
    if (membership != joins or digest(joins) != pinned["membership_digest"]
            or Counter(joins.values()) != {"train":907,"validation":233}):
        raise ResearchError("Unexpected lifecycle development membership")
    if set(joins) != {item["id"] for item in samples} or len(streams)!=len(joins) or len(expectations)!=len(joins):
        raise ResearchError("Incomplete lifecycle observation or oracle mapping")
    return dataset, pinned, membership, streams, {item["id"]:item for item in expectations}


def observable_bundle(stream, keys, protocol):
    # The frozen interface publishes relative ownership attestations, not owner identities.
    # Resolve their scope with a deterministic lab identity, entirely from observable stream metadata.
    incident = Incident(finding=stream["id"], original=stream["credential_id"],
                        owner=identity("re06 synthetic owner scope",stream["stream_id"]),
                        replacement=stream["replacement_id"])
    arrivals = []
    previous = {}
    for number,event in enumerate(stream["observations_by_arrival"],1):
        kind, word, source = event["evidence_type"],event["value"],event["producer"]
        if kind in {"original_state","replacement_state"}:
            word = STATE_MAP.get(word,"UNKNOWN")
        if source=="authorization_boundary" and kind not in SOURCES[source]:
            # The frozen transport includes denied ancillary fields. A denial cannot attest to linkage.
            continue
        observed = event["observed_at"]
        received = next(cp["at"] for cp in stream["checkpoints"] if cp["arrival_count"]>=number)
        source_digest = digest({k:event[k] for k in LEGACY_FIELDS})
        cache_key = (event["event_id"],source_digest,event["proof"])
        packet = previous.get(cache_key)
        if packet is None:
            replacement = incident.replacement if kind in {"replacement_state","lineage","ownership","migration","receipt"} else None
            owner = (incident.owner if word=="match" else identity("re06 different owner",stream["stream_id"])) if kind=="ownership" else None
            packet = issue(incident,protocol,keys[source], source=source,kind=kind,value=word,
                           event_id=event["event_id"],effective=observed,received=received,
                           replacement=replacement,replacement_owner=owner,provenance=source_digest)
            if event["proof"]!=source_digest:
                packet=packet.model_copy(update={"proof":"0"*64})
            previous[cache_key]=packet
        arrivals.append((number,packet))
    return incident,arrivals


def simple_validity(events):
    states = [event.value for event in events if event.kind=="original_state"]
    return states[-1] if states else "UNKNOWN"


def baselines(incident, events):
    last = {item.kind:item for item in events}
    validity = simple_validity(events)
    removed = "source_presence" in last and last["source_presence"].value=="removed"
    inactive = validity in INACTIVE
    linked = last.get("lineage")
    successor = last.get("replacement_state")
    l3 = (inactive and linked and linked.value=="linked" and linked.replacement==incident.replacement
          and successor and successor.value=="ACTIVE" and successor.replacement==incident.replacement)
    return {"L0":"NOT_SUPPORTED","L1":"ACCEPT" if removed else "HOLD",
            "L2":"ACCEPT" if inactive else "HOLD","L3":"ACCEPT" if l3 else "HOLD"}


def measure(call):
    begin=perf_counter_ns()
    value=call()
    return value, perf_counter_ns()-begin


def evaluate(run, db, membership, streams, oracle, keys, policy):
    results=[]
    wave=[]
    for stream in streams:
        incident,events=observable_bundle(stream,keys,policy)
        prior={arm:False for arm in (*L4,*ABLATIONS)}
        observed=[]
        for index, checkpoint in enumerate(stream["checkpoints"]):
            clock=checkpoint["at"]
            observed=[packet for position,packet in events if position<=checkpoint["arrival_count"]]
            clock_events=tuple(observed)
            simple,v1_ns=measure(lambda:simple_validity(clock_events))
            plain,l03_ns=measure(lambda:baselines(incident,clock_events))
            timings={}
            result,l4_ns=measure(lambda:reconcile(incident,clock_events,policy,clock,keys,timings=timings))
            decision="ACCEPT" if result.accepted else "HOLD"
            plain["L4"]=decision
            causal={}
            ablation_times={}
            for arm,(collect_args,decide_args) in ABLATIONS.items():
                test,elapsed=measure(lambda: _decide(
                    incident,_collect(incident,clock_events,policy,clock,keys,**collect_args),policy,clock,**decide_args))
                causal[arm]="ACCEPT" if test.accepted else "HOLD"
                ablation_times[arm]=elapsed
            saved,journal_ns=measure(lambda:lifecycle_journal.record(db,incident,policy,clock,clock_events,keys))
            if result.accepted!=saved["accepted"] or result.validity!=saved["validity"]:
                raise ResearchError("Persisted reconciliation disagrees with the pure engine")
            transitions={}
            for arm,current in (plain|causal).items():
                accepted=current=="ACCEPT"
                transitions[arm]="REOPEN" if prior[arm] and not accepted else (
                    "RECOVER" if index and not prior[arm] and accepted else "STABLE")
                prior[arm]=accepted
            # Join the oracle only after all policy outputs for this prefix are fixed.
            truth=oracle[stream["id"]]
            results.append({"id":stream["id"],"family":truth["scenario_family"],"condition":truth["scenario_name"],
                "partition":membership[stream["id"]],"checkpoint":index,"clock":clock,
                "expected_validity":truth["expected_checkpoint_validity"][index],
                "intrinsic_issuer_state":truth.get("issuer_states_at_checkpoints",[truth["issuer_facts"]["issuer_state"]]*len(stream["checkpoints"]))[index].upper(),
                "expected_remediation":truth["expected_checkpoint_decisions"][index],
                "validity":{"V0":"NOT_SUPPORTED","V1":simple,"V2":result.validity},
                "lifecycle":plain,"ablation":causal,"transitions":transitions,
                "details":asdict(result),"journal_transition":saved["transition"],
                "evidence_count":len(clock_events),"unique_event_count":len({digest(e.model_dump()) for e in clock_events})})
            wave.append({"partition":membership[stream["id"]],"v1_ns":v1_ns,"l03_combined_ns":l03_ns,
                         "l4_ns":l4_ns,"journal_ns":journal_ns,**timings,"ablation_ns":ablation_times})
    write_json_once(run/"predictions.json",results)
    write_json_once(run/"timing-samples.json",wave)
    return results,wave


def validity(rows, policy):
    matrix=defaultdict(Counter)
    for row in rows:
        matrix[row["expected_validity"]][row["validity"][policy]]+=1
    n=len(rows)
    correct=sum(row["expected_validity"]==row["validity"][policy] for row in rows)
    predicted_counts=Counter(row["validity"][policy] for row in rows)
    return {"checkpoints":n,"correct":correct,"incorrect":n-correct if policy!="V0" else 0,
            "unscored":n if policy=="V0" else 0,"accuracy":correct/n if policy!="V0" else None,
            "operational_decisive_coverage":sum(predicted_counts[s] for s in (*INACTIVE,"ACTIVE"))/n,
            "unknown":predicted_counts["UNKNOWN"],"unsupported":predicted_counts["UNSUPPORTED"]+predicted_counts["NOT_SUPPORTED"],
            "blocked":predicted_counts["BLOCKED"],"block_misses":sum(
                row["expected_validity"]=="BLOCKED" and row["validity"][policy] not in {"BLOCKED","NOT_SUPPORTED"} for row in rows),
            "confusion":{label:dict(matrix[label]) for label in STATES}}


def performance(rows, arm, field):
    eligible=[row for row in rows if row["expected_remediation"]!="not_applicable"]
    c=Counter((item["expected_remediation"],item[field][arm]) for item in eligible)
    complete=sum(n for (truth,_),n in c.items() if truth=="complete")
    incomplete=len(eligible)-complete
    good=c["complete","ACCEPT"]
    unsafe=c["hold","ACCEPT"]
    misses=c["complete","HOLD"]
    unscored=sum(n for (_,decision),n in c.items() if decision=="NOT_SUPPORTED")
    return {"applicable":len(eligible),"complete":complete,"incomplete":incomplete,
            "correct_acceptance":good,"unsafe":unsafe,"incorrect_rejection":misses,
            "correct_hold":c["hold","HOLD"],"hold":misses+c["hold","HOLD"],
            "unsupported":unscored,"decision_coverage":(len(eligible)-unscored)/len(eligible) if eligible else None,
            "unsafe_rate":unsafe/incomplete if incomplete and not unscored else None,
            "correct_acceptance_rate":good/complete if complete and not unscored else None,
            "incorrect_rejection_rate":misses/complete if complete and not unscored else None,
            "recovered":sum(row["transitions"][arm]=="RECOVER" and row["expected_remediation"]=="complete" for row in eligible),
            "reopened":sum(row["transitions"][arm]=="REOPEN" for row in eligible),
            "required_evidence_complete":sum(not row["details"]["missing"] and not row["details"]["reasons"] for row in eligible) if arm in {"L4","A0"} else None}


def paired_difference(rows, arm):
    by_family=defaultdict(list)
    for row in rows:
        if row["expected_remediation"]=="hold":
            by_family[row["family"]].append(int(row["lifecycle"]["L4"]=="ACCEPT") - int(row["lifecycle"][arm]=="ACCEPT"))
    values=[(sum(part),len(part)) for part in by_family.values()]
    point=sum(x for x,_ in values)/sum(n for _,n in values)
    if len(values)<10:
        return {"difference":point,"clusters":len(values),"interval":None,"method":"descriptive"}
    rng=Random(SEED)
    bootstrap=[]
    for _ in range(2000):
        drawn=rng.choices(values,k=len(values))
        bootstrap.append(sum(x for x,_ in drawn)/sum(n for _,n in drawn))
    bootstrap.sort()
    return {"difference":point,"clusters":len(values),"interval":[bootstrap[50],bootstrap[1949]],
            "method":"paired family percentile bootstrap","seed":SEED,"resamples":2000}


def aggregate(rows,wave):
    result={}
    for part in ("train","validation"):
        selected=[row for row in rows if row["partition"]==part]
        profiles=[row for row in wave if row["partition"]==part]
        hidden=defaultdict(Counter)
        expected_by_case=defaultdict(list)
        for item in selected:
            hidden[item["intrinsic_issuer_state"]][item["validity"]["V2"]]+=1
            expected_by_case[item["id"]].append(item["expected_remediation"])
        result[part]={"credential_instances":len({row["id"] for row in selected}),
                      "families":len({row["family"] for row in selected}),"checkpoints":len(selected),
                      "intrinsic_state_by_v2_observation":{k:dict(v) for k,v in hidden.items()},
                      "eligible_recovery_transitions":sum(
                          a=="hold" and b=="complete" for path in expected_by_case.values() for a,b in zip(path,path[1:])),
                      "eligible_reopen_transitions":sum(
                          a=="complete" and b=="hold" for path in expected_by_case.values() for a,b in zip(path,path[1:])),
                      "repeated_deliveries_at_checkpoints":sum(row["evidence_count"]-row["unique_event_count"] for row in selected),
                      "validity":{arm:validity(selected,arm) for arm in ("V0","V1","V2")},
                      "lifecycle":{arm:performance(selected,arm,"lifecycle") for arm in L4},
                      "ablation":{arm:performance(selected,arm,"ablation") for arm in ABLATIONS},
                      "unsafe_paired_delta":{arm:paired_difference(selected,arm) for arm in ("L1","L2","L3")},
                      "by_condition":{k:performance([r for r in selected if r["condition"]==k],"L4","lifecycle")
                                      for k in sorted({r["condition"] for r in selected})},
                      "latency_ns":{key:describe([row[key] for row in profiles])
                          for key in ("v1_ns","l03_combined_ns","l4_ns","journal_ns","identity_and_decision_ns",
                                      "validation_order_freshness_ns")}}
    return result


def describe(values):
    return {"n":len(values),"median":median(values),"p95":sorted(values)[max(0,int(len(values)*.95)-1)]}


def supplemental(db,keys):
    """Authored offline checks outside v3, registered as a separate v4 development corpus."""
    policy=Policy()
    cases=[]
    rows=[]
    for name in ("permanent_revocation","missing_history","interrupted_bundle","contradiction_reopens","policy_mismatch",
                 "same_channel_reorder","revocation_recovery"):
        row=sample("re06-supplement",name,name,name,name,"generic","unknown" if name=="contradiction_reopens" else "inactive")
        row["lifecycle"]={"issuer_group":identity("re06 issuer",name),
                          "expected_rotation":"hold" if name in {"contradiction_reopens","policy_mismatch"} else "complete"}
        rows.append(row)
    register(db,{"family":"SG-Lifecycle","version":4,"source":"synthetic","source_id":identity("re06 supplement"),
                 "policy_hash":digest([policy.model_dump(),[row["id"] for row in rows]])})
    data=import_samples(db,"SG-Lifecycle",4,rows)
    for row,name in zip(rows,("permanent_revocation","missing_history","interrupted_bundle","contradiction_reopens",
                               "policy_mismatch","same_channel_reorder","revocation_recovery"),strict=True):
        revocation=name in {"permanent_revocation","revocation_recovery"}
        incident=Incident(finding=row["id"],original=row["credential_id"],owner=identity("re06 own",name),
                          replacement=None if revocation else identity("re06 replacement",name),
                          mode="permanent_revocation" if revocation else "rotation")
        def event(source,kind,value,at=100,under=policy):
            return issue(incident,under,keys[source], source=source,kind=kind,value=value,
                         event_id=identity(name,source,kind,value,at),effective=at,
                         replacement=incident.replacement if kind in {"lineage","ownership","replacement_state","receipt","migration"} else None,
                         replacement_owner=incident.owner if kind=="ownership" else None)
        bundle=[event("issuer","original_state","REVOKED"),event("git_attestor","history","searched"),
                event("audit_service","receipt","bound"),event("consumer_attestor","migration",
                                                               "none_required" if revocation else "confirmed")]
        if not revocation:
            bundle += [event("issuer","replacement_state","ACTIVE"),event("issuer","lineage","linked"),
                       event("owner_registry","ownership","match")]
        if name=="missing_history":
            prepared=[(101,[e for e in bundle if e.kind!="history"],"HOLD"),(103,[event("git_attestor","history","searched",102)],"RECOVERED")]
        elif name=="interrupted_bundle":
            prepared=[(100,bundle[:-2],"HOLD"),(102,bundle[-2:],"RECOVERED")]
        elif name=="contradiction_reopens":
            prepared=[(100,bundle,"REMEDIATION_VERIFIED"),
                      (102,[event("issuer_replica","original_state","ACTIVE",101)],"REOPENED")]
        elif name=="policy_mismatch":
            prepared=[(100,bundle,"REMEDIATION_VERIFIED"),
                      (102,[event("issuer","original_state","REVOKED",101,Policy(freshness_seconds=299))],"REOPENED")]
        elif name=="same_channel_reorder":
            prepared=[(102,[*bundle,event("issuer","original_state","ACTIVE",99)],"REMEDIATION_VERIFIED")]
        elif name=="revocation_recovery":
            prepared=[(100,[*bundle[1:],event("issuer","original_state","UNKNOWN",99)],"HOLD"),
                      (102,bundle[:1],"RECOVERED")]
        else:
            prepared=[(100,bundle,"REMEDIATION_VERIFIED")]
        for at,incoming,expected in prepared:
            measured=lifecycle_journal.record(db,incident,policy,at,incoming,keys)
            actual=measured["transition"] if expected in {"REOPENED","RECOVERED"} else measured["remediation"]
            cases.append({"case":name,"clock":at,"finding":row["id"],"expected":expected,
                          "actual":actual,"passed":actual==expected,"accepted":measured["accepted"],
                          "evidence_refs":measured["evidence_refs"],"chain_anchor":lifecycle_journal.verify_chain(db,row["id"])})
    return {"dataset_hash":data["checksum"],"instances":len(rows),"checks":cases}


def live_repetitions(keys):
    policy=Policy()
    rows=[]
    with sqlite3.connect(":memory:") as connection:
        incident=Incident(finding=identity("re06 live finding"),original=identity("re06 live subject"),owner=identity("re06 live owner"))
        issuer=LifecycleIssuer(connection,[Grant("operator",incident.finding,incident.owner,incident.original)],keys)
        issuer.seed(incident.original,incident.owner,0,expires=10)
        for i in range(70):
            actor="other" if i%7==0 else "operator"
            stage={}
            result=issuer.observe(actor,incident,policy,i%14,identity("re06 live",i),timed_out=i%11==0,timings=stage)
            rows.append({"state":result.state,"actor_authorized":actor=="operator",**stage})
    return rows


def main():
    run=new_run_directory("re06-eglr")
    print(run,flush=True)
    dataset,pinned,membership,streams,oracle=verify_source(run)
    keys=lab_keys()
    # The replay studies already identified incidents. History coverage is probed separately in v4.
    policy=Policy(require_history=False)
    write_json_once(run/"configuration.json",{"milestone":"RE-06","dataset_version":VERSION,
        "dataset_hash":dataset["checksum"],"split_hash":pinned["split_hash"],"scope":"frozen development only",
        "policy":policy.model_dump(),"hash":policy.checksum,"ablations":ABLATIONS,"resample_seed":SEED,
        "source_commit":project_git("rev-parse","HEAD"),"git_dirty":bool(project_git("status","--porcelain=v1")),
        "clock":"frozen fixture epochs","python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
        "hypotheses":["authorization-aware handling","fewer unsafe acceptances","owner and linkage guards",
                      "freshness/order/integrity guards","measurable overhead"]})
    start=perf_counter_ns()
    with connect(run/"registry.sqlite3") as db:
        lifecycle_journal.install(db)
        rows,wave=evaluate(run,db,membership,streams,oracle,keys,policy)
        extra=supplemental(db,keys)
        write_json_once(run/"journal-anchors.json",{item["id"]:lifecycle_journal.verify_chain(db,item["id"]) for item in streams})
        actual_decisions=db.execute("SELECT count(*) FROM eglr_decisions").fetchone()[0]
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ResearchError("Experiment catalog integrity check failed")
    batch=perf_counter_ns()-start
    live=live_repetitions(keys)
    write_json_once(run/"issuer-timing.json",live)
    write_json_once(run/"supplemental-failures.json",extra)
    summary=aggregate(rows,wave)
    summary.update({"issuer_lab":{"authorized_requests":sum(row["actor_authorized"] for row in live),
        "calls":len(live),"unauthorized_results_other_than_blocked":sum(
            not row["actor_authorized"] and row["state"]!="BLOCKED" for row in live),
        "latency_ns":{key:describe([row[key] for row in live]) for key in ("authorization_ns","lookup_ns")}},
        "environment":{"system":platform.platform(),"cpus":psutil.cpu_count(),"ram_bytes":psutil.virtual_memory().total},
        "batch_ns":batch,"catalog_bytes":(run/"registry.sqlite3").stat().st_size,
        "initial_catalog_bytes":Path(read_json(DOCS/"re04/frozen-development-partitions.json")["catalog_path"]).stat().st_size,
        "process_peak_working_set_bytes":getattr(psutil.Process().memory_info(),"peak_wset",None),
        "recorded_journal_decisions":actual_decisions,"development_only":True,"independent_results":0,
        "supplemental_checks":{"passed":sum(row["passed"] for row in extra["checks"]),"total":len(extra["checks"])}})
    write_json_once(run/"summary.json",summary)
    hashes={p.name:sha(p) for p in run.iterdir() if p.is_file()}
    write_json_once(run/"experiment-registry.json",{"run_id":run.name,"arms":list(L4)+["V0","V1","V2",*ABLATIONS],
        "dataset_version":3,"dataset_hash":dataset["checksum"],"split_hash":pinned["split_hash"],
        "supplemental_dataset_version":4,"supplemental_hash":extra["dataset_hash"],"scope":"development only",
        "artifacts":hashes})


if __name__=="__main__":
    main()
