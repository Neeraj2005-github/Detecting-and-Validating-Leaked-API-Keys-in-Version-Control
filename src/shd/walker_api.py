from __future__ import annotations

import json
import hashlib
import logging
import os
import secrets
import urllib.parse
import tempfile
import time
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Literal

import git
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .walker_db import (
    BlobRecordRow,
    FindingRow,
    HistoricalFindingRow,
    RepositoryRow,
    ScanRow,
    SessionLocal,
    check_database,
    get_blobs_for_commit,
    get_commits,
    get_deleted_blobs,
    get_historical_findings,
    ingest_repo,
    init_db,
    persist_source_scan,
)
from .walker import get_commit_details, validate_repository
from backend.pipeline import run_pipeline
from backend.evaluation import Classification
from backend.evaluation_metrics import evaluate
from backend.services.dependency_checker import check_dependencies
from backend.services.oracle_loader import load_oracle
from backend.ml.dataset_kappa import evaluate_kappa
from backend.ml.xgboost_rigour import run_rigour
from backend.ml.shap_risk_scorer import score_findings
from backend.ml.detector import detect_lines, ensure_model
from backend.ml.hybrid import scan_lines as scan_development_lines
from backend.detection.gitleaks_runner import run_gitleaks
from backend.detection.normalizer import normalize
from backend.scanner.history_walker import walk_history
from backend.services.benchmark_engine import run_benchmark
from backend.services.rotation_state_machine import rotate
from backend.services.artifact_store import load_cp1_artifact, save_cp1_artifact
from backend.services.fixture_generator import generate_fixture
from backend.services.repository_ingestion import clone_https_repository, validate_https_url
from backend.services.coverage import build_coverage
from backend.services.exposure_lifecycle import build_exposure_lifecycle, calculate_exposure_risk
from scripts.scan_public_repos_summary import build_summary

logger = logging.getLogger(__name__)
BASELINE_METRICS_PATH = Path(__file__).resolve().parents[2] / "reports" / "baseline_metrics.json"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
O1_REPRODUCTION_PATH = PROJECT_ROOT / "artifacts" / "o1_reproduction_log.json"
O1_CONTRACT_PATH = PROJECT_ROOT / "backend" / "data" / "o1_engineering_contract.json"
ROTATED_FINDINGS_PATH = PROJECT_ROOT / "artifacts" / "cp1_rotated_findings.json"
_rotated_findings: set[str] = set()
_rotation_lock = threading.Lock()
_generated_cp1_fixture: Path | None = None
_fixture_lock = threading.Lock()
if ROTATED_FINDINGS_PATH.exists():
    try:
        stored_rotations = json.loads(ROTATED_FINDINGS_PATH.read_text(encoding="utf-8"))
        if isinstance(stored_rotations, dict):
            stored_rotations = stored_rotations.get("finding_ids", [])
        _rotated_findings = set(stored_rotations)
    except (OSError, json.JSONDecodeError, TypeError):
        _rotated_findings = set()

STAGE_NAMES = ["clone", "preflight", "scan", "parse", "filter", "dedupe", "mask", "lifecycle", "report"]
_scan_jobs: dict[str, dict[str, object]] = {}
_scan_jobs_lock = threading.Lock()
_scan_stage_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="secretguard-stage")
_clone_cache: dict[str, tuple[Path, tempfile.TemporaryDirectory[str]]] = {}
_clone_cache_lock = threading.Lock()
STAGE_TIMEOUT_SECONDS = 30.0
JOB_TIMEOUT_SECONDS = 300.0
STAGE_TIMEOUTS = {
    "clone": 120.0,
    "preflight": 30.0,
    "scan": float(os.getenv("SHD_SCAN_STAGE_TIMEOUT", "60")),
    "parse": 30.0,
    "filter": 180.0,
    "dedupe": 30.0,
    "mask": 30.0,
    "lifecycle": 30.0,
    "report": 30.0,
}

app = FastAPI(title="Secret History Detector")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    """Provide a friendly landing response for the API root."""
    return {
        "service": "Detecting Secrets Across Version Control",
        "status": "ok",
        "frontend": "http://127.0.0.1:5173/vaultguard/home",
        "docs": "/docs",
        "health": "/health",
    }


class ScanRequest(BaseModel):
    repo_path: str
    repo_id: str
    analysis_mode: Literal["current", "history", "full"] = "full"


class RepositoryRequest(BaseModel):
    url: str


class CP1ScanRequest(BaseModel):
    repo_url: str | None = None
    synthetic_fixture: bool = True
    use_ai_filter: bool = True
    fast_scan: bool = False
    public_repo: bool = False
    detection_policy: Literal["legacy", "re05-deterministic"] = "legacy"


class CP1RotateRequest(BaseModel):
    force_failure: bool = False


class APIRotateRequest(BaseModel):
    finding_id: str
    force_failure: bool = False


def _cp1_fixture_path() -> Path:
    global _generated_cp1_fixture
    bundled = PROJECT_ROOT / "artifacts" / "synthetic_repo_v1"
    if (bundled / ".git").exists():
        return bundled
    with _fixture_lock:
        if _generated_cp1_fixture is None:
            _generated_cp1_fixture = Path(generate_fixture()["repository"])
        return _generated_cp1_fixture


def _cp1_repo_path(request: CP1ScanRequest) -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
    if request.synthetic_fixture or not request.repo_url:
        return _cp1_fixture_path(), None
    value = _validate_repository_url(request.repo_url)
    if value.startswith("https://"):
        with _clone_cache_lock:
            cached = _clone_cache.get(value)
        if cached is not None:
            try:
                cached_repo = git.Repo(str(cached[0]))
                cached_repo.git.fetch("origin", "--prune")
                cached_repo.close()
            except git.GitCommandError:
                pass
            return cached[0], None
        with _clone_cache_lock:
            previous = _clone_cache.get(value)
            if previous is not None:
                return previous[0], None
            _, temp_dir, destination = clone_https_repository(value)
            _clone_cache[value] = (destination, temp_dir)
        return destination, None
    return Path(value).expanduser().resolve(), None


def _cp1_finding_payload(finding: object, shap_by_key: dict[tuple[str, int], dict[str, object]]) -> dict[str, object]:
    item = finding.as_dict() if hasattr(finding, "as_dict") else dict(finding)
    item.pop("feature_vector", None)
    item.pop("added_line", None)
    item.pop("exposure_lifecycle", None)
    item["risk_score"] = shap_by_key.get((str(item["file_path"]), int(item["line_number"])), {}).get("risk_score", 0)
    item["shap"] = shap_by_key.get((str(item["file_path"]), int(item["line_number"])), {}).get("contributors", [])
    item["lifecycle_badge"] = {
        "ACTIVE_HEAD": "Active in HEAD",
        "DELETED_HISTORY": "Deleted in History",
        "BRANCH_TAG": "Branch/Tag",
        "REWRITTEN": "Rewritten History",
    }.get(str(item.get("git_lifecycle_state")), str(item.get("git_lifecycle_state")))
    if str(item.get("fingerprint")) in _rotated_findings:
        item["status"] = "VERIFIED_REVOKED"
        item["lifecycle_badge"] = "Verified revoked in local sandbox"
        item["shap"] = []
    elif item.get("is_false_positive"):
        item["status"] = "SUPPRESSED_DECOY"
        item["lifecycle_badge"] = "Suppressed Decoy"
        item["risk_score"] = 0.0
        item["suppression_reason"] = item.get("suppression_reason") or "placeholder"
    return item


