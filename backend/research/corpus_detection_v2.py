"""Version-two source recipes and label-independent feature lineage."""

from base64 import b64decode, b64encode
from pathlib import Path

from backend.ml import detector

from . import features
from .contracts import digest
from .corpus_detection import (
    ALNUM, CONTEXTS, MODULES, NEGATIVES, SYNTAX, benign_value, characters,
    observable, synthetic_value, verify_source,
)
from .corpus_identity import identity, rng_for, sample, source_digest
from .db import ResearchError

V2_SYNTAX = SYNTAX + (
    ("Environment", "env", '{name}="{value}"'),
    ("XML", "xml", '<entry name="{name}">{value}</entry>'),
    ("Properties", "properties", '{name}={value}'),
    ("Java", "java", 'String {name} = "{value}";'),
    ("TypeScript", "ts", 'const {name}: string = "{value}";'),
    ("CI YAML", "yaml", '  {name}: "{value}"'),
)
CREDENTIALS = (
    ("cloud_representation", "provider_token"), ("api_auth", "provider_token"),
    ("version_control_access", "provider_token"), ("database_connection", "database"),
    ("service_auth", "password"), ("private_key_representation", "key_material"),
    ("generic_application", "generic"), ("transformed_application", "generic"),
)
EXTRA_NEGATIVES = {
    "build_identifier": ("build-", "release_"), "cache_identifier": ("cache:", "kv_"),
    "file_identifier": ("inode-", "blob_"), "example_configuration": ("example-", "default_"),
}
ALL_NEGATIVES = NEGATIVES + tuple(EXTRA_NEGATIVES)


def v2_value(pair, rng, role, subgroup, category):
    recipe = rng_for("v2 source grammar", pair)
    token, encoded = synthetic_value(recipe, category)
    if category == "provider_token":
        token = "sgsim_" + subgroup + "_" + token.rsplit("_", 1)[1]
    if role == "public_data":
        if category == "database":
            start = token.index("//fixture:") + len("//fixture:")
            stop = token.index("@")
            token = token[:start] + characters(rng, ALNUM, stop - start) + token[stop:]
        elif category == "key_material":
            raw = b64decode(token).decode("ascii")
            token = b64encode((raw[:-8] + characters(rng, ALNUM, 8)).encode("ascii")).decode("ascii")
        else:
            positions = [p for p, c in enumerate(token) if c in ALNUM][-8:]
            chars = list(token)
            for position in positions:
                chars[position] = rng.choice(ALNUM)
            token = "".join(chars)
    if subgroup == "transformed_application":
        token = b64encode(("SG-TRANSIENT:" + token).encode("ascii")).decode("ascii")
        encoded = True
    return token, encoded


def verify_v2(token, path, line, encoded, role, subgroup, category, kind):
    if category == "provider_token":
        if not token.startswith(f"sgsim_{subgroup}_"):
            raise ResearchError("Invalid simulator namespace")
        verify_source(token, path, line, encoded, "other", "public_data", None)
    elif subgroup == "transformed_application":
        if not encoded or not b64decode(token, validate=True).startswith(b"SG-TRANSIENT:"):
            raise ResearchError("Invalid inert transformed fixture")
        verify_source(token, path, line, encoded, "other", "public_data", None)
    else:
        verify_source(token, path, line, encoded, category, role, kind)


def generate_detection_v2(profile, *, observe=None):
    rows, evidence, tokens = [], [], set()
    extractor_hash = source_digest((Path(features.__file__), Path(detector.__file__)))
    for syntax_index, (language, extension, template) in enumerate(V2_SYNTAX):
        for context_index, (context, (directory, names)) in enumerate(CONTEXTS.items()):
            family = ("v2", language, context)
            family_number = syntax_index * len(CONTEXTS) + context_index
            per_family = 25 if profile == "pilot" else 125
            pairs = per_family * 3 // 10 + family_number % 2
            for index in range(per_family):
                # Role is authored in a separate pairing schedule, outside observable extraction.
                positive = index < pairs
                matched = index < 2 * pairs
                slot = index % pairs if matched else index
                pair = (family, slot)
                fixture = (profile, family, index)
                rng = rng_for("v2 sample value", fixture)
                layout = rng_for("v2 layout", pair)
                name = layout.choice(names)
                if language == "Environment":
                    name = name.upper()
                path = f"{directory}/{layout.choice(MODULES)}.{extension}"
                if language == "CI YAML":
                    path = f"{directory}/workflows/{layout.choice(MODULES)}.{extension}"
                suffix = layout.choice(("", " ", "  "))
                role = "issuer_fixture" if positive else "public_data"
                subgroup, category = CREDENTIALS[(slot + family_number) % len(CREDENTIALS)] if matched else (None, "other")
                kind = None
                if matched:
                    token, encoded = v2_value((profile, pair), rng, role, subgroup, category)
                    kind = None if positive else "unissued_lookalike"
                else:
                    kind = ALL_NEGATIVES[(index + family_number) % len(ALL_NEGATIVES)]
                    if kind in EXTRA_NEGATIVES:
                        token = rng.choice(EXTRA_NEGATIVES[kind]) + characters(rng, ALNUM, rng.choice((16, 24, 40)))
                        encoded = False
                    else:
                        token, encoded = benign_value(rng, kind)
                line = template.format(name=name, value=token) + suffix
                verify_v2(token, path, line, encoded, role, subgroup, category, kind)
                if observe is not None:
                    observe(token, path, line, encoded)
                token_digest = digest(["v2 source value", token])
                if token_digest in tokens:
                    raise ResearchError("Duplicate generated v2 candidate")
                tokens.add(token_digest)
                values = observable(token, path, line, encoded)
                label = {"issuer_fixture": "positive", "public_data": "negative"}[role]
                row = sample("detection-v2", fixture, fixture, (family, slot % 4), family, category, label)
                row["features"] = {"schema_version": features.VERSION, "extractor_hash": extractor_hash, "values": values}
                closer = identity("v2 mirror", profile, pair) if matched else None
                evidence.append({
                    "id": row["id"], "generation_family": row["fixture_family"], "scenario_family": context,
                    "source_role": role, "negative_kind": kind, "credential_representation": subgroup,
                    "near_duplicate_group": identity("v2 detection shape", family, subgroup or kind, name, len(token)),
                    "paired_template": closer,
                    "parent_sample_id": (identity("detection-v2", "sample", (profile, family, slot))
                                         if matched and not positive else None),
                    "language": language, "extension": extension, "path": path, "assignment_name": name,
                    "prefix_bucket": digest(token[:3]), "encoded": encoded,
                    "feature_lineage": {"observable_digest": digest(["v2 observation", token, path, line, encoded]),
                                        "vector_digest": digest(values), "extractor_hash": extractor_hash},
                })
                rows.append(row)
    return rows, evidence
