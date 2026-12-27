# RE-04 experimental protocol, revision 1

**SecretGuard · Detecting and Validating Leaked API Keys in Version Control · KL University · CYBER-137 · B99**

The frozen research question is whether cross-source, time-bounded corroboration reduces incorrect remediation closure while preserving correct and timely acceptance for identical lifecycle inputs. Prior work establishes Git-history detection, classifier-based suppression, issuer validation and staged rotation. The closed comparison is a controlled contribution study. [Prior-work boundaries](../re03/related-work-matrix.md)

| Research question | Paired comparisons and principal endpoints |
|---|---|
| RQ1 current-source and historical detection | Matched supported scope by tool, occurrence recall and unique-credential recall, with current and history-only strata. [Scanner contract](scanner-benchmark-contract.md) |
| RQ2 ML false-positive suppression | Same candidate stream for keep-all, fixed rules and the three proposed models. Compare false discovery change under a development recall-preservation constraint. [ML protocol](ml-training-protocol.md) |
| RQ3 authorization-aware validity | Detailed seven-state confusion matrix, authorization behavior, observability and state-wise error under the same evidence. [Lifecycle coverage](lifecycle-state-coverage.md) |
| RQ4 evidence-gated lifecycle remediation | P4 versus P3 on paired checkpoints, with P0–P2 reference policies. Report incorrect acceptance, incorrect rejection, recovery, de-acceptance and decision latency. [Lifecycle protocol](lifecycle-comparison-protocol.md) |
| RQ5 resource costs | Same worker budget and workload with wall time, process-tree CPU/RSS, failure and throughput denominators. [Scanner contract](scanner-benchmark-contract.md) |

Dataset identities are SG-Detection v2 expanded, SG-History v2 and SG-Lifecycle v3. Detection pilot v2 is diagnostic only. The RE-02 source and feature contract remain revision 1. The two-part development freeze excludes RE-03's exposed rehearsal from any independent role. The independent test commitment must come from the separate custodian following source-lineage and access checks. Authorization is distinct from dataset structure. Technical development may proceed under the project owner's authorization. Training, independent scoring and formal acceptance require their respective approvals. [Frozen development manifests](frozen-development-partitions.json) · [Independent boundary](independent-custody-protocol.md)

The statistical, scoring and procedure documents are revision 1 and content-addressed in the reproducibility manifest. Guide-dependent thresholds and unavailable binary pins are explicitly provisional or pending. Any later deviation requires a new version, reason, dated owner, pre/post-unblinding marker, affected questions and primary-versus-exploratory designation. Preserve the earlier protocol and evidence. Use local inert credentials and authorized code. No external verification or sensitive benchmark acquisition is necessary for controlled research.

[Statistical analysis plan](statistical-analysis-plan.md) · [Proposed rubrics](proposed-kpi-rubrics.md) · [Approval requirements](guide-approval-requirements.md)
