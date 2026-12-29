"""Post-hoc component-removal diagnostics over separately authored local cases."""

import ast
from collections import defaultdict
from dataclasses import replace
import inspect
from random import Random
from statistics import median
from time import perf_counter_ns

from backend.services import lifecycle_evidence as engine, lifecycle_journal
from backend.services.experiment_outputs import write_json_once

from .contracts import digest
from .corpus_identity import identity
from .db import connect
from .re06 import lab_keys

ARMS = {"A0": "Full policy", "A1": "Original inactivity", "A2": "Successor activity", "A3": "Successor linkage",
        "A4": "Ownership", "A5": "Migration", "A6": "Audit receipt", "A7a": "Freshness",
        "A7b": "Conflict veto", "A7c": "Authenticator check", "A8": "Reopen notification", "A9": "Required history"}
SWITCHES = {"A2": "replacement_validity", "A3": "linkage", "A4": "ownership", "A5": "migration"}
CASES = ("complete", "active", "expired-successor", "unlinked", "wrong-owner", "no-migration", "no-receipt",
         "stale-receipt", "exposure-conflict", "invalid-receipt-attestation", "withdrawal", "neutral-update",
         "missing-history", "permanent-revocation")


def counterfactual_decider(gate):
    tree = ast.parse(inspect.getsource(engine._decide))
    body = tree.body[0].body
    selected = [node for node in body if isinstance(node, ast.If) and any(
        isinstance(item, ast.Constant) and item.value == gate for item in ast.walk(node))]
    if len(selected) != 1:
        raise ValueError("Expected exactly one top-level missing-evidence guard")
    body.remove(selected[0])
    context = vars(engine).copy()
    exec(compile(tree, "<diagnostic-copy-of-decision-function>", "exec"), context)
    return context["_decide"]


def fixtures():
    data = []
    for case in CASES:
        for variant in range(8):
            key = (case, variant)
            at = 1000 + variant * 20
            rotation = case != "permanent-revocation"
            incident = engine.Incident(finding=identity("r09 case", key), original=identity("r09 original", key),
                owner=identity("r09 owner", key), replacement=identity("r09 next", key) if rotation else None,
                mode="rotation" if rotation else "permanent_revocation")
            def event(source, kind, value, delta=0, replacement=None, replacement_owner=None, invalid=False):
                return {"source": source, "kind": kind, "value": value, "effective": at+delta,
                    "replacement": replacement, "replacement_owner": replacement_owner, "invalid": invalid,
                    "event_id": identity("r09 event", key, source, kind, value, delta)}
            initial = [event("issuer", "original_state", "ACTIVE" if case=="active" else "REVOKED"),
                       event("git_attestor", "source_presence", "history")]
            if case != "missing-history":
                initial.append(event("git_attestor", "history", "searched"))
            if rotation:
                initial += [event("issuer", "replacement_state", "EXPIRED" if case=="expired-successor" else "ACTIVE", replacement=incident.replacement),
                            event("issuer", "lineage", "unlinked" if case=="unlinked" else "linked", replacement=incident.replacement),
                            event("owner_registry", "ownership", "match", replacement=incident.replacement,
                                  replacement_owner=identity("r09 other owner", key) if case=="wrong-owner" else incident.owner)]
            if case != "no-migration":
                initial.append(event("consumer_attestor", "migration", "confirmed" if rotation else "none_required", replacement=incident.replacement))
            if case != "no-receipt":
                initial.append(event("audit_service", "receipt", "bound", -301 if case=="stale-receipt" else 0,
                                     replacement=incident.replacement, invalid=case=="invalid-receipt-attestation"))
            if case == "exposure-conflict":
                conflict = event("git_attestor", "source_presence", "removed")
                initial.append(conflict)
            complete = case in {"complete", "withdrawal", "neutral-update", "permanent-revocation"}
            checks = [{"at": at, "incoming": initial, "complete": complete, "expected_reopen": False}]
            if case == "withdrawal":
                checks.append({"at": at+12, "incoming": [event("policy_authority", "scope", "withdrawn", 9)],
                               "complete": False, "expected_reopen": True})
            elif case == "neutral-update":
                checks.append({"at": at+12, "incoming": [event("issuer", "original_state", "REVOKED", 8)],
                               "complete": True, "expected_reopen": False})
            data.append({"scenario": case, "subject": incident.model_dump(), "checkpoints": checks})
    return data


