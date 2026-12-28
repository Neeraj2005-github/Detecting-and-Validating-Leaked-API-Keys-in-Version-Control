"""Lexical P1 scanning for the operational workbench, with a bounded per-scan cache."""

from dataclasses import dataclass
from functools import lru_cache
import base64
import binascii
import hmac
from pathlib import Path
from time import perf_counter

from backend.ml import detector
from backend.ml.hybrid import (
    ASSIGNMENT,
    LINE_LIMIT,
    PLACEHOLDER,
    PUBLIC_WORD,
    REFERENCE,
    SECRET_WORD,
    TEXT_CONFIG,
)

REVIEW_KINDS = {"opaque_configuration", "encoded_configuration", "credential_assignment"}


@dataclass(frozen=True, slots=True)
class P1Occurrence:
    commit_sha: str
    file_path: str
    line_number: int
    secret_type: str
    fingerprint: str
    decision: str


def _configuration_path(path):
    location = Path(path)
    return location.suffix.lower() in TEXT_CONFIG or location.name == ".env"


def _assignment_candidate(text, configuration):
    match = ASSIGNMENT.match(text)
    if not match:
        return None
    name = match["name"]
    token = next(value for value in (match["double"], match["single"], match["bare"]) if value is not None)
    if REFERENCE.search(token) or PLACEHOLDER.search(token) or PUBLIC_WORD.search(name):
        return None
    if SECRET_WORD.search(name) and len(token) >= 8:
        return "credential_assignment", token
    if configuration and len(token) >= 18:
        # A neutral, opaque configuration literal is a review candidate.
        if detector.shannon_entropy(token) >= 3.35:
            return "opaque_configuration", token
    return None


def _candidates_for_surface(text, configuration):
    if "\0" in text or len(text) > LINE_LIMIT:
        return []
    assignment = _assignment_candidate(text, configuration)
    kinds = {}
    for kind, token, encoded in detector._candidates(text):
        # Canonicalization strips only source delimiters from recognized types.
        token = token.strip().strip("'\x22`;,")
        if token and kind != "generic_assignment":
            kinds[(token, encoded)] = kind
    if assignment:
        kind, token = assignment
        if len(token) % 4 == 0 and detector.BASE64_RE.fullmatch(token):
            try:
                decoded = base64.b64decode(token, validate=True).decode("ascii")
            except (UnicodeDecodeError, ValueError, binascii.Error):
                decoded = ""
            if (len(decoded) >= 16 and decoded.isprintable()
                    and (detector.shannon_entropy(decoded) >= 3.35
                         or any(pattern.search(decoded) for _, pattern in detector.PATTERNS))):
                kinds[(decoded, True)] = "encoded_configuration"
                return [(k, t, e) for (t, e), k in kinds.items()]
        kinds.setdefault((token, False), kind)
    return [(kind, token, enc) for (token, enc), kind in kinds.items()]


def scan_p1_surfaces(surfaces, *, key, limit):
    """Reuse P1 lexical detection within one scan, without computing research-only features."""
    key_bytes = key.encode()

    @lru_cache(maxsize=512)
    def proposals(text, configuration):
        return tuple((kind, hmac.new(key_bytes, token.encode(), "sha256").hexdigest())
                     for kind, token, _ in _candidates_for_surface(text, configuration))

    for lines, stats in surfaces:
        found = {}
        candidate_seconds = dedupe_seconds = 0.0
        for row in lines:
            path = row["file_path"]
            start = perf_counter()
            candidates_at_line = proposals(row["added_line"], _configuration_path(path))
            candidate_seconds += perf_counter() - start
            if not candidates_at_line:
                continue
            start = perf_counter()
            for kind, fingerprint in candidates_at_line:
                position = (row["commit_sha"], path, row["line_number"], fingerprint)
                if position not in found:
                    found[position] = P1Occurrence(*position[:3], kind, fingerprint,
                                                   "review" if kind in REVIEW_KINDS else "retained")
            if len(found) > limit:
                raise OverflowError("candidate limit exceeded")
            dedupe_seconds += perf_counter() - start
        stats.update(candidate_seconds=candidate_seconds, dedupe_seconds=dedupe_seconds, extract_seconds=0.0,
                     inference_seconds=0.0, cache_hits=proposals.cache_info().hits)
        yield found.values()
