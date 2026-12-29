# RE-08 evaluation report

**Development research package complete.** The frozen release was evaluated on a sealed same-team synthetic holdout. Independent custody, external benchmark access, and formal university acceptance remain pending. The held-out comparisons and raw evidence are ready for manual review. No frozen thresholds were tuned.

| Question | Measured result |
|---|---|
| RQ1 detection | P1 and original CP1 found 56/56 and 48/56 eligible history occurrences. P1 found 21/21 history-only placements. Current source and other baselines are separate in the [detection table](detection-results.md). |
| RQ2 candidate classification | The frozen random forest had 47.1% precision, 87.8% recall, and 0.613 F1 on 2,240 candidates. The paired recall/FDR condition failed. [Model evaluation](ml-evaluation.md) |
| RQ3 lifecycle | EGLR and L3 produced 0 and 106 unsafe closures across 220 applicable incomplete first checkpoints. They accepted 60 and 60 of 60 complete first checkpoints. [Validity and remediation](lifecycle-evaluation.md) |
| RQ4 resources | The timing analysis separates scanner process regimes, sampled process-tree resources, local issuer behavior, and pure versus journaled reconciliation. RE-07 packed scaling remains development evidence. [Runtime analysis](performance-analysis.md) |

The final regression passed 33/33 targeted backend tests. The preservation check matched all 389 inventoried upstream artifacts. No protected development partitions or model bytes changed. Earlier unsupported ML claims remain withdrawn. [Prior withdrawal](../re01/ml-withdrawal.md) · [Test JUnit](../../../runtime/experiments/v1/re08-tests-final-20261228T143040374562Z-_qajk013/backend.xml) · [Dataset audit](dataset-audit.md) · [Limitations](threats-to-validity.md)

The supported claim is a paired comparison on these authored examples with documented coverage and resource bounds. Independent generalization, real-provider validity, population prevalence and superiority over incompatible published benchmarks remain unestablished. [Protocol](evaluation-protocol.md) · [Related work](related-work-matrix.md) · [Grouped statistics](statistical-evidence.md) · [Machine-readable experiment manifest](reproducibility-manifest.json)
