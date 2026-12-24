"""Sources, intended roles, and structural checks for detection candidates."""

from base64 import b64decode, b64encode
from pathlib import Path
import re
import string
from urllib.parse import urlsplit
from uuid import UUID

from backend.ml import detector

from . import features
from .contracts import digest
from .corpus_identity import CATEGORIES, identity, rng_for, sample, source_digest
from .db import ResearchError

SYNTAX = (
    ("Python", "py", '{name} = "{value}"'),
    ("JavaScript", "js", 'const {name} = "{value}";'),
    ("Go", "go", 'var {name} = "{value}"'),
    ("Ruby", "rb", '{name} = "{value}"'),
    ("Shell", "sh", 'export {name}=\'{value}\''),
    ("JSON", "json", '"{name}": "{value}"'),
    ("YAML", "yml", '{name}: "{value}"'),
    ("TOML", "toml", '{name} = "{value}"'),
    ("INI", "ini", '{name} = {value}'),
    ("Markdown", "md", '* {name}: `{value}`'),
)
CONTEXTS = {
    "assignment": ("src", ("setting", "api_key", "session_id")),
    "documentation": ("docs", ("example", "access_token", "connection")),
    "test": ("tests", ("fixture", "client_secret", "payload")),
    "configuration": ("config", ("password", "channel", "credential")),
    "deployment": ("deploy", ("secret", "version", "resource")),
}
NEGATIVES = ("uuid", "checksum", "random_identifier", "documentation_example",
             "test_placeholder", "environment_reference", "content_hash",
             "benign_encoded", "high_entropy_nonsecret")
MODULES = ("service", "worker", "client", "gateway")
ALNUM = string.ascii_letters + string.digits


def characters(rng, alphabet, length):
    return "".join(rng.choices(alphabet, k=length))


def synthetic_value(rng, category):
    payload = characters(rng, ALNUM, rng.choice((14, 19, 25, 32, 41, 56)))
    if category == "provider_token":
        return rng.choice(("sgsim_app_", "sgsim_session_", "sgsim_edge_")) + payload, False
    if category == "database":
        host = rng.choice(("warehouse.invalid", "ledger.invalid", "queue.invalid"))
        return f"postgresql://fixture:{payload}@{host}/sandbox", False
    if category == "password":
        return rng.choice(("fixture-", "local~", "sample.")) + payload + rng.choice(("!", "_", "%")), False
    if category == "key_material":
        return b64encode(("SG-INERT:" + payload).encode("ascii")).decode("ascii"), True
    return rng.choice(("sgsim-", "fixture.", "local_")) + payload, False


def benign_value(rng, kind):
    if kind == "uuid":
        return str(UUID(int=rng.getrandbits(128), version=4)), False
    if kind in {"checksum", "content_hash"}:
        result = digest(["benign content", rng.getrandbits(128)])
        return (result[:rng.choice((16, 32, 40, 64))] if kind == "checksum" else f"sha256:{result}"), False
    if kind == "benign_encoded":
        content = "PUBLIC-DATA:" + characters(rng, ALNUM, rng.choice((12, 28, 42, 64)))
        return b64encode(content.encode("ascii")).decode("ascii"), True
    if kind == "environment_reference":
        return "${" + rng.choice(("APP_TOKEN_", "SERVICE_KEY_", "BUILD_VAR_")) + characters(
            rng, string.ascii_uppercase, 12) + "}", False
    if kind == "test_placeholder":
        return rng.choice(("TEST_ONLY_", "example-", "not-set-")) + characters(rng, ALNUM, rng.choice((9, 16, 30))), False
    if kind == "documentation_example":
        return rng.choice(("example-id-", "guide-", "demo.")) + characters(rng, ALNUM, rng.choice((12, 22, 37))), False
    if kind == "random_identifier":
        return rng.choice(("req_", "job-", "asset.")) + characters(rng, ALNUM, rng.choice((11, 20, 39))), False
    return characters(rng, ALNUM + "_-", rng.choice((16, 22, 32, 48, 64, 80))), False


def observable(token, path, line, encoded):
    return dict(zip(features.FEATURE_NAMES, features.extract_vector(token, path, line, encoded=encoded), strict=True))


