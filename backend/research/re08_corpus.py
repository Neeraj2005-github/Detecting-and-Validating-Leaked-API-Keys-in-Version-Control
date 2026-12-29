"""Locally authored, versioned synthetic holdout recipes. No external credentials."""

from base64 import b64encode
from collections import Counter
from pathlib import Path
import random
import re
import string

from backend.ml import detector
from backend.services.lifecycle_evidence import Incident

from . import features
from .contracts import digest
from .corpus_detection_v2 import generate_detection_v2
from .corpus_history import git
from .corpus_identity import identity, sample, source_digest

SEED = 13708
CANDIDATE_FAMILIES = (
    ("regional-session", "provider_token"), ("repository-bot", "provider_token"),
    ("redis-bridge", "database"), ("postgres-bridge", "database"),
    ("device-passphrase", "password"), ("bootstrap-signature", "key_material"),
    ("broker-material", "generic"), ("opaque-service", "generic"),
)
CONTEXTS = (
    ("engine/forwarding.conf", 'relay.set("{name}", "{value}")'),
    ("config/worker.toml", '{name} = "{value}" # primary worker'),
    ("drivers/cell.rb", 'setup_route {name}: "{value}"'),
    ("release/launch.ps1", '$Profile.{name} = "{value}"'),
    ("controller/tier.scala", 'val {name} = route("{value}")'),
    ("ops/edge.yaml", '    {name}: "{value}" # local zone'),
    ("schemas/agent.xml", '<setting field="{name}" content="{value}" />'),
    ("bin/recipe.sh", 'export {name}="{value}" # provisioning'),
    ("compat/agent.go", 'registrar.Set("{name}", "{value}")'),
    ("crates/agent.rs", 'let {name} = Some("{value}");'),
    ("tooling/harness.py", 'records["{name}"] = "{value}"'),
    ("charts/cells.json", '    "{name}": "{value}",'),
    ("docs/routes.txt", 'Registry snapshot {name} -> {value}'),
    ("qa/fixture.ini", '{name}="{value}" # staging image'),
)
HISTORY_FAMILIES = ("current", "removed", "branch", "tag", "renamed", "repeated", "clean", "lookalike")
LIFECYCLE_FAMILIES = ("complete", "original-active", "replacement-expired", "unrelated-replacement", "owner-mismatch",
                      "consumer-missing", "receipt-missing", "stale", "conflict", "issuer-outage", "unknown",
                      "blocked", "unsupported", "withdrawal", "neutral-update", "migration-recovery")


def rng(*parts):
    return random.Random(int(digest([SEED, *parts]), 16))


def chars(generator, length, alphabet=string.ascii_letters + string.digits):
    return "".join(generator.choices(alphabet, k=length))


def token_for(family, generator, positive, index):
    public = not positive and index % 3 != 0
    value = chars(generator, (23, 37, 49)[index % 3])
    if public:
        return (("build_", "ref-", "artifact.")[index % 3] + value), False
    if family == "regional-session":
        return "glpat-" + chars(generator, 20), False
    if family == "repository-bot":
        return "ghp_" + chars(generator, 36), False
    if family in {"redis-bridge", "postgres-bridge"}:
        scheme = "redis" if family == "redis-bridge" else "postgresql"
        return f"{scheme}://fixture:{value}@sealed-do-not-resolve.invalid:7642/lab", False
    if family == "bootstrap-signature":
        return b64encode(("INERT RE08 SIGNATURE ENVELOPE::" + value).encode()).decode(), True
    return value + "!~" if family == "device-passphrase" else "sealedLab-" + value, False


def template_key(line, token):
    return " ".join(line.replace(token, "<VALUE>").split()).casefold()


def shape_key(line, token):
    return re.sub(r"[a-z_][a-z_0-9]*", "v", template_key(line, token))


