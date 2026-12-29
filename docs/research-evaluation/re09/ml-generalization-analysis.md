# Frozen model generalization

At the preserved RE-05 thresholds the learned classifiers did not improve the prespecified paired suppression outcome. RF traded 36 fewer false alarms for 28 additional misses relative to rules. Its recall of 787/896 (87.83%) misses the 98.00% selection floor by 10.17 points and the holdout M1-minus-two-point margin (88.96%) by 1.13 points. The observed FDR change is −0.12 pp, with the cell-clustered interval crossing zero. Suppression was not promoted. [Selection rule and frozen development](../re05/report.md) · [Held-out raw-score links](../re08/ml-evaluation.md)

| Arm | TP | FP | TN | FN | Recall | F1 | FDR | ROC AUC | Average precision | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M1 deterministic | 815 | 921 | 423 | 81 | 90.96% | .619 | 53.05% | — | — | — |
| M2 logistic | 850 | 1268 | 76 | 46 | 94.87% | .564 | 59.87% | .567 | .451 | .255 |
| M3 random forest | 787 | 885 | 459 | 109 | 87.83% | .613 | 52.93% | .622 | .535 | .235 |
| M4 XGBoost | 731 | 855 | 489 | 165 | 81.58% | .589 | 53.91% | .604 | .488 | .233 |

Candidate FPR for M3 is 885/1,344 (65.85%) and FDR is 885/1,672 (52.93%). The always-keep reference has 896 true positives and 1,344 false positives, recall 100% and FDR 60%. The always-negative reference has 896 false negatives and undefined precision and FDR. The candidate population already passed a proposal stage. Neither precision nor recall here measures all Git lines or end-to-end discovery.

## Distribution and error structure

The frozen development selection split contains 526 positives of 1,750 (30.06%), versus 896 of 2,240 (40.00%) on this holdout. RF development recall was 98.10% and F1 was .637. The corresponding holdout changes are −10.26 pp recall and −.0241 F1. Rules improved from 71.29% recall and .454 F1 on development to 90.96% and .619 on the holdout. These are cross-cohort differences under fixed policies. Prevalence, templates, and representation mix all differ. There were zero detected exact token, vector and recorded context overlaps with the 10,000-row development inventory. Shared construction and high-level credential categories still constrain transfer. [Dataset audit](../re08/dataset-audit.md)

The largest standardized mean difference across the 14 features is line length (+1.035 pooled SD, mean 62.29→85.68). Assignment-operator presence falls from 100.00% to 82.72% (−.646 SD) and entropy rises from 4.589 to 4.837 (+.629 SD). Negative-keyword proximity was .133 in development and zero on the holdout. Line length and entropy individually yield univariate holdout AUCs of .592 and .572. These measure marginal discrimination only. Spearman correlations include token length with line length (.949), uppercase with lowercase ratio (−.868) and entropy with token length (.779). Correlated features and no controlled feature interventions limit attribution. Feature association was measured from frozen inputs and scores, with no new SHAP pass or model retraining. [Feature shifts](paper-tables/feature-shift.csv) · [Feature associations](paper-tables/feature-correlations.csv)

Regional-session contributes 90 of the 109 RF misses, so RF recall there is 22/112 (19.64%), versus at least 94.64% in the other seven representations. Unissued lookalikes contribute 505 of 885 RF false positives. Public identifiers contribute the other 380. This operational ambiguity arises even when a value resembles a credential and local context is plausible. The dataset entangles representation and templates. Isolating causes would need a new controlled workload. [Results by family](paper-tables/ml-family.csv) · [Errors by family and label](paper-tables/ml-errors.csv)

## Ranking, calibration and uncertainty

RF has the strongest ranking among the learned arms in this finite candidate population, with AP .535 against the 40% positive reference. Its count-weighted 10-bin expected calibration error (ECE) is .106, compared with .116 for logistic and .180 for XGBoost. Scores within ±.05 of their frozen threshold number 201, 416 and 263 respectively. That score band is a measure of sensitivity to small changes in point score. Neither that band nor ECE supplies a probability interval for individual predictions. Each reliability point has a frequency and sample count in the figure source data. The feature-shift and threshold visualizations are exploratory. The threshold grid is descriptive and provides no deployment cutoff. [Calibration](paper-figures/ml-calibration.pdf) · [Precision–recall](paper-figures/ml-pr.pdf) · [ROC](paper-figures/ml-roc.pdf) · [Threshold recall](paper-figures/ml-threshold-recall.pdf) · [Threshold F1](paper-figures/ml-threshold-f1.pdf)
