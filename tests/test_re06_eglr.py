from dataclasses import replace
import sqlite3

import pytest

from backend.research.corpus_identity import identity
from backend.research.db import ResearchError, connect
from backend.services.lifecycle_evidence import Incident, Policy, SOURCES, issue, reconcile
from backend.services.lifecycle_issuer import Grant, LifecycleIssuer
from backend.services.lifecycle_journal import install, record, verify_chain


@pytest.fixture
def lab():
    incident = Incident(finding=identity("finding"), original=identity("original"), owner=identity("owner"),
                        replacement=identity("replacement"))
    policy = Policy()
    keys = {source: ("fixture|" + source).encode() for source in SOURCES}
    return incident, policy, keys


def packet(lab, kind, value, *, at=100, source=None, replacement=None, owner=None, revision=None, tag=None):
    incident, policy, keys = lab
    source = source or {
        "original_state":"issuer", "replacement_state":"issuer", "scope":"policy_authority",
        "lineage":"issuer", "ownership":"owner_registry", "source_presence":"git_attestor", "history":"git_attestor",
        "migration":"consumer_attestor", "receipt":"audit_service",
    }[kind]
    if replacement is None and kind in {"ownership","replacement_state","lineage","migration","receipt"}:
        replacement=incident.replacement
    if owner is None and kind=="ownership":
        owner=incident.owner
    return issue(incident,policy,keys[source],source=source,kind=kind,value=value,
                 event_id=identity("test packet",kind,value,source,at,tag),effective=at,revision=revision,
                 replacement=replacement,replacement_owner=owner)


def full(lab):
    return [packet(lab,k,v) for k,v in [
        ("original_state","REVOKED"),("history","searched"),("lineage","linked"),
        ("ownership","match"),("replacement_state","ACTIVE"),("receipt","bound"),("migration","confirmed"),
    ]]


def evaluate(lab, events, at=101):
    incident,policy,keys=lab
    return reconcile(incident,events,policy,at,keys)


@pytest.mark.parametrize("remove",["history","receipt","lineage","ownership","migration","replacement_state"])
def test_missing_requirements_hold(lab,remove):
    events=full(lab)
    out=evaluate(lab,[item for item in events if item.kind!=remove])
    assert not out.accepted
    assert remove in out.missing
    if remove in {"receipt","migration"}:
        assert out.issuer_rotation_verified


@pytest.mark.parametrize("state",["ACTIVE","UNKNOWN","BLOCKED","UNSUPPORTED"])
def test_original_gate_and_git_deletion(lab,state):
    events=[event for event in full(lab) if event.kind!="original_state"]
    events += [packet(lab,"original_state",state),packet(lab,"source_presence","removed")]
    result=evaluate(lab,events)
    assert result.validity==state and result.exposure=="removed" and not result.accepted


def test_replacement_owner_identity_and_linkage(lab):
    base=full(lab)
    variants=[
        ("ownership",packet(lab,"ownership","match",owner=identity("wrong owner"))),
        ("lineage",packet(lab,"lineage","unlinked")),
        ("replacement_state",packet(lab,"replacement_state","ACTIVE",replacement=identity("unrelated active"))),
        ("replacement_state",packet(lab,"replacement_state","REVOKED")),
    ]
    for kind,event in variants:
        assert not evaluate(lab,[item for item in base if item.kind!=kind]+[event]).accepted


def test_replay_dedup_order_and_stale(lab):
    events=full(lab)+[packet(lab,"original_state","ACTIVE",at=99)]
    original=evaluate(lab,events)
    assert original.accepted and evaluate(lab,list(reversed(events))+events[:2])==original
    stale = evaluate(lab,events,401)
    assert not stale.accepted and ("original_state", "stale") in stale.evidence_gaps
    fresh = [issue(lab[0],lab[1],lab[2][item.source],source=item.source,kind=item.kind,value=item.value,
                  event_id=identity("fresh",item.event_id),effective=402,replacement=item.replacement,
                  replacement_owner=item.replacement_owner) for item in full(lab)]
    assert evaluate(lab,events+fresh,403).accepted


def test_same_revision_and_cross_source_conflicts_hold(lab):
    base=full(lab)
    for contrary in (packet(lab,"original_state","ACTIVE",source="issuer_replica"),
                     packet(lab,"original_state","ACTIVE",revision=100)):
        result=evaluate(lab,base+[contrary])
        assert result.validity=="UNKNOWN" and not result.accepted


def test_withdrawal_remains_binding_after_observation_expiry(lab):
    fresh = [issue(lab[0],lab[1],lab[2][item.source],source=item.source,kind=item.kind,value=item.value,
                   event_id=identity("after withdrawal",item.event_id),effective=500,
                   replacement=item.replacement,replacement_owner=item.replacement_owner) for item in full(lab)]
    withdrawal = packet(lab,"scope","withdrawn",at=101)
    held = evaluate(lab,[withdrawal,*fresh],501)
    assert held.validity=="UNSUPPORTED" and not held.accepted
    assert evaluate(lab,[withdrawal,*fresh,packet(lab,"scope","allowed",at=502)],503).accepted


def test_integrity_policy_and_future_fail_closed(lab):
    base=full(lab)
    invalid=packet(lab,"receipt","bound",at=101).model_copy(update={"proof":"0"*64})
    future=packet(lab,"receipt","bound",at=120)
    bad_policy=packet(lab,"receipt","bound",at=101).model_copy(update={"policy_hash":"0"*64})
    for event in (invalid,future,bad_policy):
        outcome=evaluate(lab,base+[event])
        assert not outcome.accepted and outcome.rejected_evidence


