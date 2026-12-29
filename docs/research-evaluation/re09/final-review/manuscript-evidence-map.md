# Manuscript evidence map

The paper should lead with the problem of deciding when a discovered credential incident is ready to close. A removed Git occurrence, original credential inactivity, authority to assess rotation, a valid successor, and completed remediation are different observations. Put the method and the paired initial closure result before the secondary detection and ML results. Limit the narrative to the [authoritative claims](corrected-research-claims.md) and use the [code-checked contribution](final-contribution-statement.md) for the model and pseudocode.

## Study design

| Stage | Role in the paper | Evidence and boundary |
|---|---|---|
| RE-01 to RE-05 development | Trace the withdrawn early claims, dataset freezing and deterministic P1 selection. | The early four-stage ablation and zero-positive legacy test split cannot supply publication results. Frozen development is where models and thresholds were selected. [Withdrawal register](../../re01/ml-withdrawal.md) · [Development freeze](../../re04/report.md) · [Selection and repository validation](../../re05/report.md) |
| RE-06 and RE-07 development | Describe evidence contracts, distinct development tie, local workbench and resource checks. | Do not pool these with RE-08. [RE-06 evidence](../../re06/report.md) · [RE-07 implementation](../../re07/report.md) |
| RE-08 sealed holdout | Use as the main paired study. It is same-team synthetic. | 56 paired Git repositories across eight topology families, 2,240 paired candidate decisions in 112 context × representation cells, and 320 original credential lifecycles in 16 families with 380 nested checkpoints. No arm was selected or tuned using these results. [Evaluation protocol](../../re08/evaluation-protocol.md) · [Provenance and overlap audit](../../re08/dataset-audit.md) · [Frozen run manifest](../../re08/reproducibility-manifest.json) |
| RE-09 diagnostics and Astra review | Attribute observed scanner misses, stratify candidate alarms, investigate component removal, and reproduce recorded metrics. | Post-hoc diagnostics use a separately versioned workload where applicable. Computational replay from raw records is distinct from independently collected evidence. [RE-09 methods](../statistical-methodology.md) · [Review audit](../critical-review/statistical-audit.md) · [Preservation and replay](preservation-receipt.json) |

**Arm glossary.** P1 is the deterministic operational scanner retained with review. B1 is frozen original CP1, B2 is pinned stock Gitleaks 8.18.4, and B3 is detect-secrets under its supported current-source configuration. B4 is TruffleHog without a qualified execution configuration for this study. M1 is the deterministic candidate rules comparator and M3 the frozen random forest. L3 is the minimal internal original-inactive and linked-active-successor comparator, L4 is EGLR, V1 is latest observed validity and V2 is EGLR’s reconciled validity. A0 is the intact diagnostic policy, with other A arms removing stated checks or the diagnostic transition flag. [Scanner and model configurations](../../re08/baseline-configurations.md) · [Lifecycle definitions](../../re06/methodology.md) · [Ablation arm definitions](../ablation-study.md)

Use RE-08 RQ3 as the primary manuscript question, asking how closure and reevaluation behave on paired authored evidence prefixes. Retain current and historical detection (RQ1), frozen candidate suppression (RQ2), and measured execution cost (RQ4) as secondary. Use the diagnostic gate removals as a separate post-hoc mechanism study. The seal and project protocol document local ordering and inputs. Externally administered preregistration or independent custody was not established. [Protocol and question reconciliation](../../re08/evaluation-protocol.md) · [Custody status](../../re04/independent-custody-status.md)

## Lifecycle method and results

