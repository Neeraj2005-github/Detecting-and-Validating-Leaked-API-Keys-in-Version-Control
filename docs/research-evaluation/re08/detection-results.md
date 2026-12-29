# CP1 detection results

The paired experiment uses 56 synthetic Git repositories. Current tracked HEAD and reachable added-line histories are separate views. Unmatched alerts outside the finite control set are unresolved. TP, FP, TN and FN refer only to the declared positive and negative slots. P1, B1 and B2 each use the same reachable refs. Histories are short and the positive credential category is provider-token representation. The test does not establish transfer to all credential types.

| Surface | Arm | Complete / planned | TP | FP | TN | FN | Unresolved | Precision | Recall | F1 | Control FPR | FDR | Repository recall | Unique recall | History-only recall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current | B1 | 56/56 | 28 | 7 | 63 | 0 | 0 | 80.0% | 100.0% | 88.9% | 10.0% | 20.0% | 100.0% | 100.0% | Undefined |
| current | B2 | 56/56 | 28 | 7 | 63 | 0 | 0 | 80.0% | 100.0% | 88.9% | 10.0% | 20.0% | 100.0% | 100.0% | Undefined |
| current | B3 | 56/56 | 28 | 53 | 17 | 0 | 0 | 34.6% | 100.0% | 51.4% | 75.7% | 65.4% | 100.0% | 100.0% | Undefined |
| current | B4 | Unsupported | — | — | — | — | — | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined |
| current | P1 | 56/56 | 28 | 63 | 7 | 0 | 0 | 30.8% | 100.0% | 47.1% | 90.0% | 69.2% | 100.0% | 100.0% | Undefined |
| history | B1 | 56/56 | 48 | 7 | 63 | 8 | 0 | 87.3% | 85.7% | 86.5% | 10.0% | 12.7% | 97.6% | 97.6% | 95.2% |
| history | B2 | 56/56 | 49 | 7 | 63 | 7 | 0 | 87.5% | 87.5% | 87.5% | 10.0% | 12.5% | 100.0% | 100.0% | 100.0% |
| history | B3 | Unsupported | — | — | — | — | — | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined |
| history | B4 | Unsupported | — | — | — | — | — | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined | Undefined |
| history | P1 | 56/56 | 56 | 63 | 7 | 0 | 0 | 47.1% | 100.0% | 64.0% | 90.0% | 52.9% | 100.0% | 100.0% | 100.0% |

P1's higher occurrence recall comes with lower finite-control precision. It flagged 63 of 70 labeled history controls, compared with 7 of 70 for stock Gitleaks. Both matched 21 history-only positions in this corpus. Historical missed-coordinate counts by topology were B1 renamed 7, B1 tag 1, B2 renamed 7. The rename opportunities count the newly attributed path. Stock Git diff behavior can suppress a pure rename patch, while the P1 policy explicitly requests added-line attribution without rename detection. This explains a scope-configuration difference, not evidence of more distinct credentials found at a renamed path.

Across 656 planned executions, including explicit unsupported cells and repeated timings, the status ledger contains 488 complete, 168 unsupported. The repeated subset agreed exactly in 48/48 repository-arm-surface cells. No source-line count is used as a negative population. Scope restrictions and tool options are listed in the [baseline configuration](baseline-configurations.md).

[Raw scanner records](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/history-predictions.jsonl) · [Adjudicated per-repository records](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/history-adjudicated.json) · [Topology breakdown](paper-tables/history-by-topology.csv) · [History-only recall figure](paper-figures/history-only-recall.svg)
