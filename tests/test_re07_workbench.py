import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend import workbench_api
from backend.services import lifecycle_journal, workbench_scan
from backend.services.workbench import Workbench, open_database
from scripts.re07_demo import change, create, git
from src.shd.cli import main as cli

PREFIX = "/api/workbench"
NOW = 1800000000


def auth(value):
    return {"Authorization": "Bearer " + value}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    config_path, markers, first = create(tmp_path, now=NOW)
    config = json.loads(config_path.read_text())
    monkeypatch.setenv("SECRETGUARD_WORKBENCH_CONFIG", str(config_path))
    workbench_api.settings.cache_clear()
    workspace, operator, assessor = workbench_api.settings()
    clock = [NOW]
    workspace.clock = lambda: clock[0]
    with TestClient(workbench_api.app, base_url="http://localhost", client=("127.0.0.1", 41000)) as client:
        yield client, workspace, config, auth(assessor), auth(operator), markers, first, clock
    workbench_api.settings.cache_clear()


def run_scan(client, headers, history=True, request=None):
    response = client.post(PREFIX + "/repositories/synthetic-demo/scans", headers=headers,
                           json={"request_id": request or str(uuid4()), "history": history})
    assert response.status_code == 200, response.text
    return response.json()


def case_id(config, marker):
    key = config["identity_key"]
    token = hmac.new(key.encode(), marker.encode(), hashlib.sha256).hexdigest()
    return workbench_scan.identity(key, "finding", "synthetic-demo", token)


def assess(client, headers, finding, request=None):
    response = client.post(f"{PREFIX}/findings/{finding}/assessments", headers=headers,
                           json={"request_id": request or str(uuid4())})
    assert response.status_code == 200, response.text
    return response.json()


def test_operator_workflow_and_reopening(lab, caplog, tmp_path):
    client, service, config, assessor, operator, markers, first, clock = lab
    responses = []
    retry = str(uuid4())
    scan = run_scan(client, operator, request=retry)
    assert run_scan(client, operator, request=retry) == scan
    assert scan["status"] == "COMPLETE"
    assert scan["coverage"]["commits_actually_scanned"] == 2
    scan_path = f"{PREFIX}/scans/{scan['id']}"
    page = client.get(scan_path, headers=operator).json()
    assert len(page["findings"]) == len(markers)
    responses.append(page)
    finding = case_id(config, markers["rotation"])
    route = f"{PREFIX}/findings/{finding}"
    detail = client.get(route, headers=operator).json()
    assert detail["current"] is False and detail["historical"] is True
    assert detail["occurrences"][0]["commit"] == first
    assert detail["decision"] is None
    denied = client.post(route + "/assessments", headers=operator, json={"request_id": str(uuid4())})
    assert denied.status_code == 403 and denied.json()["detail"] == "BLOCKED"
    active = assess(client, assessor, finding)["decision"]
    assert active["validity"] == "ACTIVE" and not active["accepted"]
    responses.append(active)
    change(service.data, "rotate", now=clock[0])
    partial = assess(client, assessor, finding)["decision"]
    assert partial["remediation"] == "ISSUER_ROTATION_VERIFIED" and not partial["accepted"]
    assert sorted(partial["missing"]) == ["migration", "receipt"]
    change(service.data, "migrate", now=clock[0])
    request = str(uuid4())
    verified = assess(client, assessor, finding, request)
    assert verified["decision"]["accepted"] and verified["decision"]["transition"] == "RECOVERED"
    assert assess(client, assessor, finding, request) == verified
    workspace = Workbench(service.data, config["repositories"], config["bindings"], identity_key=config["identity_key"],
                          signing_key=config["signing_key"], state_clock=lambda: clock[0])
    assert workspace.finding(finding)["audit_tail"] == verified["audit_tail"]
    change(service.data, "withdraw", now=clock[0])
    reopened = assess(client, assessor, finding)
    assert reopened["decision"]["transition"] == "REOPENED" and not reopened["decision"]["accepted"]
    assert any(item["accepted"] for item in reopened["timeline"][:-1])
    change(service.data, "restore", now=clock[0])
    assert assess(client, assessor, finding)["decision"]["transition"] == "RECOVERED"
    clock[0] += 301
    stale = client.get(route, headers=operator).json()
    assert stale["decision"]["transition"] == "REOPENED" and not stale["decision"]["accepted"]
    assert stale["decision"]["validity"] == "UNKNOWN"
    exported = client.get(route + "/export", headers=operator)
    assert exported.status_code == 200 and exported.headers["Cache-Control"] == "no-store"
    responses += [verified, reopened, stale, exported.json()]
    output = tmp_path / "cli.json"
    assert cli(["workbench-scan", "synthetic-demo", "--out", str(output)]) == 0
    cli_result = json.loads(output.read_text(encoding="utf-8"))
    assert {entry["id"] for entry in cli_result["findings"]} == {entry["id"] for entry in page["findings"]}
    audit_bytes = service.database.read_bytes()
    for marker in markers.values():
        assert marker not in json.dumps(responses) + caplog.text + output.read_text(encoding="utf-8")
        assert marker.encode() not in audit_bytes
    assert not list(service.data.glob("p1-*"))


