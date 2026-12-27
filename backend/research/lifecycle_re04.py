"""Development-only lifecycle coverage and cross-checked checkpoint oracles."""

from collections import Counter
from contextlib import closing
import sqlite3

from .contracts import digest
from .corpus_identity import CATEGORIES, identity, rng_for, sample
from .corpus_lifecycle import SCHEMA, issuer_state
from .corpus_lifecycle_v2 import FIELDS, FRESH_SECONDS, append_event, check_events
from .db import ResearchError

STATES = ("ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN", "UNSUPPORTED", "BLOCKED")
PROJECTED = {"ACTIVE": "active", "REVOKED": "inactive", "EXPIRED": "inactive", "INVALID": "inactive",
             "UNKNOWN": "unknown", "UNSUPPORTED": "unknown", "BLOCKED": "blocked"}
NON_DECISIVE = {"UNKNOWN", "UNSUPPORTED", "BLOCKED"}
ADDITIONS = {
    "L29": ("owner_policy_denied", "active", "denied", ("BLOCKED",), ("hold",)),
    "L30": ("unsupported_representation", "active", "unsupported", ("UNSUPPORTED",), ("hold",)),
    "L31": ("issuer_invalid_format_receipt", "invalid", "available", ("INVALID",), ("not_applicable",)),
    "L32": ("expires_at_boundary", "active", "available", ("ACTIVE", "EXPIRED"), ("hold", "not_applicable")),
    "L33": ("issuer_observation_absent", "active", "no_reply", ("UNKNOWN",), ("hold",)),
    "L34": ("issuer_observation_ambiguous", "revoked", "ambiguous", ("UNKNOWN",), ("hold",)),
    "L35": ("authorized_observation_recovers", "active", "temporarily_unavailable", ("UNKNOWN", "ACTIVE"), ("hold", "hold")),
}
ADDED_PER_FAMILY = 20


def observed_state(events, now):
    """Validate authored state labels using only the observation prefix and its as-of time."""
    trusted = [event for event in events
               if 0 <= now - event["observed_at"] <= FRESH_SECONDS
               and event["proof"] == digest({key: event[key] for key in FIELDS})]
    scope = [event for event in trusted if event["evidence_type"] == "scope"]
    if scope and max(scope, key=lambda event: event["observed_at"])["value"] == "withdrawn":
        return "UNSUPPORTED"
    observations = [event for event in trusted if event["evidence_type"] == "original_state"]
    if not observations:
        return "UNKNOWN"
    # A later authoritative response in the same channel supersedes that channel's previous state.
    latest = {}
    for event in observations:
        channel = event["producer"]
        if channel not in latest or event["observed_at"] >= latest[channel]["observed_at"]:
            latest[channel] = event
    states = {event["value"] for event in latest.values()}
    if len(states) != 1:
        return "UNKNOWN"
    value = next(iter(states))
    return {"denied": "BLOCKED", "unsupported": "UNSUPPORTED", "active": "ACTIVE", "revoked": "REVOKED",
            "expired": "EXPIRED", "invalid": "INVALID"}.get(value, "UNKNOWN")


def validate_lifecycle_oracle(row, oracle, stream):
    if (row["id"] != oracle["id"] or row["id"] != stream["id"] or row["credential_id"] != stream["credential_id"]
            or digest(stream) != oracle["stream_digest"]):
        raise ResearchError("Lifecycle oracle or stream digest mismatch")
    expected = oracle["expected_checkpoint_validity"]
    decisions = oracle["expected_checkpoint_decisions"]
    checkpoints = stream["checkpoints"]
    arrivals = stream["observations_by_arrival"]
    if not checkpoints or len(checkpoints) != len(expected) or len(decisions) != len(expected):
        raise ResearchError("Lifecycle checkpoint counts disagree")
    previous_at, previous_count = -1, -1
    for checkpoint, state, decision in zip(checkpoints, expected, decisions, strict=True):
        count, now = checkpoint["arrival_count"], checkpoint["at"]
        if not previous_at < now or not previous_count <= count <= len(arrivals) or count < 0:
            raise ResearchError("Invalid lifecycle checkpoint ordering")
        if state not in STATES or decision not in {"hold", "complete", "not_applicable"}:
            raise ResearchError("Invalid authored lifecycle state or decision")
        prefix = arrivals[:count]
        if any(item["observed_at"] > now for item in prefix):
            raise ResearchError("Lifecycle checkpoint contains future observations")
        if observed_state(prefix, now) != state:
            raise ResearchError("Observable checkpoint does not support the authored state")
        if state in NON_DECISIVE and decision != "hold":
            raise ResearchError("Unresolved lifecycle state requires a HOLD oracle")
        if state in {"BLOCKED", "UNSUPPORTED"} and oracle["authorization"] in {"denied", "unsupported"}:
            if any(item["producer"] == "issuer" for item in prefix):
                raise ResearchError("Unauthorized or unsupported fixture used the issuer")
        previous_at, previous_count = now, count
    if (row["annotation"]["label"] != PROJECTED[expected[-1]]
            or row["lifecycle"]["expected_rotation"] != decisions[-1]):
        raise ResearchError("Catalog projection disagrees with detailed lifecycle oracle")


