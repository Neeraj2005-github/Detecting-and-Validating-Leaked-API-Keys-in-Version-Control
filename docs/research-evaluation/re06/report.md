# RE-06 development completion report

**SecretGuard · Detecting and Validating Leaked API Keys in Version Control · KL University · CYBER-137 · B99**

EGLR is implemented and ready for manual integration review. The development results show an advantage under the fault families in training, and a tie with the simpler L2 and L3 policies on the frozen validation part. Independent evaluation and formal CP1/CP2 acceptance remain **HOLD**.

## Dataset and validity

| Frozen v3 population | Development training | Development validation |
|---|---:|---:|
| Distinct original credential instances | 907 | 233 |
| Scenario families | 28 | 7 |
| Decision checkpoints | 1,017 | 233 |
| Checkpoints applicable to remediation | 941 | 162 |
| Authored complete / incomplete | 142 / 799 | 35 / 127 |

The earlier 1,000-credential corpus is retained within v3, which adds 140 cases. Checkpoints remain nested within credential and family. Seven supplemental v4 cases have separate registration and no influence on v3 denominators. There are zero independent final evaluation runs. [Registry and dataset evidence](evidence.json)

| Validity arm | Training correct | Validation correct |
|---|---:|---:|
| V0 detection-only | Not supported | Not supported |
| V1 last reported state | 910 / 1,017 | 233 / 233 |
| V2 authorization-aware reconciliation | 1,017 / 1,017 | 233 / 233 |

The V2 decisive-coverage fractions were 71.09% and 60.94% respectively. The denominator includes all authored observable states. UNKNOWN, UNSUPPORTED and BLOCKED remain distinct in the confusion matrix and are not classified as issuer inactivity. Intrinsic local issuer state appears in a separate cross-tab. The validity match rates are for controlled development observations only. [Detailed state outcomes and denominators](evidence.json)

## Paired closure policies

| Policy | Train unsafe / correct accept / incorrect refusal | Validation unsafe / correct accept / incorrect refusal |
|---|---:|---:|
| L0 detection-only | Not supported | Not supported |
| L1 source deletion | 36 / 0 / 142 | 0 / 0 / 35 |
| L2 original inactive | 464 / 142 / 0 | 0 / 35 / 0 |
| L3 inactive and linked active successor | 321 / 142 / 0 | 0 / 35 / 0 |
| L4 EGLR | 0 / 142 / 0 | 0 / 35 / 0 |

L4 held all 799 incomplete training and 127 incomplete validation checkpoints. In training it accepted all 35 authored recoveries and reopened all 35 scoped withdrawals. The validation partition contains no authored recovery or reopening checkpoints. Seven supplemental cases passed all 12 authored checks, including three recovery decisions and two reopenings. They also exercised permanent revocation, missing history, fresh observations with reordered deliveries and an incompatible policy. Actual issuer and journal rollback tests exercised interrupted writes. [Policy, recovery and supplemental artifacts](evidence.json)

## Ablation and limits

On the frozen training part, removal of source/exposure separation, owner check, linkage, successor validity, migration, freshness, or explicit unknown handling each yielded 36 unsafe acceptances. Removing integrity yielded 35. Removing revision ordering did not change the outcome on this frozen population. Ablated arm counts all tied on validation. A paired family bootstrap conditions the training comparisons on the deliberately selected development families. Validation is descriptive. No observed violations in a finite scope does not prove safety for all credentials or events. [Ablation, fault and statistical evidence](evidence.json)

## Engineering and reproducibility

The typed evidence service checks scoped source authentication, identity, clock and revision consistency before guarded acceptance. It distinguishes issuer-level rotation from complete remediation and supports an authorized permanent revocation policy. The journal verifies a per-case linked audit history, preserves previous decisions, and deduplicates retried checkpoint evaluations. [Formal method](methodology.md) · [Security invariants and tests](security-invariants.md)

Median validation latency was 0.214 ms for pure EGLR and 0.983 ms through the SQLite journal. The full batch took 7.36 s and the peak process working set was 83.7 MB. The meaning of the timings is local computation using synthetic issuer records. Paired policy runs do not represent real-provider remediation latency. Both run copies bind the same frozen dataset/split and as-of clocks. [Runtime and reproduction](evidence.json) · [Commands](reproducibility.md)

## Review and handoff

- All 374 inventoried frozen files matched. The full backend run passed 250 tests. [Hashes](evidence.json) ? [Regression evidence](test-evidence.md)
- The university mapping covers O3–O5, KPI-2–KPI-5 and NT-1–NT-5. Guide-approved rubrics, independent cases and external provider evidence remain pending. [University traceability](university-traceability.md)
- The paper package contains thirteen measured CSV tables and twelve vector figures. [Paper index](../../../runtime/experiments/v1/re06-paper-20261227T161448949625Z-d8detjz3/paper-index.json)
- Added the lifecycle evidence, issuer and journal service modules under backend/services, the frozen replay in backend/research/re06.py, the paper exporter in scripts/re06_paper.py and the regressions in tests/test_re06_eglr.py. No public API or frontend route changed.
- The technical RE-07 handoff is ready for review. Full operator integration and independent study execution require the next authorization.

Suggested commit message

    feat(research): reconcile credential lifecycle with scoped evidence
