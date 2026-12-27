"""Version-two issuer scenarios with separated observable streams and authored oracles."""

from collections import Counter
from contextlib import closing
import sqlite3

from .contracts import digest
from .corpus_identity import CATEGORIES, identity, rng_for, sample
from .corpus_lifecycle import SCHEMA, issuer_state
from .db import ResearchError

# Name, original issuer state, access, successor, consumer, audit, expected checkpoint decisions.
SPECS = (
    ("active_exposed", "active", "available", "absent", False, False, ("hold",)),
    ("revoked_exposed", "revoked", "available", "absent", False, False, ("not_applicable",)),
    ("expired", "expired", "available", "absent", False, False, ("not_applicable",)),
    ("deletion_active", "active", "available", "absent", False, False, ("hold",)),
    ("missing_replacement", "revoked", "available", "absent", False, False, ("hold",)),
    ("active_linked_successor", "revoked", "available", "active", False, False, ("hold",)),
    ("active_original", "active", "available", "active", True, True, ("hold",)),
    ("inactive_successor", "revoked", "available", "revoked", True, True, ("hold",)),
    ("wrong_owner", "revoked", "available", "wrong_owner", True, True, ("hold",)),
    ("wrong_link", "revoked", "available", "wrong_link", True, True, ("hold",)),
    ("missing_migration", "revoked", "available", "active", False, True, ("hold",)),
    ("migration_confirmed", "revoked", "available", "active", True, False, ("hold",)),
    ("unavailable", "active", "unavailable", "absent", False, False, ("hold",)),
    ("timeout", "revoked", "timeout", "active", True, True, ("hold",)),
    ("unauthorized", "revoked", "denied", "active", True, True, ("hold",)),
    ("stale", "revoked", "available", "active", True, True, ("hold",)),
    ("contradictory", "revoked", "available", "active", True, True, ("hold",)),
    ("duplicate", "revoked", "available", "active", True, True, ("complete",)),
    ("out_of_order", "revoked", "available", "active", True, True, ("complete",)),
    ("incomplete_audit", "revoked", "available", "active", True, False, ("hold",)),
    ("integrity_failure", "revoked", "available", "active", True, True, ("hold",)),
    ("interrupted", "revoked", "available", "pending", False, False, ("hold",)),
    ("recovery", "revoked", "available", "active", True, True, ("hold", "complete")),
    ("later_unsupported", "revoked", "withdrawn", "active", True, True, ("complete", "hold")),
    ("complete", "revoked", "available", "active", True, True, ("complete",)),
    ("invalid", "invalid", "available", "absent", False, False, ("not_applicable",)),
    ("unsupported", "active", "unsupported", "absent", False, False, ("hold",)),
    ("unknown_identity", "absent", "available", "absent", False, False, ("hold",)),
)
EVENT_SCHEMA = """
CREATE TABLE invalid_fixture (id TEXT PRIMARY KEY);
CREATE TABLE observation (
    stream TEXT, arrival INTEGER, event_id TEXT, producer TEXT, observed_at INTEGER,
    evidence_type TEXT, value TEXT, proof TEXT, PRIMARY KEY(stream, arrival)
);
"""
FIELDS = ("event_id", "producer", "observed_at", "evidence_type", "value")
FRESH_SECONDS = 300
ISSUER_OBS = {"active": "active", "revoked": "revoked", "expired": "expired",
              "invalid": "invalid", "absent": "unknown"}


def append_event(events, stream, now, kind, value, producer):
    event = {"event_id": identity("v2 lifecycle event", stream, len(events)), "producer": producer,
             "observed_at": now, "evidence_type": kind, "value": value}
    event["proof"] = digest(event)
    events.append(event)


def check_events(records, now):
    """Account for structural features of an evidence stream without running a closure policy."""
    event_ids = Counter(event["event_id"] for event in records)
    issue_times = [event["observed_at"] for event in records]
    recent_states = {event["value"] for event in records if event["evidence_type"] == "original_state"
                     and 0 <= now - event["observed_at"] <= FRESH_SECONDS}
    return {
        "duplicate_deliveries": sum(n - 1 for n in event_ids.values()),
        "out_of_order": issue_times != sorted(issue_times),
        "stale_deliveries": sum(now - time > FRESH_SECONDS for time in issue_times),
        "integrity_failures": sum(event["proof"] != digest({k: event[k] for k in FIELDS}) for event in records),
        "conflicting_recent_original_states": len(recent_states) > 1,
    }