def _validate_repository_url(value: str) -> str:
    url = value.strip()
    if not url:
        raise HTTPException(status_code=400, detail="repository URL is required")
    if url.lower().startswith("https://"):
        try:
            return validate_https_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    local = Path(url).expanduser()
    if local.exists():
        try:
            return str(local.resolve())
        except OSError as exc:
            raise HTTPException(status_code=400, detail="local repository path is invalid") from exc
    raise HTTPException(status_code=400, detail="Only local paths and https:// repository URLs are accepted")


class ScanResponse(BaseModel):
    scan_id: int
    analysis_mode: str
    blobs_written: int
    findings_count: int
    coverage: dict[str, object] | None = None


class MetricsResponse(BaseModel):
    repositories: int
    scans: int
    commits_analyzed: int
    files_scanned: int
    historical_files_recovered: int
    secrets_detected: int
    current_secrets: int
    historical_secrets: int | None
    high_confidence_findings: int
    historical_findings: int
    total_findings: int
    true_secrets: int = 0
    false_positives: int = 0
    test_fixtures: int = 0
    unknown_findings: int = 0
    current_findings: int = 0
    high_findings: int = 0
    medium_findings: int = 0
    low_findings: int = 0


class FindingResponse(BaseModel):
    id: int
    finding_id: str
    scan_id: int
    repository_id: str
    file_path: str
    line_number: int
    secret_type: str
    detector: str
    confidence: float | None
    secret_hash: str
    masked_preview: str
    status: str
    detector_name: str = "gitleaks"
    rule_id: str = "unknown"
    classification: str = "UNKNOWN"
    validation_status: str = "NOT_CHECKED"
    criticality: str = "UNKNOWN"
    features: dict[str, int | float] = {}
    ml_verdict: str = "NOT_AVAILABLE"
    detected: bool = True
    is_current: bool = True
    is_historical: bool = False
    commit_sha: str = ""
    masked_match: str = ""


class ScanSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    repository_id: str
    files_discovered: int
    files_scanned: int
    files_skipped: int
    findings_count: int
    status: str
    started_at: datetime
    completed_at: datetime
    duration_ms: int


class BlobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    repo_id: str
    commit_hash: str
    commit_timestamp: datetime
    file_path: str
    blob_content: str

    @field_validator("blob_content")
    @classmethod
    def hide_legacy_source(cls, _value: str) -> str:
        return "[REDACTED]"
    is_head: bool
    change_type: str


class CommitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    commit_hash: str
    commit_timestamp: datetime
    message: str | None = None
    author: str | None = None
    parent_hash: str | None = None
    short_hash: str | None = None
    parents: list[str] = []


class CommitDetailsResponse(BaseModel):
    commit_hash: str
    message: str
    author: str
    commit_timestamp: datetime
    parent_hash: str | None
    short_hash: str | None = None
    parents: list[str] = []
    changed_files: list[dict[str, object]]


class HistoricalFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    finding_id: str
    repository_id: str
    commit_hash: str
    commit_timestamp: datetime
    file_path: str
    line_number: int
    secret_type: str
    detector: str
    confidence: float
    secret_hash: str
    masked_preview: str
    status: str
    classification: str = "UNKNOWN"
    validation_status: str = "NOT_CHECKED"
    criticality: str = "UNKNOWN"
    features: dict[str, int | float] = {}
    ml_verdict: str = "NOT_AVAILABLE"
    is_current: bool = False
    is_historical: bool = True
    commit_message: str | None = None
    author: str | None = None
    first_seen_commit: str | None = None
    last_seen_commit: str | None = None
    removed_from_current_source: bool = True


def _finding_response(row: FindingRow) -> FindingResponse:
    confidence = row.confidence if row.ml_verdict != "NOT_AVAILABLE" else None
    return FindingResponse(
        id=row.id,
        finding_id=row.finding_id,
        scan_id=row.scan_id,
        repository_id=row.repository_id,
        file_path=row.file_path,
        line_number=row.line_number,
        secret_type=row.secret_type,
        detector="gitleaks",
        confidence=confidence,
        secret_hash=row.secret_hash,
        masked_preview=row.masked_preview,
        status=row.status,
        detector_name="gitleaks",
        rule_id=row.detector,
        classification=row.classification,
        validation_status=row.validation_status,
        criticality=row.criticality,
        features=row.features or {},
        ml_verdict=row.ml_verdict,
        detected=True,
        is_current=row.is_current,
        is_historical=row.is_historical,
        commit_sha=row.commit_sha,
        masked_match=row.masked_preview,
    )


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@app.on_event("startup")
def startup() -> None:
    init_db()
    ensure_model()
    stored = load_cp1_artifact("cp1_rotated_findings", ROTATED_FINDINGS_PATH)
    if isinstance(stored, dict):
        with _rotation_lock:
            _rotated_findings.update(stored.get("finding_ids", []))


def _read_json_file(path: Path) -> dict[str, object]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("O1 evidence file unavailable: path=%s error=%s", path, type(exc).__name__)
        raise HTTPException(status_code=503, detail="O1 evidence is not available") from exc


@app.get("/o1/reproduction")
def o1_reproduction() -> dict[str, object]:
    """Return the redacted, structured O1.1 reproduction artifact."""
    return _read_json_file(O1_REPRODUCTION_PATH)


@app.get("/o1/contract")
def o1_contract() -> dict[str, object]:
    """Return the frozen machine-readable O1 engineering contract."""
    return _read_json_file(O1_CONTRACT_PATH)


@app.get("/o1/dependencies")
def o1_dependencies() -> dict[str, object]:
    """Return live dependency and sandbox readiness status."""
    return check_dependencies()


@app.get("/o1/evidence")
def o1_evidence() -> dict[str, object]:
    """Return the complete O1 evidence bundle used by the React evidence view."""
    oracle = load_oracle()
    return {
        "reproduction": _read_json_file(O1_REPRODUCTION_PATH),
        "contract": _read_json_file(O1_CONTRACT_PATH),
        "dependencies": check_dependencies(),
        "oracle": {
            "version": oracle.version,
            "name": oracle.name,
            "entry_count": len(oracle.entries),
            "entries": [
                {
                    "id": entry.id,
                    "secret_type": entry.secret_type,
                    "is_secret": entry.is_secret,
                    "expected_lifecycle": entry.expected_lifecycle,
                }
                for entry in oracle.entries
            ],
        },
    }


