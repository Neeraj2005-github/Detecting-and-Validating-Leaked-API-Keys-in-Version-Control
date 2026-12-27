# Lifecycle comparison protocol, revision 1

Each comparison receives the identical ordered observable event prefix, as-of time, subject, declared scope and response budget. Expected outcomes and intrinsic issuer state remain oracle-only. Freeze evidence authority, freshness, timestamps, receipt integrity, subject bindings and unsupported behavior before implementation. Preserve current fixture freshness as a development parameter. Prohibit outbound provider checks. These are experimental abstractions.

| Policy | Observable decision rule for the future controlled study |
|---|---|
| P0 detection-only | Provides an exposure observation and no automated closure. |
| P1 deletion-only | Accepts based on reported source removal. Retain unsafe outcomes when removal and issuer facts disagree. |
| P2 inactivity-only | Accepts from an authoritative inactive original state. Record explicit status granularity and authorized scope. |
| P3 linked replacement | Requires inactivity plus an observed active linked replacement. |
| P4 evidence-gated hypothesis | Requires policy-authorized fresh, subject-bound corroboration of original state, active replacement identity/owner/lineage, migration and audit integrity. Holds on unavailable, blocked, unsupported or contradictory checks. This is a protocol definition. |

Compare all policies on matched planned cases and time prefixes. A policy may be better or worse on any condition. For deployment relevance, use both incorrect acceptance among authored incompletes and incorrect rejection/delay among complete cases. Report P0's abstention and P1–P3 effects transparently. Define recovery as expected decision after authoritatively resolving a previously missing condition. Define de-acceptance as returning to HOLD when current authorization/evidence no longer supports closure. Evaluate scoped failures in Git, issuer authorization or transport, incomplete/missing evidence, wrong ownership/lineage, invalid replacement, stale timestamps, contradiction, duplicate, range/order, integrity, migration and normal completion. Count blocked, unknown and unsupported as distinct outcomes. Signed receipt semantics and multi-account access remain guide/custodian design checks.

Preregister paired component ablations that remove exactly one requirement from P4 at a time: owner binding, lineage binding, replacement validity, migration, freshness, integrity, ordering or explicit abstention. Authorization and network restrictions apply to all arms. Assess any hypothetical removal purely in offline decision simulation. Freeze analysis before replay. The present milestone validates authored oracle observations and executes no policy comparison. [Detailed state evidence](lifecycle-state-coverage.md) · [Statistical protocol](statistical-analysis-plan.md)
