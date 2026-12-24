"""Transactional ingestion for versioned local research manifests."""

from collections import Counter
from datetime import datetime, timezone
import json
import sqlite3

from .contracts import (
    COVERAGE, EXCLUSIONS, Registration, Sample, canonical, digest, parse,
)
from .db import ResearchError
from .features import validate_vector

MANIFEST_FIELDS = ("family", "version", "contract", "purpose", "source",
                   "source_id", "approval_id", "policy_hash")
SAMPLE_FIELDS = ("id", "repo_group", "credential_id", "credential_family",
                 "fixture_family", "location_id", "category")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def dataset(db, family, version):
    row = db.execute(
        """SELECT d.*, p.source, p.source_id, p.approval_id, p.policy_hash,
                  i.checksum, i.sample_count, i.imported_at
           FROM datasets d JOIN provenance p ON p.dataset_id=d.id
           LEFT JOIN imports i ON i.dataset_id=d.id WHERE d.family=? AND d.version=?""",
        (family, version),
    ).fetchone()
    if row is None:
        raise ResearchError("Dataset version is not registered")
    return dict(row)


def register(db, value):
    reg = parse(Registration, value)
    if reg.source == "sanitized" and (not reg.approval_id or reg.purpose == "capacity"):
        raise ResearchError("Sanitized research input requires custodian approval")
    try:
        key = db.execute(
            "INSERT INTO datasets(family,version,contract,purpose) VALUES (?,?,?,?)",
            (reg.family, reg.version, reg.contract, reg.purpose),
        ).lastrowid
        db.execute("INSERT INTO provenance VALUES (?,?,?,?,?)",
                   (key, reg.source, reg.source_id, reg.approval_id, reg.policy_hash))
    except sqlite3.IntegrityError:
        raise ResearchError("Dataset version already registered") from None
    return dataset(db, reg.family, reg.version)


def _sample(value, family):
    sample = parse(Sample, value)
    allowed = set(COVERAGE[family]) | EXCLUSIONS
    if family == "SG-Lifecycle":
        allowed |= {"unknown", "blocked"}
    if sample.annotation.label not in allowed:
        raise ResearchError("Annotation label is outside the dataset contract")
    expected = {
        "SG-Detection": ("features",),
        "SG-History": ("history",),
        "SG-Lifecycle": ("lifecycle",),
    }
    supplied = tuple(key for key in ("features", "history", "lifecycle") if getattr(sample, key) is not None)
    required = expected[family]
    if supplied != required and not (
        family == "SG-Detection" and not supplied and sample.annotation.label in EXCLUSIONS
    ):
        raise ResearchError("Sample fields do not match the dataset family")
    if sample.history:
        if sample.annotation.label == "exposed" and sample.history.scope == "clean":
            raise ResearchError("An exposure requires a history location scope")
        if sample.annotation.label == "clean" and sample.history.scope != "clean":
            raise ResearchError("A clean control requires the clean scope")
    vector = validate_vector(sample.features.values) if sample.features else None
    return sample, vector


