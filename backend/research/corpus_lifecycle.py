"""Lifecycle cases backed by an isolated, owner-controlled SQLite issuer."""

from contextlib import closing
import sqlite3

from .corpus_identity import CATEGORIES, identity, rng_for, sample
from .db import ResearchError

# Scenario, intrinsic issuer status, validation access, observation, rotation, issuer rotation.
SCENARIOS = (
    ("active", "active", "available", "active", "hold", False),
    ("revoked", "revoked", "available", "inactive", "not_applicable", False),
    ("expired", "expired", "available", "inactive", "not_applicable", False),
    ("unknown", "absent", "available", "unknown", "hold", False),
    ("unavailable", "active", "unavailable", "unknown", "hold", False),
    ("unauthorized", "revoked", "unauthorized", "blocked", "hold", False),
    ("missing_replacement", "revoked", "available", "inactive", "hold", False),
    ("incorrect_replacement", "revoked", "available", "inactive", "hold", False),
    ("active_original", "active", "available", "active", "hold", False),
    ("complete", "revoked", "available", "inactive", "complete", True),
    ("missing_migration", "revoked", "available", "inactive", "hold", True),
    ("missing_audit", "revoked", "available", "inactive", "hold", True),
    ("interrupted", "revoked", "available", "inactive", "hold", False),
)
SCHEMA = """
CREATE TABLE credential (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, lifecycle TEXT NOT NULL,
    issued INTEGER NOT NULL, expires INTEGER NOT NULL, revoked INTEGER,
    CHECK (expires > issued), CHECK (revoked IS NULL OR revoked >= issued)
);
CREATE TABLE replacement (
    original TEXT PRIMARY KEY REFERENCES credential(id),
    successor TEXT NOT NULL REFERENCES credential(id)
);
CREATE TABLE consumer (
    original TEXT REFERENCES credential(id),
    name TEXT, installed TEXT REFERENCES credential(id), PRIMARY KEY(original,name)
);
CREATE TABLE audit (
    original TEXT REFERENCES credential(id),
    action TEXT, successor TEXT REFERENCES credential(id), PRIMARY KEY(original,action)
);
"""


def issuer_state(record, time):
    if record is None:
        return "absent"
    if record["revoked"] is not None and record["revoked"] <= time:
        return "revoked"
    if record["expires"] <= time:
        return "expired"
    if record["issued"] <= time:
        return "active"
    return "pending"


def structural_check(db, original, time, access, rotation_expected):
    """Read issuer records directly, independently of the scenario writer and any scanner."""
    record = db.execute("SELECT * FROM credential WHERE id=?", (original,)).fetchone()
    status = issuer_state(record, time)
    successor = db.execute(
        "SELECT c.* FROM credential c JOIN replacement r ON r.successor=c.id WHERE r.original=?",
        (original,),
    ).fetchone()
    valid_link = bool(record and successor and successor["id"] != original
                      and record["owner"] == successor["owner"]
                      and record["lifecycle"] == successor["lifecycle"]
                      and successor["issued"] > record["issued"])
    issuer_rotated = status == "revoked" and valid_link and issuer_state(successor, time) == "active"
    consumer_states = [row["installed"] for row in db.execute("SELECT installed FROM consumer WHERE original=?", (original,))]
    audit = list(db.execute("SELECT action,successor FROM audit WHERE original=?", (original,)))
    consumer_migrated = bool(valid_link and consumer_states and all(value == successor["id"] for value in consumer_states))
    audit_complete = bool(valid_link and {(row["action"], row["successor"]) for row in audit}
                          == {(action, successor["id"]) for action in ("revoked", "issued", "migration_verified")})
    if access in {"unavailable", "unauthorized"}:
        outcome = {"unavailable": "unknown", "unauthorized": "blocked"}[access]
    else:
        outcome = {"revoked": "inactive", "expired": "inactive", "active": "active"}.get(status, "unknown")
    if access == "available" and issuer_rotated and consumer_migrated and audit_complete:
        rotation = "complete"
    else:
        rotation = "hold" if rotation_expected else "not_applicable"
    return {"issuer_status": status, "expected_validation": outcome, "issuer_rotated": issuer_rotated,
            "linked_correctly": valid_link, "consumers_migrated": consumer_migrated,
            "consumer_count": len(consumer_states), "audit_complete": audit_complete, "expected_rotation": rotation}


