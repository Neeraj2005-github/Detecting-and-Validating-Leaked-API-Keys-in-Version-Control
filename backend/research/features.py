"""Numeric-only registry for the existing detector feature extractor."""

from math import isfinite, ulp

from backend.ml.detector import (
    FEATURE_NAMES, NEGATIVE_KEYWORDS, POSITIVE_KEYWORDS, extract_14_features,
)
from .db import ResearchError

VERSION = 1
# Definition, upper bound, integer-valued.
DEFINITIONS = (
    ("Base-2 Shannon entropy of token characters.", 21, False),
    ("Entropy divided by log2 of the observed alphabet, or zero for one symbol.", 1, False),
    ("Token character count.", 2147483647, True),
    ("Fraction of digit characters.", 1, False),
    ("Fraction of uppercase characters.", 1, False),
    ("Fraction of lowercase characters.", 1, False),
    ("Fraction of non-alphanumeric characters.", 1, False),
    ("Fraction of adjacent character pairs that differ.", 1, False),
    ("Distinct positive keywords present in the token-centered context window.", len(POSITIVE_KEYWORDS), True),
    ("Distinct negative keywords present in the token-centered context window.", len(NEGATIVE_KEYWORDS), True),
    ("Path risk: 0.15 for test/doc paths, 1 for config paths, 0.5 otherwise.", 1, False),
    ("One if candidate provenance indicates base64, otherwise zero.", 1, True),
    ("One if the line contains an equals sign or colon, otherwise zero.", 1, True),
    ("Context line character count.", 2147483647, True),
)


def registry():
    return [
        {"name": name, "definition": description, "type": "integer" if integer else "float",
         "minimum": 0, "maximum": maximum, "missing": "reject",
         "extractor": "backend.ml.detector.extract_14_features", "version": VERSION}
        for name, (description, maximum, integer) in zip(FEATURE_NAMES, DEFINITIONS, strict=True)
    ]


def validate_vector(vector: dict) -> list[float]:
    if set(vector) != set(FEATURE_NAMES):
        raise ResearchError("Feature names must match the registered schema exactly")
    result = []
    for name, (_, maximum, integer) in zip(FEATURE_NAMES, DEFINITIONS, strict=True):
        value = vector[name]
        if (type(value) not in (int, float) or not 0 <= value <= maximum or not isfinite(value)
                or (integer and int(value) != value)):
            raise ResearchError("Feature vector contains an invalid numeric value")
        if name == "file_path_risk_score" and value not in {0.15, 0.5, 1.0}:
            raise ResearchError("Invalid path risk score")
        result.append(float(value))
    return result


def extract_vector(token: str, path: str, line: str, *, encoded: bool = False) -> list[float]:
    """Return only numeric features; this boundary has no label input."""
    vector = extract_14_features(token, path, line, is_base64_encoded=encoded)
    # Summing Shannon entropy can round above the theoretical maximum.
    if 1 < vector["normalized_entropy"] <= 1 + 8 * ulp(1.0):
        vector["normalized_entropy"] = 1.0
    return validate_vector(vector)