def execute(run):
    policy = engine.Policy()
    packets = fixtures()
    config = {"arms": ARMS, "policy": policy.model_dump(), "fixture_digest": digest(packets), "seed": 13709,
              "timing_repetitions": 5, "scope": "post-hoc synthetic diagnostic; each arm removes one declared check"}
    write_json_once(run / "ablation-configuration.json", config)
    write_json_once(run / "ablation-fixtures.json", packets)
    deciders = {"A1": counterfactual_decider("confirmed_original_inactive"), "A6": counterfactual_decider("receipt")}
    keys, raw, rng = lab_keys(), [], Random(13709)

    def decide(arm, subject, delivered, clock):
        if arm == "A0":
            return engine.reconcile(subject, delivered, policy, clock, keys)
        resolved = engine._collect(subject, delivered, policy, clock, keys, freshness=arm!="A7a", integrity=arm!="A7c")
        if arm == "A7b":
            resolved = replace(resolved, conflict=False)
        active_policy = policy.model_copy(update={"require_history": False}) if arm == "A9" else policy
        return deciders.get(arm, engine._decide)(subject, resolved, active_policy, clock,
                                                **({SWITCHES[arm]: False} if arm in SWITCHES else {}))

    with connect(run / "ablation-journal.sqlite3") as db:
        lifecycle_journal.install(db)
        for fixture in packets:
            subject = engine.Incident.model_validate(fixture["subject"])
            delivered, prior = [], {}
            for index, step in enumerate(fixture["checkpoints"]):
                incoming = []
                for item in step["incoming"]:
                    event = engine.issue(subject, policy, keys[item["source"]], **{k:v for k,v in item.items() if k!="invalid"})
                    incoming.append(event.model_copy(update={"proof":"0"*64}) if item["invalid"] else event)
                delivered.extend(incoming)
                official = lifecycle_journal.record(db, subject, policy, step["at"], incoming, keys)
                order = list(ARMS)
                rng.shuffle(order)
                for arm in order:
                    elapsed = []
                    for _ in range(config["timing_repetitions"]):
                        start = perf_counter_ns()
                        decision = decide(arm, subject, delivered, step["at"])
                        elapsed.append(perf_counter_ns()-start)
                    reopen = prior.get(arm, False) and not decision.accepted and arm != "A8"
                    if arm == "A0" and (decision.accepted, reopen) != (official["accepted"], official["transition"]=="REOPENED"):
                        raise ValueError("Diagnostic control differs from unmodified journal")
                    prior[arm] = decision.accepted
                    raw.append({"arm": arm, "case": subject.finding, "family": fixture["scenario"], "checkpoint": index,
                        "complete": step["complete"], "expected_reopen": step["expected_reopen"], "accepted": decision.accepted,
                        "reopened": reopen, "timing_ns": elapsed})
    grouped = defaultdict(list)
    for row in raw:
        grouped[row["arm"]].append(row)
    result = {}
    for arm, rows in sorted(grouped.items()):
        errors = [row for row in rows if row["accepted"] and not row["complete"]]
        result[arm] = {"unsafe": len(errors), "unsafe_by_family": {family: sum(r["family"]==family for r in errors)
            for family in sorted({r["family"] for r in errors})}, "correct_accept": sum(r["accepted"] and r["complete"] for r in rows),
            "incorrect_block": sum(not r["accepted"] and r["complete"] for r in rows),
            "correct_reopen": sum(r["expected_reopen"] and r["reopened"] for r in rows),
            "false_reopen": sum(not r["expected_reopen"] and r["reopened"] for r in rows),
            "median_ns": median(median(r["timing_ns"]) for r in rows)}
    write_json_once(run / "ablation-predictions.json", raw)
    return {"instances": len(packets), "checkpoints": len(grouped["A0"]), "eligible_complete": sum(r["complete"] for r in grouped["A0"]),
            "eligible_incomplete": sum(not r["complete"] for r in grouped["A0"]), "reopen_opportunities": 8, "arms": result}