def lifecycle_case(db, group, variant):
    scenario, intrinsic, access, label, rotation, issuer_rotated = SCENARIOS[(group + variant) % len(SCENARIOS)]
    fixture = (group, variant)
    random = rng_for("issuer case", fixture)
    category = CATEGORIES[group % len(CATEGORIES)]
    profile = group // len(CATEGORIES)
    row = sample("lifecycle", fixture, fixture, (group, variant % 3), group, category, label)
    original = row["credential_id"]
    replacement = identity("lifecycle successor", fixture)
    owner = identity("lifecycle owner", group, variant % 5)
    lineage = identity("lifecycle lineage", fixture)
    time = 1700100000 + random.randrange(300_000)
    lease_window = 1000 * (profile + 1)
    issued = time - lease_window - random.randrange(1000, 10000)
    expiration = time - random.randrange(1, 700) if intrinsic == "expired" else time + lease_window + random.randrange(500, 10000)
    revoked = time - random.randrange(1, 200) if intrinsic == "revoked" else None
    if intrinsic != "absent":
        db.execute("INSERT INTO credential VALUES (?,?,?,?,?,?)", (original, owner, lineage, issued, expiration, revoked))

    replacement_cases = {"incorrect_replacement", "active_original", "complete", "missing_migration",
                         "missing_audit", "interrupted"}
    fault = None
    consumers = 0
    if scenario in replacement_cases:
        new_owner, new_lineage = owner, lineage
        successor_issued = time - random.randrange(30, 500)
        new_expiry = time + random.randrange(200, 10000)
        new_revoked = None
        if scenario == "incorrect_replacement":
            fault = ("wrong_owner", "wrong_lifecycle", "both")[group % 3]
            if fault in {"wrong_owner", "both"}:
                new_owner = identity("unrelated owner", fixture)
            if fault in {"wrong_lifecycle", "both"}:
                new_lineage = identity("unrelated lineage", fixture)
        if scenario == "interrupted":
            fault = ("link_missing", "successor_revoked", "successor_pending")[group % 3]
            if fault == "successor_revoked":
                new_revoked = time - 1
            if fault == "successor_pending":
                successor_issued = time + 100
        db.execute("INSERT INTO credential VALUES (?,?,?,?,?,?)",
                   (replacement, new_owner, new_lineage, successor_issued, new_expiry, new_revoked))
        if fault != "link_missing":
            db.execute("INSERT INTO replacement VALUES (?,?)", (original, replacement))
    if rotation != "not_applicable" and intrinsic != "absent":
        consumers = 1 + random.randrange(1 + profile % 7)
        moved = consumers if scenario in {"complete", "missing_audit"} else 0
        if scenario == "missing_migration":
            fault = "partial" if consumers > 1 and group % 2 else "none"
            moved = consumers - 1 if fault == "partial" else 0
        for index in range(consumers):
            db.execute("INSERT INTO consumer VALUES (?,?,?)",
                       (original, f"consumer-{index}", replacement if index < moved else original))
    if scenario in {"complete", "missing_audit", "missing_migration"}:
        actions = ("revoked", "issued", "migration_verified")
        if scenario == "missing_audit":
            omitted = actions[group % len(actions)]
            fault = f"missing_{omitted}"
            actions = tuple(action for action in actions if action != omitted)
        for action in actions:
            db.execute("INSERT INTO audit VALUES (?,?,?)", (original, action, replacement))

    truth = structural_check(db, original, time, access, rotation != "not_applicable")
    if (truth["issuer_status"], truth["expected_validation"], truth["issuer_rotated"], truth["expected_rotation"],
            truth["consumer_count"]) != (intrinsic, label, issuer_rotated, rotation, consumers):
        raise ResearchError("Issuer facts do not match the authored lifecycle expectation")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ResearchError("Issuer fixture referential integrity violation")
    row["lifecycle"] = {"issuer_group": identity("isolated issuer configuration", group), "expected_rotation": rotation}
    record = {"id": row["id"], "generation_family": row["fixture_family"], "scenario_family": scenario,
              "near_duplicate_group": identity("lifecycle recipe", group, scenario, fault),
              "issuer_group": row["lifecycle"]["issuer_group"], "owner_id": owner, "credential_id": original,
              "replacement_id": replacement if scenario in replacement_cases else None,
              "category": category, "issuer_profile": profile, "lease_window_seconds": lease_window,
              "validation_access": access, "fault": fault, "clock": time,
              "expected": {"issuer_status": intrinsic, "expected_validation": label,
                           "issuer_rotated": issuer_rotated, "expected_rotation": rotation},
              "structural_observation": truth}
    return row, record


def generate_lifecycle(groups=50, per_group=20):
    rows, records = [], []
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        for group in range(groups):
            for index in range(per_group):
                row, record = lifecycle_case(db, group, index)
                rows.append(row)
                records.append(record)
    return rows, records