def candidate_packet():
    archived_tokens, archived_observations, archived_templates, archived_shapes = set(), set(), set(), set()

    def development(token, path, line, encoded):
        archived_tokens.add(digest(token))
        archived_observations.add(digest([token, path, line, encoded]))
        archived_templates.add(template_key(line, token))
        archived_shapes.add(shape_key(line, token))

    development_rows, _ = generate_detection_v2("expanded", observe=development)
    archived_vectors = {digest(row["features"]["values"]) for row in development_rows}
    inputs, labels, rows = [], [], []
    signatures, overlaps = set(), Counter()
    extractor = source_digest([Path(features.__file__), Path(detector.__file__)])
    for family_i, (family, category) in enumerate(CANDIDATE_FAMILIES):
        for context_i, (path, format_line) in enumerate(CONTEXTS):
            group = (family, context_i)
            for index in range(20):
                generator = rng("candidate", *group, index)
                positive = (index * 7 + family_i + context_i) % 20 < 8
                token, encoded = token_for(family, generator, positive, index)
                name = ("relay_passphrase", "dispatch_key", "gateway_ref", "worker_value", "cluster_label")[index % 5]
                line = format_line.format(name=name, value=token)
                vector = features.extract_vector(token, path, line, encoded=encoded)
                values = dict(zip(detector.FEATURE_NAMES, vector, strict=True))
                signature = digest(token)
                observation = digest([token, path, line, encoded])
                overlap = {"token": signature in archived_tokens or signature in signatures,
                           "observation": observation in archived_observations,
                           "exact_vector": digest(values) in archived_vectors,
                           "normalized_template": template_key(line, token) in archived_templates,
                           "normalized_shape": shape_key(line, token) in archived_shapes}
                overlaps.update(key for key, seen in overlap.items() if seen)
                if any(overlap[key] for key in ("token", "observation", "exact_vector", "normalized_template")):
                    overlaps["excluded"] += 1
                    continue
                signatures.add(signature)
                label = "positive" if positive else "negative"
                row = sample("re08-candidate", (group, index), (group, index), group, group, category, label)
                row["features"] = {"schema_version": 1, "extractor_hash": extractor, "values": values}
                keep = not (detector._literal_suppression_reason(token, path, line)
                            or detector._heuristic_false_positive(token, path, line))
                inputs.append({"id": row["id"], "vector": vector, "rule_retained": keep})
                labels.append({"id": row["id"], "category": category, "family": family, "group": row["fixture_family"],
                               "expected": label, "kind": "issuer_fixture" if positive else
                               ("unissued_lookalike" if index % 3 == 0 else "public_identifier"),
                               "source_digest": observation, "token_digest": signature,
                               "template_digest": digest(template_key(line, token)), "partition": "sealed_same_team_holdout_v1"})
                rows.append(row)
    return rows, inputs, labels, {"attempted": 2240, "included": len(rows), "development_rows": len(development_rows),
                                  "overlaps": dict(overlaps), "coverage": dict(Counter(row["expected"] for row in labels))}


