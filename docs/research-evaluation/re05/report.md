# RE-05 development research report

**SecretGuard · KL University · CYBER-137 · Team B99**

The research runner verified the authorized development seal and fitted all three approved model families. The random forest led candidate classification under the written recall constraint. The end-to-end comparison assessed whether that result transferred to the same upstream repository candidates. Formal CP1/CP2 and independent evaluation remain **HOLD**.

| Area | Evidence |
|---|---|
| Dataset validation | Detection v2 contains 8,250 train and 1,750 validation candidates. History v2 contains 162 and 44 eligible rows respectively. Lifecycle v3 contains 907 and 233 development cases; these are distinct from its checkpoint records. Lifecycle oracle outcomes were excluded from model input. Training reverified the frozen schema, hashes and groups. [Training and schema verification](training-methodology.md) |
| Candidate classification | M3 random forest led the comparison with 516 TP, 578 FP, 646 TN and 10 FN. Precision was 47.17%, recall 98.10%, F1 63.70%, FPR 47.22% and FDR 52.83% on the development validation set. [M0–M4 and thresholds](training-methodology.md) |
| Hyperparameter and feature analysis | Group-aware five-fold training search, controlled weighting, eight ablations and exact validation threshold selection. Lexical-only matched or slightly exceeded all-feature F1. Six validation components support descriptive comparisons. [Ablation and feature isolation](training-methodology.md) |
| Repository detection | P1 found 75/75 common-scope placements on development-training histories and 25/25 on validation, versus 13/75 and 5/25 for the matched CP1 detector and B6. P1 found 39/39 history-only training placements. Validation contained zero history-only positives, so its history-only recall is undefined. P1 recorded 150 unresolved validation coordinates. |
| Selected development policy | Deterministic P1 with review is the selected opt-in policy. The forest preserved 25/25 supported validation placements but did not reduce measured false discoveries on the finite Git controls. It suppressed two supported training placements and reduced unresolved validation coordinates from 150 to 80. Unresolved coordinates cannot establish FDR reduction. |
| False positives and negatives | Random forest errors included 517 retained credential-shaped lookalikes and eight misses in the generic application representation. A preserved error taxonomy separates candidate generation, reachability, exclusions, suppression and unresolved scanner outputs. [Error and scope evidence](evidence.json) |
| Resource use | Five runs per policy on the controlled 100-commit fixture yielded 0.94 s median for B6 and 0.60 s for P1, excluding fixture materialization. P1's maximum sampled process-tree RSS was approximately 245 MB. These are small local synthetic workloads. [Timing, CPU and stage evidence](evidence.json) |
| Explainability | The forest's TreeSHAP audit explains 35 development rows. The leading sampled mean absolute impacts include symbol ratio, token length and entropy. Masked examples and additivity evidence accompany the run. These attributions describe the learned model. [Attribution evidence](evidence.json) |
| Integration | CLI and CP1 API make the enhanced deterministic policy explicitly selectable and retain masked evidence and review status. The research benchmark verifies model digests before loading and falls back to deterministic review on missing or invalid configuration. [System integration](detection-benchmark.md) |
| Tests and preservation | Full regression results, earlier frozen files, repeat fit checks and paper output indexes are in the versioned evidence. [Regression summary](test-evidence.md) · [Measured evidence](evidence.json) |
| Formal and external readiness | Approved scoring, independent custody and held-out evidence remain pending. Training and detector observations do not establish field prevalence, generalized validity or formal university acceptance. RE-06 awaits project review and authorization. [Traceability and limitations](reproducibility.md) |

## Files

Implementation touched the existing research model registry and authorization gate, the Git history walker, CLI and FastAPI paths, and the legacy fitting smoke assertion. New files include `backend/ml/hybrid.py`, `backend/research/re05_training.py`, `backend/research/re05_history.py`, `tests/test_re05_detection.py`, `scripts/re05_paper.py` and the RE-05 research package. The versioned runtime evidence contains the sanitized validation predictions, candidate/occurrence output, model artifacts, registry, metrics and figures.

Suggested commit message

```text
feat(research): evaluate development detection and retain safe candidate review
```
