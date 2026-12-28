# Integrated system architecture

The RE-07 entry point serves one local laboratory operator. The React workbench uses a dedicated loopback FastAPI application. The CP1 application and CLI remain available for comparison and reproduction. Deploy them separately from the RE-07 API.

```mermaid
flowchart LR
    Operator[React operator workbench] --> API[Loopback FastAPI and capability checks]
    CLI[Workbench CLI] --> P1[P1 deterministic candidate and identity pipeline]
    API --> P1
    Local[Allowlisted local Git repository] --> Projection[Disposable Git objects and refs projection]
    Projection --> Head[Tracked HEAD text]
    Projection --> History[Reachable added lines]
    Head --> P1
    History --> P1
    P1 --> Store[(Operational SQLite)]
    API --> EGLR[EGLR v1]
    Store --> EGLR
    Issuer[(Isolated synthetic issuer SQLite)] --> EGLR
    EGLR --> Store
    Registry[Registered development results] --> API
    Catalog[(Research SQLite catalog)] -. offline research runner .-> Registry
```

Repository identity is an administrator-chosen alias. The P1 detector analyzes tracked text at HEAD and separately searches reachable Git additions. A credential has a keyed fingerprint and a repository-bound finding ID. Each occurrence binds a surface, commit OID, path locator and line. Path locators are keyed digests because Git filenames can contain secrets. Occurrence review labels describe the deterministic detector disposition. They cannot supply credential validity.

The operational database has a distinct SQLite application ID and schema version. It owns scan requests, coverage, masked findings, scan-to-finding occurrences, case mappings, assessment receipts and EGLR journal rows. Foreign keys and unique constraints enforce identity and request ownership. An assessment obtains a single SQLite write transaction for journal and case updates. Scans finish outside the transaction and are published in one transaction. The scanner lock protects the supported single-process deployment. The same application store and keys are required for restart.

The issuer database has its own SQLite application ID. Its controlled writer records synthetic credentials, owner terms, replacement links, migrations, receipts and authority withdrawals. The operational API receives a read-only issuer connection after verifying a per-finding scope. The research catalog is a different SQLite file and the API does not open it. The research overview projects selected fields from the registered RE-05 and RE-06 JSON records. The archived scanner, model and research runners remain usable from their dedicated commands.

## Decision sequence

```mermaid
sequenceDiagram
    participant O as Operator
    participant A as RE-07 API
    participant G as P1 scanner
    participant I as Local issuer
    participant J as EGLR journal
    O->>A: Start an allowlisted scan
    A->>G: Snapshot and inspect HEAD plus selected history
    G-->>A: Masked findings and coverage
    A->>J: Persist scan and occurrences in operational SQLite
    O->>A: Assess a finding with assessor capability
    A->>I: Read scoped fixture facts
    I-->>A: Original and replacement facts or bounded failure status
    A->>J: Record signed observations and reconcile
    J-->>O: Validity, evidence gaps, remediation decision and timeline
    Note over I,J: Later withdrawal, coverage loss or freshness expiry can reopen closure
```

The 300-second EGLR development window applies to scanner search, issuer and supporting observations. Current evidence may distinguish issuer rotation from full closure. Full closure requires a distinct linked same-owner active replacement, eligible original inactivity, adequate searched history, confirmed required migration and a bound receipt. The local issuer action and the operator assessment are separate. The operator refreshes a case to evaluate new issuer observations. Reads re-evaluate freshness and the latest coverage and can append an audit transition. This deployment has no background subscription to issuer events.