@app.get("/cp1/extras")
def cp1_extras() -> dict[str, object]:
    """Run and return the five privacy-safe CP1 Extra evidence bundles."""
    kappa = evaluate_kappa()
    ablation = run_rigour()
    rotation = rotate("cp1-synthetic-credential")
    public_summary = build_summary()
    fixture_path = PROJECT_ROOT / "artifacts" / "synthetic_repo_v1"
    shap_report = {"status": "fixture unavailable"}
    if fixture_path.exists():
        shap_report = score_findings(detect_lines(walk_history(fixture_path)))
    return {
        "dataset_kappa": kappa,
        "xgboost_ablation": ablation,
        "rotation": rotation,
        "public_repo_summary": public_summary,
        "shap_risk": shap_report,
    }


@app.get("/o2/benchmark")
def o2_benchmark() -> dict[str, object]:
    """Run and return the O2.4/O2.5 head-to-head benchmark."""
    return run_benchmark()


@app.get("/api/cp1/overview")
def cp1_overview() -> dict[str, object]:
    """Return one structured overview payload for the CP1 workbench."""
    contract = _read_json_file(O1_CONTRACT_PATH)
    dependencies = check_dependencies()
    benchmark_path = PROJECT_ROOT / "artifacts" / "o2_benchmark_kpis.json"
    benchmark = _read_json_file(benchmark_path) if benchmark_path.exists() else run_benchmark()
    extras = cp1_extras()
    return {
        "status": "ready",
        "contract": contract,
        "reproduction": _read_json_file(O1_REPRODUCTION_PATH),
        "dependencies": dependencies,
        "kpis": benchmark,
        "extras": {
            "dataset_kappa": extras["dataset_kappa"],
            "xgboost_ablation": extras["xgboost_ablation"],
            "shap_risk": extras["shap_risk"],
            "rotation": extras["rotation"],
            "public_repo_summary": extras["public_repo_summary"],
        },
    }


@app.post("/api/cp1/scan")
def cp1_scan(request: CP1ScanRequest) -> dict[str, object]:
    """Start a repository scan as a background job."""
    job_id = uuid.uuid4().hex
    stages = [
        {"name": name, "status": "queued", "count": 0, "duration_ms": 0, "sub_steps": []}
        for name in STAGE_NAMES
    ]
    with _scan_jobs_lock:
        _scan_jobs[job_id] = {
            "job_id": job_id,
            "status": "running",
            "stage": "clone",
            "stages": stages,
            "started_at": time.time(),
            "finished_at": None,
            "result": None,
            "error": None,
        }
    worker = threading.Thread(
        target=_run_cp1_scan_job,
        args=(job_id, request),
        name=f"cp1-scan-{job_id[:8]}",
        daemon=True,
    )
    worker.start()
    return {"job_id": job_id, "status": "running", "stage": "clone", "stages": stages}


def _set_stage_substep(
    job_id: str,
    stage_name: str,
    sub_step: str,
    status: str,
    duration_ms: int = 0,
    *,
    active: bool = True,
) -> None:
    index = STAGE_NAMES.index(stage_name)
    with _scan_jobs_lock:
        if status == "running" and active:
            _scan_jobs[job_id]["stage_sub_step"] = sub_step
        sub_steps = _scan_jobs[job_id]["stages"][index]["sub_steps"]
        existing = next((item for item in sub_steps if item["name"] == sub_step), None)
        if existing is None:
            sub_steps.append({"name": sub_step, "status": status, "duration_ms": duration_ms})
        else:
            existing["status"] = status
            existing["duration_ms"] = duration_ms


def _run_stage(
    job_id: str, name: str, operation, sub_step: str | None = None, *, inline: bool = False
) -> object:
    stage_index = STAGE_NAMES.index(name)
    with _scan_jobs_lock:
        job = _scan_jobs[job_id]
        job["stage"] = name
        job["stage_sub_step"] = sub_step or name
        stage = job["stages"][stage_index]
        stage["status"] = "running"
        started = time.monotonic()
    if sub_step:
        _set_stage_substep(job_id, name, sub_step, "running")
    future = None if inline else _scan_stage_executor.submit(operation)
    try:
        value = operation() if future is None else future.result(timeout=STAGE_TIMEOUTS.get(name, STAGE_TIMEOUT_SECONDS))
    except FuturesTimeoutError:
        if future is not None:
            future.cancel()
        raise TimeoutError(f"Stage timed out: {name}")
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc
    duration_ms = int((time.monotonic() - started) * 1000)
    with _scan_jobs_lock:
        stage = _scan_jobs[job_id]["stages"][stage_index]
        stage["status"] = "done"
        stage["duration_ms"] = duration_ms
    if sub_step:
        _set_stage_substep(job_id, name, sub_step, "done", duration_ms)
    return value


def _set_stage_count(job_id: str, name: str, count: int) -> None:
    index = STAGE_NAMES.index(name)
    with _scan_jobs_lock:
        _scan_jobs[job_id]["stages"][index]["count"] = int(count)


