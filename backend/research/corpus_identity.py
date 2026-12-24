"""Shared identities for the version-one synthetic corpus recipes."""

import hashlib
import random

from .contracts import digest

SEED = 13703
VERSION = 1
CATEGORIES = ("provider_token", "database", "password", "key_material", "generic")
ORACLE = "synthetic fixture author; structural verification only"


def identity(*parts):
    return "id_" + digest([VERSION, SEED, *parts])[:32]


def rng_for(*parts):
    return random.Random(int(digest([VERSION, SEED, *parts]), 16))


def sample(corpus, location, credential, repo, family, category, label):
    return {
        "id": identity(corpus, "sample", location),
        "location_id": identity(corpus, "location", location),
        "credential_id": identity(corpus, "credential", credential),
        "repo_group": identity(corpus, "repo", repo),
        "credential_family": identity(corpus, "credential family", family),
        "fixture_family": identity(corpus, "fixture family", family),
        "category": category,
        "annotation": {"reviewer_id": identity(ORACLE), "label": label},
    }


def source_digest(paths):
    return digest({
        path.name: hashlib.sha256(path.read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()
        for path in paths
    })
