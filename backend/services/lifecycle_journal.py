"""Append-only lifecycle audit stored within the versioned research SQLite catalog."""

from dataclasses import asdict
import json

from backend.research.contracts import canonical, digest
from backend.research.db import ResearchError
from .lifecycle_evidence import Observation, reconcile

ZERO = "0" * 64


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS eglr_incidents (
        finding TEXT PRIMARY KEY, scope TEXT NOT NULL
    ) STRICT""")
    db.execute("""CREATE TABLE IF NOT EXISTS eglr_evidence (
        finding TEXT NOT NULL REFERENCES eglr_incidents(finding), digest TEXT NOT NULL,
        payload TEXT NOT NULL, PRIMARY KEY(finding,digest)
    ) STRICT""")
    db.execute("""CREATE TABLE IF NOT EXISTS eglr_decisions (
        finding TEXT NOT NULL REFERENCES eglr_incidents(finding), ordinal INTEGER NOT NULL,
        request_id TEXT NOT NULL, predecessor TEXT NOT NULL, chain_hash TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(finding,ordinal), UNIQUE(finding,request_id)
    ) STRICT""")
    for table in ("eglr_incidents", "eglr_evidence", "eglr_decisions"):
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_{action.lower()} BEFORE {action} ON {table}
                       BEGIN SELECT RAISE(ABORT, 'lifecycle evidence is append-only'); END""")


def verify_chain(db, finding, trusted_tail=None):
    previous = ZERO
    for position, row in enumerate(db.execute(
        "SELECT * FROM eglr_decisions WHERE finding=? ORDER BY ordinal", (finding,)
    ), 1):
        payload = json.loads(row["payload"])
        if (row["ordinal"] != position or row["predecessor"] != previous
                or digest([finding, position, row["request_id"], previous, payload]) != row["chain_hash"]):
            raise ResearchError("Lifecycle audit chain invalid")
        previous = row["chain_hash"]
    if trusted_tail is not None and trusted_tail != previous:
        raise ResearchError("Lifecycle audit tail differs from trusted anchor")
    return previous


def record(db, incident, policy, clock, incoming, keys, *, trusted_tail=None, timings=None):
    """Atomically apply a bundle and retain previous decisions by occurrence and request digest."""
    db.execute("SAVEPOINT eglr_record")
    try:
        result = _record(db, incident, policy, clock, incoming, keys, trusted_tail, timings)
    except BaseException:
        db.execute("ROLLBACK TO eglr_record")
        raise
    finally:
        db.execute("RELEASE eglr_record")
    return result


def _record(db, incident, policy, clock, incoming, keys, anchor, timings):
    previous_tail = verify_chain(db, incident.finding, anchor)
    scope = canonical(incident.model_dump())
    db.execute("INSERT INTO eglr_incidents VALUES (?,?) ON CONFLICT DO NOTHING", (incident.finding, scope))
    if db.execute("SELECT scope FROM eglr_incidents WHERE finding=?", (incident.finding,)).fetchone()[0] != scope:
        raise ResearchError("Cannot change the identity or mode of an existing lifecycle incident")
    prior = db.execute("SELECT * FROM eglr_decisions WHERE finding=? ORDER BY ordinal DESC LIMIT 1",
                       (incident.finding,)).fetchone()
    previous = json.loads(prior["payload"]) if prior else None
    if previous and clock < previous["evaluated_at"]:
        raise ResearchError("Lifecycle evaluation clock cannot go backward")
    for event in incoming:
        payload = event.model_dump()
        db.execute("INSERT INTO eglr_evidence VALUES (?,?,?) ON CONFLICT DO NOTHING",
                   (incident.finding, digest(payload), canonical(payload)))
    rows = db.execute("SELECT digest,payload FROM eglr_evidence WHERE finding=? ORDER BY digest",
                      (incident.finding,)).fetchall()
    for row in rows:
        if digest(json.loads(row["payload"])) != row["digest"]:
            raise ResearchError("Stored lifecycle evidence digest invalid")
    events = [Observation.model_validate_json(row["payload"], strict=True) for row in rows]
    request = digest([scope, policy.checksum, clock, [row["digest"] for row in rows]])
    existing = db.execute("SELECT payload FROM eglr_decisions WHERE finding=? AND request_id=?",
                          (incident.finding, request)).fetchone()
    if existing:
        return json.loads(existing["payload"])
    decision = asdict(reconcile(incident, events, policy, clock, keys, timings=timings))
    decision.update({
        "transition": ("INITIAL" if previous is None else
                       "REOPENED" if previous["accepted"] and not decision["accepted"] else
                       "RECOVERED" if not previous["accepted"] and decision["accepted"] else "REEVALUATED"),
        "evidence_digests": [row["digest"] for row in rows],
    })
    ordinal = 1 if prior is None else prior["ordinal"] + 1
    db.execute("INSERT INTO eglr_decisions VALUES (?,?,?,?,?,?)",
               (incident.finding, ordinal, request, previous_tail,
                digest([incident.finding, ordinal, request, previous_tail, decision]), canonical(decision)))
    return json.loads(canonical(decision))