def import_samples(db, family, version, values):
    data = dataset(db, family, version)
    if data["checksum"]:
        raise ResearchError("Dataset is already imported; register a new version")
    if not isinstance(values, list) or not values:
        raise ResearchError("Import requires a non-empty array of samples")
    key = data["id"]
    parsed = []
    for index, value in enumerate(values, 1):
        try:
            parsed.append(_sample(value, family))
        except ResearchError as error:
            raise ResearchError(f"Import row {index}: {error}") from None
    parsed.sort(key=lambda item: item[0].id)
    records = [sample.model_dump() for sample, _ in parsed]
    for record, (_, vector) in zip(records, parsed, strict=True):
        if vector is not None:
            record["features"]["values"] = vector
    manifest = {field: data[field] for field in MANIFEST_FIELDS}
    checksum = digest({"dataset": manifest, "samples": records})
    db.execute("SAVEPOINT ingest_samples")
    try:
        db.executemany("INSERT INTO repository_groups VALUES (?,?)",
                       [(key, group) for group in sorted({s.repo_group for s, _ in parsed})])
        db.executemany("INSERT INTO samples VALUES (?,?,?,?,?,?,?,?)", [
            (key, s.id, s.repo_group, s.credential_id, s.credential_family, s.fixture_family, s.location_id, s.category)
            for s, _ in parsed
        ])
        db.executemany("INSERT INTO annotations VALUES (?,?,?,?)", [
            (key, s.id, s.annotation.reviewer_id, s.annotation.label) for s, _ in parsed
        ])
        db.executemany("INSERT INTO feature_vectors VALUES (?,?,?,?,?)", [
            (key, s.id, s.features.schema_version, s.features.extractor_hash, canonical(vector))
            for s, vector in parsed if s.features
        ])
        db.executemany("INSERT INTO history_scenarios VALUES (?,?,?,?,?)", [
            (key, s.id, s.history.commit_oid, s.history.line, s.history.scope) for s, _ in parsed if s.history
        ])
        db.executemany("INSERT INTO lifecycle_scenarios VALUES (?,?,?,?)", [
            (key, s.id, s.lifecycle.issuer_group, s.lifecycle.expected_rotation) for s, _ in parsed if s.lifecycle
        ])
        db.execute("INSERT INTO imports VALUES (?,?,?,?)", (key, checksum, len(records), utc_now()))
    except sqlite3.IntegrityError:
        db.execute("ROLLBACK TO ingest_samples")
        db.execute("RELEASE ingest_samples")
        raise ResearchError("Import rejected: duplicate sample identity or occurrence") from None
    db.execute("RELEASE ingest_samples")
    return validate(db, family, version)


def verify_checksum(db, data):
    rows = db.execute(
        """SELECT s.*, a.reviewer_id,a.label,f.schema_version,f.extractor_hash,f.vector,
                  h.commit_oid,h.line,h.scope,l.issuer_group,l.expected_rotation
           FROM samples s JOIN annotations a ON (a.dataset_id,a.sample_id)=(s.dataset_id,s.id)
           LEFT JOIN feature_vectors f ON (f.dataset_id,f.sample_id)=(s.dataset_id,s.id)
           LEFT JOIN history_scenarios h ON (h.dataset_id,h.sample_id)=(s.dataset_id,s.id)
           LEFT JOIN lifecycle_scenarios l ON (l.dataset_id,l.sample_id)=(s.dataset_id,s.id)
           WHERE s.dataset_id=? ORDER BY s.id""", (data["id"],)
    )
    records = []
    for row in rows:
        item = {key: row[key] for key in SAMPLE_FIELDS}
        item["annotation"] = {key: row[key] for key in ("reviewer_id", "label")}
        item["features"] = (
            {"schema_version": row["schema_version"], "extractor_hash": row["extractor_hash"],
             "values": json.loads(row["vector"])} if row["vector"] is not None else None
        )
        item["history"] = ({key: row[key] for key in ("commit_oid", "line", "scope")}
                           if row["commit_oid"] else None)
        item["lifecycle"] = ({key: row[key] for key in ("issuer_group", "expected_rotation")}
                             if row["issuer_group"] else None)
        records.append(item)
    manifest = {key: data[key] for key in MANIFEST_FIELDS}
    if digest({"dataset": manifest, "samples": records}) != data["checksum"]:
        raise ResearchError("Dataset content checksum mismatch")


def validate(db, family, version, *, verify=False):
    data = dataset(db, family, version)
    labels = Counter(dict(db.execute(
        "SELECT label,count(*) FROM annotations WHERE dataset_id=? GROUP BY label", (data["id"],)
    ).fetchall()))
    count = db.execute("SELECT count(*) FROM samples WHERE dataset_id=?", (data["id"],)).fetchone()[0]
    if data["checksum"] and (count != data["sample_count"] or sum(labels.values()) != count):
        raise ResearchError("Dataset integrity check failed")
    if verify and data["checksum"]:
        verify_checksum(db, data)
    return {
        **data, "status": "imported" if data["checksum"] else "registered",
        "labels": dict(sorted(labels.items())),
        "excluded": sum(labels[label] for label in EXCLUSIONS),
        "repository_groups": db.execute(
            "SELECT count(*) FROM repository_groups WHERE dataset_id=?", (data["id"],)
        ).fetchone()[0],
        "distinct_credentials": db.execute(
            "SELECT count(DISTINCT credential_id) FROM samples WHERE dataset_id=?", (data["id"],)
        ).fetchone()[0],
        "missing_required_labels": [label for label in COVERAGE[family] if not labels[label]],
    }
