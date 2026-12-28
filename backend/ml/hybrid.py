"""Bounded deterministic candidate generation with conservative review handling."""

from __future__ import annotations

import base64
import binascii
from dataclasses import asdict, dataclass
from functools import lru_cache
import hashlib
import hmac
import logging
import math
from pathlib import Path
import re
from time import perf_counter
from typing import Mapping

import git
import joblib

from backend.ml import detector
from backend.research.features import FEATURE_NAMES, extract_vector

ASSIGNMENT = re.compile(
    r"""^\s*(?:(?:export|const|let|var|String)\s+)?["']?(?P<name>[\w.-]{1,80})["']?"""
    r"""(?:\s*:\s*(?:string|String))?\s*(?:=|:)\s*(?:"(?P<double>[^"\r\n]{1,512})"|"""
    r"""'(?P<single>[^'\r\n]{1,512})'|(?P<bare>[^\s"'#;,]{1,512}))(?=\s|[,;#}]|$)""",
)
SECRET_WORD = re.compile(r"(?:^|[_.-])(?:passwd|password|pwd|secret|token|credential|api[_-]?key|auth[_-]?key|private[_-]?key)(?:$|[_.-])", re.I)
PUBLIC_WORD = re.compile(r"(?:^|[_.-])(?:id|identifier|checksum|hash|digest|version|build|cache)(?:$|[_.-])", re.I)
REFERENCE = re.compile(r"""\$\{|^\$\w|^%\w+%$|(?i:process\.env\.|system\.getenv|os\.environ)""")
PLACEHOLDER = re.compile(r"^(?:changeme|replace_me|your[_-]|example(?:[-_]|$)|placeholder|not-set|reference_only)", re.I)
TEXT_CONFIG = {".env", ".ini", ".conf", ".toml", ".json", ".yaml", ".yml", ".properties", ".cfg", ".txt"}
REVIEW_KINDS = {"opaque_configuration", "encoded_configuration", "credential_assignment"}
LINE_LIMIT = 8192
BLOB_LIMIT = 1024 * 1024
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class HybridFinding(detector.DetectionCandidate):
    decision: str = "review"
    inference_status: str = "deterministic"
    legacy_rules_keep: bool = True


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


def assignment_candidate(text, path):
    return _assignment_candidate(text, _configuration_path(path))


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


def candidates(text, path):
    return _candidates_for_surface(text, _configuration_path(path))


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


def model_policy(path, expected_sha, recorded_features, threshold):
    """Load only the operator-selected local object under an independently pinned digest."""
    try:
        if tuple(recorded_features) != tuple(FEATURE_NAMES) or not math.isfinite(threshold) or not 0 <= threshold <= 1:
            raise ValueError("incompatible feature or decision metadata")
        payload = Path(path).read_bytes()
        if not hmac.compare_digest(hashlib.sha256(payload).hexdigest(), expected_sha):
            raise ValueError("untrusted model digest")
        from io import BytesIO

        model = joblib.load(BytesIO(payload))
        if not callable(getattr(model, "predict_proba", None)) or model.n_features_in_ != len(FEATURE_NAMES):
            raise ValueError("incompatible model")
        return model, threshold
    except Exception:
        LOGGER.warning("Development model unavailable or incompatible; deterministic candidate review retained")
        return None


def classify(score, threshold, width=.05):
    if not math.isfinite(score) or not 0 <= score <= 1:
        return "review"
    if score >= threshold:
        return "retained"
    return "review" if score >= threshold - width else "suppressed"


def scan_lines(lines, *, policy=None, key=detector.FINGERPRINT_SALT, timings=None):
    observations = {}
    stats = {"candidate_seconds": 0.0, "extract_seconds": 0.0, "inference_seconds": 0.0, "dedupe_seconds": 0.0}
    for item in lines:
        row = item if isinstance(item, Mapping) else asdict(item)
        path, text = row["file_path"], row["added_line"]
        start = perf_counter()
        proposals = candidates(text, path)
        stats["candidate_seconds"] += perf_counter() - start
        for kind, token, encoded in proposals:
            start = perf_counter()
            vector = tuple(extract_vector(token, path, text, encoded=encoded))
            stats["extract_seconds"] += perf_counter() - start
            fingerprint = hmac.new(key.encode(), token.encode(), "sha256").hexdigest()
            location = (row["commit_sha"], path, row["line_number"], fingerprint)
            start = perf_counter()
            rule_keep = not (detector._literal_suppression_reason(token, path, text)
                             or detector._heuristic_false_positive(token, path, text))
            observations.setdefault(location, (row, kind, vector, encoded, rule_keep))
            stats["dedupe_seconds"] += perf_counter() - start
    probabilities = None
    if policy and observations:
        start = perf_counter()
        try:
            probabilities = policy[0].predict_proba([item[2] for item in observations.values()])[:, 1]
        except Exception:
            LOGGER.warning("Development inference failed; deterministic candidate review retained")
        stats["inference_seconds"] += perf_counter() - start
    findings = []
    for index, ((commit, path, line, fp), (row, kind, vector, encoded, rule_keep)) in enumerate(observations.items()):
        review = kind in REVIEW_KINDS
        score = float(probabilities[index]) if probabilities is not None else 0.0
        inference = "deterministic" if probabilities is None else "scored"
        decision = ("review" if review else "retained") if probabilities is None else classify(score, policy[1])
        if not math.isfinite(score):
            score, inference = 0.0, "invalid_score"
        findings.append(HybridFinding(commit, path, line, kind, "[REDACTED]", fp,
            dict(zip(FEATURE_NAMES, vector, strict=True)), vector, score, decision == "suppressed",
            bool(row.get("still_in_head")), str(row.get("git_lifecycle_state", "UNKNOWN")), encoded,
            "development threshold" if decision == "suppressed" else "", decision, inference, rule_keep))
    if timings is not None:
        timings.update(stats)
    return findings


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


def head_lines(repository):
    """Yield bounded tracked text from the HEAD tree, without following symlinks."""
    with git.Repo(Path(repository).resolve()) as repo:
        head = repo.head.commit
        for item in head.tree.traverse():
            if not isinstance(item, git.Blob) or item.mode & 0o170000 != 0o100000 or item.size > BLOB_LIMIT:
                continue
            raw = item.data_stream.read()
            if b"\0" in raw:
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            for number, line in enumerate(text.splitlines(), 1):
                yield {"commit_sha": head.hexsha, "file_path": item.path, "line_number": number,
                       "added_line": line, "still_in_head": True, "git_lifecycle_state": "ACTIVE_HEAD"}
