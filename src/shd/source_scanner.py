from __future__ import annotations

import hashlib
import os
import tempfile
import time
import zipfile
import hmac
from dataclasses import dataclass
from pathlib import Path

import git

from .matcher import match
from .models import BlobRecord, SourceFinding
from backend.evaluation import ValidationStatus, classify_path, criticality_level
from backend.ml_filter.features import extract_features

SUPPORTED_EXTENSIONS = {
    ".c", ".conf", ".config", ".cpp", ".go", ".ini", ".java", ".js",
    ".json", ".jsx", ".pem", ".properties", ".py", ".sh", ".ts", ".tsx",
    ".txt", ".xml", ".yaml", ".yml",
}
SUPPORTED_FILENAMES = {".env", ".env.local", ".env.production", "Dockerfile"}
SKIPPED_DIRECTORIES = {".git", ".venv", "__pycache__", "node_modules", "build", "dist"}
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_LINE_LENGTH = 1 * 1024 * 1024
PER_FILE_TIMEOUT_SECONDS = 2.0


@dataclass(frozen=True)
class SourceScanResult:
    findings: list[SourceFinding]
    files_discovered: int
    files_scanned: int
    files_skipped: int


def _is_supported(path: Path) -> bool:
    return path.name in SUPPORTED_FILENAMES or path.suffix.lower() in SUPPORTED_EXTENSIONS


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data


def _fingerprint(value: str, *, key: bytes | None = None) -> str:
    signing_key = key if key is not None else os.getenv("SHD_HMAC_KEY", "").encode("utf-8")
    if not signing_key:
        raise RuntimeError("SHD_HMAC_KEY is required")
    return hmac.new(signing_key, value.strip().encode("utf-8"), hashlib.sha256).hexdigest()


def _mask(value: str) -> str:
    value = value.strip()
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}{'*' * max(4, len(value) - 8)}{value[-4:]}"


def scan_source(repo_path: str, *, hmac_key: bytes | None = None) -> SourceScanResult:
    if repo_path.startswith(("http://", "https://", "git://", "git@", "ssh://")):
        with tempfile.TemporaryDirectory(prefix="shd_source_clone_") as temporary_path:
            git.Repo.clone_from(repo_path, temporary_path)
            return _scan_local_source(temporary_path, hmac_key=hmac_key)
    return _scan_local_source(repo_path, hmac_key=hmac_key)


def _scan_local_source(repo_path: str, *, hmac_key: bytes | None = None) -> SourceScanResult:
    root = Path(repo_path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("repository path must be an existing directory")
    if not (root / ".git").exists():
        raise ValueError("repository path must contain a .git directory")

    key = hmac_key if hmac_key is not None else os.getenv("SHD_HMAC_KEY", "").encode("utf-8")
    findings: list[SourceFinding] = []
    files_discovered = files_scanned = files_skipped = 0
    for current_root, directories, filenames in os.walk(root):
        directories[:] = sorted(name for name in directories if name not in SKIPPED_DIRECTORIES)
        for filename in sorted(filenames):
            path = Path(current_root) / filename
            files_discovered += 1
            if path.is_symlink():
                files_skipped += 1
                continue
            try:
                resolved = path.resolve(strict=True)
                resolved.relative_to(root)
            except (OSError, RuntimeError, ValueError):
                files_skipped += 1
                continue
            if not _is_supported(path):
                files_skipped += 1
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    files_skipped += 1
                    continue
                data = path.read_bytes()
                if _is_binary(data):
                    files_skipped += 1
                    continue
                content = data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                files_skipped += 1
                continue

            files_scanned += 1
            relative_path = path.relative_to(root).as_posix()
            started = time.perf_counter()
            if any(len(line) > MAX_LINE_LENGTH for line in content.splitlines()):
                files_skipped += 1
                files_scanned -= 1
                continue
            if time.perf_counter() - started > PER_FILE_TIMEOUT_SECONDS:
                files_skipped += 1
                files_scanned -= 1
                continue
            blob = BlobRecord(
                commit_hash="working-tree",
                commit_timestamp=None,
                file_path=relative_path,
                blob_content=content,
                is_head=True,
            )
            for raw in match(blob):
                if not key:
                    raise RuntimeError("SHD_HMAC_KEY is required")
                findings.append(
                    SourceFinding(
                        finding_id=hmac.new(
                            key,
                            f"{relative_path}:{raw.line_number}:{raw.secret_type}:{raw.matched_string}".encode("utf-8"),
                            hashlib.sha256,
                        ).hexdigest(),
                        repository_path=str(root),
                        file_path=relative_path,
                        line_number=raw.line_number,
                        secret_type=raw.secret_type,
                        detector=raw.detector_source,
                        confidence=raw.detector_confidence,
                        secret_hash=_fingerprint(raw.matched_string, key=key),
                        masked_preview=_mask(raw.matched_string),
                        status="open",
                        commit_sha="working-tree",
                        classification=classify_path(relative_path).value,
                        validation_status=ValidationStatus.NOT_CHECKED.value,
                        criticality=criticality_level(
                            secret_type=raw.secret_type,
                            confidence=raw.detector_confidence,
                            classification=classify_path(relative_path),
                            is_current=True,
                            is_historical=False,
                        ),
                        features=extract_features(raw.matched_string, relative_path, content.splitlines()[raw.line_number - 1]),
                    )
                )

    return SourceScanResult(
        findings=findings,
        files_discovered=files_discovered,
        files_scanned=files_scanned,
        files_skipped=files_skipped,
    )
