"""Evidence contract and pure lifecycle reconciliation for the offline issuer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import hashlib
import hmac
from time import perf_counter_ns
from typing import Literal

from pydantic import Field

from backend.research.contracts import Contract, Digest, Opaque, canonical, digest

Validity = Literal["ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN", "UNSUPPORTED", "BLOCKED"]
Kind = Literal["original_state", "replacement_state", "lineage", "ownership", "migration",
               "receipt", "source_presence", "scope", "history"]
VALUES = {
    "original_state": {"ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN", "UNSUPPORTED", "BLOCKED"},
    "replacement_state": {"ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN"},
    "lineage": {"linked", "unlinked"}, "ownership": {"match", "mismatch"},
    "migration": {"confirmed", "missing", "none_required"}, "receipt": {"bound", "incomplete"},
    "source_presence": {"current", "removed", "history"}, "scope": {"allowed", "withdrawn", "denied", "unsupported"},
    "history": {"searched", "missing"},
}
SOURCES = {
    "issuer": frozenset({"original_state", "replacement_state", "lineage"}),
    "issuer_replica": frozenset({"original_state"}),
    "authorization_boundary": frozenset({"original_state", "scope"}),
    "validator_router": frozenset({"original_state"}),
    "issuer_gateway": frozenset({"original_state"}),
    "owner_registry": frozenset({"ownership"}), "consumer_attestor": frozenset({"migration"}),
    "audit_service": frozenset({"receipt"}), "git_attestor": frozenset({"source_presence", "history"}),
    "policy_authority": frozenset({"scope"}),
}
NONDECISIVE = {"UNKNOWN", "BLOCKED", "UNSUPPORTED"}
INACTIVE = {"REVOKED", "EXPIRED", "INVALID"}


class Incident(Contract):
    finding: Opaque
    original: Opaque
    owner: Opaque
    replacement: Opaque | None = None
    mode: Literal["rotation", "permanent_revocation"] = "rotation"


class Policy(Contract):
    version: Literal["eglr-v1"] = "eglr-v1"
    freshness_seconds: int = Field(default=300, gt=0, le=86400)
    clock_uncertainty_seconds: int = Field(default=0, ge=0, le=60)
    require_history: bool = True

    @property
    def checksum(self):
        return digest(self.model_dump())


class Observation(Contract):
    schema_version: Literal[1] = 1
    event_id: Opaque
    finding: Opaque
    credential: Opaque
    owner_scope: Opaque
    source: Literal["issuer", "issuer_replica", "authorization_boundary", "validator_router", "issuer_gateway",
                    "owner_registry", "consumer_attestor", "audit_service", "git_attestor", "policy_authority"]
    kind: Kind
    effective: int = Field(ge=0)
    observed: int = Field(ge=0)
    received: int = Field(ge=0)
    revision: int = Field(ge=0)
    value: Literal["ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN", "UNSUPPORTED", "BLOCKED",
                   "linked", "unlinked", "match", "mismatch", "confirmed", "missing", "none_required",
                   "bound", "incomplete", "current", "removed", "history", "allowed", "withdrawn", "denied",
                   "unsupported", "searched"]
    replacement: Opaque | None = None
    replacement_owner: Opaque | None = None
    policy_hash: Digest
    provenance_digest: Digest
    proof: Digest


@dataclass(frozen=True)
class Resolved:
    values: dict[str, Observation]
    missing: dict[str, str]
    refs: tuple[str, ...]
    rejected: tuple[tuple[str, str], ...]
    duplicates: int
    conflict: bool
    invalid: bool


@dataclass(frozen=True)
class Decision:
    exposure: str
    validity: str
    remediation: str
    accepted: bool
    issuer_rotation_verified: bool
    reasons: tuple[str, ...]
    missing: tuple[str, ...]
    evidence_gaps: tuple[tuple[str, str], ...]
    evidence_refs: tuple[str, ...]
    rejected_evidence: tuple[tuple[str, str], ...]
    evaluated_at: int
    policy_version: str
    policy_hash: str


def sign_payload(payload, key):
    return hmac.new(key, canonical(payload).encode("utf-8"), hashlib.sha256).hexdigest()


def issue(incident, policy, key, *, source, kind, value, event_id, effective, observed=None,
          received=None, revision=None, replacement=None, replacement_owner=None, provenance=None):
    observed = effective if observed is None else observed
    received = observed if received is None else received
    payload = Observation(event_id=event_id, finding=incident.finding, credential=incident.original,
                          owner_scope=incident.owner, policy_hash=policy.checksum,
                          provenance_digest=provenance or digest(event_id), source=source, kind=kind, value=value,
                          effective=effective, observed=observed, received=received,
                          revision=effective if revision is None else revision, replacement=replacement,
                          replacement_owner=replacement_owner, proof="0" * 64)
    proof = sign_payload(payload.model_dump(exclude={"proof"}), key)
    return payload.model_copy(update={"proof": proof})


def _collect(incident, events, policy, clock, keys, *, freshness=True, integrity=True, ordered=True):
    """Shared deterministic filter. Relaxed options are exercised solely by the research harness."""
    by_channel = defaultdict(list)
    versions = defaultdict(set)
    seen, rejected = set(), []
    conflict = invalid = False
    duplicates = 0
    for event in events:
        payload = event.model_dump()
        signature = digest(payload)
        if signature in seen:
            duplicates += 1
            continue
        seen.add(signature)
        reason = None
        key = keys.get(event.source)
        if event.kind not in SOURCES[event.source] or event.value not in VALUES[event.kind] or key is None:
            reason = "untrusted_source_or_type"
        elif event.finding != incident.finding or event.credential != incident.original or event.owner_scope != incident.owner:
            reason = "unrelated_subject"
        elif event.policy_hash != policy.checksum:
            reason = "policy_changed"
        elif integrity and not hmac.compare_digest(event.proof, sign_payload(event.model_dump(exclude={"proof"}), key)):
            reason = "integrity_invalid"
        elif not event.effective <= event.observed <= event.received <= clock:
            reason = "invalid_time_order"
        elif event.source in {"authorization_boundary", "validator_router", "issuer_gateway"} and (
            event.kind == "original_state" and event.value not in NONDECISIVE
        ):
            reason = "boundary_cannot_assert_issuer_state"
        if reason:
            rejected.append((signature, reason))
            if reason != "unrelated_subject":
                invalid = True
            continue
        versions[(event.source, event.event_id)].add(signature)
        by_channel[(event.kind, event.source)].append(event)
    if any(len(value) != 1 for value in versions.values()):
        conflict = True
    by_kind = defaultdict(list)
    missing = {}
    for (kind, _source), channel in by_channel.items():
        latest = max(event.revision for event in channel) if ordered else channel[-1].revision
        contenders = [event for event in channel if event.revision == latest] if ordered else channel[-1:]
        if len({(event.value, event.replacement, event.replacement_owner) for event in contenders}) > 1:
            conflict = True
            missing[kind] = "revision_conflict"
            continue
        chosen = max(contenders, key=lambda event: (event.effective, event.observed, event.event_id))
        if ordered and any(event.effective > chosen.effective for event in channel if event.revision < latest):
            conflict = True
            missing[kind] = "revision_time_conflict"
            continue
        # A withdrawal is an authorization fact. It stays in force until superseded,
        # even after the status, migration and receipt evidence have aged out.
        durable_denial = kind == "scope" and chosen.value in {"denied", "withdrawn", "unsupported"}
        if (freshness and not durable_denial
                and clock - chosen.observed + policy.clock_uncertainty_seconds > policy.freshness_seconds):
            missing[kind] = "stale"
            continue
        by_kind[kind].append(chosen)
    values = {}
    for kind, contenders in sorted(by_kind.items()):
        if len({(event.value, event.replacement, event.replacement_owner) for event in contenders}) > 1:
            conflict = True
            missing[kind] = "source_conflict"
            continue
        values[kind] = max(contenders, key=lambda event: (event.effective, event.source, event.event_id))
        missing.pop(kind, None)
    return Resolved(values, missing, tuple(sorted(event.event_id for event in values.values())),
                    tuple(sorted(rejected)), duplicates, conflict, invalid)


def value(current, kind):
    return current.values[kind].value if kind in current.values else None


def interpreted_validity(current):
    scope = value(current, "scope")
    if scope == "denied":
        return "BLOCKED"
    if scope in {"unsupported", "withdrawn"}:
        return "UNSUPPORTED"
    observed = value(current, "original_state")
    return observed if observed in VALUES["original_state"] else "UNKNOWN"


def _decide(incident, resolved, policy, clock, *, ownership=True, linkage=True, replacement_validity=True,
            migration=True, explicit_unknown=True, removal_shortcut=False):
    exposure = value(resolved, "source_presence") or "unknown"
    validity = interpreted_validity(resolved)
    reasons = []
    missing = []
    if resolved.invalid:
        reasons.append("invalid_evidence")
    if resolved.conflict:
        reasons.append("conflicting_evidence")
    if policy.require_history and value(resolved, "history") != "searched":
        missing.append("history")
    if validity not in INACTIVE and (explicit_unknown or validity != "UNKNOWN"):
        missing.append("confirmed_original_inactive")
    if incident.mode == "permanent_revocation" and validity != "REVOKED":
        missing.append("confirmed_revocation")
    rotation_ok = False
    if incident.mode == "rotation":
        if not incident.replacement or incident.replacement == incident.original:
            missing.append("distinct_replacement")
        for kind, expected, enabled in (
            ("lineage", "linked", linkage), ("ownership", "match", ownership),
            ("replacement_state", "ACTIVE", replacement_validity),
        ):
            if enabled:
                event = resolved.values.get(kind)
                if not event or event.value != expected or event.replacement != incident.replacement:
                    missing.append(kind)
                elif kind == "ownership" and event.replacement_owner != incident.owner:
                    missing.append(kind)
        rotation_ok = not reasons and not missing
    if migration:
        target = "confirmed" if incident.mode == "rotation" else "none_required"
        observation = resolved.values.get("migration")
        if not observation or observation.value != target or (incident.mode == "rotation"
                                                              and observation.replacement != incident.replacement):
            missing.append("migration")
    receipt = resolved.values.get("receipt")
    if not receipt or receipt.value != "bound" or receipt.replacement != incident.replacement:
        missing.append("receipt")
    accepted = not reasons and not missing
    if removal_shortcut and exposure == "removed":
        accepted = True
    if accepted:
        state = "REMEDIATION_VERIFIED"
    elif validity == "BLOCKED":
        state = "BLOCKED"
    elif rotation_ok:
        state = "ISSUER_ROTATION_VERIFIED"
    else:
        state = "HOLD"
    return Decision(exposure, validity, state, accepted, rotation_ok, tuple(reasons),
                    tuple(sorted(set(missing))), tuple(sorted(resolved.missing.items())),
                    resolved.refs, resolved.rejected, clock,
                    policy.version, policy.checksum)


def reconcile(incident, events, policy, clock, keys, *, timings=None):
    start = perf_counter_ns()
    resolved = _collect(incident, events, policy, clock, keys)
    unchanged = perf_counter_ns()
    result = _decide(incident, resolved, policy, clock)
    if timings is not None:
        timings.update(validation_order_freshness_ns=unchanged-start,
                       identity_and_decision_ns=perf_counter_ns()-unchanged)
    return result
