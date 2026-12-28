# Evidence-gated credential lifecycle reconciliation

**SecretGuard · CYBER-137 · KL University · Team B99**

## Problem and related work

The hypothesis is that corroborating scoped, current issuer, ownership, consumer and receipt observations reduces premature remediation while retaining legitimate closure. Detection establishes exposure. Issuer state characterizes whether a credential can be used. Reconciliation determines whether closure obligations are met. A Git removal and an active credential can therefore coexist.

GitHub exposes issuer-backed validity checks. AWS tests a pending credential before finalizing managed rotation. Vault documents expiry and revocation through leases. AssetHarvester associates candidates with assets through static analysis. The controlled comparison here isolates the effect of temporal, scoped corroboration on accept/reject decisions. It makes no global novelty claim. [GitHub validity checks](https://docs.github.com/en/code-security/concepts/secret-security/validity-checks) · [AWS rotation functions](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html) · [Vault leases](https://developer.hashicorp.com/vault/docs/concepts/lease) · [AssetHarvester](https://doi.org/10.1109/ICSE55347.2025.00067)

## Evidence and authorization

Version 1 binds a finding, original credential, owner scope, optional replacement and replacement owner, source/type, source event identity, revision, effective/observed/received seconds, policy hash, sanitized provenance digest and authenticator. Structured types require opaque IDs and closed enums. The trust boundary is an operator-provisioned lab key per source. An ordinary checksum is not a source credential. ML scores and raw secrets are absent from the input.

| Source | Allowed evidence |
|---|---|
| Issuer | Original validity, successor validity, original-successor linkage |
| Issuer replica | Additional original validity observation |
| Authorization boundary, validator router, gateway | Nondecisive blocked, unsupported and unknown status |
| Owner registry | Attested matching owner and successor ID |
| Consumer attestor | Scoped migration or explicit no-consumer condition |
| Audit service | Bound or incomplete remediation receipt |
| Git attestor | Exposure and searched-history state |
| Policy authority | Authoritative access/withdrawal state |

The isolated issuer extends the existing SQLite credential registry with issuance, expiry, revocation, ownership, kind and consumer association. A local principal grant must cover the exact finding/original/owner before lookup. The issuer can explicitly establish ACTIVE, REVOKED, EXPIRED and INVALID. Absent or unavailable authoritative information gives UNKNOWN, a missing approved state contract gives UNSUPPORTED, and authorization denial gives BLOCKED. An injected clock and SQLite progress handler support bounded laboratory operations. Timeout and dependency failure do not convert to inactive. Operations create only synthetic opaque IDs. The laboratory verifier receives signed observations rather than querying hidden oracle tables.

## Temporal and decision predicates

The provisional development freshness rule is 300 seconds with configurable conservative clock uncertainty. Effective ≤ observed ≤ received ≤ evaluation time is mandatory. Within a source/type channel the greatest supported revision is authoritative. A repeated event identity with different authenticated content, equal-revision disagreement, conflicting current sources, or revision/time inconsistency blocks closure. Duplicates collapse without adding corroboration. Revision selection comes before the freshness check. An old arrival never overwrites the latest authoritative state. Rejected integrity or policy evidence causes a safe HOLD. Withdrawn authority overrides previously accepted state. A denied or withdrawn scope remains binding after ordinary evidence expires, until a later authenticated policy observation supersedes it.

For rotation, require known inactive original, distinct successor, authenticated matching original-to-successor linkage, successor owner equality, current active successor, and policy-required coverage. Issuer rotation is distinguished from full closure. Closure additionally requires scoped consumer confirmation and a fresh bound receipt. The permanent revocation branch requires explicit REVOKED, no replacement obligation, no applicable consumers and a bound receipt. Both branches fail closed on integrity, unresolved conflicts, and applicable history gaps. The Git source state never supplies any of these validity or identity predicates.

| Prior decision | Trigger and guard | Output |
|---|---|---|
| None | First matched incident and current evaluation clock | INITIAL decision with missing and rejected evidence |
| HOLD or issuer-only verification | All guarded requirements become true | RECOVERED and remediation verified |
| Accepted | Material scope, conflict, freshness, or validity evidence invalidates eligibility | REOPENED and current safe state persisted |
| Any | Same canonical evidence, policy and time | Idempotent replay |
| Any | Backdated evaluation or changed incident identity/mode | Reject the state transition transactionally |

The journal preserves cumulative evidence and prior decisions under append-only SQLite triggers and savepoints. Chain verification detects alteration and missing tails relative to an independently retained anchor. A store owner that also controls the anchor can rewrite both. Rejected invalid findings remain auditable and may need a newly authorized incident or corrected input lineage; the system favors a conservative HOLD.

## Comparison methodology

L0 has no closure capability. L1 accepts Git deletion, L2 accepts apparent original inactivity, and L3 additionally needs a linked active successor. L4 applies the full method. V0 supplies no validity outcome, V1 interprets the last reported observation, and V2 reconciles time, scope and source trust. V1 respects explicit blocked/unsupported evidence when it appears as the original observation. This avoids building an artificially pessimistic failure baseline. L0–L3 and all evidence ablations are reachable only inside the experimental harness.

The frozen RE-04 package defines the checkpoint outcomes and issuer truths. The adapter verifies the frozen packet digest, binds relative owner assertions to an opaque laboratory scope, and preserves bad proof cases. The first checkpoint to observe an event supplies an auditable replay receipt convention. These envelopes simulate authenticated laboratory transport and do not retroactively attest production issuers. Expected states are joined after predictions. No history-coverage assertion is invented for frozen v3. Its exposure context uses the prior-identified-incident comparison policy. The separate v4 development cases enforce history search under the strict default policy.

Outcomes distinguish valid observation accuracy and decisive coverage, plus correct acceptance, unsafe acceptance/incomplete, incorrect rejection/complete, HOLD and recovery. Report unsupported policy capability separately. Independent units remain scenario-family clusters with nested credential cases and checkpoints. A paired family bootstrap is shown only when the evaluation part has adequate families; the smaller frozen validation part is descriptive. [Frozen comparison protocol](../re04/lifecycle-comparison-protocol.md) · [Statistical plan](../re04/statistical-analysis-plan.md)