In RE-08, L3 and L4 see the same delivered evidence prefix for each case. L3 is a minimal internal policy. It reads the latest delivered original state and requires inactivity plus an attested linked active successor. L3 omits EGLR’s freshness, conflict and scope reconciliation, as well as ownership, migration and receipt gates. Of the 106 L3-only unsafe acceptances, 20 occurred in the stale family and six in the conflicting-input family. The policy effect bundles scope, temporal and substantive safeguards. On the less distinguishing RE-06 validation set, L3 and L4 tied at 0/127 unsafe and 35/35 complete. Keep that development tie next to the RE-08 result. [Baseline implementation](../../../../backend/research/re06.py#L127) · [RE-06 validation](../../re06/report.md) · [RE-08 lifecycle evaluation](../../re08/lifecycle-evaluation.md)

| Initial case group | Count and paired output | Paper interpretation |
|---|---|---|
| Incomplete | 220 in 11 families. 106 accepted only by L3, 114 held by both, zero accepted only by L4 and zero accepted by both. | L4 0/220 versus L3 106/220 unsafe closures. Signed risk difference $(0-106)/220=-48.18$ percentage points. |
| Complete | 60 in three families. Both accepted 60/60. | Equal observed acceptance. No noninferiority conclusion. |
| Inapplicable to closure | 40 | Included in validity comparisons and excluded from both initial closure denominators. |
| Nested checkpoints | 380 across the same 320 original credentials. 240 incomplete (0 accepted by L4 and 126 by L3), 100 complete (100 accepted per arm), 40 inapplicable. | Describe checkpoint counts separately. Later decisions share earlier credential state and evidence. |

| Initial incomplete scenario families | Cases per family | L3 unsafe per family | L4 unsafe per family |
|---|---:|---:|---:|
| Original active, successor expired, unrelated replacement, issuer outage and blocked | 20 | 0 | 0 |
| Owner mismatch, consumer missing, receipt missing, stale evidence and migration recovery at the initial missing-migration checkpoint | 20 | 20 | 0 |
| Conflicting original observations | 20 | 6 | 0 |

For the paired initial risk difference, each of 2,000 bootstrap draws resampled 11 whole families of incomplete cases with replacement using seed 13704. Both arms and their denominators travel together. The 2.5th and 97.5th percentiles give the **exploratory family-resampled 95% interval [−75.45, −20.91] percentage points**. Dropping one family at a time gives −53.00 to −43.00 points. Families were deliberately authored, so this is sensitivity to relative weights in the observed mix. Zero observed L4 unsafe decisions places no bound on deployment risk. The group structure does not justify row-level tests, a population significance claim, or a noninferiority claim from equal observed acceptance. [Bootstrap methods](../statistical-methodology.md) · [Raw reviewer verification](preservation-receipt.json)

Report three transition counts independently. EGLR reopened 20/20 evaluated withdrawals within **one authorization-withdrawal family**, had 0/20 false reopenings in the separate neutral-update family, and recovered 20/20 migration-recovery cases. A separate calculation from the saved records matched the journal transitions. The validity endpoint is exact concordance with the authored observable state. Initial V2 matches are 320/320, including 200 decisive and 120 nondecisive outputs (80 UNKNOWN, 20 UNSUPPORTED and 20 BLOCKED). V1 matches are 280/320. Across 380 nested checkpoints, V2 and V1 matches are 380/380 and 320/380 respectively. [Lifecycle and validity evidence](../../re08/lifecycle-evaluation.md) · [Journal state and empirical scope](final-contribution-statement.md#eligibility-and-journal)

## Secondary detection results

| Unit in the sealed Git history | P1 | B1 original CP1 | B2 Gitleaks 8.18.4 |
|---|---:|---:|---:|
| Historical occurrence matched at a labeled coordinate | 56/56 | 48/56 | 49/56 |
| Repository-scoped credential identities detected | 42/42 | 41/42 | 42/42 |
| History-only placement matched | 21/21 | 20/21 | 21/21 |
| Clean negative control coordinates flagged | 63/70 | 7/70 | 7/70 |
| Positive coordinates after excluding the entire rename family | 42/42 | 41/42 | 42/42 |

An **occurrence** is a labeled coordinate in a repository, scan surface, commit, path and line. A **credential identity** is a repository-scoped identity that can occur at more than one coordinate. **Commit-level attribution** describes the association of an occurrence with the specific commit and path where the scan reported it. The seven extra P1 matches over Gitleaks were destinations in pure-rename commits. P1 used added-line attribution without rename detection. That configuration produced additional location evidence for already detected identities. The study does not report a general whole-commit recall rate. Original CP1 also filtered one tag coordinate after reaching it. A **clean-control alarm** is any matched alert on a predeclared negative coordinate. The denominator is 70 history controls. It differs from FDR, the fraction of adjudicated alerts at negative coordinates. [Topology and error evidence](../detection-error-analysis.md) · [Frozen scanner results](../../re08/detection-results.md) · [Configured runs](../../re08/baseline-configurations.md)

Show the 80-point clean-control alarm gap alongside occurrence recall. P1’s finite history precision was 56/119 (47.06%) and F1 was 0.640. These and the control alarm rate missed the provisional CP1 targets in this cohort. No analyst time or production alert budget was measured. The total scan ledger is 488 completed and 168 unsupported cells out of 656 planned cells, including repeat timings. History is unsupported for B3 in the chosen configuration and B4 lacks a qualified offline run. Use supported-arm denominators and identify out-of-oracle alerts separately. [CP1 targets](../../../o1_engineering_contract.md) · [Scanner adjudication and negative controls](../../re08/detection-results.md)

## Negative ML result

| Candidate metric at the frozen policy | M3 random forest | M1 deterministic rules |
|---|---:|---:|
| Positive recall, 896 positives | 787/896 (87.83%) | 815/896 (90.96%) |
| F1 | 0.613 | 0.619 |
| False alarms among 581 unissued lookalikes | 505/581 (86.9%) | 472/581 (81.2%) |
| False alarms among 763 public identifiers | 380/763 (49.8%) | 449/763 (58.8%) |
| Candidate FPR among 1,344 negatives | 885/1,344 (65.85%) | 921/1,344 (68.53%) |
| FDR among each arm’s flagged candidates | 885/1,672 (52.93%) | 921/1,736 (53.05%) |

At the frozen RF score cutoff (0.20671121730573977), recall missed the prespecified 98% floor and the paired 88.96% margin (M1 recall minus two percentage points). FDR changed by −0.12 percentage points with exploratory paired interval [−2.47, 2.34] points using 112 authored cells. The aggregate reduction came from fewer public-identifier alerts, while more unissued lookalikes were flagged and 28 more positives were missed in aggregate. Conditional strata are post hoc and reflect the synthetic role mix. **The combined suppression hypothesis failed.** Development had already selected deterministic P1 with review because repository validation did not demonstrate a finite-control false-discovery improvement from RF suppression. The sealed candidate finding gives no reason to promote suppression. [Frozen score cutoffs and predictions](../../../../runtime/experiments/v1/re08-holdout-20261228T195440563/model-inference-config.json) · [Frozen ML evaluation](../../re08/ml-evaluation.md) · [RE-05 selection](../../re05/report.md) · [Reviewer error strata](../critical-review/claims-audit.md)

## Post-hoc ablation and resources

Frame the separately versioned 112-subject, 128-checkpoint, 12-arm ablation as a designed component investigation after the main evaluation. A0 matches the persistent journal at all 128 diagnostic checkpoints. Removing selected guards exposes constructed false acceptances. A1 also affects withdrawal via original validity, A6 overlaps with freshness on stale receipts, and A7b removes a global conflict veto. A8 suppresses the diagnostic transition flag while leaving eligibility unchanged. Treat the results as localized examples, with five repetitions per timing cell and multiple arms sharing observations. [Ablation source](../../../../backend/research/re09_ablation.py) · [Frozen results](../ablation-study.md)

If reporting runtime, distinguish local computational stages and nested first/repeat scans on eight repositories from the separate RE-07 packed 100-commit benchmark. The packed case met the provisional target. An earlier distinct-path 100-commit workload had a 19.50 s median. RE-08 first scans do not have a uniformly cold host state. The 95th percentile from eight first scans is descriptive. Provider, production, data migration and analyst latency are unmeasured. [RE-08 timings](../../re08/performance-analysis.md) · [RE-07 benchmark](../../re07/performance-report.md)

## Related work

| Prior capability or work | Manuscript use and comparison boundary |
|---|---|
| GitGuardian playbooks and incident statuses | Already document automatic closure after a valid-to-invalid recheck and configured reopening after new real-time detections. Some endpoint playbooks also reopen when a secret returns after removal. Cite the triggers alongside EGLR’s predicate-dependent reevaluation. Treat unverified feature equivalences as unknown. [Revocation and endpoint playbooks](https://docs.gitguardian.com/platform/automate-with-playbooks/available-playbooks) · [Detection regression and case states](https://docs.gitguardian.com/internal-repositories-monitoring/incidents/overview) |
| GitHub, AWS, Vault and External Secrets Operator | GitHub documents periodic issuer-backed checks; AWS documents staged version creation, setting, testing and promotion; Vault documents lease expiry and revocation; External Secrets Operator documents refresh and status for synchronization. These are existing credential-management or remediation capabilities. They are not performance baselines in the sealed comparison. [GitHub validity](https://docs.github.com/en/code-security/concepts/secret-security/validity-checks) · [AWS rotation](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html) · [Vault leases](https://developer.hashicorp.com/vault/docs/concepts/lease) · [ExternalSecret API](https://external-secrets.io/latest/api/externalsecret/) |
| Real leakage and observed remediation | El Yadmani et al. study cloud-bucket disclosure and remediation outcomes (IEEE S&P 2025, DOI 10.1109/SP61157.2025.00009). Secret Reviewer studies source, commit history and observed key validity for Hugging Face Spaces (ICSE 2026). Meli et al. establish earlier public-Git leakage evidence (NDSS 2019). Use these for motivation and endpoint distinctions, without pooling outcomes. [IEEE S&P publication record](https://repository.tudelft.nl/record/uuid%3Ac54c9272-7220-448c-a7b8-f82124fea579) · [ICSE program](https://conf.researchr.org/details/icse-2026/icse-2026-research-track/75/A-Large-Scale-Empirical-Study-of-Secret-Key-Leakage-in-Hugging-Face-Spaces) · [NDSS proceedings](https://www.ndss-symposium.org/ndss-paper/how-bad-can-it-git-characterizing-secret-leakage-in-public-github-repositories/) |
| Repository detection, asset association, prioritization and learned filtering | Treat SecretBench and the ESEM detector-report study as candidate and tool-evaluation precedent, AssetHarvester as static asset association, and RiskHarvester as prioritization. Cite Credential Digger-era filtering and the checked-in-secrets developer study for existing pipelines and adoption concerns. Use the verified journal rather than a preprint alone where available. [Verified publication and metadata map](../critical-review/novelty-audit.md#academic-citation-and-coverage-corrections) |

The paper’s gap is a clearly specified combined closure policy with a reproducible paired study of its eligibility and reevaluation behavior on shared observable evidence. Existing products and related work leave room to study that particular policy and cohort. They do not establish priority over all systems. [Contribution scope](final-contribution-statement.md)

## Artifact and caption checklist

- Lead the lifecycle figure with the pair table, 220 incomplete and 60 complete initial cases, and family counts. Put the exploratory interval and the meaning of “first checkpoint” in the caption. Attach the one-family withdrawal and neutral counts to any transition figure.
- Put occurrence, identity, history-only and clean-control counts side by side for scanner figures. Describe rename attribution in text. Label FPR and FDR with their respective negative-control and alert denominators in scanner and ML plots.
- Use seconds for scanner wall time and milliseconds for lifecycle stage timing. Each condition must show the number of first observations and nested repeats. Put ablation labels, including A8, beside the separately marked post-hoc workload.
- Link the immutable figures and source tables, the read-only replay and manifest, and the documented separate version-matched model inference environment for anyone repeating inference. The final check replayed decisions from saved outputs. It did not run detectors or refit or reload models. [Frozen figure index](../paper-figures/README.md) · [Reproducibility manifest](../reproducibility-manifest.json) · [Read-only verification receipt](preservation-receipt.json)
