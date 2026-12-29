# Authorized technical demonstration

Use only the generated local synthetic alias. Keep configuration contents, tokens and issuer secrets out of projected windows and recordings. This is a demo of observed system behavior. The research results come from the sealed evaluation, with separate denominators. [Verified RE-07 runbook](../../re07/clean-environment-runbook.md) · [API and contract](../../re07/api-reference.md)

## Preparation

From the repository root and a locked Windows 3.12 environment, create a new local lab. The generated configuration path identifies the demo directory. Use the authorized assessor token from the private configuration and do not print the file.

```powershell
$sgPython = (Resolve-Path .venv/Scripts/python.exe).Path
$env:SECRETGUARD_WORKBENCH_CONFIG = & $sgPython -m scripts.re07_demo create
$sgLab = Split-Path -Parent $env:SECRETGUARD_WORKBENCH_CONFIG
& $sgPython -m uvicorn backend.workbench_api:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In another console start the client from `frontend` with `npm.cmd run dev -- --host 127.0.0.1`, and open `http://127.0.0.1:5173/workbench`. In a separate issuer console, substitute the directory returned from the authorized config path. Use a unique assessment request ID if demonstrating from the API.

| Order | Demonstration action | Expected observation and explanation |
|---:|---|---|
| 1 | Scan `synthetic-demo` with history enabled and select a history-only finding. | The exposed identity has no tracked HEAD presence in this fixture. Show a masked commit/path occurrence. |
| 2 | Assess the finding. | Original ACTIVE and remediation HOLD. This separates repository exposure and issuer state. |
| 3 | In the issuer console run `python -m scripts.re07_demo rotate --directory <lab-directory>` and reassess. | Issuer rotation can be verified while migration and receipt are outstanding. |
| 4 | Run `python -m scripts.re07_demo migrate --directory <lab-directory>` and reassess. | REMEDIATION_VERIFIED in the authorized synthetic lab. Read the evidence summary without displaying raw issuer or key data. |
| 5 | Run `python -m scripts.re07_demo withdraw --directory <lab-directory>` and reassess. | The journal records REOPENED because a new evaluation no longer satisfies eligibility. Withdrawal is the single family behind the 20 reported reopening opportunities. |
| 6 | Show the timeline and sanitized export. | Confirm ordered decisions and masked information. Explain that the local audit tail is under the same operational boundary. |

For an unattended local rehearsal run `python -m scripts.re07_clean_smoke`. It creates a new experiment directory and tests the expected transitions, persistence after restart and redacted outputs. Keep the repository evidence intact. If a live session is unavailable, walk through the archived [clean-smoke receipt](../../re07/verification/clean-smoke.json) and the [RE-07 security verification](../../re07/security-and-negative-tests.md), labeling them as recorded evidence.
