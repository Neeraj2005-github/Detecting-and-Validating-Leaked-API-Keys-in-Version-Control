# Operator API reference

Start `backend.workbench_api:app` with a loopback bind. The API accepts only loopback clients and known loopback Host headers. Send `Authorization: Bearer <operator-or-assessor-token>`. Only the assessor capability can obtain issuer observations. Both capabilities can inspect status, scan approved aliases and export sanitized evidence. FastAPI serves OpenAPI at `/openapi.json`. All paths below use the `/api/workbench` prefix.

| Method and path | Request | Response |
|---|---|---|
| `GET /repositories` | None | Allowed aliases, assessor capability and the most recent 100 scans |
| `POST /repositories/{repository}/scans` | UUID `request_id` and optional boolean `history` | Persisted scan receipt, status, coverage and stage timings |
| `GET /scans/{scan_id}` | 64-hex receipt ID | Receipt and masked findings with exposure and occurrence counts |
| `GET /findings/{finding}` | 64-hex finding ID | Occurrences, latest repository scan, last appearance, decision, evidence and audit timeline |
| `POST /findings/{finding}/assessments` | UUID `request_id` | Updated finding and timeline after an authorized EGLR assessment |
| `GET /findings/{finding}/export` | 64-hex finding ID | Versioned sanitized JSON attachment |
| `GET /research` | None | Registered development metrics and formal acceptance status |

For a scan use `{"request_id":"bfbdd4c8-7ddf-4100-8fbe-ea8a73d60ebf","history":true}`. Repository aliases come from server configuration. Request bodies reject additional fields. Reusing a scan request returns the same receipt. A reused ID with a different history option returns `409`. Reusing an assessment ID does not repeat the issuer request. The response still reflects current case evidence and freshness.

`COMPLETE` applies to the declared supported surface and scanner bounds. `PARTIAL` includes the coverage limitation codes. `FAILED` includes a safe stage reason and no statement of clean coverage. Expected client errors include `401` for missing authorization, `403` for a missing capability or a non-loopback caller, `404` for absent resources or unapproved aliases, `409` for conflicting requests or failed integrity, and `422` for invalid requests. Operational store unavailability returns `503`. An issuer outage becomes an auditable `UNKNOWN` observation and cannot close remediation.

Case fields separate `validity`, `remediation`, `accepted`, and `transition`. The final field may report `INITIAL`, `REEVALUATED`, `RECOVERED` or `REOPENED`. Evidence includes timestamps, source, a typed value, replacement IDs where applicable, freshness and rejection reason. Decision history contains the audit hash and predecessor. Sanitized exports omit issuer proofs, plaintext, submitted filesystem paths, source lines, provider tokens and research oracle labels.