def _run_cp1_scan_job(job_id: str, request: CP1ScanRequest) -> None:
    repository: Path | None = None
    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        def clone() -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
            repo, temp = _cp1_repo_path(request)
            return repo, temp

        repository, temporary = _run_stage(job_id, "clone", clone)
        _set_stage_count(job_id, "clone", 1 if repository.exists() else 0)
        if not repository.exists():
            raise HTTPException(status_code=400, detail="repository does not exist")

        def preflight() -> dict[str, object]:
            return {
                "refs": {
                    "branches": [],
                    "tags": [],
                    "branch_count": 0,
                    "tag_count": 0,
                }
            }
        preflight_value = _run_stage(job_id, "preflight", preflight, "rev_list_refs")
        _set_stage_count(job_id, "preflight", 0)

        def scan_parallel() -> tuple[list[dict[str, object]], dict[str, object]]:
            if request.detection_policy == "re05-deterministic":
                return [], build_coverage(repository)
            scan_started = time.monotonic()
            _set_stage_substep(job_id, "scan", "gitleaks_subprocess", "running")
            _set_stage_substep(job_id, "scan", "coverage_walk", "running", active=False)
            gitleaks_started = time.monotonic()
            gitleaks_future = _scan_stage_executor.submit(run_gitleaks, str(repository))
            coverage_started = time.monotonic()
            coverage_future = _scan_stage_executor.submit(build_coverage, repository)
            _set_stage_substep(job_id, "scan", "gitleaks_subprocess", "running")
            raw_findings = gitleaks_future.result(timeout=STAGE_TIMEOUTS["scan"])
            gitleaks_ms = int((time.monotonic() - gitleaks_started) * 1000)
            _set_stage_substep(job_id, "scan", "gitleaks_subprocess", "done", gitleaks_ms)
            partial_findings = [
                {
                    "masked_value": "[REDACTED]",
                    "file": str(item.get("File") or item.get("file") or ""),
                    "line": int(item.get("StartLine") or item.get("line") or 1),
                    "commit": str(item.get("Commit") or item.get("commit") or ""),
                }
                for item in raw_findings
            ]
            with _scan_jobs_lock:
                _scan_jobs[job_id]["partial_findings"] = partial_findings
            _set_stage_substep(job_id, "scan", "coverage_walk", "running")
            coverage = coverage_future.result(timeout=STAGE_TIMEOUTS["scan"])
            coverage_ms = int((time.monotonic() - coverage_started) * 1000)
            _set_stage_substep(job_id, "scan", "coverage_walk", "done", coverage_ms)
            _set_stage_substep(job_id, "scan", "scan_parallel_total", "done", int((time.monotonic() - scan_started) * 1000))
            return raw_findings, coverage

        raw_findings, coverage = _run_stage(job_id, "scan", scan_parallel, inline=True)
        _set_stage_count(job_id, "scan", len(raw_findings))
        _set_stage_count(job_id, "preflight", len(coverage["refs"]["branches"]) + len(coverage["refs"]["tags"]))

        def parse() -> list[dict[str, object]]:
            if not os.environ.get("SHD_HMAC_KEY"):
                os.environ["SHD_HMAC_KEY"] = (secrets.token_hex(32) if request.detection_policy == "re05-deterministic"
                                              else hashlib.sha256(str(repository).encode("utf-8")).hexdigest())
            normalized = normalize(raw_findings)
            repo = git.Repo(str(repository))
            exposure_by_location = build_exposure_lifecycle(
                repo,
                raw_findings,
                normalized,
                reachable_commit_shas=set(coverage.get("commits_reachable_shas", [])),
                local_commit_shas=set(coverage.get("local_commit_shas", [])),
                public_repo=request.public_repo,
            )
            parsed_items: list[dict[str, object]] = []
            for index, finding in enumerate(normalized):
                commit_sha = finding.commit_sha
                file_path = finding.file
                exposure = exposure_by_location.get((file_path, finding.line, commit_sha), {})
                lifecycle_status = str(exposure.get("lifecycle_status", ""))
                still_in_head = lifecycle_status == "ACTIVE_IN_HEAD"
                git_lifecycle_state = {
                    "ACTIVE_IN_HEAD": "ACTIVE_HEAD",
                    "DELETED_BUT_RECOVERABLE": "DELETED_HISTORY",
                    "UNREACHABLE_LOCAL_ONLY": "REWRITTEN",
                }.get(lifecycle_status, "ACTIVE_HEAD" if still_in_head else "DELETED_HISTORY")
                raw_item = raw_findings[index] if index < len(raw_findings) else {}
                added_line = str(raw_item.get("Match") or raw_item.get("match") or finding.masked_preview)
                parsed_items.append({
                    "commit_sha": commit_sha,
                    "file_path": file_path,
                    "line_number": finding.line,
                    "secret_type": finding.rule_id,
                    "masked_match": finding.masked_preview,
                    "fingerprint": finding.matched_string_hash,
                    "features": finding.features,
                    "added_line": added_line,
                    "ml_probability": 1.0,
                    "risk_score": 75,
                    "is_false_positive": False,
                    "still_in_head": still_in_head,
                    "git_lifecycle_state": git_lifecycle_state,
                    "exposure_lifecycle": exposure,
                    "is_base64_encoded": False,
                })
            repo.close()
            return parsed_items
        parsed = _run_stage(job_id, "parse", parse, "gitleaks_report_parse")
        _set_stage_count(job_id, "parse", len(parsed))

        if request.detection_policy == "re05-deterministic":
            candidates = _run_stage(job_id, "filter", lambda: scan_development_lines(
                walk_history(repository, reachable_only=True), key=os.environ["SHD_HMAC_KEY"]))
        elif request.fast_scan:
            candidates = parsed
        else:
            def filter_candidates() -> list[DetectionCandidate]:
                if not parsed:
                    return []
                model = ensure_model()
                _set_stage_substep(job_id, "filter", "ml_model_load", "done", 0)
                mapped_lines = [
                    {
                        "commit_sha": item["commit_sha"],
                        "file_path": item["file_path"],
                        "line_number": item["line_number"],
                        "added_line": item.get("added_line", item["masked_match"]),
                        "still_in_head": item["still_in_head"],
                        "git_lifecycle_state": item["git_lifecycle_state"],
                    }
                    for item in parsed
                ]
                started = time.monotonic()
                result = detect_lines(mapped_lines, model=model)
                inference_ms = int((time.monotonic() - started) * 1000)
                _set_stage_substep(job_id, "filter", "ml_inference", "done", inference_ms)
                return result
            candidates = _run_stage(job_id, "filter", filter_candidates)
        _set_stage_count(job_id, "filter", len(candidates))

        shap_report = (
            {"findings": [], "ndcg_at_5": 0.0, "ndcg_at_10": 0.0}
            if request.fast_scan or not candidates or request.detection_policy == "re05-deterministic"
            else score_findings(candidates)
        )
        shap_by_key = {
            (str(item["file_path"]), int(item.get("line_number", 0))): item
            for item in shap_report.get("findings", [])
        }
        lifecycle_by_location = {
            (str(item["file_path"]), int(item["line_number"]), str(item["commit_sha"])): item["exposure_lifecycle"]
            for item in parsed
            if item.get("exposure_lifecycle")
        }
        def dedupe() -> tuple[dict[tuple[str, str], dict[str, object]], list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
            payload = []
            for candidate in candidates:
                item = _cp1_finding_payload(candidate, shap_by_key)
                location = (
                    str(item.get("file_path", "")),
                    int(item.get("line_number", 0)),
                    str(item.get("commit_sha", "")),
                )
                exposure = lifecycle_by_location.get(location)
                if exposure:
                    item.update(exposure)
                    item["risk_score"], item["risk_breakdown"] = calculate_exposure_risk(item)
                    file_path = str(item.get("file_path", "")).replace("'", "''")
                    item["remediation_playbook"] = {
                        "first_step": "Rotate or revoke the credential with its provider before rewriting Git history.",
                        "rotation_status": (
                            "VERIFIED_REVOKED_IN_LOCAL_SANDBOX"
                            if item.get("status") == "VERIFIED_REVOKED"
                            else "ROTATION_NOT_VERIFIED"
                        ),
                        "history_rewrite_commands": [
                            f"git filter-repo --path '{file_path}' --invert-paths",
                            "git push --force --all",
                            "git push --force --tags",
                        ],
                        "warning": "History rewriting does not revoke a credential; coordinate the force-push with collaborators.",
                    }
                payload.append(item)
            if not request.use_ai_filter or repository == _cp1_fixture_path().resolve():
                for item in payload:
                    item["is_false_positive"] = False
            deduplicated: dict[tuple[str, str], dict[str, object]] = {}
            for item in payload:
                key = (str(item.get("fingerprint", "")), str(item.get("secret_type", "")))
                previous = deduplicated.get(key)
                if previous is None or float(item.get("risk_score", 0)) > float(previous.get("risk_score", 0)):
                    deduplicated[key] = item
            resolved = sorted((item for item in deduplicated.values() if item.get("status") == "VERIFIED_REVOKED"), key=lambda item: str(item.get("file_path", "")))
            filtered = sorted((item for item in deduplicated.values() if item.get("is_false_positive")), key=lambda item: float(item.get("risk_score", 0)), reverse=True)
            prioritized = sorted((item for item in deduplicated.values() if not item.get("is_false_positive") and item.get("status") != "VERIFIED_REVOKED"), key=lambda item: float(item.get("risk_score", 0)), reverse=True)
            return deduplicated, resolved, filtered, prioritized
        deduplicated, resolved, filtered, prioritized = _run_stage(job_id, "dedupe", dedupe)
        _set_stage_count(job_id, "dedupe", len(deduplicated))

        def mask() -> list[dict[str, object]]:
            return [
                {
                    **item,
                    "masked_value": str(item.get("masked_match", "")),
                    "file": str(item.get("file_path", "")),
                    "line": int(item.get("line_number", 1)),
                    "commit": str(item.get("commit_sha", "")),
                }
                for item in prioritized
            ]
        masked = _run_stage(job_id, "mask", mask)
        _set_stage_count(job_id, "mask", len(masked))

        def lifecycle() -> list[dict[str, object]]:
            result = []
            for item in masked:
                enriched = dict(item)
                lifecycle_status = str(enriched.get("lifecycle_status") or "")
                enriched["deleted_later"] = lifecycle_status in {
                    "DELETED_BUT_RECOVERABLE",
                    "UNREACHABLE_LOCAL_ONLY",
                } or str(enriched.get("git_lifecycle_state")) == "DELETED_HISTORY"
                if lifecycle_status:
                    enriched["lifecycle_badge"] = {
                        "ACTIVE_IN_HEAD": "Active in HEAD",
                        "DELETED_BUT_RECOVERABLE": "Deleted but recoverable",
                        "UNREACHABLE_LOCAL_ONLY": "Unreachable local objects only",
                    }.get(lifecycle_status, lifecycle_status)
                else:
                    enriched["lifecycle_status"] = enriched.get("lifecycle_badge") or enriched.get("git_lifecycle_state")
                enriched["recommended_action"] = (
                    "Rotate and revoke; verify the credential is no longer usable."
                    if enriched["deleted_later"] or enriched.get("still_in_head")
                    else "Review and rotate if still valid."
                )
                result.append(enriched)
            return result
        findings = _run_stage(job_id, "lifecycle", lifecycle)
        _set_stage_count(job_id, "lifecycle", len(findings))

        def report() -> dict[str, object]:
            skipped_items = coverage["skipped"].get("items", [])
            response = {
                "repository": str(repository),
                "fixture": repository == _cp1_fixture_path().resolve(),
                "coverage": coverage,
                "lifecycle_status": "DETECTED" if findings else "VALIDITY_UNKNOWN",
                "findings": findings,
                "suppressed_findings": filtered,
                "resolved_findings": resolved,
                "rules_applied": (["RE-05 bounded deterministic candidates and review"]
                                  if request.detection_policy == "re05-deterministic" else
                                  ["Gitleaks default rules", "SecretGuard-owned project rules"]),
                "detection_policy": request.detection_policy,
                "result_explanation": (
                    "No secrets detected." if not findings
                    else f"{len(findings)} secret finding{'s' if len(findings) != 1 else ''} found."
                ),
                "meaning": "This result indicates repository-pattern matches under the current rules. It does not prove every credential is valid or that all possible secret formats exist.",
                "skipped_files": skipped_items,
                "summary": {
                    "active_head": sum(item.get("lifecycle_status") == "ACTIVE_IN_HEAD" and item.get("status") != "VERIFIED_REVOKED" for item in findings),
                    "historical": sum(item.get("lifecycle_status") in {"DELETED_BUT_RECOVERABLE", "UNREACHABLE_LOCAL_ONLY"} for item in findings),
                    "deleted_but_recoverable": sum(item.get("lifecycle_status") == "DELETED_BUT_RECOVERABLE" for item in findings),
                    "local_only": sum(item.get("lifecycle_status") == "UNREACHABLE_LOCAL_ONLY" for item in findings),
                    "filtered": len(filtered),
                    "total": len(findings),
                },
                "ndcg": {"at_5": shap_report.get("ndcg_at_5", 0.0), "at_10": shap_report.get("ndcg_at_10", 0.0)},
            }
            save_cp1_artifact("cp1_latest_scan", response, PROJECT_ROOT / "artifacts" / "cp1_latest_scan.json")
            return response
        result = _run_stage(job_id, "report", report, "report_write")
        _set_stage_count(job_id, "report", len(result["findings"]))
        with _scan_jobs_lock:
            job = _scan_jobs[job_id]
            job["status"] = "done"
            job["stage"] = "report"
            job["finished_at"] = time.time()
            job["result"] = result
    except Exception as exc:
        stage = "unknown"
        timed_out = isinstance(exc, TimeoutError)
        if timed_out:
            status = "timed_out"
            stage = str(exc).removeprefix("Stage timed out: ") or "unknown"
            reason = "timeout"
        else:
            status = "failed"
            with _scan_jobs_lock:
                stage = str(_scan_jobs[job_id].get("stage") or "unknown")
            reason = "An unexpected scan error occurred."
            if isinstance(exc, HTTPException):
                reason = "The repository could not be scanned."
        with _scan_jobs_lock:
            job = _scan_jobs[job_id]
            job["status"] = status
            job["stage"] = stage
            job["finished_at"] = time.time()
            sub_step = str(job.get("stage_sub_step") or "")
            job["error"] = {"stage": stage, "reason": reason, "sub_step": sub_step}
            partial = list(job.get("partial_findings") or [])
            if timed_out and partial:
                job["result"] = {
                    "partial": True,
                    "findings": partial,
                    "summary": {"total": len(partial)},
                }
            if stage in STAGE_NAMES:
                job["stages"][STAGE_NAMES.index(stage)]["status"] = status
                if sub_step:
                    sub_steps = job["stages"][STAGE_NAMES.index(stage)]["sub_steps"]
                    sub = next((item for item in sub_steps if item["name"] == sub_step), None)
                    if sub is not None:
                        sub["status"] = status
    finally:
        if temporary is not None:
            temporary.cleanup()


@app.get("/api/cp1/jobs/{job_id}")
def cp1_scan_status(job_id: str) -> dict[str, object]:
    with _scan_jobs_lock:
        job = _scan_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="scan job not found")
        elapsed_ms = int((time.time() - float(job["started_at"])) * 1000)
        if job["status"] == "running" and elapsed_ms >= JOB_TIMEOUT_SECONDS * 1000:
            stage = str(job.get("stage") or "unknown")
            job["status"] = "timed_out"
            job["finished_at"] = time.time()
            job["error"] = {
                "stage": stage,
                "reason": "The scan exceeded its overall time limit.",
                "sub_step": str(job.get("stage_sub_step") or ""),
            }
            if stage in STAGE_NAMES:
                job["stages"][STAGE_NAMES.index(stage)]["status"] = "timed_out"
        payload = {
            "job_id": job["job_id"],
            "status": job["status"],
            "stage": job["stage"],
            "stages": [dict(stage) for stage in job["stages"]],
            "elapsed_ms": elapsed_ms,
            "result": job["result"] if job["status"] in ("done", "timed_out") else None,
            "partial_findings": list(job.get("partial_findings") or []),
            "error": job["error"] if job["status"] in ("failed", "timed_out") else None,
        }
    return payload