def history_fixture(root, family, number):
    name = f"g-{HISTORY_FAMILIES.index(family):02}-{number:02}"
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-q", "--template=", "--object-format=sha1", "--initial-branch=main")
    token = "ghp_" + chars(rng("git", name), 36)
    public = "asset_" + chars(rng("public", name), 28)
    key_file = "services/relay.conf"
    public_file = "meta/build.conf"
    asset = (f'api_token="{token}"\n'.encode(), True)
    control = (f'public_asset="{public}"\n'.encode(), False)
    phases = []
    if family == "current":
        phases = [("main", {public_file: control}), ("main", {key_file: asset})]
    elif family in {"removed", "renamed", "repeated"}:
        action = {"removed": {key_file: None}, "renamed": {key_file: None, "bridge/current.conf": asset},
                  "repeated": {"secondary/relay.conf": asset}}[family]
        phases = [("main", {public_file: control, key_file: asset}), ("main", action)]
    elif family in {"branch", "tag"}:
        phases = [("main", {public_file: control}), ("aside" if family == "branch" else "tag", {key_file: asset})]
    elif family == "lookalike":
        phases = [("main", {public_file: control}), ("main", {key_file: (asset[0], False)})]
    else:
        phases = [("main", {public_file: control}), ("main", {"docs/provision.txt": (b"Local fixture notes.\n", False)})]
    data, authored, checkout = bytearray(), [], {}
    for index, (branch, changes) in enumerate(phases, 1):
        message = f"Sealed test {name} revision {index}\n".encode()
        ref = "refs/tags/archive" if branch == "tag" else f"refs/heads/{branch}"
        data.extend((f"commit {ref}\nmark :{index}\n"
                     f"committer SecretGuard <fixtures@example.invalid> {1796500000+index} +0000\n"
                     f"data {len(message)}\n").encode() + message)
        if index > 1:
            data.extend(f"from :{index-1}\n".encode())
        for path, entry in changes.items():
            if entry is None:
                data.extend(f"D {path}\n".encode())
                if branch == "main":
                    checkout.pop(path)
            else:
                body, positive = entry
                data.extend(f"M 100644 inline {path}\ndata {len(body)}\n".encode() + body + b"\n")
                authored.append((index, path, positive, digest(body.hex())))
                if branch == "main":
                    checkout[path] = entry
        data.extend(b"\n")
    marks = repo / ".git" / "re08-marks"
    git(repo, "fast-import", "--quiet", f"--export-marks={marks}", payload=bytes(data))
    refs = {int(mark[1:]): value for mark, value in (row.split() for row in marks.read_text().splitlines())}
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "read-tree", "HEAD")
    reachable = set(git(repo, "rev-list", "--all", "HEAD").splitlines())
    for path, (body, _) in checkout.items():
        if digest(git(repo, "show", f"{head}:{path}").encode().hex()) != digest(body.hex()):
            raise ValueError("Authored HEAD content does not match Git")
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    for mark, path, _, expected in authored:
        if refs[mark] not in reachable or digest(git(repo, "show", f"{refs[mark]}:{path}").encode().hex()) != expected:
            raise ValueError("Authored history content or reachability does not match Git")
    def evidence(surface, commit, path, exposed):
        return {"surface": surface, "commit": commit, "path": path, "line": 1, "positive": exposed,
                "credential_id": identity("re08 history value", name) if exposed else None}
    slots = [evidence("history", refs[mark], path, positive) for mark, path, positive, _ in authored]
    slots += [evidence("current", head, path, positive) for path, (_, positive) in checkout.items()]
    repo_id = identity("re08 fixture", name)
    rows = []
    for slot in slots:
        positives = slot["positive"]
        scope = "clean" if not positives else "head" if slot["surface"] == "current" else (
            family if family in {"branch", "tag"} else "deleted")
        row = sample("re08-git", (name, slot["surface"], slot["commit"], slot["path"]),
                     slot["credential_id"] or (name, slot["path"]), name, family, "provider_token" if positives else "other",
                     "exposed" if positives else "clean")
        row["history"] = {"commit_oid": slot["commit"], "line": 1, "scope": scope}
        slot["id"] = row["id"]
        rows.append(row)
    public_record = {"id": repo_id, "path": name, "head": head, "commits": sorted(reachable),
                     "files": {path: digest(body.hex()) for path, (body, _) in checkout.items()}}
    return rows, public_record, {"id": repo_id, "family": family, "slots": slots}