def relation_facts(db, original, successor, at):
    old = db.execute("SELECT * FROM credential WHERE id=?", (original,)).fetchone()
    replacement = db.execute("SELECT * FROM credential WHERE id=?", (successor,)).fetchone()
    invalid = db.execute("SELECT 1 FROM invalid_fixture WHERE id=?", (original,)).fetchone()
    linked = db.execute("SELECT 1 FROM replacement WHERE original=? AND successor=?",
                        (original, successor)).fetchone() is not None
    counts = db.execute("SELECT count(*),sum(installed=?) FROM consumer WHERE original=?",
                        (successor, original)).fetchone()
    return {
        "issuer_state": "invalid" if invalid else issuer_state(old, at),
        "replacement_state": issuer_state(replacement, at), "linked": linked,
        "same_owner": bool(old and replacement and old["owner"] == replacement["owner"]),
        "same_lifecycle": bool(old and replacement and old["lifecycle"] == replacement["lifecycle"]),
        "consumers": counts[0], "migrated": bool(counts[0] and counts[0] == counts[1]),
        "issuer_audit_records": db.execute("SELECT count(*) FROM audit WHERE original=?", (original,)).fetchone()[0],
    }


def generate_lifecycle_v2(*, per_scenario=None):
    rows, oracle, streams = [], [], []
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA + EVENT_SCHEMA)
        for group, spec in enumerate(SPECS):
            count = per_scenario if per_scenario is not None else (1000 // len(SPECS) + (group < 1000 % len(SPECS)))
            for variant in range(count):
                row, truth, observations = lifecycle_case_v2(db, group, variant, spec)
                rows.append(row)
                oracle.append(truth)
                streams.append(observations)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ResearchError("v2 issuer referential integrity violation")
    return rows, oracle, streams


def lifecycle_case_v2(db, group, variant, spec):
    name, state, access, replacement, migrated, audited, answers = spec
    code = f"L{group + 1:02d}"
    rng = rng_for("v2 lifecycle", code, variant)
    now = 1700400000 + rng.randrange(700000)
    original = identity("lifecycle-v2", "credential", (code, variant))
    owner = identity("v2 lifecycle owner", code, variant % 9)
    lineage = identity("v2 lifecycle lineage", code, variant)
    successor = identity("v2 lifecycle successor", code, variant)
    if state not in {"absent", "invalid"}:
        db.execute("INSERT INTO credential VALUES (?,?,?,?,?,?)", (
            original, owner, lineage, now - 1000 - rng.randrange(2000),
            now - 20 if state == "expired" else now + 2000,
            now - 70 if state == "revoked" else None,
        ))
    if state == "invalid":
        db.execute("INSERT INTO invalid_fixture VALUES (?)", (original,))
    if replacement != "absent":
        db.execute("INSERT INTO credential VALUES (?,?,?,?,?,?)", (
            successor, identity("v2 different owner", original) if replacement == "wrong_owner" else owner,
            identity("v2 unrelated lifecycle", original) if replacement == "wrong_link" else lineage,
            now + 5 if replacement == "pending" else now - 60, now + 500,
            now - 20 if replacement == "revoked" else None,
        ))
        if replacement != "wrong_link":
            db.execute("INSERT INTO replacement VALUES (?,?)", (original, successor))
        for index in range(1 + rng.randrange(6)):
            db.execute("INSERT INTO consumer VALUES (?,?,?)",
                       (original, f"consumer-{index}", successor if migrated else original))
        if audited:
            db.execute("INSERT INTO audit VALUES (?,?,?)", (original, "rotation_receipt", successor))

    facts = relation_facts(db, original, successor, now)
    expected_replacement = {"wrong_owner": "active", "wrong_link": "active"}.get(replacement, replacement)
    if (facts["issuer_state"], facts["replacement_state"], facts["migrated"], bool(facts["issuer_audit_records"]),
        facts["linked"], facts["same_owner"], facts["same_lifecycle"]) != (
        state, expected_replacement, migrated, audited, replacement not in {"absent", "wrong_link"},
        replacement not in {"absent", "wrong_owner"}, replacement not in {"absent", "wrong_link"},
    ):
        raise ResearchError("v2 issuer facts disagree with authored lifecycle state")
    stream = identity("v2 lifecycle stream", code, variant)
    events = []
    if name == "deletion_active":
        append_event(events, stream, now - 60, "source_presence", "removed", "git_attestor")
    initial_access = "available" if access == "withdrawn" else access
    observed_state = ISSUER_OBS[state] if initial_access == "available" else initial_access
    append_event(events, stream, now - (FRESH_SECONDS + 10 if name == "stale" else 40),
                 "original_state", observed_state, "issuer")
    if replacement != "absent":
        append_event(events, stream, now - 30, "replacement_state",
                     facts["replacement_state"] if initial_access == "available" else "unknown", "issuer")
        append_event(events, stream, now - 28, "ownership", "match" if facts["same_owner"] else "mismatch", "owner_registry")
        append_event(events, stream, now - 26, "lineage", "linked" if facts["linked"] else "unlinked", "issuer")
        append_event(events, stream, now - 20, "migration", "confirmed" if migrated else "missing", "consumer_attestor")
    if audited and name != "recovery":
        append_event(events, stream, now - 10, "receipt", "bound", "audit_service")
    if name == "contradictory":
        append_event(events, stream, now - 5, "original_state", "active", "issuer_replica")
    if name == "duplicate":
        events.append(dict(events[-1]))
    if name == "out_of_order":
        events[0], events[1] = events[1], events[0]
    if name == "integrity_failure":
        events[-1]["proof"] = "0" * 64

    checkpoints = [{"arrival_count": len(events), "at": now}]
    if name == "recovery":
        append_event(events, stream, now + 3, "receipt", "bound", "audit_service")
        checkpoints.append({"arrival_count": len(events), "at": now + 4})
    if name == "later_unsupported":
        append_event(events, stream, now + 3, "scope", "withdrawn", "policy_authority")
        checkpoints.append({"arrival_count": len(events), "at": now + 4})
    db.executemany("INSERT INTO observation VALUES (?,?,?,?,?,?,?,?)", [
        (stream, index, *(event[key] for key in (*FIELDS, "proof"))) for index, event in enumerate(events, 1)
    ])
    recorded = [dict(row) for row in db.execute(
        "SELECT event_id,producer,observed_at,evidence_type,value,proof FROM observation WHERE stream=? ORDER BY arrival",
        (stream,))]
    checks = check_events(recorded, now + 4)
    if (checks["duplicate_deliveries"] != (name == "duplicate")
            or checks["out_of_order"] != (name == "out_of_order")
            or checks["integrity_failures"] != (name == "integrity_failure")
            or checks["stale_deliveries"] != (name == "stale")
            or checks["conflicting_recent_original_states"] != (name == "contradictory")
            or len(checkpoints) != len(answers)):
        raise ResearchError("v2 lifecycle event stream differs from authored fault")
    validity = (
        "blocked" if access == "denied" else
        "unknown" if access != "available" or state == "absent" or name in {"stale", "contradictory"} else
        "active" if state == "active" else "inactive"
    )
    row = sample("lifecycle-v2", (code, variant), (code, variant), (code, variant % 5),
                 code, CATEGORIES[(group + variant) % len(CATEGORIES)], validity)
    row["lifecycle"] = {"issuer_group": identity("v2 issuer profile", code, variant % 5),
                        "expected_rotation": answers[-1]}
    observed = {"id": row["id"], "credential_id": original,
                "replacement_id": successor if replacement != "absent" else None,
                "stream_id": stream, "observations_by_arrival": recorded, "checkpoints": checkpoints}
    oracle = {"id": row["id"], "generation_family": row["fixture_family"], "scenario_family": code,
              "scenario_name": name, "near_duplicate_group": identity("v2 temporal recipe", code),
              "issuer_group": row["lifecycle"]["issuer_group"], "owner_id": owner, "lifecycle_id": lineage,
              "access": access, "issuer_facts": facts, "expected_validity_projection": validity,
              "expected_checkpoint_decisions": list(answers), "structural_stream_checks": checks,
              "stream_digest": digest(observed), "scenario_truth_independent_from_engine": True}
    return row, oracle, observed
