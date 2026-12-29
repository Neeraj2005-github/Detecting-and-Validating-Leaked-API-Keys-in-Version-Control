# Frozen candidate classifiers

The sealed holdout contains 2,240 candidates with 896 positives across 112 groups. Only opaque IDs and fixed numeric feature vectors reach inference. The outcome join, per-family strata, and error labels occur after prediction. M-NEG is a majority-class negative reference. Learned scores use the locked thresholds. Identical repeated prediction records were observed: **yes**.

| Arm | TP | FP | TN | FN | Precision | Recall | F1 | Balanced accuracy | MCC | ROC AUC | Average precision | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M-NEG | 0 | 0 | 1344 | 896 | Undefined | 0.000 | 0.000 | 0.500 | Undefined | Undefined | Undefined | Undefined |
| M0 | 896 | 1344 | 0 | 0 | 0.400 | 1.000 | 0.571 | 0.500 | Undefined | Undefined | Undefined | Undefined |
| M1 | 815 | 921 | 423 | 81 | 0.469 | 0.910 | 0.619 | 0.612 | 0.263 | Undefined | Undefined | Undefined |
| M2 | 850 | 1268 | 76 | 46 | 0.401 | 0.949 | 0.564 | 0.503 | 0.011 | 0.567 | 0.451 | 0.255 |
| M3 | 787 | 885 | 459 | 109 | 0.471 | 0.878 | 0.613 | 0.610 | 0.248 | 0.622 | 0.535 | 0.235 |
| M4 | 731 | 855 | 489 | 165 | 0.461 | 0.816 | 0.589 | 0.590 | 0.194 | 0.604 | 0.488 | 0.233 |

The RF comparison missed the combined recall and false-discovery condition. RF recall is 87.8%. The development recall floor is 98.0% and this paired M1 recall minus the prespecified two-point margin is 89.0%. RF false discovery is 52.9% against M1's 53.1%. RF F1 is 0.613 and M1 F1 is 0.619. Among RF false positives, 505 are unissued lookalikes. Sources also distinguish public identifiers from authored positive formats and report errors per family. The shifted synthetic holdout and finite candidate population constrain interpretation.

[Raw frozen-model predictions](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/model-predictions.json) · [Second inference execution](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/model-predictions-repeat.json) · [By family](paper-tables/candidate-by-family.csv) · [Errors](paper-tables/candidate-errors.csv) · [PR curves](paper-figures/candidate-precision-recall.svg) · [ROC curves](paper-figures/candidate-roc.svg) · [Calibration](paper-figures/candidate-calibration.svg)
