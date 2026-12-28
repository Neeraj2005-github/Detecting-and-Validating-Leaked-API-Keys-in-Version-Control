"""Loopback operator API for the integrated SecretGuard research lab."""

from functools import lru_cache
import hmac
import json
import os
from pathlib import Path
import sqlite3
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Path as ApiPath, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.services.workbench import Workbench, WorkbenchError

app = FastAPI(title="SecretGuard operator workbench", version="1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173",
                                                 "http://127.0.0.1:5174", "http://localhost:5174"],
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"],
                   expose_headers=["Content-Disposition"])
Identifier = Annotated[str, ApiPath(pattern=r"^[a-f0-9]{64}$")]
Alias = Annotated[str, ApiPath(pattern=r"^[a-z][a-z0-9-]{0,39}$")]
ROOT = Path(__file__).resolve().parents[1]


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class ScanOperation(Operation):
    history: StrictBool = True


@lru_cache(maxsize=1)
def settings():
    try:
        from re import fullmatch

        location = Path(os.environ["SECRETGUARD_WORKBENCH_CONFIG"]).resolve(strict=True)
        config = json.loads(location.read_text(encoding="utf-8"))
        keys = [config[name] for name in ("operator_token", "assessor_token", "identity_key", "signing_key")]
        if not all(fullmatch(r"[a-f0-9]{64}", key) for key in keys) or len(set(keys)) != len(keys):
            raise ValueError("invalid server keys")
        if not config["repositories"] or any(not fullmatch(r"[a-z][a-z0-9-]{0,39}", alias) for alias in config["repositories"]):
            raise ValueError("invalid repository alias")
        if any(not fullmatch(r"[a-f0-9]{64}", key) for key in config["bindings"]):
            raise ValueError("invalid binding key")
        service = Workbench(location.parent, config["repositories"], config["bindings"], identity_key=keys[2], signing_key=keys[3])
    except (OSError, ValueError, LookupError, TypeError, sqlite3.Error) as exc:
        raise WorkbenchError(503, "workbench_configuration_unavailable") from exc
    return service, keys[0], keys[1]


def authorized(authorization: Annotated[str | None, Header()] = None):
    service, operator, assessor = settings()
    candidate = (authorization or "").encode("utf-8")
    assessor_match = hmac.compare_digest(candidate, ("Bearer " + assessor).encode("ascii"))
    operator_match = hmac.compare_digest(candidate, ("Bearer " + operator).encode("ascii"))
    if not (assessor_match or operator_match):
        raise WorkbenchError(401, "operator_authorization_required")
    return service, assessor_match


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, _error):
    return JSONResponse({"detail": "invalid_request"}, status_code=422)


@app.exception_handler(WorkbenchError)
async def workbench_error(_request, error):
    return JSONResponse({"detail": error.reason}, status_code=error.status)


@app.middleware("http")
async def protect_responses(request: Request, call_next):
    if request.client is None or request.client.host not in {"127.0.0.1", "::1"}:
        response = JSONResponse({"detail": "loopback_required"}, status_code=403)
    else:
        response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/workbench/repositories")
def repositories(access=Depends(authorized)):
    service, assessor = access
    return {"repositories": sorted(service.repositories), "can_assess": assessor, "scans": service.list_scans()}


@app.post("/api/workbench/repositories/{repository}/scans")
def scan(repository: Alias, operation: ScanOperation, access=Depends(authorized)):
    return access[0].scan(repository, str(operation.request_id), operation.history)


@app.get("/api/workbench/scans/{scan_id}")
def scan_detail(scan_id: Identifier, access=Depends(authorized)):
    return access[0].scan_detail(scan_id)


@app.get("/api/workbench/findings/{finding}")
def finding_detail(finding: Identifier, access=Depends(authorized)):
    return access[0].finding(finding)


@app.post("/api/workbench/findings/{finding}/assessments")
def assessment(finding: Identifier, operation: Operation, access=Depends(authorized)):
    return access[0].finding(finding, assessment=str(operation.request_id), can_assess=access[1])


@app.get("/api/workbench/findings/{finding}/export")
def sanitized_export(finding: Identifier, access=Depends(authorized)):
    return JSONResponse({"schema_version": 1, "case": access[0].finding(finding)},
                        headers={"Content-Disposition": 'attachment; filename="secretguard-case.json"'})


@app.get("/api/workbench/research")
def research(_access=Depends(authorized)):
    try:
        reports = ROOT / "docs" / "research-evaluation"
        detection = json.loads((reports / "re05" / "evidence.json").read_text(encoding="utf-8"))
        lifecycle = json.loads((reports / "re06" / "evidence.json").read_text(encoding="utf-8"))
        comparison = detection["scanner_comparison"]["validation"]
        return {"status": "DEVELOPMENT_ONLY", "formal_acceptance": lifecycle["formal_acceptance"],
                "candidate_validation": detection["models"][detection["candidate_winner"]]["metrics"],
                "detection_validation": {arm: comparison[arm]["metrics"] for arm in ("B5", "P1")},
                "history_only_validation_eligible": detection["validation_history_only_eligible_occurrences"],
                "lifecycle": {partition: {arm: lifecycle[partition]["lifecycle"][arm] for arm in ("L3", "L4")}
                              for partition in ("train", "validation")}}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise WorkbenchError(503, "registered_research_evidence_unavailable") from exc