def test_permanent_revocation_needs_no_replacement_but_checks_consumers(lab):
    incident,policy,keys=lab
    lab=(incident.model_copy(update={"mode":"permanent_revocation","replacement":None}),policy,keys)
    evidence=[packet(lab,"history","searched"),packet(lab,"original_state","REVOKED"),
              packet(lab,"migration","none_required"),packet(lab,"receipt","bound")]
    out=evaluate(lab,evidence)
    assert out.accepted and not out.issuer_rotation_verified
    assert not evaluate(lab,evidence[:-2]+[packet(lab,"migration","missing"),evidence[-1]]).accepted


def test_issuer_authorization_state_and_timeout(lab,monkeypatch):
    incident,policy,keys=lab
    db=sqlite3.connect(":memory:")
    issuer=LifecycleIssuer(db,[Grant("operator",incident.finding,incident.owner,incident.original)],keys)
    issuer.seed(incident.original,incident.owner,10,expires=30)
    assert issuer.observe("operator",incident,policy,20,identity("active")).state=="ACTIVE"
    assert issuer.observe("operator",incident,policy,30,identity("expired")).state=="EXPIRED"
    issuer.retire_permanently(incident.original,31)
    assert issuer.observe("operator",incident,policy,32,identity("revoked")).state=="REVOKED"
    def forbidden(*_):
        raise AssertionError("a denied or timed-out operation must not query the issuer")
    monkeypatch.setattr(issuer,"_lookup",forbidden)
    assert issuer.observe("outsider",incident,policy,20,identity("denied")).state=="BLOCKED"
    assert issuer.observe("operator",incident,policy,20,identity("timeout"),timed_out=True).state=="UNKNOWN"


@pytest.mark.parametrize("kind,expected",[("absent","UNKNOWN"),("invalid","INVALID"),("other","UNSUPPORTED")])
def test_issuer_contract_explicit_states(lab,kind,expected):
    incident,policy,keys=lab
    with sqlite3.connect(":memory:") as db:
        issuer=LifecycleIssuer(db,[Grant("operator",incident.finding,incident.owner,incident.original)],keys)
        if kind=="invalid":
            issuer.reject_identity(incident.original,incident.owner)
        elif kind=="other":
            issuer.seed(incident.original,incident.owner,10,kind="unsupported-profile")
        assert issuer.observe("operator",incident,policy,20,identity("observation")).state==expected


def test_interrupted_issuer_rotation_rolls_back_and_consumer_migrates(lab):
    incident,policy,keys=lab
    with sqlite3.connect(":memory:") as db:
        issuer=LifecycleIssuer(db,[Grant("operator",incident.finding,incident.owner,incident.original)],keys)
        issuer.seed(incident.original,incident.owner,0)
        unrelated=identity("occupied replacement")
        issuer.seed(unrelated,incident.owner,0)
        with pytest.raises(sqlite3.IntegrityError):
            issuer.rotate(incident.original,unrelated,1)
        assert issuer.observe("operator",incident,policy,1,identity("rollback")).state=="ACTIVE"
        consumer=identity("consumer")
        issuer.associate_consumer(consumer,incident.original)
        issuer.rotate(incident.original,incident.replacement,2)
        assert issuer.observe("operator",incident,policy,3,identity("retired")).state=="REVOKED"
        assert not issuer.migration_confirmed(incident.original,incident.replacement)
        with pytest.raises(ValueError,match="unrelated"):
            issuer.migrate_consumer(consumer,unrelated)
        issuer.migrate_consumer(consumer,incident.replacement)
        assert issuer.migration_confirmed(incident.original,incident.replacement)


def test_journal_idempotence_recovery_reopening_and_audit_tail(tmp_path,lab):
    incident,policy,keys=lab
    events=full(lab)
    with connect(tmp_path/"local.sqlite3") as db:
        install(db)
        a=record(db,incident,policy,100,events[:-1],keys)
        assert a["remediation"]=="ISSUER_ROTATION_VERIFIED"
        b=record(db,incident,policy,101,events[-1:],keys)
        assert b["transition"]=="RECOVERED"
        assert record(db,incident,policy,101,events+events,keys)==b
        tail=verify_chain(db,incident.finding)
        c=record(db,incident,policy,102,[packet(lab,"scope","withdrawn",at=102)],keys,trusted_tail=tail)
        assert c["transition"]=="REOPENED" and not c["accepted"]
        with pytest.raises(ResearchError,match="trusted anchor"):
            verify_chain(db,incident.finding,tail)
        with pytest.raises(ResearchError,match="backward"):
            record(db,incident,policy,100,events,keys)
        with pytest.raises(ResearchError,match="change the identity"):
            record(db,incident.model_copy(update={"owner":identity("another owner")}),policy,103,[],keys)
        with pytest.raises(sqlite3.IntegrityError,match="append-only"):
            db.execute("DELETE FROM eglr_decisions")
        assert db.execute("SELECT count(*) FROM eglr_decisions").fetchone()[0]==3


def test_atomic_evidence_write_and_plaintext_rejected(tmp_path,lab):
    incident,policy,keys=lab
    with connect(tmp_path/"local.sqlite3") as db:
        install(db)
        db.execute("""CREATE TRIGGER deny_write BEFORE INSERT ON eglr_decisions
                         BEGIN SELECT RAISE(ABORT,'intentional failure'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            record(db,incident,policy,101,full(lab),keys)
        assert db.execute("SELECT count(*) FROM eglr_evidence").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM eglr_incidents").fetchone()[0]==0
    with pytest.raises(ValueError):
        Incident(finding="credential-plaintext",original=incident.original,owner=incident.owner)
    from backend.services.lifecycle_evidence import Observation
    with pytest.raises(ValueError):
        Observation.model_validate({**full(lab)[0].model_dump(),"ml_confidence":1})
