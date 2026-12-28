# Security invariants and threats

| Invariant | Enforced and tested mechanism |
|---|---|
| 1. Git removal cannot establish revocation | Git source can assert exposure/search only. ACTIVE or UNKNOWN with removal still holds. |
| 2. Denied access cannot close an incident | Exact principal grant checked before lifecycle query; BLOCKED fails the closure gate. |
| 3. Unknown cannot confirm rotation | Only definitive eligible inactive states support the original predicate. |
| 4. Unrelated successor cannot close a finding | Signed finding/original/scope and exact successor binding checks. |
| 5. Active original prevents completion | ACTIVE fails inactivity irrespective of other obligations. |
| 6. Missing migration prevents full acceptance | Issuer rotation may be verified separately. |
| 7. Unresolved contradiction prevents closure | Source/revision/time consistency is enforced. |
| 8. Duplicate evidence cannot add corroboration | Canonical duplicates and identical re-evaluation are idempotent. |
| 9. Freshness limits verified decisions | Expired evidence cannot sustain a result at a later clock checkpoint. |
| 10. Integrity failure prevents reliance | Signature or policy mismatch fails closed and is auditable. |
| 11. ML cannot authorize a transition | Strict evidence contract excludes logits and raw credentials. |
| 12. Unsafe/rejected assessments remain auditable | Append-only rows, per-evaluation savepoint and externally comparable tail. |

The lab trust boundary includes the local OS, issuer DB, independently provisioned lab source keys and issuer authorization configuration. Revocation, expiry and migration correctness are measured against authored oracles. The experiments do not cover malicious authorized issuers, production synchronization uncertainty, consumer discovery, trust-anchor compromise or real-provider API behavior. SQLite triggers guard ordinary row edits and the chain detects inconsistent history relative to a retained trusted tip. Both can be bypassed by a database administrator able to replace the store and corresponding anchor.
