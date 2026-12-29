# RE-09 completion report correction supplement

**Version 1 · Final research corrections following the Astra review**

All technically achievable critical and major reporting corrections are complete. The recommended manuscript is *Evidence-Gated Credential Lifecycle Reconciliation for Leaked API Keys in Version Control: A Controlled Empirical Study*. The manuscript direction is technically **ready for RE-10 drafting after manual review**, within the controlled-study claim boundary. This supplement supersedes the frozen [RE-09 completion report](../report.md) for manuscript wording and readiness interpretation. The original research record remains intact. [Correction register](correction-register.md) · [Authoritative claims](corrected-research-claims.md)

## Adopted narrative

1. **Problem and motivation.** A Git exposure can persist after source changes, and an exposure finding supplies limited evidence about the original credential, its successor or consumer migration. Closure requires an explicit policy. Prior disclosure research and existing product workflows motivate comparing the decision logic under controlled evidence.
2. **Contribution and platform.** Present EGLR’s multi-evidence closure predicate and the transition journal. Explain scope, observation freshness, declared ownership and migration assertions, and the workbench’s local trust boundary. Use P1 as a supporting source of exposure evidence. [Code-checked contribution](final-contribution-statement.md)
3. **Methods and evidence hierarchy.** Separate development evidence, the sealed same-team RE-08 evaluation, and RE-09’s post-hoc diagnostics. State that L3 is a minimal internal comparator on shared delivered evidence and explain the authored oracle, paired case units and family resampling.
4. **Primary lifecycle result.** L4 recorded 0/220 unsafe initial closures and L3 recorded 106/220. The absolute paired difference was −48.18 percentage points, with exploratory family-resampled 95% interval [−75.45, −20.91]. Both accepted 60/60 complete initial cases. EGLR recorded 20/20 required reopenings on reevaluated authorization withdrawals in one authored family. Give 106 L3-only acceptances, 114 joint holds and the family counts beside this result. [Lifecycle results and methods](manuscript-evidence-map.md#lifecycle-method-and-results)
5. **Secondary detection and negative ML results.** P1’s 56/56 versus 49/56 Gitleaks compares historical coordinates. All seven extra matches were rename destinations and both scanners detected the same 42 identities and 21/21 history-only placements. The 63/70 versus 7/70 clean-control alarms remain central to the trade-off. Frozen RF missed the 98% floor with 87.83% recall and had F1 0.613 versus 0.619 for rules. It flagged more unissued lookalikes. The suppression hypothesis failed and deterministic P1 with review remained selected. [Detection](manuscript-evidence-map.md#secondary-detection-results) · [ML](manuscript-evidence-map.md#negative-ml-result)
6. **Components, related work and limitations.** Show the post-hoc gate removal examples and clarify that A8 suppresses a diagnostic transition flag. Acknowledge existing industry closure, reopening, issuer and rotation capabilities. Present the designed family mix, finite observed zero, local trust, comparator, absence of independent data and resource boundaries. Put shared-front-end comparisons, independent synthetic and provider validation, and practical cost evidence in future work. [Ablation](manuscript-evidence-map.md#post-hoc-ablation-and-resources) · [Related work](manuscript-evidence-map.md#related-work) · [Limitations and future evidence](limitations-register.md)

## Readiness and evidence

| Gate | Status | Basis |
|---|---|---|
| Critical and major RE-09 corrections | Complete | Claim wording, metric scope, comparator, observed trigger, methodology, novelty and adverse results are resolved in this supplement. |
| Quantitative and artifact reconciliation | Verified | Replayed the existing cross-check from saved inputs. Results matched the previous output byte for byte. No mathematical or scoring correction was warranted. Verified the 389 upstream inventory entries and the RE-07/08/09 manifests and prior critical-review files. [Preservation receipt](preservation-receipt.json) |
| RE-10 manuscript preparation | Technically ready, pending manual review | Adopt the corrected register and preserve linking, cohort and evidence labels when drafting. |
| Independent evaluation | Pending | No independently curated release with authorized access was available. [Custody status](../../re04/independent-custody-status.md) |
| External generalization | Unestablished | Current results are confined to same-team synthetic cohorts, local issuer and stated configurations. |
| Production readiness | Unestablished | The local prototype lacks field evidence for live provider workflows, consumer migration, operational costs and safety. [RE-07 controlled release evidence](../../re07/report.md) |
| Formal university acceptance | Hold | Requires independent review, approved rubrics, resource checks and stakeholder validation. [University reconciliation](../university-kpi-reconciliation.md) |

This correction changed documentation only. The untouched reviewer calculation was replayed without rescanning, running estimators or changing any policy. No analysis code changed, so a new code regression run was unnecessary. The preservation receipt records the outputs and checks. Manual review is the handoff point. RE-10 has not begun.