@pytest.mark.parametrize(("scenario", "expected"), [("active", "ACTIVE"), ("expired", "EXPIRED"),
    ("invalid", "INVALID"), ("unsupported", "UNSUPPORTED"), ("unknown", "UNKNOWN"), ("blocked", "BLOCKED")])
def test_validity_and_untrusted_input(lab, scenario, expected):
    client, _, config, assessor, operator, markers, _, _ = lab
    assert client.get(PREFIX + "/repositories").status_code == 401
    assert client.post(PREFIX + "/repositories/synthetic-demo/scans", headers=assessor,
                       json={"request_id": str(uuid4()), "history": markers[scenario], "policy": "L1"}).json() == {"detail": "invalid_request"}
    assert client.post(PREFIX + "/repositories/arbitrary-path/scans", headers=assessor,
                       json={"request_id": str(uuid4())}).status_code == 404
    run_scan(client, operator)
    finding = case_id(config, markers[scenario])
    status = assess(client, assessor, finding)["decision"]
    assert status["validity"] == expected and not status["accepted"]


def test_unavailable_partial_and_integrity(lab):
    client, service, config, assessor, operator, markers, _, clock = lab
    run_scan(client, operator)
    finding = case_id(config, markers["rotation"])
    assert assess(client, assessor, finding)["decision"]["validity"] == "ACTIVE"
    issuer_backup = service.issuer.with_suffix(".backup")
    service.issuer.rename(issuer_backup)
    try:
        assert assess(client, assessor, finding)["decision"]["validity"] == "UNKNOWN"
    finally:
        issuer_backup.rename(service.issuer)
    change(service.data, "rotate", now=clock[0])
    change(service.data, "migrate", now=clock[0])
    assert assess(client, assessor, finding)["decision"]["accepted"]
    scan = run_scan(client, operator, history=False)
    assert scan["status"] == "PARTIAL" and scan["coverage"]["commits_actually_scanned"] == 0
    updated = client.get(f"{PREFIX}/findings/{finding}", headers=operator).json()
    assert updated["decision"]["transition"] == "REOPENED" and "history" in updated["decision"]["missing"]
    with sqlite3.connect(service.database) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE eglr_decisions SET payload='{}'")
        db.execute("DROP TRIGGER eglr_evidence_update")
        db.execute("UPDATE eglr_evidence SET payload='{}'")
    response = client.get(f"{PREFIX}/findings/{finding}", headers=operator)
    assert response.status_code == 409 and response.json()["detail"] == "audit_or_case_integrity_invalid"


def test_snapshot_excludes_repository_config_and_failed_scan(lab, monkeypatch):
    client, service, config, assessor, operator, _, _, _ = lab
    repo = Path(config["repositories"]["synthetic-demo"])
    # The scanner projects Git objects and refs. A local config unreadable as Git config stays outside the projection.
    (repo / ".git" / "config").write_text("not a valid git config\n", encoding="ascii")
    assert run_scan(client, operator)["status"] == "COMPLETE"
    monkeypatch.setattr(workbench_scan, "GIT_TIMEOUT", 0)
    failure = run_scan(client, operator)
    assert failure["status"] == "FAILED" and failure["coverage"] is None
    assert failure["findings_count"] == 0
    assert not list(service.data.glob("p1-*"))


def test_storage_failure_and_registered_research(lab):
    client, service, _, assessor, _, _, _, _ = lab
    response = client.get(PREFIX + "/research", headers=assessor)
    assert response.status_code == 200, response.text
    assert response.json()["history_only_validation_eligible"] == 0
    path = service.database.with_suffix(".backup")
    service.database.rename(path)
    try:
        assert client.get(PREFIX + "/repositories", headers=assessor).status_code == 503
        assert not service.database.exists()
    finally:
        path.rename(service.database)


@pytest.mark.parametrize("corruption", ["wrong_owner", "unlinked"])
def test_mismatched_successor_cannot_close(lab, corruption):
    client, service, config, assessor, operator, markers, _, clock = lab
    run_scan(client, operator)
    finding = case_id(config, markers["rotation"])
    change(service.data, "rotate", now=clock[0])
    change(service.data, "migrate", now=clock[0])
    with sqlite3.connect(service.issuer) as db:
        replacement = config["bindings"][finding]["replacement"]
        if corruption == "wrong_owner":
            db.execute("UPDATE credential_terms SET owner=? WHERE id=?", ("id_" + "5" * 32, replacement))
        else:
            db.execute("UPDATE credential SET replaces=NULL WHERE id=?", (replacement,))
    decision = assess(client, assessor, finding)["decision"]
    assert decision["validity"] == "REVOKED"
    assert not decision["accepted"] and not decision["issuer_rotation_verified"]
    assert ("ownership" if corruption == "wrong_owner" else "lineage") in decision["missing"]


