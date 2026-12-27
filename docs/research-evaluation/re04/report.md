# RE-04 completion report

**SecretGuard · Detecting and Validating Leaked API Keys in Version Control · KL University · CYBER-137 · B99**

The RE-04 technical development freeze is complete. The lifecycle coverage gap is corrected, and the experimental protocol and reproducibility manifest are ready for review. Independent acceptance custody, formal university acceptance and authorization to train in RE-05 remain **HOLD**.

| Item | Disposition and evidence |
|---|---|
| A. SG-Detection | **PASS.** The frozen development catalog uses 10,000 usable candidates, including 3,000 positives and 7,000 negatives. The 2,000-row pilot remains a separate diagnostic cohort. [Reconciliation](dataset-reconciliation.md) |
| B. SG-History | **PASS.** The 100 Git histories contain 124 planted occurrences, with 106 supported and 18 documented exclusions. The separate finite negative population comprises 100 generated public controls. [Reconciliation](dataset-reconciliation.md) |
| C. SG-Lifecycle | **PASS.** V3 has 1,140 distinct original credentials, 35 scenario families and 1,250 nested checkpoints. [Coverage](lifecycle-state-coverage.md) |
| D. UNKNOWN and BLOCKED | **PASS.** Both development partitions now contain all seven detailed final states. Validation contains 20 UNKNOWN, 36 BLOCKED and 35 UNSUPPORTED cases. The oracle checks found zero unresolved completion labels. [Coverage](lifecycle-state-coverage.md) |
| E. Duplicate and leakage checks | **PASS** for the checked development boundaries. Prespecified grouping prevents prohibited identity, recipe and exact vector crossings. Pilot and expanded share related recipes and are never treated as independently sampled cohorts. The custodian must verify exact/template overlap for reserved inputs. [Leakage audit](feature-leakage-verification.md) |
| F. Actual freeze | **PASS.** Train/validation rows are 8,250/1,750 detection, 162/44 history, and 907/233 lifecycle. SQLite seals both partitions, the manifest captures their checksums, and no independent test members are stored in that catalog. [Frozen partitions](frozen-development-partitions.json) |
| G. Independent custody | **HOLD.** A separate principal, access attestation and held-out lineage commitments remain pending. The prior rehearsal had visible development labels. [Status](independent-custody-status.md) |
| H. Research methodology | **PASS** for the versioned development protocol. Prespecified statistical methods, matching and uncertainty rules are content-addressed. Guide-dependent choices retain their provisional status. [Protocol](experimental-protocol.md) · [Reproducibility](reproducibility-manifest.json) |
| I. Baseline comparison | **HOLD** for independent execution. Gitleaks and detect-secrets versions are locally recorded. TruffleHog, approved workload pins, scope confirmation and final P1/reference configuration need review. [Contract](scanner-benchmark-contract.md) |
| J. ML training | **HOLD.** Frozen development data and planned cross-validation/search are available for authorized RE-05. The training gate remains closed. [ML protocol](ml-training-protocol.md) |
| K. University approval | **HOLD.** Provisional rubrics and a partial worksheet on preserved development evidence are available. Formal weighted scores, guide approval, CP1/CP2 acceptance and verified waiver disposition remain pending. [Rubrics](proposed-kpi-rubrics.md) · [Traceability](university-traceability.md) |
| L. Regression checks | See the JUnit counts, exclusions and backend log in the [test evidence](test-evidence.md). Shared frontend surfaces were outside the change. |
| M. Preservation | Results and digest locations are recorded in the [reproducibility manifest](reproducibility-manifest.json). The separate RE-03 package stayed in place. |
| N. Files | Core changes in `backend/research/corpus_detection_v2.py`, `experiments.py` and `partition.py`. New workflow and checks in `backend/research/re04.py`, `lifecycle_re04.py` and `custody_re04.py`. New regressions in `tests/test_research_re04.py`, manuscript exporter in `scripts/re04_tables.py`, and the evidence package in this directory. |
| O. Outstanding gates | Actual independent custody and review, guide rubrics, final scope and resource commitments, explicit RE-05 training authorization, and optional external benchmark permission. [Approval requirements](guide-approval-requirements.md) |
| P. Suggested commit | `feat(research): seal RE-04 development partitions and lifecycle coverage` |
| Q. RE-05 | Technical handoff **PASS**. Begin model fitting only after manual review and explicit training authorization. |

[Paper tables A–J](paper-tables.md) · [Ground-truth checks and annotation procedure](ground-truth-validation.md) · [Provisional rubric application](provisional-rubric-evaluation.json)