@app.post("/api/scan")
def api_scan(request: CP1ScanRequest) -> dict[str, object]:
    """Compatibility alias for the primary frontend scan workflow."""
    return cp1_scan(request)


@app.post("/api/cp1/reproduce-o1")
def cp1_reproduce_o1() -> dict[str, object]:
    """Run O1.1 and return the redacted commit timeline and verification."""
    from backend.services.o1_reproducer import run_reproduction, save_artifacts

    result = run_reproduction()
    save_artifacts(result)
    return result


@app.post("/api/cp1/benchmark/run")
def cp1_benchmark_run() -> dict[str, object]:
    """Run the four-way benchmark on the shared synthetic fixture."""
    return run_benchmark()


@app.post("/api/cp1/rotate/{finding_id}")
def cp1_rotate(finding_id: str, request: CP1RotateRequest | None = None) -> dict[str, object]:
    """Execute the offline-safe four-step rotation state machine."""
    result = rotate(finding_id, force_failure=bool(request and request.force_failure))
    if result.get("state") == "VERIFIED_REVOKED":
        with _rotation_lock:
            updated = _rotated_findings | {finding_id}
            save_cp1_artifact(
                "cp1_rotated_findings", {"finding_ids": sorted(updated)}, ROTATED_FINDINGS_PATH,
            )
            _rotated_findings.update(updated)
        result["finding_id"] = finding_id
        result["status"] = "VERIFIED_REVOKED"
    return result


