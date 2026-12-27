# Lifecycle state coverage correction

V2 contained 249 UNKNOWN and 36 BLOCKED projected cases. The old rehearsal selected whole groups with the RE-02 active/inactive minima. Its 142 members included 36 active and 106 inactive cases. UNKNOWN and BLOCKED were present in v2, and their omission was caused by partition coverage requirements rather than absent underlying cases. A single denied scenario family could not supply two partitions while keeping its recipe together.

V3 retains v2 as archived evidence, adds detailed observed checkpoint states and adds development families for owner-policy denial, unsupported representation, explicit issuer rejection, expiry at its boundary, absent signal, ambiguous signal and authorized recovery. Existing stale, conflicting, timeout, unavailable issuer, wrong-owner, replacement and integrity cases remain present. A second evidence source for a logical state does not establish independent experimental custody. The versioned sidecar maps detailed states to the compatibility projection stored in the RE-02 catalog. Revoked/expired/invalid collapse to legacy inactive in that projection only. Unsupported collapses to legacy unknown in the catalog and stays distinct in the detailed experimental contract. The future scorer must use the detailed state sidecar rather than legacy binary/partial metrics.

| Detailed final case state | Definition | All v3 | Train | Validation |
|---|---|---:|---:|---:|
| ACTIVE | Authorized, current issuer observation confirms validity | 128 | 92 | 36 |
| REVOKED | Issuer confirms explicit revocation | 536 | 501 | 35 |
| EXPIRED | Issuer record establishes that expiry has been reached | 56 | 20 | 36 |
| INVALID | Issuer contract explicitly rejects identity or representation | 55 | 20 | 35 |
| UNKNOWN | Authorized evidence is absent, stale, contradictory, ambiguous or unavailable | 219 | 199 | 20 |
| UNSUPPORTED | Approved scope lacks a validator or authority has been withdrawn | 90 | 55 | 35 |
| BLOCKED | Authorization prevents an issuer request | 56 | 20 | 36 |

The observer only receives released evidence events and checkpoint clocks. A known issuer state can differ from the observed outcome under failed visibility or denied access. The development oracle check requires HOLD for UNKNOWN, BLOCKED and UNSUPPORTED. It verifies the absence of issuer events in blocked/unsupported boundary cases and checks future, stale, conflicting and replayed observations without scoring a lifecycle decision engine. All 1,250 checkpoint labels passed and zero unresolved checkpoints were labeled complete. These are oracle assertions. The independent study must author new cases and prove the applied policy's behavior separately. [Machine ledger](dataset-reconciliation.json)
