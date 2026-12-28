"""Persistent single-operator integration of P1 and the isolated EGLR lab."""

from contextlib import closing, contextmanager
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
from threading import Lock
from time import time

from backend.research.contracts import Opaque, canonical, digest
from backend.research.db import ResearchError
from pydantic import BaseModel, ConfigDict

from . import lifecycle_journal as journal
from .lifecycle_evidence import Incident, Observation, Policy, SOURCES, issue, reconcile
from .lifecycle_issuer import Grant, LifecycleIssuer
from .workbench_scan import ScanRefused, identity, scan_repository

APPLICATION_ID = 0x53475237
ISSUER_ID = 0x53474937
SCHEMA_VERSION = 1
POLICY = Policy()
MAX_EVALUATIONS = 1024


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    original: Opaque
    owner: Opaque
    replacement: Opaque | None = None


class WorkbenchError(Exception):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status, self.reason = status, reason


def opaque(value):
    return "id_" + value[:32]


def open_database(path, mode="rw"):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=2)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


class Workbench:
    def __init__(self, data, repositories, bindings, *, identity_key, signing_key, state_clock=time):
        self.data = Path(data).resolve()
        self.database = self.data / "operations.sqlite3"
        self.issuer = self.data / "issuer.sqlite3"
        self.repositories = {alias: Path(source).resolve(strict=True) for alias, source in repositories.items()}
        self.bindings = {fingerprint: Binding.model_validate(bind) for fingerprint, bind in bindings.items()}
        self.identity_key = identity_key
        self.keys = {source: bytes.fromhex(identity(signing_key, "eglr-source", source)) for source in SOURCES}
        self.key_id = identity(identity_key, "storage-key", digest(sorted(key.hex() for key in self.keys.values())))
        self.clock = state_clock
        self.scan_lock = Lock()
        self.data.mkdir(exist_ok=True, parents=True)
        self._initialize()

    def _initialize(self):
        with closing(open_database(self.database, "rwc")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            app = db.execute("PRAGMA application_id").fetchone()[0]
            if app == APPLICATION_ID and db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
                stored = db.execute("SELECT value FROM workbench_config WHERE name='key_id'").fetchone()
                if stored and stored[0] == self.key_id:
                    return
            if app or db.execute("SELECT name FROM sqlite_schema WHERE type='table' LIMIT 1").fetchone():
                raise WorkbenchError(503, "operational_database_contract_invalid")
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            db.execute("CREATE TABLE workbench_config(name TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT")
            db.execute("INSERT INTO workbench_config VALUES ('key_id',?)", (self.key_id,))
            db.execute("CREATE TABLE workbench_repositories(id TEXT PRIMARY KEY) STRICT")
            db.execute("""CREATE TABLE workbench_scans(
                ordinal INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, repository TEXT NOT NULL
                REFERENCES workbench_repositories(id), completed INTEGER NOT NULL,
                request TEXT NOT NULL, history INTEGER NOT NULL CHECK(history IN(0,1)), payload TEXT NOT NULL,
                UNIQUE(repository,request)) STRICT""")
            db.execute("""CREATE TABLE workbench_findings(
                id TEXT PRIMARY KEY, repository TEXT NOT NULL REFERENCES workbench_repositories(id),
                credential TEXT NOT NULL, category TEXT NOT NULL, UNIQUE(repository,credential)) STRICT""")
            db.execute("""CREATE TABLE workbench_exposures(
                scan TEXT NOT NULL REFERENCES workbench_scans(id), finding TEXT NOT NULL REFERENCES workbench_findings(id),
                payload TEXT NOT NULL, PRIMARY KEY(scan,finding)) STRICT""")
            db.execute("CREATE INDEX workbench_repo_scans ON workbench_scans(repository,ordinal DESC)")
            db.execute("CREATE INDEX workbench_finding_scans ON workbench_exposures(finding,scan)")
            journal.install(db)
            db.execute("""CREATE TABLE workbench_cases(
                finding TEXT PRIMARY KEY REFERENCES workbench_findings(id),
                incident TEXT UNIQUE NOT NULL REFERENCES eglr_incidents(finding), tail TEXT NOT NULL) STRICT""")
            db.execute("""CREATE TABLE workbench_requests(
                finding TEXT NOT NULL REFERENCES workbench_cases(finding), request TEXT NOT NULL,
                reason TEXT NOT NULL, PRIMARY KEY(finding,request)) STRICT""")

    @contextmanager
    def _db(self, *, write=False):
        try:
            with closing(open_database(self.database)) as db, db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
                    raise WorkbenchError(503, "operational_database_contract_invalid")
                yield db
        except sqlite3.Error as exc:
            raise WorkbenchError(503, "operational_database_unavailable") from exc
        except (ResearchError, ValueError) as exc:
            raise WorkbenchError(409, "audit_or_case_integrity_invalid") from exc

    def list_scans(self):
        with self._db() as db:
            return [json.loads(row[0]) for row in db.execute(
                "SELECT payload FROM workbench_scans ORDER BY ordinal DESC LIMIT 100")]

    def scan(self, repository, request, history=True):
        if repository not in self.repositories:
            raise WorkbenchError(404, "repository_not_authorized")
        if not self.scan_lock.acquire(blocking=False):
            raise WorkbenchError(409, "scan_in_progress")
        try:
            return self._scan(repository, request, history)
        finally:
            self.scan_lock.release()

    def _scan(self, repository, request, history):
        with self._db() as db:
            prior = db.execute("SELECT history,payload FROM workbench_scans WHERE repository=? AND request=?",
                               (repository, request)).fetchone()
            if prior:
                if bool(prior[0]) != history:
                    raise WorkbenchError(409, "request_id_already_used")
                return json.loads(prior[1])
        try:
            result = scan_repository(self.repositories[repository], key=self.identity_key, repository=repository,
                                     temporary_root=self.data, history=history)
        except ScanRefused as exc:
            result = {"status": "FAILED", "reason": str(exc), "coverage": None, "findings": [], "timings": {}}
        now = int(self.clock())
        scan_id = identity(self.identity_key, "scan", repository, request)
        findings = result.pop("findings")
        result.update(id=scan_id, repository=repository, completed_at=now, findings_count=len(findings))
        with self._db(write=True) as db:
            db.execute("INSERT OR IGNORE INTO workbench_repositories VALUES (?)", (repository,))
            inserted = db.execute("""INSERT INTO workbench_scans(id,repository,completed,request,history,payload)
                       VALUES (?,?,?,?,?,?) ON CONFLICT(repository,request) DO NOTHING""",
                                  (scan_id, repository, now, request, history, canonical(result)))
            if not inserted.rowcount:
                prior = db.execute("SELECT history,payload FROM workbench_scans WHERE id=?", (scan_id,)).fetchone()
                if bool(prior[0]) != history:
                    raise WorkbenchError(409, "request_id_already_used")
                return json.loads(prior[1])
            for item in findings:
                db.execute("INSERT OR IGNORE INTO workbench_findings VALUES (?,?,?,?)",
                           (item["id"], repository, item["credential"], item["category"]))
                db.execute("INSERT INTO workbench_exposures VALUES (?,?,?)", (scan_id, item["id"], canonical(item)))
        return result

    def scan_detail(self, scan_id):
        with self._db() as db:
            row = db.execute("SELECT payload FROM workbench_scans WHERE id=?", (scan_id,)).fetchone()
            if not row:
                raise WorkbenchError(404, "scan_not_found")
            scans = db.execute("SELECT payload FROM workbench_exposures WHERE scan=? ORDER BY finding", (scan_id,))
            return {**json.loads(row[0]), "findings": [self._public_finding(r[0], occurrence=False) for r in scans]}

    @staticmethod
    def _public_finding(payload, *, occurrence=True):
        item = json.loads(payload)
        item.pop("credential")
        if not occurrence:
            item["occurrence_count"] = len(item.pop("occurrences"))
        return item

    def _case_context(self, db, finding):
        row = db.execute("SELECT * FROM workbench_findings WHERE id=?", (finding,)).fetchone()
        if not row:
            raise WorkbenchError(404, "finding_not_found")
        latest = db.execute("SELECT ordinal,payload FROM workbench_scans WHERE repository=? ORDER BY ordinal DESC LIMIT 1",
                            (row["repository"],)).fetchone()
        observed = db.execute("""SELECT e.scan,e.payload FROM workbench_exposures e JOIN workbench_scans s ON e.scan=s.id
                              WHERE e.finding=? ORDER BY s.ordinal DESC LIMIT 1""", (finding,)).fetchone()
        return row, latest["ordinal"], json.loads(latest["payload"]), observed

    def _git_evidence(self, incident, scan, observed, revision, now):
        clock = scan["completed_at"]
        if clock > now:
            raise WorkbenchError(409, "evaluation_clock_invalid")
        complete = scan["status"] == "COMPLETE" and scan["coverage"]["commits_actually_scanned"] > 0
        field = {"kind": "history", "value": "searched" if complete else "missing"}
        events = [field]
        if observed["scan"] == scan["id"]:
            item = json.loads(observed["payload"])
            events.append({"kind": "source_presence", "value": "current" if item["current"] else "history"})
        elif complete:
            events.append({"kind": "source_presence", "value": "removed"})
        return [self._sign(incident, clock, "git_attestor", scan["id"], revision=revision, **event) for event in events]

    def _sign(self, incident, now, source, operation, *, kind, value, revision=None, **fields):
        event_id = opaque(digest([incident.finding, operation, source, kind]))
        return issue(incident, POLICY, self.keys[source], source=source, kind=kind, value=value, event_id=event_id,
                     revision=revision, effective=now, **fields)

    def _issuer_evidence(self, incident, now, request, revision):
        fields, scope = [], None
        try:
            with closing(open_database(self.issuer, "ro")) as db, db:
                db.execute("BEGIN")
                if db.execute("PRAGMA application_id").fetchone()[0] != ISSUER_ID:
                    raise sqlite3.DatabaseError("wrong issuer store")
                withdrawn = db.execute("SELECT 1 FROM lab_withdrawals WHERE original=?", (incident.original,)).fetchone()
                if withdrawn:
                    scope, state, reason = "withdrawn", "BLOCKED", "scope_withdrawn"
                else:
                    grant = Grant("workbench_assessor", incident.finding, incident.owner, incident.original)
                    issuer = LifecycleIssuer(db, [grant], self.keys, initialize=False)
                    response = issuer.observe(grant.principal, incident, POLICY, now, opaque(digest(request)))
                    state, reason = response.state, response.reason
                    scope = "allowed"
                    if incident.replacement and state in {"REVOKED", "EXPIRED", "INVALID"}:
                        replacement = incident.replacement
                        row = db.execute("""SELECT c.replaces,t.owner FROM credential c JOIN credential_terms t
                                         ON t.id=c.id WHERE c.id=?""", (replacement,)).fetchone()
                        if row:
                            related = row["replaces"] == incident.original
                            owner_ok = row["owner"] == incident.owner
                            checked = "UNKNOWN"
                            if related and owner_ok:
                                successor = Incident(finding=incident.finding, original=replacement, owner=incident.owner)
                                checked, _ = issuer._lookup(successor, now)
                            migrated = related and owner_ok and issuer.migration_confirmed(incident.original, replacement)
                            receipt = db.execute("SELECT 1 FROM lab_receipts WHERE original=? AND replacement=?",
                                                 (incident.original, replacement)).fetchone()
                            fields = [
                                ("issuer", "lineage", "linked" if related else "unlinked", {}),
                                ("owner_registry", "ownership", "match" if owner_ok else "mismatch", {"replacement_owner": row["owner"]}),
                                ("issuer", "replacement_state", checked if checked in {"ACTIVE", "REVOKED", "EXPIRED", "INVALID"} else "UNKNOWN", {}),
                                ("consumer_attestor", "migration", "confirmed" if migrated else "missing", {}),
                                ("audit_service", "receipt", "bound" if receipt else "incomplete", {}),
                            ]
        except sqlite3.Error:
            state, reason, fields, scope = "UNKNOWN", "issuer_unavailable", [], None
        # Each poll is one authority channel. Recording a new failure supersedes older issuer state.
        events = [self._sign(incident, now, "issuer", request, kind="original_state", value=state, revision=revision)]
        if scope:
            events.append(self._sign(incident, now, "policy_authority", request, kind="scope", value=scope, revision=revision))
        for source, kind, value, extras in fields:
            events.append(self._sign(incident, now, source, request, kind=kind, value=value, revision=revision,
                                     replacement=incident.replacement, **extras))
        # Explicitly invalidate former positive rotation facts if this poll cannot corroborate them.
        if incident.replacement and not fields:
            for source, kind, value in (("issuer", "lineage", "unlinked"), ("owner_registry", "ownership", "mismatch"),
                ("issuer", "replacement_state", "UNKNOWN"), ("consumer_attestor", "migration", "missing"),
                ("audit_service", "receipt", "incomplete")):
                events.append(self._sign(incident, now, source, request, kind=kind, value=value,
                                         revision=revision, replacement=incident.replacement))
        return events, reason

    def _update(self, db, finding, row, ordinal, scan, observed, *, request=None):
        case = db.execute("SELECT incident,tail FROM workbench_cases WHERE finding=?", (finding,)).fetchone()
        binding = self.bindings.get(finding)
        incident = Incident(finding=opaque(finding), original=binding.original if binding else opaque(row["credential"]),
                            owner=binding.owner if binding else opaque(identity(self.identity_key, "unbound-owner", finding)),
                            replacement=binding.replacement if binding else None)
        tail = case["tail"] if case else journal.ZERO
        journal.verify_chain(db, incident.finding, tail)
        previous = db.execute("SELECT ordinal,payload FROM eglr_decisions WHERE finding=? ORDER BY ordinal DESC LIMIT 1",
                              (incident.finding,)).fetchone()
        if not previous and request is None:
            return
        if case:
            bound = db.execute("SELECT scope FROM eglr_incidents WHERE finding=?", (incident.finding,)).fetchone()
            if not bound or bound[0] != canonical(incident.model_dump()):
                raise WorkbenchError(409, "case_binding_changed")
        now = int(self.clock())
        events = self._git_evidence(incident, scan, observed, ordinal, now)
        old = json.loads(previous["payload"]) if previous else None
        if old and now < old["evaluated_at"]:
            raise WorkbenchError(409, "evaluation_clock_invalid")
        reason = None
        if request and not db.execute("SELECT 1 FROM workbench_requests WHERE finding=? AND request=?",
                                      (finding, request)).fetchone():
            revision = previous["ordinal"] + 1 if previous else 1
            if binding:
                new, reason = self._issuer_evidence(incident, now, request, revision)
                events.extend(new)
            else:
                reason = "local_issuer_binding_missing"
                events.append(self._sign(incident, now, "policy_authority", request, kind="scope", value="denied", revision=revision))
        stored = self._evidence(db, incident.finding)
        evaluated = asdict(reconcile(incident, [*stored, *events], POLICY, now, self.keys))
        comparable = {k: v for k, v in evaluated.items() if k != "evaluated_at"}
        if reason or not old or canonical(comparable) != canonical({k: old[k] for k in comparable}):
            if previous and previous["ordinal"] >= MAX_EVALUATIONS:
                raise WorkbenchError(409, "case_evaluation_limit")
            journal.record(db, incident, POLICY, now, events, self.keys, trusted_tail=tail)
            tail = journal.verify_chain(db, incident.finding)
            db.execute("""INSERT INTO workbench_cases VALUES (?,?,?)
                       ON CONFLICT(finding) DO UPDATE SET tail=excluded.tail""", (finding, incident.finding, tail))
            if reason:
                db.execute("INSERT INTO workbench_requests VALUES (?,?,?)", (finding, request, reason))

    @staticmethod
    def _evidence(db, incident):
        events = []
        for row in db.execute("SELECT digest,payload FROM eglr_evidence WHERE finding=? ORDER BY digest", (incident,)):
            payload = json.loads(row["payload"])
            if digest(payload) != row["digest"]:
                raise ResearchError("Stored lifecycle evidence digest invalid")
            events.append(Observation.model_validate(payload))
        return events

    def finding(self, finding, *, assessment=None, can_assess=False):
        with self._db(write=True) as db:
            row, ordinal, scan, observed = self._case_context(db, finding)
            if assessment and not can_assess:
                raise WorkbenchError(403, "BLOCKED")
            self._update(db, finding, row, ordinal, scan, observed, request=assessment)
            case = db.execute("SELECT incident,tail FROM workbench_cases WHERE finding=?", (finding,)).fetchone()
            result = {**self._public_finding(observed["payload"]), "scan": scan, "appearance_scan": observed["scan"],
                      "repository": row["repository"], "decision": None, "timeline": [], "evidence": [], "audit_tail": None}
            if not case:
                return result
            timeline = [{**json.loads(entry["payload"]), "chain_hash": entry["chain_hash"],
                         "predecessor": entry["predecessor"], "ordinal": entry["ordinal"]} for entry in db.execute(
                "SELECT payload,chain_hash,predecessor,ordinal FROM eglr_decisions WHERE finding=? ORDER BY ordinal", (case["incident"],))]
            decision = timeline[-1]
            now = int(self.clock())
            assessment = db.execute("SELECT reason FROM workbench_requests WHERE finding=? ORDER BY rowid DESC LIMIT 1",
                                    (finding,)).fetchone()
            result.update(decision=decision, timeline=timeline, audit_tail=case["tail"],
                          latest_assessment_reason=assessment[0] if assessment else None, evidence=[
                {**event.model_dump(exclude={"proof", "owner_scope", "credential", "finding"}),
                 "current": event.event_id in decision["evidence_refs"],
                 "fresh": now - event.observed <= POLICY.freshness_seconds,
                 "rejected": dict(decision["rejected_evidence"]).get(digest(event.model_dump()))}
                for event in self._evidence(db, case["incident"])])
            return result
