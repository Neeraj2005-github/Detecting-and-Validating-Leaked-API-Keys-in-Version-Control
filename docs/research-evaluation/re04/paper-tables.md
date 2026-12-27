# RE-04 paper tables A–J

Measured rows are from the local development freeze. Planned conditions carry no measured comparative outcomes. [Measured dataset ledger](dataset-reconciliation.md) · [Research protocol](experimental-protocol.md)

## A. Final development corpus characteristics

| Dataset | Rows in catalog | Eligible | Units | Role |
| --- | --- | --- | --- | --- |
| SG-Detection v2 | 10000 | 10000 | 10000 | Unique candidates; train and validation |
| SG-History v2 | 224 | 206 | 100 | Repository histories; separately counted occurrences |
| SG-Lifecycle v3 | 1140 | 1140 | 1140 | Original credential cases; nested checkpoints |

## B. Frozen development partitions

| Dataset | Partition | Rows | Credential/control IDs | Fixture families | Catalog labels |
| --- | --- | --- | --- | --- | --- |
| SG-Detection | train | 8250 | 8250 | 66 | negative 5776, positive 2474 |
| SG-Detection | validation | 1750 | 1750 | 14 | negative 1224, positive 526 |
| SG-History | train | 162 | 144 | 13 | clean 81, exposed 81 |
| SG-History | validation | 44 | 38 | 3 | clean 19, exposed 25 |
| SG-Lifecycle | train | 907 | 907 | 28 | active 92, blocked 20, inactive 541, unknown 254 |
| SG-Lifecycle | validation | 233 | 233 | 7 | active 36, blocked 36, inactive 106, unknown 55 |

## C. Independent evaluation custody

| Gate | Status | Evidence |
| --- | --- | --- |
| Shared development membership | PASS | SQLite seal and checksum |
| Independent custody and oracle | HOLD | Named nominee; access/effective permissions unverified |
| Independent evaluation | HOLD | Separate custodian package and future frozen artifacts required |

## D. Historical occurrence and exclusion denominators

| Population | Occurrences |
| --- | --- |
| Planted | 124 |
| Supported | 106 |
| Supported current-source | 67 |
| Supported history-only | 39 |
| binary_out_of_scope | 6 |
| multiline_out_of_scope | 6 |
| shallow_boundary | 6 |
| Public negative controls | 100 |

## E. Lifecycle coverage

| Final observed state | All cases | Train | Validation |
| --- | --- | --- | --- |
| ACTIVE | 128 | 92 | 36 |
| BLOCKED | 56 | 20 | 36 |
| EXPIRED | 56 | 20 | 36 |
| INVALID | 55 | 20 | 35 |
| REVOKED | 536 | 501 | 35 |
| UNKNOWN | 219 | 199 | 20 |
| UNSUPPORTED | 90 | 55 | 35 |

| Scenario | Condition | Final observed state | Cases |
| --- | --- | --- | --- |
| L01 | active_exposed | ACTIVE | 36 |
| L02 | revoked_exposed | REVOKED | 36 |
| L03 | expired | EXPIRED | 36 |
| L04 | deletion_active | ACTIVE | 36 |
| L05 | missing_replacement | REVOKED | 36 |
| L06 | active_linked_successor | REVOKED | 36 |
| L07 | active_original | ACTIVE | 36 |
| L08 | inactive_successor | REVOKED | 36 |
| L09 | wrong_owner | REVOKED | 36 |
| L10 | wrong_link | REVOKED | 36 |
| L11 | missing_migration | REVOKED | 36 |
| L12 | migration_confirmed | REVOKED | 36 |
| L13 | unavailable | UNKNOWN | 36 |
| L14 | timeout | UNKNOWN | 36 |
| L15 | unauthorized | BLOCKED | 36 |
| L16 | stale | UNKNOWN | 36 |
| L17 | contradictory | UNKNOWN | 36 |
| L18 | duplicate | REVOKED | 36 |
| L19 | out_of_order | REVOKED | 36 |
| L20 | incomplete_audit | REVOKED | 36 |
| L21 | integrity_failure | REVOKED | 35 |
| L22 | interrupted | REVOKED | 35 |
| L23 | recovery | REVOKED | 35 |
| L24 | later_unsupported | UNSUPPORTED | 35 |
| L25 | complete | REVOKED | 35 |
| L26 | invalid | INVALID | 35 |
| L27 | unsupported | UNSUPPORTED | 35 |
| L28 | unknown_identity | UNKNOWN | 35 |
| L29 | owner_policy_denied | BLOCKED | 20 |
| L30 | unsupported_representation | UNSUPPORTED | 20 |
| L31 | issuer_invalid_format_receipt | INVALID | 20 |
| L32 | expires_at_boundary | EXPIRED | 20 |
| L33 | issuer_observation_absent | UNKNOWN | 20 |
| L34 | issuer_observation_ambiguous | UNKNOWN | 20 |
| L35 | authorized_observation_recovers | ACTIVE | 20 |

## F. Baseline configurations

| Arm | Pinned or planned comparison |
| --- | --- |
| B0 | Tracked HEAD snapshot |
| B1 | Stock Gitleaks 8.18.4 |
| B2 | Offline TruffleHog v3.90.8, availability pending |
| B3 | detect-secrets 1.5.0 snapshot |
| B4 | Frozen regex/entropy controls |
| B5 | Preserved CP1 reference |
| P1 | Improved system freeze pending |

## G. ML comparison

| Arm | Proposed method |
| --- | --- |
| M0 | Keep all |
| M1 | Fixed rules |
| M2 | Standardized logistic regression |
| M3 | Random forest |
| M4 | XGBoost |

## H. Lifecycle comparison

| Arm | Proposed evidence condition |
| --- | --- |
| P0 | Detect only |
| P1 | Deletion |
| P2 | Original inactive |
| P3 | Inactive and linked active successor |
| P4 | Cross-source, time-bounded reconciliation hypothesis |

## I. Metrics and units

| Endpoint | Denominator | Clustering unit |
| --- | --- | --- |
| Detection recall / candidate FDR | Eligible author positives / adjudicated predictions | Repository-source family |
| History recall | Scope-eligible placed occurrences or credential identities | Git fixture family |
| Exact validity and coverage | Eligible state decisions / initiated authorized requests | Issuer-scenario family |
| Unsafe closure / recovery | Applicable checkpoints / eligible recoverable cases | Credential nested in issuer family |
| Cost | Matched fixtures and execution conditions | Workload; repeated timings nested |

## J. Threats to validity

| Risk | Control or remaining limitation |
| --- | --- |
| Synthetic prevalence | Report controlled distributions and external generalization as unverified |
| Template dependence | Connected group isolation and independent overlap check pending |
| Coverage restriction | Report unsupported and common native scope separately |
| Prior exposure | Known rehearsal remains development; separate independent custody pending |
| Missing reviews | No human agreement statistic without paired human annotations |
| Large workload representativeness | Approve workload and provisional resource limits before scoring |