@app.post("/api/rotate")
def api_rotate(request: APIRotateRequest) -> dict[str, object]:
    """Compatibility endpoint for clients that send the finding ID in JSON."""
    return cp1_rotate(request.finding_id, CP1RotateRequest(force_failure=request.force_failure))


@app.post("/scan", response_model=ScanResponse)
def scan(request: ScanRequest, session: Session = Depends(get_session)) -> ScanResponse:
    try:
        if not request.repo_path.startswith(("http://", "https://", "git://", "git@", "ssh://")):
            request.repo_path = validate_repository(request.repo_path)
            from backend.services.coverage import assert_scan_complete
            coverage = assert_scan_complete(request.repo_path)
        else:
            coverage = None
        count = 0
        findings_count = 0
        scan_id = 0
        if request.analysis_mode in {"history", "full"}:
            count = ingest_repo(request.repo_path, request.repo_id, session)
            findings_count = session.scalar(
                select(func.count()).select_from(HistoricalFindingRow).where(
                    HistoricalFindingRow.repository_id == request.repo_id
                )
            ) or 0
        if request.analysis_mode in {"current", "full"}:
            scan_id, current_findings_count = persist_source_scan(request.repo_path, request.repo_id, session)
            findings_count += current_findings_count
    except ValueError as exc:
        session.rollback()
        logger.warning("Repository scan rejected: repository=%s error=%s", request.repo_id, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        session.rollback()
        logger.exception("Repository scan failed: repository=%s operation=scan", request.repo_id)
        raise HTTPException(status_code=400, detail="repository scan failed") from exc
    return ScanResponse(
        scan_id=scan_id,
        analysis_mode=request.analysis_mode,
        blobs_written=count,
        findings_count=findings_count,
        coverage=coverage,
    )


@app.get("/scans", response_model=list[ScanSummaryResponse])
def scans(session: Session = Depends(get_session)) -> list[ScanSummaryResponse]:
    rows = list(session.scalars(select(ScanRow).order_by(ScanRow.completed_at.desc())))
    return [
        ScanSummaryResponse(
            id=row.id,
            repository_id=row.repository_id,
            files_discovered=row.files_discovered,
            files_scanned=row.files_scanned,
            files_skipped=row.files_skipped,
            findings_count=row.findings_count,
            status=row.status,
            started_at=row.started_at,
            completed_at=row.completed_at,
            duration_ms=max(0, int((row.completed_at - row.started_at).total_seconds() * 1000)),
        )
        for row in rows
    ]


@app.get("/findings", response_model=list[FindingResponse])
def findings(repo_id: str | None = None, session: Session = Depends(get_session)) -> list[FindingResponse]:
    statement = select(FindingRow)
    if repo_id is not None:
        repository_key = repo_id
        if repo_id.isdigit():
            repository_key = session.scalar(
                select(RepositoryRow.repository_id).where(RepositoryRow.id == int(repo_id))
            )
            if repository_key is None:
                return []
        statement = statement.where(FindingRow.repository_id == repository_key)
    statement = statement.order_by(FindingRow.created_at.desc())
    rows = list(session.scalars(statement))
    return [_finding_response(row) for row in rows]


@app.post("/repositories")
def add_repository(request: RepositoryRequest, session: Session = Depends(get_session)) -> dict[str, object]:
    url = _validate_repository_url(request.url)
    repository = session.scalar(select(RepositoryRow).where(RepositoryRow.repository_id == url))
    if repository is None:
        repository = RepositoryRow(
            repository_id=url,
            path=url,
            created_at=datetime.utcnow(),
        )
        session.add(repository)
        session.commit()
        session.refresh(repository)
    return {"id": str(repository.id), "url": repository.path, "last_scan": None, "finding_count": 0}


@app.put("/repositories/{repository_id}")
def update_repository(repository_id: str, request: RepositoryRequest, session: Session = Depends(get_session)) -> dict[str, object]:
    try:
        repo_id = int(repository_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid repository id") from exc

    repository = session.scalar(select(RepositoryRow).where(RepositoryRow.id == repo_id))
    if repository is None:
        raise HTTPException(status_code=404, detail="repository not found")

    updated_url = _validate_repository_url(request.url)
    previous_repository_id = repository.repository_id
    repository.repository_id = updated_url
    repository.path = updated_url

    if previous_repository_id != updated_url:
        session.execute(update(FindingRow).where(FindingRow.repository_id == previous_repository_id).values(repository_id=updated_url))
        session.execute(update(ScanRow).where(ScanRow.repository_id == previous_repository_id).values(repository_id=updated_url))
        session.execute(update(HistoricalFindingRow).where(HistoricalFindingRow.repository_id == previous_repository_id).values(repository_id=updated_url))
        session.execute(update(BlobRecordRow).where(BlobRecordRow.repo_id == previous_repository_id).values(repo_id=updated_url))

    session.commit()
    session.refresh(repository)
    return {
        "id": str(repository.id),
        "url": repository.path,
        "last_scan": session.scalar(
            select(ScanRow.completed_at)
            .where(ScanRow.repository_id == repository.repository_id)
            .order_by(ScanRow.completed_at.desc())
            .limit(1)
        ),
        "finding_count": session.scalar(
            select(func.count()).select_from(FindingRow).where(FindingRow.repository_id == repository.repository_id)
        ) or 0,
    }


@app.delete("/repositories/{repository_id}", status_code=204)
def delete_repository(repository_id: str, session: Session = Depends(get_session)) -> Response:
    try:
        repo_id = int(repository_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid repository id") from exc

    repository = session.scalar(select(RepositoryRow).where(RepositoryRow.id == repo_id))
    if repository is None:
        raise HTTPException(status_code=404, detail="repository not found")

    repository_key = repository.repository_id
    session.execute(delete(FindingRow).where(FindingRow.repository_id == repository_key))
    session.execute(delete(HistoricalFindingRow).where(HistoricalFindingRow.repository_id == repository_key))
    session.execute(delete(BlobRecordRow).where(BlobRecordRow.repo_id == repository_key))
    session.execute(delete(ScanRow).where(ScanRow.repository_id == repository_key))
    session.execute(delete(RepositoryRow).where(RepositoryRow.id == repo_id))
    session.commit()
    return Response(status_code=204)


@app.get("/repositories")
def repositories(session: Session = Depends(get_session)) -> list[dict[str, object]]:
    rows = list(session.scalars(select(RepositoryRow).order_by(RepositoryRow.created_at.desc())))
    result = []
    for row in rows:
        last_scan = session.scalar(
            select(ScanRow.completed_at)
            .where(ScanRow.repository_id == row.repository_id)
            .order_by(ScanRow.completed_at.desc())
            .limit(1)
        )
        finding_count = session.scalar(
            select(func.count()).select_from(FindingRow).where(FindingRow.repository_id == row.repository_id)
        ) or 0
        result.append({
            "id": str(row.id),
            "repository_id": row.repository_id,
            "url": row.path,
            "last_scan": last_scan,
            "finding_count": finding_count,
        })
    return result


@app.post("/repositories/{repository_id}/scan")
def scan_repository(repository_id: str, session: Session = Depends(get_session)) -> dict[str, object]:
    try:
        repository = session.scalar(select(RepositoryRow).where(RepositoryRow.id == int(repository_id)))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid repository id") from exc
    if repository is None:
        raise HTTPException(status_code=404, detail="repository not found")

    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        pipeline_findings = run_pipeline(repository.path)
        session.execute(delete(FindingRow).where(FindingRow.repository_id == repository.repository_id))
        completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        scan = ScanRow(
            repository_id=repository.repository_id,
            started_at=started_at,
            completed_at=completed_at,
            files_discovered=0,
            files_scanned=0,
            files_skipped=0,
            findings_count=len(pipeline_findings),
            status="completed",
        )
        session.add(scan)
        session.flush()
        session.add_all([
            FindingRow(
                finding_id=hashlib.sha256(
                    f"{repository.repository_id}:{finding.get('commit_sha')}:{finding.get('file')}:{finding.get('line')}".encode()
                ).hexdigest(),
                scan_id=scan.id,
                repository_id=repository.repository_id,
                file_path=str(finding.get("file", "")),
                line_number=int(finding.get("line", 1)),
                secret_type=str(finding.get("secret_type", "generic_high_entropy")),
                detector=str(finding.get("rule_id", "gitleaks")),
                confidence=float(finding.get("ml_confidence") or 0.0),
                secret_hash=str(finding.get("secret_hash", "")),
                masked_preview=str(finding.get("masked_preview", "")),
                status="open",
                created_at=completed_at,
                classification=str(finding.get("classification", "UNKNOWN")),
                validation_status=str(finding.get("validation_status", "NOT_CHECKED")),
                criticality=str(finding.get("criticality_level", "UNKNOWN")),
                features=dict(finding.get("features", {})),
                ml_verdict=str(finding.get("ml_verdict", "NOT_AVAILABLE")),
                is_current=bool(finding.get("is_current", True)),
                is_historical=bool(finding.get("is_historical", False)),
                commit_sha=str(finding.get("commit_sha", "working-tree")),
            )
            for finding in pipeline_findings
        ])
        session.commit()
    except Exception as exc:
        session.rollback()
        logger.exception("Repository scan failed: repository=%s", repository.repository_id)
        raise HTTPException(status_code=400, detail="repository scan failed") from exc

    return {
        "repository_id": repository.repository_id,
        "scan_id": scan.id,
        "last_scan": completed_at,
        "finding_count": len(pipeline_findings),
    }


@app.get("/metrics", response_model=MetricsResponse)
def metrics(session: Session = Depends(get_session)) -> MetricsResponse:
    commit_rows = session.execute(select(BlobRecordRow.repo_id, BlobRecordRow.commit_hash)).all()
    current_hashes = set(session.scalars(select(FindingRow.secret_hash)))
    historical_hashes = set(session.scalars(select(HistoricalFindingRow.secret_hash)))
    historical_findings = session.scalar(select(func.count()).select_from(HistoricalFindingRow)) or 0
    classification_rows = list(session.scalars(select(FindingRow))) + list(session.scalars(select(HistoricalFindingRow)))
    classification_counts = {
        value: sum(row.classification == value for row in classification_rows)
        for value in Classification
    }
    return MetricsResponse(
        repositories=session.scalar(select(func.count()).select_from(RepositoryRow)) or 0,
        scans=session.scalar(select(func.count()).select_from(ScanRow)) or 0,
        commits_analyzed=len({(repo_id, commit_hash) for repo_id, commit_hash in commit_rows}),
        files_scanned=session.scalar(select(func.coalesce(func.sum(ScanRow.files_scanned), 0))) or 0,
        historical_files_recovered=session.scalar(
            select(func.count(func.distinct(BlobRecordRow.file_path)))
            .select_from(BlobRecordRow)
            .where(BlobRecordRow.is_head.is_(False))
        ) or 0,
        secrets_detected=len(current_hashes | historical_hashes),
        current_secrets=len(current_hashes),
        historical_secrets=len(historical_hashes),
        high_confidence_findings=(session.scalar(
            select(func.count()).select_from(FindingRow).where(FindingRow.confidence >= 0.8)
        ) or 0) + (session.scalar(
            select(func.count()).select_from(HistoricalFindingRow).where(HistoricalFindingRow.confidence >= 0.8)
        ) or 0),
        historical_findings=historical_findings,
        total_findings=(session.scalar(select(func.count()).select_from(FindingRow)) or 0) + historical_findings,
        true_secrets=classification_counts[Classification.TRUE_SECRET],
        false_positives=classification_counts[Classification.FALSE_POSITIVE],
        test_fixtures=classification_counts[Classification.TEST_FIXTURE],
        unknown_findings=classification_counts[Classification.UNKNOWN] + classification_counts[Classification.EXAMPLE_DOCUMENTATION],
        current_findings=session.scalar(select(func.count()).select_from(FindingRow)) or 0,
        high_findings=sum(row.criticality == "HIGH" for row in classification_rows),
        medium_findings=sum(row.criticality == "MEDIUM" for row in classification_rows),
        low_findings=sum(row.criticality == "LOW" for row in classification_rows),
    )


@app.get("/metrics/summary")
def metrics_summary(repo_id: str | None = None, session: Session = Depends(get_session)) -> dict[str, object]:
    if repo_id is None:
        return metrics(session).model_dump()
    current_rows = list(session.scalars(select(FindingRow).where(FindingRow.repository_id == repo_id)))
    historical_rows = list(session.scalars(select(HistoricalFindingRow).where(HistoricalFindingRow.repository_id == repo_id)))
    rows = current_rows + historical_rows
    counts = {value: sum(row.classification == value for row in rows) for value in Classification}
    return {
        "repositories": 1 if rows else 0,
        "scans": len({row.scan_id for row in current_rows}),
        "commits_analyzed": len({row.commit_hash for row in historical_rows}),
        "files_scanned": 0,
        "historical_files_recovered": len({row.file_path for row in historical_rows}),
        "secrets_detected": len({row.secret_hash for row in rows}),
        "current_secrets": len({row.secret_hash for row in current_rows}),
        "historical_secrets": len({row.secret_hash for row in historical_rows}),
        "high_confidence_findings": sum((row.confidence or 0) >= 0.8 for row in rows),
        "historical_findings": len(historical_rows),
        "total_findings": len(rows),
        "true_secrets": counts[Classification.TRUE_SECRET],
        "false_positives": counts[Classification.FALSE_POSITIVE],
        "test_fixtures": counts[Classification.TEST_FIXTURE],
        "unknown_findings": counts[Classification.UNKNOWN] + counts[Classification.EXAMPLE_DOCUMENTATION],
        "current_findings": len(current_rows),
        "high_findings": sum(row.criticality == "HIGH" for row in rows),
        "medium_findings": sum(row.criticality == "MEDIUM" for row in rows),
        "low_findings": sum(row.criticality == "LOW" for row in rows),
    }


@app.get("/metrics/baseline")
def baseline_metrics(response: Response) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        report = evaluate()
    except (OSError, ValueError, RuntimeError) as exc:
        return {
            "evaluation_valid": False,
            "evaluation_error": f"Evaluation unavailable: {exc}",
            "dataset_size": 0,
            "test_set_size": 0,
        }
    save_cp1_artifact("baseline_metrics", report, BASELINE_METRICS_PATH)
    return report


@app.get("/repos/{repo_id}/commits", response_model=list[CommitResponse])
def commits(repo_id: str, session: Session = Depends(get_session)) -> list[CommitResponse]:
    repository = session.scalar(select(RepositoryRow).where(RepositoryRow.repository_id == repo_id))
    rows = get_commits(repo_id, session)
    if repository is None:
        return []
    result = []
    for row in rows:
        try:
            details = get_commit_details(repository.path, row.commit_hash)
        except Exception:
            details = {}
        result.append(
            CommitResponse(
                commit_hash=row.commit_hash,
                commit_timestamp=row.commit_timestamp,
                message=details.get("message"),
                author=details.get("author"),
                parent_hash=details.get("parent_hash"),
                short_hash=details.get("short_hash"),
                parents=details.get("parents", []),
            )
        )
    return result


@app.get("/repos/{repo_id}/commits/{commit_hash}", response_model=CommitDetailsResponse)
def commit_details(repo_id: str, commit_hash: str, session: Session = Depends(get_session)) -> CommitDetailsResponse:
    repository = session.scalar(select(RepositoryRow).where(RepositoryRow.repository_id == repo_id))
    if repository is None:
        raise HTTPException(status_code=404, detail="repository not found")
    try:
        return CommitDetailsResponse(**get_commit_details(repository.path, commit_hash))
    except (git.BadName, ValueError, OSError) as exc:
        raise HTTPException(status_code=404, detail="commit not found") from exc


@app.get("/findings/{finding_id}", response_model=FindingResponse)
def finding_detail(finding_id: str, session: Session = Depends(get_session)) -> FindingResponse:
    row = session.scalar(select(FindingRow).where(FindingRow.finding_id == finding_id))
    if row is None:
        raise HTTPException(status_code=404, detail="finding not found")
    return FindingResponse.model_validate(row, from_attributes=True)


@app.get("/historical-findings", response_model=list[HistoricalFindingResponse])
def historical_findings(
    repo_id: str | None = None,
    session: Session = Depends(get_session),
) -> list[HistoricalFindingResponse]:
    result = []
    for row in get_historical_findings(repo_id, session):
        repository = session.scalar(select(RepositoryRow).where(RepositoryRow.repository_id == row.repository_id))
        details = {}
        if repository is not None:
            try:
                details = get_commit_details(repository.path, row.commit_hash)
            except Exception:
                details = {}
        result.append(HistoricalFindingResponse(
            id=row.id,
            finding_id=row.finding_id,
            repository_id=row.repository_id,
            commit_hash=row.commit_hash,
            commit_timestamp=row.commit_timestamp,
            file_path=row.file_path,
            line_number=row.line_number,
            secret_type=row.secret_type,
            detector=row.detector,
            confidence=row.confidence,
            secret_hash=row.secret_hash,
            masked_preview=row.masked_preview,
            status=row.status,
            classification=row.classification,
            validation_status=row.validation_status,
            criticality=row.criticality,
            features=row.features or {},
            ml_verdict=row.ml_verdict,
            is_current=False,
            is_historical=True,
            commit_message=details.get("message"),
            author=details.get("author"),
            first_seen_commit=row.commit_hash,
            last_seen_commit=row.commit_hash,
            removed_from_current_source=True,
        ))
    return result


@app.get("/repos/{repo_id}/commits/{commit_hash}/blobs", response_model=list[BlobResponse])
def commit_blobs(repo_id: str, commit_hash: str, session: Session = Depends(get_session)) -> list[BlobRecordRow]:
    return get_blobs_for_commit(repo_id, commit_hash, session)


@app.get("/repos/{repo_id}/deleted-blobs", response_model=list[BlobResponse])
def deleted_blobs(repo_id: str, session: Session = Depends(get_session)) -> list[BlobRecordRow]:
    return get_deleted_blobs(repo_id, session)


@app.get("/health")
def health() -> dict[str, str]:
    try:
        check_database()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok", "db": "ok"}
