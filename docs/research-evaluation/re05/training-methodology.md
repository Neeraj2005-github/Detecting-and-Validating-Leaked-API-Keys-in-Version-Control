# Development training, feature verification and model comparison

**SecretGuard · KL University · CYBER-137 · Team B99**

The RE-05 brief authorized development training. The runner copied the byte-verified RE-04 catalog into an isolated training run and recomputed the SG-Detection v2 import and split checksums before any fit. The authorized training partition has 2,474 positives and 5,776 negatives. Validation has 526 positives and 1,224 negatives. No independent acceptance membership exists in this catalog. The loader checks disjoint repository, credential, credential-family, fixture-family, connected-component and exact-vector membership. Replay checks related candidate and template groups using the authored development provenance. All input vectors were previously sealed under feature schema 1 and the source replay reproduced the numeric data. [Configuration, numeric outcomes and partition checks](evidence.json)

## Design and preregistration

The study follows the RE-04 model and statistical protocol. H1 asks whether candidate generation improves exact supported history recognition over the frozen reference. H2 asks whether the same candidates produce fewer false discoveries under classification. H3 asks whether recall remains operationally useful. H4 asks whether observed context helps beyond lexical/entropy features. H5 asks whether execution costs are compatible with the provisional envelope. The development thresholds and search grid were written before model fitting. Final independent results and production generalization remain HOLD. [RE-04 protocol](../re04/experimental-protocol.md) · [Development study config](evidence.json)

We used the unchanged 14-feature extractor, including six lexical, two entropy, four context and two representation measures. Labels, raw tokens, template IDs, repository IDs, partition membership, issuer outcomes and lifecycle truth do not enter model matrices. Features represent only candidate text, surrounding line, path and observed encoding. The regression changes expected labels on identical observations and verifies equal vectors.

The frozen length feature remained a legitimate computed measurement. Controlled formats can nonetheless induce length correlations and scope confounding. Holding source family and exact-vector groups together limits leakage. Within the selected forest, removing length degraded the development F1 on the fixed recall constraint, while lexical features alone matched or slightly exceeded all-feature F1. The figures support descriptive corpus-specific associations, not causal superiority. Prefixes and paths with sharply different label roles can inflate performance on this synthetic population. [Feature definitions](../re04/feature-leakage-verification.md) · [Ablation and leakage measures](evidence.json)

Five stratified component-group folds operate within training. Logistic standardization is fitted inside each fold and on training only for final development assessment. Random forest and XGBoost use raw numeric columns. Weighted variants use fold-local class balance. Search ranks grouped training out-of-fold average precision, with deterministic ties. Validation compares the winners and selects thresholds from that separate component partition at a 98% recall floor, combining the provisional two-point loss bound against M0 and M1 with the 0.90 absolute target. Scores below the binary threshold suppress for Level A, with a separately reported review band in score-sensitivity analysis. The Level B transfer policy retains that review band. No resampling was used. The configuration and per-fold scores preserve the complete grid. Threshold selection uses only development validation and is optimistic for the same cohort. There are six validation components, below the preregistered minimum for a grouped interval. [Model and threshold evidence](evidence.json)

## Measured Level A validation

| Method | TP | FP | TN | FN | Precision | Recall | F1 | FPR | FDR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M0 keep all | 526 | 1,224 | 0 | 0 | 30.06% | 100.00% | 46.22% | 100.00% | 69.94% |
| M1 fixed rules | 375 | 751 | 473 | 151 | 33.30% | 71.29% | 45.40% | 61.36% | 66.70% |
| M2 logistic | 516 | 882 | 342 | 10 | 36.91% | 98.10% | 53.64% | 72.06% | 63.09% |
| M3 random forest | 516 | 578 | 646 | 10 | 47.17% | 98.10% | 63.70% | 47.22% | 52.83% |
| M4 XGBoost | 516 | 598 | 626 | 10 | 46.32% | 98.10% | 62.93% | 48.86% | 53.68% |

M3 reduces candidate FDR by 17.11 percentage points from M0 and 13.86 points from M1 at a 1.90-point recall reduction against M0. It filters 646 labeled benign candidates while rejecting ten synthetic positives. Threshold 0.20671 is selected for this development operating point. The other trainable models met the same recall floor. The full corpus class allocation, close syntactic pairings and target prevalence shape FDR, so these values do not estimate deployment alert burden. [Confusion matrices and scores](evidence.json)

| Ablation | Features | F1 | False positives |
|---|---:|---:|---:|
| A0 entropy | 2 | .5328 | 895 |
| A1 lexical | 6 | .6395 | 574 |
| A2 lexical + entropy | 8 | .6282 | 603 |
| A3 context | 4 | .4687 | 1,160 |
| A4 lexical + entropy + context | 12 | .6335 | 587 |
| A5 all | 14 | .6370 | 578 |
| A6 all without length | 13 | .6248 | 612 |
| A7 all without path risk | 13 | .6366 | 579 |

The forest architecture and selected training hyperparameters were held constant for ablation refits. Thresholds were chosen separately under the same development recall floor, so the comparison is between feasible operating points, not a fixed score value. This cohort does not support H4's claim that context improves beyond lexical features. Probability reliability, Brier scores and bin population are descriptive and no score is treated as calibrated field probability. TreeSHAP's additive check and masked positive, benign, misclassification and uncertainty examples are available as behavioral diagnostics. [Ablation, calibration and TreeSHAP artifacts](evidence.json)