def verify_source(token, path, line, encoded, category, role, negative_kind):
    if line.count(token) != 1 or not path or any(c.isspace() for c in token):
        raise ResearchError("Invalid detection source occurrence")
    if role == "issuer_fixture" or negative_kind == "unissued_lookalike":
        valid = {
            "provider_token": lambda: token.startswith(("sgsim_app_", "sgsim_session_", "sgsim_edge_")),
            "database": lambda: (urlsplit(token).hostname or "").endswith(".invalid"),
            "password": lambda: token.startswith(("fixture-", "local~", "sample.")),
            "key_material": lambda: encoded and b64decode(token, validate=True).startswith(b"SG-INERT:"),
            "generic": lambda: token.startswith(("sgsim-", "fixture.", "local_")),
        }
        if not valid[category]():
            raise ResearchError("Synthetic credential escapes its inert namespace")
    if negative_kind == "benign_encoded" and not b64decode(token, validate=True).startswith(b"PUBLIC-DATA:"):
        raise ResearchError("Invalid public encoded control")
    if negative_kind == "uuid" and UUID(token).version != 4:
        raise ResearchError("Invalid UUID control")
    if negative_kind == "environment_reference" and not re.fullmatch(r"\$\{[A-Z_]+\}", token):
        raise ResearchError("Invalid variable reference control")


def generate_detection(per_family=200):
    if per_family < 5 or per_family % 5:
        raise ResearchError("Detection family size must be a positive multiple of five")
    rows, evidence, tokens = [], [], set()
    extractor_hash = source_digest((Path(features.__file__), Path(detector.__file__)))
    mirrored_count = per_family * 3 // 10
    for language, extension, template in SYNTAX:
        for context, (directory, names) in CONTEXTS.items():
            family = (language, context)
            for index in range(per_family):
                fixture = (family, index)
                pair_index = index % mirrored_count
                layout = rng_for("detection layout", family, pair_index)
                category = CATEGORIES[pair_index % len(CATEGORIES)]
                name = layout.choice(names)
                module = layout.choice(MODULES)
                path = f"{directory}/{module}.{extension}"
                suffix = layout.choice(("", " ", "  "))
                rng = rng_for("detection value", fixture)
                positive = index < mirrored_count
                role = "issuer_fixture" if positive else "public_data"
                negative_kind = None
                if index < 2 * mirrored_count:
                    # Draw matching formats and lengths from the same recipe for both roles.
                    recipe = rng_for("detection recipe", family, pair_index)
                    token, encoded = synthetic_value(recipe, category)
                    if not positive:
                        positions = [p for p, c in enumerate(token) if c in ALNUM]
                        if category == "database":
                            positions = range(token.index("//fixture:") + len("//fixture:"), token.index("@"))
                        elif category == "key_material":
                            raw = b64decode(token).decode("ascii")
                            token = b64encode((raw[:-8] + characters(rng, ALNUM, 8)).encode("ascii")).decode("ascii")
                            positions = []
                        else:
                            positions = positions[-8:]
                        token_chars = list(token)
                        for position in positions:
                            token_chars[position] = rng.choice(ALNUM)
                        token = "".join(token_chars)
                        negative_kind = "unissued_lookalike"
                else:
                    negative_kind = NEGATIVES[(index + SYNTAX.index((language, extension, template))) % len(NEGATIVES)]
                    token, encoded = benign_value(rng, negative_kind)
                    category = "other"
                line = template.format(name=name, value=token) + suffix
                verify_source(token, path, line, encoded, category, role, negative_kind)
                token_hash = digest(token)
                if token_hash in tokens:
                    raise ResearchError("Duplicate generated detection value")
                tokens.add(token_hash)
                label = {"issuer_fixture": "positive", "public_data": "negative"}[role]
                row = sample("detection", fixture, fixture, (family, pair_index % 4), family, category, label)
                values = observable(token, path, line, encoded)
                row["features"] = {"schema_version": features.VERSION, "extractor_hash": extractor_hash, "values": values}
                # Extension + context + value grammar + exact length, independent of label and extractor.
                grammar = category if category != "other" else negative_kind
                shape = identity("detection shape", family, grammar, name, len(token))
                rows.append(row)
                evidence.append({"id": row["id"], "source_role": role, "negative_kind": negative_kind,
                                 "generation_family": row["fixture_family"], "scenario_family": context,
                                 "near_duplicate_group": shape, "language": language, "extension": extension,
                                 "path": path, "assignment_name": name, "prefix_bucket": digest(token[:3]),
                                 "encoded": encoded})
    return rows, evidence
