# Reachable-history detection and review burden

The oracle records one slot per repository, surface, commit, normalized path and one-based line. A **flagged clean control** is a labeled negative coordinate matching at least one alert in the same surface. Multiple tool findings at that coordinate contribute one control alarm. The control rate uses 70 authored negative slots per surface. Adjudicated historical FDR instead uses all matched positive and negative alerted slots (e.g. 63/119 for P1). ML candidate-level FPR uses a different population (1,344 negative feature vectors). No arbitrary Git source line, entire file or repository supplies a negative denominator for these rates. Out-of-oracle alerts remain unresolved. Their observed count was zero in the supported primary comparisons. [Scored opportunities](paper-tables/detection-opportunities.csv) · [Scorer scope](../re08/baseline-configurations.md)

| Historical measure | P1 | B1 archived CP1 | B2 Gitleaks |
|---|---:|---:|---:|
| Detected occurrences | 56/56 | 48/56 | 49/56 |
| History-only detections | 21/21 | 20/21 | 21/21 |
| Unique credential detections | 42/42 | 41/42 | 42/42 |
| Positive repository detections | 42/42 | 41/42 | 42/42 |
| Flagged clean controls | 63/70 | 7/70 | 7/70 |
| Finite precision | 56/119 | 48/55 | 49/56 |
| Finite FDR | 63/119 | 7/55 | 7/56 |
| Finite F1 | .640 | .865 | .875 |

All supported current arms match 28/28 positive coordinates. Current clean-control counts are P1 63/70, B1 7/70, B2 7/70 and snapshot-only B3 detect-secrets 53/70. Current P1 finite precision is 28/91 (30.77%). Over 656 planned scanner cells (including repeat timings), 488 completed and 168 were unsupported. B3 lacks an approved native history configuration and B4 TruffleHog lacked a pinned offline-qualified installation. Scanner repeat coordinates matched in 48/48 repeated repository-arm-surface cells. [Scope and outcomes](../re08/detection-results.md)

## Misses and duplicate handling

- B1 and B2 each miss all seven newly attributed rename coordinates. P1 scans pure renames as added-line material at the new path. The B1 walker passed none of the seven new coordinates to classification. In a diagnostic bypass, the same archived detector retained each omitted line when provided directly. B2's stock Git patch policy and the measured rename misses are consistent with suppressing additions for pure renames. Both references matched an earlier coordinate for those credential identities, so the rename gain does not improve B2's unique detection.
- B1's eighth miss is a tag-only coordinate. Its walker reached the exact coordinate, and the legacy detector generated a candidate and classified it as a false positive. P1 and B2 both matched it. This is a filtering miss rather than a missing ref or scorer mismatch. P1 and B2 have zero observed misses in the authored positive history cohort.
- The raw-minus-unique-coordinate count is zero for P1, B1 and B2 on both surfaces. Snapshot B3 collapses 35 additional hits at already reported coordinates, which can include distinct rules firing on one line. Repeated placements and renames can still increase the number of distinct valid coordinates for the same credential. This distinction accounts for the 56 eligible occurrences but 42 credential identities.

[Topology breakdown](paper-tables/detection-by-topology.csv) · [Versioned CP1 miss probe](../../../runtime/experiments/v1/re09-validation-20261229T040756236662Z-9rofzlyo/legacy-miss-diagnostics.json) · [Frozen walker configuration](../re08/baseline-configurations.md)

## Alarm types and practical implications

Of 63 history alarms on clean controls, 56 are neutral opaque configuration literals and seven are provider-shaped GitHub-token lookalikes. The analogous current controls show the same breakdown. The opaque configuration assignment path uses minimum length 18 and Shannon entropy at least 3.35, so high-entropy, non-secret identifiers in configuration remain review candidates. The 56 such alarms cover seven controls in each of eight topology families. In the lookalike topology all seven additional controls match a provider shape. Format alone cannot distinguish an inert token-shaped value from a credential. The configured assignment filters exclude references, common placeholders and public names from that assignment path. These 70 controls do not isolate a representative denominator for real placeholder families or encoded credential behavior. Positive history evidence is a single broad provider-token class, so no comparative conclusion follows for password, private-key or other credential classes. [P1 lexical rules](../../../backend/ml/workbench_p1.py) · [Rule classes beside each control](paper-tables/detection-opportunities.csv)

P1 generates 56 additional control alarms for seven additional occurrence matches versus Gitleaks, or eight per extra coordinate in this finite workload. Both tools find all 42 positive credential identities and 21 history-only placements. This trade-off fails the frozen CP1 precision, F1 and FPR targets on these controls and is unsuitable as the sole review queue under that guardrail. The true review time, acceptable alert budget and costs in deployment remain unmeasured. Candidate prioritization, source-aware context or suppression could be studied as future changes on fresh development data with a new independent evaluation. [CP1 thresholds](../../o1_engineering_contract.md) · [Recall and alarm figure](paper-figures/recall-versus-clean-controls.pdf)
