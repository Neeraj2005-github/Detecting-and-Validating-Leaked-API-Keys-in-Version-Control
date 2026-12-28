"""Local synthetic issuer extension and bounded authorization-aware interface."""

from __future__ import annotations

from dataclasses import dataclass
import sqlite3
from time import perf_counter_ns

from backend.research.contracts import Opaque
from pydantic import TypeAdapter

from .lifecycle_evidence import Incident, Policy, issue
from .synthetic_credentials import SyntheticCredentialRegistry

OPAQUE = TypeAdapter(Opaque)


@dataclass(frozen=True)
class Grant:
    principal: str
    finding: str
    owner: str
    credential: str


@dataclass(frozen=True)
class ValidityResult:
    state: str
    reason: str
    authorization: str
    timestamp: int
    observation: object | None


class LifecycleIssuer:
    """One isolated SQLite registry. Principals and source keys come from the local operator."""

    def __init__(self, connection, grants, keys, *, budget_ms=50, clock_ns=perf_counter_ns, initialize=True):
        self.db = connection
        self.grants = frozenset(grants)
        self.keys = keys
        self.clock_ns = clock_ns
        self.budget_ms = budget_ms
        self.db.execute(f"PRAGMA busy_timeout={min(max(int(budget_ms), 0), 250)}")
        self.db.execute("PRAGMA foreign_keys=ON")
        if not initialize:
            return
        self.registry = SyntheticCredentialRegistry(connection)
        self.db.executescript("""
            CREATE TABLE credential_terms (
                id TEXT PRIMARY KEY REFERENCES credential(id), owner TEXT NOT NULL,
                issued INTEGER NOT NULL, expires INTEGER, revoked INTEGER, kind TEXT NOT NULL
            );
            CREATE TABLE rejected_identity (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL
            );
            CREATE TABLE issuer_consumer (
                id TEXT PRIMARY KEY, original TEXT NOT NULL REFERENCES credential(id),
                current TEXT REFERENCES credential(id)
            );
        """)

    def seed(self, credential, owner, issued, *, expires=None, revoked=None, kind="synthetic"):
        OPAQUE.validate_python(credential)
        OPAQUE.validate_python(owner)
        if expires is not None and expires < issued or revoked is not None and revoked < issued:
            raise ValueError("invalid issuer timeline")
        with self.db:
            self.db.execute("INSERT INTO credential VALUES (?, ?, NULL)", (credential, revoked is None))
            self.db.execute("INSERT INTO credential_terms VALUES (?,?,?,?,?,?)",
                            (credential, owner, issued, expires, revoked, kind))

    def reject_identity(self, credential, owner):
        OPAQUE.validate_python(credential)
        OPAQUE.validate_python(owner)
        with self.db:
            self.db.execute("INSERT INTO rejected_identity VALUES (?,?)", (credential, owner))

    def associate_consumer(self, consumer, original):
        OPAQUE.validate_python(consumer)
        with self.db:
            self.db.execute("INSERT INTO issuer_consumer VALUES (?,?,?)", (consumer, original, original))

    def migrate_consumer(self, consumer, replacement):
        with self.db:
            updated = self.db.execute("""UPDATE issuer_consumer SET current=?
                WHERE id=? AND original=(SELECT replaces FROM credential WHERE id=?)
                AND EXISTS (SELECT 1 FROM credential_terms a JOIN credential_terms b ON a.owner=b.owner
                            WHERE a.id=issuer_consumer.original AND b.id=?)""",
                (replacement, consumer, replacement, replacement))
            if updated.rowcount != 1:
                raise ValueError("unrelated_consumer_replacement")

    def rotate(self, original, successor, at, *, expires=None):
        OPAQUE.validate_python(successor)
        if expires is not None and expires <= at:
            raise ValueError("invalid_successor_expiry")
        with self.db:
            old = self.db.execute("""SELECT t.owner,t.kind FROM credential_terms t JOIN credential c ON c.id=t.id
                WHERE t.id=? AND c.active=1 AND t.issued<=? AND (t.expires IS NULL OR t.expires>?)""",
                (original, at, at)).fetchone()
            if not old or old[1] != "synthetic":
                raise ValueError("expected_active_original")
            self.db.execute("UPDATE credential SET active=0 WHERE id=?", (original,))
            self.db.execute("UPDATE credential_terms SET revoked=? WHERE id=?", (at, original))
            self.db.execute("INSERT INTO credential VALUES (?,1,?)", (successor, original))
            self.db.execute("INSERT INTO credential_terms VALUES (?,?,?,?,?,?)",
                            (successor, old[0], at, expires, None, old[1]))

    def retire_permanently(self, original, at):
        """Owner-side fixture operation; independent of verifier authorization."""
        with self.db:
            updated = self.db.execute("""UPDATE credential_terms SET revoked=?
                WHERE id=? AND issued<=? AND revoked IS NULL AND kind='synthetic'""", (at, original, at))
            if updated.rowcount != 1:
                raise ValueError("expected_known_original")
            self.db.execute("UPDATE credential SET active=0 WHERE id=?", (original,))

    def migration_confirmed(self, original, replacement):
        count, confirmed = self.db.execute("""SELECT count(*),sum(current=?)
            FROM issuer_consumer WHERE original=?""", (replacement, original)).fetchone()
        return bool(count and count == confirmed)

    def observe(self, principal, incident: Incident, policy: Policy, now, event_id, *, timed_out=False, timings=None):
        start = self.clock_ns()
        allowed = Grant(principal, incident.finding, incident.owner, incident.original) in self.grants
        approved = self.clock_ns()
        if not allowed:
            state, reason, source = "BLOCKED", "not_authorized", "authorization_boundary"
        elif timed_out or approved-start >= self.budget_ms*1_000_000:
            state, reason, source = "UNKNOWN", "issuer_timeout", "issuer_gateway"
        else:
            deadline = start + self.budget_ms*1_000_000
            try:
                self.db.set_progress_handler(lambda: self.clock_ns() >= deadline, 100)
                state, reason = self._lookup(incident, now)
                source = "validator_router" if state == "UNSUPPORTED" else "issuer"
                if self.clock_ns() >= deadline:
                    state, reason, source = "UNKNOWN", "issuer_timeout", "issuer_gateway"
            except sqlite3.Error:
                state, reason, source = "UNKNOWN", "issuer_unavailable", "issuer_gateway"
            finally:
                try:
                    self.db.set_progress_handler(None, 0)
                except sqlite3.Error:
                    pass
        end = self.clock_ns()
        if timings is not None:
            timings.update(authorization_ns=approved-start, lookup_ns=end-approved)
        envelope = issue(incident, policy, self.keys[source], source=source, kind="original_state",
                         value=state, event_id=event_id, effective=now)
        return ValidityResult(state, reason, "allowed" if allowed else "denied", now, envelope)

    def _lookup(self, incident, now):
        row = self.db.execute(
            """SELECT t.owner,t.issued,t.expires,t.revoked,t.kind,c.active FROM credential_terms t
               JOIN credential c ON c.id=t.id WHERE t.id=? AND t.owner=?""",
            (incident.original, incident.owner)).fetchone()
        if row is None:
            rejected = self.db.execute("SELECT 1 FROM rejected_identity WHERE id=? AND owner=?",
                                       (incident.original, incident.owner)).fetchone()
            return ("INVALID", "issuer_invalidity_record") if rejected else ("UNKNOWN", "no_authoritative_record")
        _, issued, expires, revoked, kind, active = row
        if kind != "synthetic":
            return "UNSUPPORTED", "no_approved_local_validator"
        if now < issued:
            return "UNKNOWN", "issuer_state_not_effective"
        if revoked is not None and now >= revoked:
            return "REVOKED", "issuer_revocation_record"
        if expires is not None and now >= expires:
            return "EXPIRED", "issuer_expiry_record"
        return ("ACTIVE", "issuer_active_record") if active else ("UNKNOWN", "inactive_without_authoritative_reason")