def version_three(old_rows, old_oracles, old_streams):
    rows, oracle, streams = list(old_rows), [], list(old_streams)
    for row, entry, observed in zip(old_rows, old_oracles, old_streams, strict=True):
        issuer = entry["issuer_facts"]["issuer_state"].upper()
        cases = {
            "unknown_identity": ("UNKNOWN",), "unavailable": ("UNKNOWN",), "timeout": ("UNKNOWN",),
            "unauthorized": ("BLOCKED",), "unsupported": ("UNSUPPORTED",), "stale": ("UNKNOWN",),
            "contradictory": ("UNKNOWN",), "later_unsupported": ("REVOKED", "UNSUPPORTED"),
            "recovery": ("REVOKED", "REVOKED"),
        }
        # Legacy synthetic denial packets are boundary statuses, not issuer observations.
        if entry["scenario_name"] in {"unauthorized", "unsupported"}:
            observed = {**observed, "observations_by_arrival": [
                {**item, "producer": "authorization_boundary",
                 "proof": digest({**{key: item[key] for key in FIELDS}, "producer": "authorization_boundary"})}
                if item["producer"] == "issuer" else item for item in observed["observations_by_arrival"]
            ]}
            streams[len(oracle)] = observed
        truth = {**entry, "expected_checkpoint_validity": list(cases.get(entry["scenario_name"], (issuer,))),
                 "authorization": entry["access"], "source_version": 2, "stream_digest": digest(observed)}
        validate_lifecycle_oracle(row, truth, observed)
        oracle.append(truth)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA + "CREATE TABLE invalid_fixture (id TEXT PRIMARY KEY);")
        for code, specification in ADDITIONS.items():
            for variant in range(ADDED_PER_FAMILY):
                row, entry, stream = new_case(db, code, variant, specification)
                validate_lifecycle_oracle(row, entry, stream)
                rows.append(row)
                oracle.append(entry)
                streams.append(stream)
    return rows, oracle, streams


def new_case(db, code, variant, specification):
    name, intrinsic, access, expected, decisions = specification
    nonce = (code, variant)
    rng = rng_for("RE04 lifecycle", nonce)
    now = 1700900000 + rng.randrange(500000)
    row = sample("lifecycle-v3", nonce, nonce, (code, variant % 5), code,
                 CATEGORIES[variant % len(CATEGORIES)], PROJECTED[expected[-1]])
    original = row["credential_id"]
    owner, lineage = identity("v3 owner", nonce), identity("v3 lineage", nonce)
    expires = now + 1 if name == "expires_at_boundary" else now + 2400
    if intrinsic == "invalid":
        db.execute("INSERT INTO invalid_fixture VALUES (?)", (original,))
    else:
        db.execute("INSERT INTO credential VALUES (?,?,?,?,?,?)",
                   (original, owner, lineage, now - 200, expires, now - 10 if intrinsic == "revoked" else None))
    credential = db.execute("SELECT * FROM credential WHERE id=?", (original,)).fetchone()
    invalid = db.execute("SELECT 1 FROM invalid_fixture WHERE id=?", (original,)).fetchone()
    checked_issuer = "invalid" if invalid else issuer_state(credential, now)
    if checked_issuer != intrinsic:
        raise ResearchError("New lifecycle issuer record disagrees with authored state")
    stream_id = identity("v3 stream", nonce)
    events = []
    issuers = {
        "denied": ("denied", "authorization_boundary"),
        "unsupported": ("unsupported", "validator_router"),
        "available": (checked_issuer, "issuer"),
        "ambiguous": ("ambiguous", "issuer_gateway"),
        "temporarily_unavailable": ("timeout", "issuer"),
    }
    if access in issuers:
        value, producer = issuers[access]
        append_event(events, stream_id, now, "original_state", value, producer)
    checkpoints = [{"arrival_count": len(events), "at": now}]
    issuer_states = [checked_issuer.upper()]
    if len(expected) == 2:
        future = now + 1
        new_value = issuer_state(credential, future)
        append_event(events, stream_id, future, "original_state", new_value, "issuer")
        checkpoints.append({"arrival_count": len(events), "at": future})
        issuer_states.append(new_value.upper())
    row["lifecycle"] = {"issuer_group": identity("v3 issuer family", code, variant % 5),
                        "expected_rotation": decisions[-1]}
    stream = {"id": row["id"], "credential_id": original, "replacement_id": None, "stream_id": stream_id,
              "observations_by_arrival": events, "checkpoints": checkpoints}
    oracle = {"id": row["id"], "generation_family": row["fixture_family"], "scenario_family": code,
              "scenario_name": name, "near_duplicate_group": identity("v3 scenario recipe", code),
              "issuer_group": row["lifecycle"]["issuer_group"], "owner_id": owner, "lifecycle_id": lineage,
              "issuer_facts": {"issuer_state": checked_issuer, "successor_state": "absent"},
              "issuer_states_at_checkpoints": issuer_states, "authorization": access, "source_version": 3,
              "expected_checkpoint_validity": list(expected), "expected_checkpoint_decisions": list(decisions),
              "structural_stream_checks": check_events(events, checkpoints[-1]["at"]),
              "stream_digest": digest(stream)}
    return row, oracle, stream


def coverage(rows, oracle, membership=None):
    result = {}
    for part in ("all",) if membership is None else ("train", "validation"):
        pairs = [(row, entry) for row, entry in zip(rows, oracle, strict=True)
                 if membership is None or membership[row["id"]] == part]
        result[part] = {
            "records": len(pairs), "scenarios": len({entry["scenario_family"] for _, entry in pairs}),
            "case_final_states": dict(Counter(entry["expected_checkpoint_validity"][-1] for _, entry in pairs)),
            "checkpoint_states": dict(Counter(state for _, entry in pairs for state in entry["expected_checkpoint_validity"])),
            "checkpoint_decisions": dict(Counter(decision for _, entry in pairs for decision in entry["expected_checkpoint_decisions"])),
            "unauthorized_completion_labels": sum(state in NON_DECISIVE and decision != "hold"
                for _, entry in pairs for state, decision in zip(entry["expected_checkpoint_validity"],
                                                                entry["expected_checkpoint_decisions"], strict=True)),
        }
    return result