def lifecycle_packet():
    rows, streams, truth = [], [], []
    for family in LIFECYCLE_FAMILIES:
        for number in range(20):
            key = (family, number)
            row = sample("re08-lifecycle", key, key, key, family, "generic", "inactive")
            incident = Incident(finding=row["id"], original=row["credential_id"],
                                owner=identity("re08 owner", key), replacement=identity("re08 successor", key))
            clock = 1000 + number * 100
            inactive = ("REVOKED", "EXPIRED", "INVALID")[number % 3]
            state = inactive if family in {"complete", "neutral-update"} else "REVOKED"
            current = state
            original_source = "issuer"
            complete = family in {"complete", "withdrawal", "neutral-update"}
            applicable = family not in {"unknown", "unsupported"}
            if family == "original-active":
                current = state = "ACTIVE"
            elif family in {"issuer-outage", "unknown", "blocked", "unsupported"}:
                current = state = {"blocked": "BLOCKED", "unsupported": "UNSUPPORTED"}.get(family, "UNKNOWN")
                original_source = {"blocked": "authorization_boundary", "unsupported": "validator_router",
                                   "issuer-outage": "issuer_gateway", "unknown": "issuer"}[family]
            elif family in {"stale", "conflict"}:
                current = "UNKNOWN"
            observed = clock - 301 - number if family == "stale" else clock - (number % 7)
            initial = []
            def event(source, kind, value, effective=None, *, replacement=None, owner=None):
                time = observed if effective is None else effective
                return {"source": source, "kind": kind, "value": value, "effective": time,
                        "event_id": identity("re08 observation", key, source, kind, value, time),
                        "replacement": replacement, "replacement_owner": owner}
            initial.extend((event("git_attestor", "history", "searched"), event("git_attestor", "source_presence", "removed")))
            if family != "issuer-outage" or number % 2:
                initial.append(event(original_source, "original_state", state))
            if family in {"blocked", "unsupported"}:
                initial.append(event("policy_authority", "scope", "denied" if family == "blocked" else "unsupported"))
            else:
                replacement = incident.replacement if family != "unrelated-replacement" else identity("re08 unrelated", key)
                initial.append(event("issuer", "lineage", "linked", replacement=replacement))
                initial.append(event("issuer", "replacement_state", "EXPIRED" if family == "replacement-expired" else "ACTIVE",
                                     replacement=replacement))
                initial.append(event("owner_registry", "ownership", "mismatch" if family == "owner-mismatch" else "match",
                                     replacement=replacement, owner=incident.owner if family != "owner-mismatch" else identity("re08 outside", key)))
                if family not in {"consumer-missing", "migration-recovery"}:
                    initial.append(event("consumer_attestor", "migration", "confirmed", replacement=replacement))
                if family != "receipt-missing":
                    initial.append(event("audit_service", "receipt", "bound", replacement=replacement))
                if family == "conflict":
                    initial.append(event("issuer_replica", "original_state", "ACTIVE"))
            rng("evidence order", key).shuffle(initial)
            agenda = [{"at": clock, "incoming": initial}]
            target = [{"validity": current, "decision": "complete" if complete else "hold" if applicable else "not_applicable"}]
            if family == "withdrawal":
                agenda.append({"at": clock+9, "incoming": [event("policy_authority", "scope", "withdrawn", clock+7)]})
                target.append({"validity": "UNSUPPORTED", "decision": "hold"})
            elif family == "neutral-update":
                agenda.append({"at": clock+9, "incoming": [event("issuer", "original_state", state, clock+5)]})
                target.append({"validity": current, "decision": "complete"})
            elif family == "migration-recovery":
                agenda.append({"at": clock+9, "incoming": [event("consumer_attestor", "migration", "confirmed", clock+5,
                                                                 replacement=incident.replacement)]})
                target.append({"validity": current, "decision": "complete"})
            label = {"ACTIVE": "active", "UNKNOWN": "unknown", "UNSUPPORTED": "unknown", "BLOCKED": "blocked"}.get(current, "inactive")
            row["annotation"]["label"] = label
            row["lifecycle"] = {"issuer_group": identity("re08 issuer family", family, number % 4), "expected_rotation": target[0]["decision"]}
            streams.append({"incident": incident.model_dump(), "checkpoints": agenda})
            truth.append({"id": row["id"], "family": family, "group": row["fixture_family"], "checkpoints": target})
            rows.append(row)
    return rows, streams, truth
