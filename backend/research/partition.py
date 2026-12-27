"""Frozen group-disjoint splits and a development-only training gate."""

from collections import Counter, defaultdict
import random

from .contracts import COVERAGE, EXCLUSIONS, digest
from .db import ResearchError
from .ingest import dataset, validate

PARTITIONS = ("train", "validation", "test")
ALGORITHM = "component-stratified-v1"
DEVELOPMENT_ALGORITHM = "development-component-re04-v1"
DEVELOPMENT_PARTITIONS = ("train", "validation")
GROUP_FIELDS = ("repo_group", "credential_id", "credential_family", "fixture_family", "issuer_group")


def _components(rows, group_fields=GROUP_FIELDS):
    parent = list(range(len(rows)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    seen = {}
    for index, row in enumerate(rows):
        for field in group_fields:
            if row[field] is not None:
                previous = seen.setdefault((field, row[field]), index)
                parent[root(index)] = root(previous)
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        groups[root(index)].append(row)
    return sorted(groups.values(), key=lambda group: group[0]["id"])


def _allocate(groups, required, seed):
    random.Random(seed).shuffle(groups)
    pools = {label: [] for label in required}
    mixed, remaining = [], []
    for group in groups:
        present = {row["label"] for row in group} & set(required)
        if len(present) == len(required):
            mixed.append(group)
        elif present:
            pools[present.pop()].append(group)
        else:
            remaining.append(group)
    plan = {partition: [] for partition in PARTITIONS}
    for partition in PARTITIONS:
        if mixed:
            plan[partition].append(mixed.pop())
        elif all(pools[label] for label in required):
            plan[partition].extend(pools[label].pop() for label in required)
        else:
            raise ResearchError("Independent components cannot provide both required labels in each partition")
    remaining.extend(mixed)
    for group_pool in pools.values():
        remaining.extend(group_pool)
    weights = {"train": 3, "validation": 1, "test": 1}
    sizes = {part: sum(len(group) for group in current) for part, current in plan.items()}
    for group in remaining:
        part = min(PARTITIONS, key=lambda part: sizes[part] / weights[part])
        plan[part].append(group)
        sizes[part] += len(group)
    return {row["id"]: part for part, groups in plan.items() for group in groups for row in group}


def freeze(db, family, version, split_version, seed, assignments=None, *, development_groups=None):
    data = validate(db, family, version, verify=True)
    if (type(split_version) is not int or not 1 <= split_version <= 2147483647
            or type(seed) is not int or not 0 <= seed <= 2147483647):
        raise ResearchError("Invalid split version or seed")
    if not data["checksum"] or data["purpose"] != "research" or data["missing_required_labels"]:
        raise ResearchError("Only imported research data with required labels can be frozen")
    if db.execute("SELECT 1 FROM splits WHERE dataset_id=? AND version=?", (data["id"], split_version)).fetchone():
        raise ResearchError("Split version already frozen")
    rows = db.execute(
        """SELECT s.*, a.label, l.issuer_group, f.vector FROM samples s
           JOIN annotations a ON (a.dataset_id,a.sample_id)=(s.dataset_id,s.id)
           LEFT JOIN lifecycle_scenarios l ON (l.dataset_id,l.sample_id)=(s.dataset_id,s.id)
           LEFT JOIN feature_vectors f ON (f.dataset_id,f.sample_id)=(s.dataset_id,s.id)
           WHERE s.dataset_id=? ORDER BY s.id""", (data["id"],),
    ).fetchall()
    scope = DEVELOPMENT_PARTITIONS if development_groups is not None else PARTITIONS
    if development_groups is None:
        groups = _components(rows)
    else:
        if set(development_groups) != {row["id"] for row in rows} or assignments is None:
            raise ResearchError("Development freeze requires validated related groups and explicit membership")
        extended = [{**row, "near_duplicate_group": development_groups[row["id"]][0],
                     "paired_template": development_groups[row["id"]][1]} for row in rows]
        groups = _components(extended, GROUP_FIELDS + ("near_duplicate_group", "paired_template", "vector"))
    eligible = {r["id"] for r in rows if r["label"] not in EXCLUSIONS}
    automatic = assignments is None
    if automatic:
        assignments = _allocate(groups, COVERAGE[family], seed)
    elif not isinstance(assignments, dict) or set(assignments) != eligible:
        raise ResearchError("Manual split must cover each eligible sample exactly once")
    members, coverage = [], {part: Counter() for part in scope}
    for group in groups:
        ids = [r["id"] for r in group if r["id"] in eligible]
        if not ids:
            continue
        partitions = [assignments[key] for key in ids]
        if any(part not in scope for part in partitions) or len(set(partitions)) != 1:
            raise ResearchError("Related repository, credential, issuer or fixture groups cross partitions")
        part = partitions[0]
        component = digest([r["id"] for r in group])
        for row in group:
            if row["id"] in eligible:
                coverage[part][row["label"]] += 1
                members.append((row["id"], component, part))
    for part, counts in coverage.items():
        if not all(counts[label] for label in COVERAGE[family]):
            raise ResearchError(f"Partition {part} lacks required class coverage")
    algorithm = (DEVELOPMENT_ALGORITHM if development_groups is not None else
                 ALGORITHM if automatic else "manual-component-audited-v1")
    split_digest = digest([data["checksum"], split_version, algorithm, seed, sorted(members)])
    record = (data["id"], split_version, algorithm, seed, data["checksum"], split_digest)
    member_records = [(data["id"], split_version, *row) for row in members]
    if algorithm == DEVELOPMENT_ALGORITHM:
        _freeze_development_members(db, record, member_records)
    else:
        db.execute("INSERT INTO splits VALUES (?,?,?,?,?,?)", record)
        db.executemany("INSERT INTO split_members VALUES (?,?,?,?,?)", member_records)
    return {"dataset_hash": data["checksum"], "split_hash": split_digest, "version": split_version,
            "algorithm": algorithm, "seed": seed, "counts": {k: dict(v) for k, v in coverage.items()},
            "components": len({row[1] for row in members}), "excluded": data["excluded"]}


def _freeze_development_members(db, record, members):
    # Populate the children and seal with the split header in a single transaction.
    previous = db.execute("PRAGMA defer_foreign_keys").fetchone()[0]
    db.execute("SAVEPOINT development_freeze")
    try:
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS development_split_members_sealed
            BEFORE INSERT ON split_members
            WHEN EXISTS (
                SELECT 1 FROM splits WHERE dataset_id=NEW.dataset_id AND version=NEW.split_version
                    AND algorithm='{DEVELOPMENT_ALGORITHM}'
            )
            BEGIN SELECT RAISE(ABORT, 'development split is sealed'); END""")
        db.execute("PRAGMA defer_foreign_keys=ON")
        db.executemany("INSERT INTO split_members VALUES (?,?,?,?,?)", members)
        db.execute("INSERT INTO splits VALUES (?,?,?,?,?,?)", record)
    except Exception:
        db.execute("ROLLBACK TO development_freeze")
        raise
    finally:
        db.execute("RELEASE development_freeze")
        db.execute(f"PRAGMA defer_foreign_keys={previous}")


def verify_frozen_split(db, data, split_version):
    split = db.execute("SELECT * FROM splits WHERE dataset_id=? AND version=?",
                       (data["id"], split_version)).fetchone()
    if split is None or split["dataset_hash"] != data["checksum"]:
        raise ResearchError("A frozen split for the current dataset hash is required")
    members = [tuple(row) for row in db.execute(
        """SELECT sample_id, component, partition FROM split_members
           WHERE dataset_id=? AND split_version=? ORDER BY sample_id""", (data["id"], split_version)
    )]
    if digest([data["checksum"], split_version, split["algorithm"], split["seed"], members]) != split["digest"]:
        raise ResearchError("Frozen membership checksum mismatch")
    return dict(split)


def require_training_ready(db, family, version, split_version, *, authorized_development=False):
    data = dataset(db, family, version)
    if family != "SG-Detection" or not data["checksum"] or data["purpose"] != "research":
        raise ResearchError("Training requires a research SG-Detection import")
    split = verify_frozen_split(db, data, split_version)
    is_development = split["algorithm"] == DEVELOPMENT_ALGORITHM
    if is_development and not authorized_development:
        raise ResearchError("Development freeze recorded; RE-05 training authorization is pending")
    if is_development and db.execute(
        "SELECT 1 FROM split_members WHERE dataset_id=? AND split_version=? AND partition='test'",
        (data["id"], split_version),
    ).fetchone():
        raise ResearchError("Development training cannot access a split containing acceptance rows")
    counted = {(row["partition"], row["label"]) for row in db.execute(
        """SELECT m.partition,a.label FROM split_members m JOIN annotations a
           ON (a.dataset_id,a.sample_id)=(m.dataset_id,m.sample_id)
           JOIN feature_vectors f ON (f.dataset_id,f.sample_id)=(m.dataset_id,m.sample_id)
           WHERE m.dataset_id=? AND m.split_version=?""", (data["id"], split_version)
    )}
    scope = DEVELOPMENT_PARTITIONS if is_development else PARTITIONS
    if not all((part, label) in counted for part in scope for label in COVERAGE[family]):
        raise ResearchError("Missing labeled features in a required partition")
    return data, split

def development_rows(db, family, version, split_version, partition):
    """Return separate features and labels, exclusively for a development partition."""
    if partition not in {"train", "validation"}:
        raise ResearchError("Development access is limited to train and validation")
    data, _ = require_training_ready(db, family, version, split_version)
    import json

    rows = db.execute(
        """SELECT f.vector,a.label FROM split_members m
           JOIN feature_vectors f ON (f.dataset_id,f.sample_id)=(m.dataset_id,m.sample_id)
           JOIN annotations a ON (a.dataset_id,a.sample_id)=(m.dataset_id,m.sample_id)
           WHERE m.dataset_id=? AND m.split_version=? AND m.partition=? ORDER BY m.sample_id""",
        (data["id"], split_version, partition),
    ).fetchall()
    return [json.loads(row["vector"]) for row in rows], [row["label"] for row in rows]
