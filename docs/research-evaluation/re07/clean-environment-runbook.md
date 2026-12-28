# Windows installation and demonstration

The recorded setup uses Python 3.12.7, Node.js 24.8.0, npm 11.6.0, Git for Windows 2.50.1 and Gitleaks 8.18.4 for the archived baseline. SQLite comes with Python. The operational P1 scanner requires Git. The lifecycle runs in a local SQLite issuer. A PowerShell execution policy that blocks `npm.ps1` can still run `npm.cmd`.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install pip==26.2
.venv\Scripts\python.exe -m pip install -r requirements.txt -c docs/research-evaluation/re07/python-workbench-win-py312.lock.txt
Push-Location frontend
npm.cmd ci
Pop-Location
```

Use the Windows CPython 3.12 constraints for the verified serving environment. The isolated lab exercise starts with empty operational and issuer locations. A fresh install requires access to the locked distribution artifacts. The RE-05 model environment uses the separate [research model constraints](python-research-models-win-py312.lock.txt). The workbench does not use these frozen classifiers for operational decisions.

## Start the local workbench

```powershell
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$env:SECRETGUARD_WORKBENCH_CONFIG = & $python -m scripts.re07_demo create
& $python -m uvicorn backend.workbench_api:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In a second PowerShell window run `npm.cmd run dev -- --host 127.0.0.1` from `frontend`. Open `http://127.0.0.1:5173/workbench`. Retrieve the assessor token from the private generated workbench config and paste it into the form. Use the operator token to exercise read-only issuer access. The environment variable `VITE_WORKBENCH_URL` can change the local API origin. The `SECRETGUARD_WORKBENCH_CONFIG` file and its parent directory must stay private to the designated lab principal. On Windows verify effective ACLs before sharing a workspace. A configuration or key rotation needs a deliberate new lab workspace or a reviewed migration.

The application provisions `operations.sqlite3` beside that config. The demo command initializes the separate `issuer.sqlite3`. Research artifacts have their own paths. Reproducing the development catalog uses [RE-04 instructions](../re04/report.md), [RE-05 instructions](../re05/reproducibility.md) and [RE-06 instructions](../re06/reproducibility.md). Workbench startup does not modify them.

## Demonstrate detection and lifecycle

1. Start a scan for `synthetic-demo` with history selected. Open the `History only` finding. Assess it and confirm the original is `ACTIVE` and remediation is on `HOLD`.
2. Run `python -m scripts.re07_demo rotate --directory <lab-directory>` in the issuer console. Reassess and confirm issuer-only verification with migration and receipt outstanding.
3. Run the same command with `migrate`. Reassess and inspect recovery, accepted remediation and the audit export.
4. Run the command with `withdraw`. Reassess and confirm reopening. `restore` enables recovery on a subsequent assessment if the prior evidence and current facts still meet policy.
5. Disable history and start another scan. Confirm partial coverage and an explicit history gap in the prior case. Run a normal scan and reassess to restore coverage.

Use separate generated workspaces for each demonstration. The `retire` action supports the inactive-original scenario without a linked replacement. The integration tests exercise issuer outages, capability denial, wrong owner and lineage, stale evidence, tamper detection and restart recovery. The operator app never sends tokens to a real credential provider.

```powershell
& $python -m src.shd.cli workbench-scan synthetic-demo --out <new-output.json>
& $python -m pytest -q -p no:cacheprovider
& $python -m scripts.re07_clean_smoke
& $python -m scripts.re07_measure
Push-Location frontend
npm.cmd test
npm.cmd run build
Pop-Location
```

For browser automation invoke `node scripts/re07_browser.mjs <absolute-python.exe> <absolute-chromium.exe> <fresh-evidence-directory>`. It starts its own API, Vite server and browser profile. The verification path stores screenshots and test results under that new evidence directory.

The retained scaling sweep uses 10 warm and 5 cold trials per arm and size. To repeat it, create a fresh versioned run directory. Copy `fixture-10`, `fixture-50`, `fixture-100`, `fixture-500`, `fixture-1000`, `fixture-commits.json`, `baseline_scanner.py` and `baseline_hybrid.py` from the directory containing the [original prepared environment](../../../runtime/experiments/v1/re07-scaling-20261228T060910879256Z-rv324c6i/environment.json). Run `python -m scripts.re07_scale benchmark <fresh-copy-of-prepared-run> --warm 10 --cold 5`. The retained [resume receipt](../../../runtime/experiments/v1/re07-scale-resumed-20261228T114449367611Z-0cifvh7a/resume-configuration.json) documents the provenance checks and the resumed portion of the original measurement.

To check frozen development predictions in the matched environment, run `python -m scripts.re07_verify_models <new-replay.json> --reference`. If the matched interpreter has a different filesystem boundary, `--frozen-inputs <checksum-identical-copy-directory>` accepts copies of the approved development catalog, three model binaries and reference predictions.
