"""Exercise fresh initialization, live loopback API and EGLR using synthetic data."""

from contextlib import contextmanager
import json
import os
import socket
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from backend.services.experiment_outputs import new_run_directory, write_json_once
from scripts.re07_demo import change, create

PREFIX = "/api/workbench"


@contextmanager
def server(config, log):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with log.open("xb") as output:
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.workbench_api:app", "--host",
                                    "127.0.0.1", "--port", str(port), "--no-proxy-headers", "--no-access-log"],
                                   env={**os.environ, "SECRETGUARD_WORKBENCH_CONFIG": str(config)},
                                   stdout=output, stderr=subprocess.STDOUT)
        try:
            opener = build_opener(ProxyHandler({}))
            origin = f"http://127.0.0.1:{port}"
            key = json.loads(config.read_text(encoding="utf-8"))["assessor_token"]

            def query(route, payload=None):
                data = json.dumps(payload).encode() if payload is not None else None
                request = Request(origin + PREFIX + route, data=data, headers={"Authorization": f"Bearer {key}",
                                                                              "Content-Type": "application/json"})
                with opener.open(request, timeout=30) as response:
                    return json.load(response)

            deadline = monotonic() + 30
            while True:
                if process.poll() is not None or monotonic() > deadline:
                    raise RuntimeError("workbench server failed to start")
                try:
                    query("/repositories")
                    break
                except URLError:
                    sleep(0.25)
            yield query
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def exercise(out):
    config, markers, original_commit = create(out / "isolated-lab")
    database = config.parent / "operations.sqlite3"
    if database.exists():
        raise RuntimeError("expected a new operational database")
    with server(config, out / "server-startup.log") as call:
        receipt = call("/repositories/synthetic-demo/scans", {"request_id": str(uuid4()), "history": True})
        scan = call(f"/scans/{receipt['id']}")
        assert scan["status"] == "COMPLETE" and scan["findings_count"] == len(markers)
        finding = next(item for item in scan["findings"] if item["historical"] and not item["current"])
        route = f"/findings/{finding['id']}"
        detail = call(route)
        assert any(row["commit"] == original_commit for row in detail["occurrences"])
        active = call(route + "/assessments", {"request_id": str(uuid4())})["decision"]
        assert active["validity"] == "ACTIVE" and not active["accepted"]
        change(config.parent, "rotate")
        partial = call(route + "/assessments", {"request_id": str(uuid4())})["decision"]
        assert partial["remediation"] == "ISSUER_ROTATION_VERIFIED" and not partial["accepted"]
        change(config.parent, "migrate")
        closed = call(route + "/assessments", {"request_id": str(uuid4())})["decision"]
        assert closed["remediation"] == "REMEDIATION_VERIFIED" and closed["accepted"]
        change(config.parent, "withdraw")
        reopened = call(route + "/assessments", {"request_id": str(uuid4())})
        assert reopened["decision"]["transition"] == "REOPENED" and not reopened["decision"]["accepted"]
    with server(config, out / "server-restart.log") as call:
        persisted = call(route)
        assert persisted["audit_tail"] == reopened["audit_tail"] and persisted["timeline"] == reopened["timeline"]
        export = call(route + "/export")
        checked = json.dumps([scan, detail, active, partial, closed, reopened, persisted, export]).encode()
        for marker in markers.values():
            assert marker.encode() not in checked and marker.encode() not in database.read_bytes()
    return {"status": "PASS", "credential_scope": "synthetic local issuer", "scan_found": scan["findings_count"],
            "history_commits": scan["coverage"]["commits_actually_scanned"], "verified_after_migration": True,
            "reopened_after_withdrawal": True, "audit_rows_after_restart": len(persisted["timeline"]),
            "synthetic_marker_leaks": 0}


if __name__ == "__main__":
    run = new_run_directory("re07-clean-smoke")
    print(run, flush=True)
    write_json_once(run / "result.json", exercise(run))