def test_interrupted_case_write_rolls_back_and_retries(lab, monkeypatch):
    client, service, config, assessor, operator, markers, _, _ = lab
    run_scan(client, operator)
    finding = case_id(config, markers["rotation"])
    request_id = str(uuid4())
    original = lifecycle_journal.record

    def interrupted(*args, **kwargs):
        original(*args, **kwargs)
        raise sqlite3.OperationalError("injected failure after journal write")

    with monkeypatch.context() as patch:
        patch.setattr(lifecycle_journal, "record", interrupted)
        response = client.post(f"{PREFIX}/findings/{finding}/assessments", headers=assessor,
                               json={"request_id": request_id})
        assert response.status_code == 503
    with sqlite3.connect(service.database) as db:
        for table in ("eglr_incidents", "eglr_evidence", "eglr_decisions", "workbench_cases", "workbench_requests"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
    assert len(assess(client, assessor, finding, request_id)["timeline"]) == 1


def test_scope_is_exact_repository_and_loopback_only(lab, tmp_path):
    client, service, config, _, operator, markers, _, _ = lab
    service.repositories["second-alias"] = service.repositories["synthetic-demo"]
    scan = service.scan("second-alias", str(uuid4()))
    credential = hmac.new(service.identity_key.encode(), markers["rotation"].encode(), hashlib.sha256).hexdigest()
    other_finding = workbench_scan.identity(service.identity_key, "finding", "second-alias", credential)
    assert scan["findings_count"] == len(markers)
    blocked = service.finding(other_finding, assessment=str(uuid4()), can_assess=True)
    assert blocked["decision"]["validity"] == "BLOCKED"
    assert blocked["latest_assessment_reason"] == "local_issuer_binding_missing"
    with TestClient(workbench_api.app, base_url="http://localhost", client=("192.0.2.12", 41000)) as remote:
        assert remote.get(PREFIX + "/repositories", headers=operator).json() == {"detail": "loopback_required"}


def test_operational_store_cannot_initialize_over_research_store(tmp_path):
    protected = tmp_path / "operations.sqlite3"
    with sqlite3.connect(protected) as db:
        db.execute("CREATE TABLE research_marker(id TEXT PRIMARY KEY)")
    before = protected.read_bytes()
    from backend.services.workbench import WorkbenchError

    with pytest.raises(WorkbenchError, match="operational_database_contract_invalid"):
        Workbench(tmp_path, {}, {}, identity_key="fixture-identity", signing_key="fixture-signing")
    assert protected.read_bytes() == before


def test_concurrent_scan_requests_retry_to_one_receipt(lab, monkeypatch):
    import backend.services.workbench as operations

    client, _, _, _, operator, _, _, _ = lab
    entered, release = Event(), Event()
    scanner = operations.scan_repository

    def bounded_wait(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return scanner(*args, **kwargs)

    monkeypatch.setattr(operations, "scan_repository", bounded_wait)
    request = str(uuid4())
    with ThreadPoolExecutor(1) as executor:
        future = executor.submit(run_scan, client, operator, request=request)
        try:
            assert entered.wait(10)
            conflict = client.post(PREFIX + "/repositories/synthetic-demo/scans", headers=operator,
                                   json={"request_id": request})
            assert conflict.status_code == 409
            assert conflict.json() == {"detail": "scan_in_progress"}
        finally:
            release.set()
        receipt = future.result(30)
    assert run_scan(client, operator, request=request) == receipt
    assert client.get(PREFIX + "/repositories", headers=operator).json()["scans"] == [receipt]


def test_concurrent_assessments_keep_one_journal_decision(lab):
    client, _, config, assessor, operator, markers, _, _ = lab
    run_scan(client, operator)
    finding = case_id(config, markers["rotation"])
    request = str(uuid4())
    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(lambda _: assess(client, assessor, finding, request), range(2)))
    assert results[0] == results[1]
    assert len(results[0]["timeline"]) == 1
    assert results[0]["decision"]["validity"] == "ACTIVE"


def test_paths_git_environment_and_object_boundaries(lab, monkeypatch, tmp_path):
    client, _, config, _, operator, markers, _, _ = lab
    payload = {"request_id": str(uuid4())}
    for alias in ("%2e%2e", "synthetic-demo%2f..%2fother", "synthetic-demo%20%26%20other"):
        response = client.post(f"{PREFIX}/repositories/{alias}/scans", headers=operator, json=payload)
        assert response.status_code in {404, 422}
    assert client.get(PREFIX + "/repositories", headers=operator).json()["scans"] == []
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "unapproved"))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "not-a-valid-count")
    assert run_scan(client, operator)["findings_count"] == len(markers)
    repository = Path(config["repositories"]["synthetic-demo"])
    alternate = repository / ".git" / "objects" / "info" / "alternates"
    alternate.write_text(str(tmp_path / "unapproved-objects"), encoding="utf-8")
    refused = run_scan(client, operator)
    assert refused["status"] == "FAILED"
    assert refused["reason"] == "unsupported_repository_metadata"
