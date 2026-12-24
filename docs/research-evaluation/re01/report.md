# RE-01 regression recovery and historical correction

**SecretGuard · CYBER-137 · Team B99**

The RE-01 engineering results apply to the local controlled fixtures. CP1 and CP2 formal acceptance remain **HOLD**. No new research corpus or replacement model was produced.

## Evidence and regressions

The starting tree contained the prior recovery edits, the untracked research audit and a pre-existing synthetic-repository gitlink change. The milestone retained those files. Byte checks confirmed that all 88 inventoried frozen files matched their starting versions, including the two tracked CP1 scan and rotation snapshots as they existed at milestone entry, plus dataset inputs, fixture specs, reports and packaged models. The checksum and starting status are in the [preflight evidence directory](../../../runtime/experiments/v1/re01-baseline-tests-20261224T041419856331Z-8vs94grp/). CP2 and comparative runs used unique directories. Regression checks exercise refusal to overwrite both a frozen oracle and existing fixture repository. Dataset manifest exports also refuse an existing destination.

| Test evidence | Result |
|---|---|
| Initial backend pass through the recovery worktree | 177 passed, 1 failed, zero setup errors. The aggregate CP2 rehearsal assertion failed. The run overlapped source changes and its log contains no per-case results. The exact rejected case cannot be reconstructed from that log. |
| Focused regression suite | 12 passed, including a quoted Git path, invalid-oracle output protection, original CP2 recovery scenarios and undefined recall. |
| First corrected backend run | 180 passed, 1 failed. A legacy assertion still expected zero for empty precision. Updated it to check undefined denominators and all five formulas. |
| Corrected backend verification | **181 passed**, zero failures, zero setup errors and zero skips in 186.22 seconds. The log retains upstream deprecation and legacy model-version warnings. |
| Frontend | 3 passed and production build exited 0. Build artifacts used a unique destination. |

Older Windows pytest fixtures failed in the protected system temp directory and previously returned zero scan findings when Git ownership rejection was masked by Gitleaks. The existing recovery changes already isolated test databases and temporary workspaces and made the runner fail on Git diagnostics. No setup failures with those signatures recurred in RE-01. A versioned pipeline run independently confirmed current-source detection, lifecycle and safe closure after the rule changes.

[Initial backend log](../../../runtime/experiments/v1/re01-baseline-tests-20261224T041419856331Z-8vs94grp/backend.log) · [Corrected backend log](../../../runtime/experiments/v1/re01-verified-backend-20261224T042346289011Z-czxfwfsd/backend.log) · [Corrected JUnit](../../../runtime/experiments/v1/re01-verified-backend-20261224T042346289011Z-czxfwfsd/backend.xml) · [Frontend test log](../../../runtime/experiments/v1/re01-verified-frontend-20261224T042445737192Z-j23908c3/test.log) · [Frontend build log](../../../runtime/experiments/v1/re01-verified-frontend-20261224T042445737192Z-j23908c3/build.log)

## Historical and rotation measurements

On the original workload, frozen and corrected SecretGuard and unchanged native Gitleaks each detected **1 of 5**. On the structurally valid controls, original SecretGuard detected **3 of 5**, corrected SecretGuard detected **5 of 5**, and Gitleaks detected **4 of 5**. Both workloads were run separately across a frozen historical SecretGuard revision and the corrected deterministic policy. The original denominator, labels and bytes remain unchanged. See the trace for each exposure, including the native matching boundary. [Historical analysis](historical-analysis.md) · [Comparison evidence](historical-comparison.json)

The corrected CP2 rehearsal passed with deterministic rules. Three repetitions of ten unique scenarios produced 30 initial executions, 21 scored validity outcomes, 15 negative recoveries and zero unsafe initial closures. The run includes zero independent evaluation cases. This demonstrates synthetic issuer-side verification and recovery only. Consumer migration, independent owner binding and production efficacy remain unverified. [Rehearsal result](cp2-rehearsal.json)

## Exact accounting of the 800-row dataset

| Partition | Positive metadata labels | Negative metadata labels | Unlabeled | Invalid label | Excluded from partition | Total |
|---|---:|---:|---:|---:|---:|---:|
| Training | 480 | 60 | 0 | 0 | 0 | 540 |
| Validation | 0 | 0 | 0 | 0 | 0 | 0 |
| Test | 0 | 260 | 0 | 0 | 0 | 260 |
| Total | 480 | 320 | 0 | 0 | 0 | 800 |

These categories describe the metadata label or the partition. All 800 rows remain ineligible as research model evidence because they contain synthetic group labels without candidate inputs, credential provenance or an admissible recall holdout. The 540 rows assigned to training were never missing from the source dataset. The holdout covers 13 of 40 groups, all negative; training covers the other 27 groups. Intersections among group sets are empty. There are 800 unique row IDs and zero exactly duplicated full rows. Removing the row-level ID leaves 41 distinct metadata profiles and 759 repeated profiles beyond the first occurrence. Credential duplication and real-repository independence cannot be verified from these columns. The per-row accounting includes every source ID once. [Accounting ledger](dataset-accounting.csv)

## Readiness and remaining blockers

- The corrected result on structural controls addresses generic-token candidate coverage. The original historical fixture still has four uncovered positive labels, and neither workload proves generalization. Approve the corrected fixture and oracle processes before using them for formal acceptance.
- The label-conditioned ablation is withdrawn. Legacy comparison and ranking evidence is marked non-generalizable. Counterpart evidence is listed in the [withdrawal register](ml-withdrawal.md). Rules-only research runs use neither packaged classifier as acceptance evidence.
- Independent holds, approved datasets, representative groups, official resource/scoring rubrics, stakeholder sign-off, consumer proof and the university handbook remain open.
- Legacy frozen bad inputs remain preserved. The invalid O2 JSON, oracle/gitlink revision mismatch and invalid rotation snapshot require disposition before dependent research tests. The previous two overwritten versions were not verified recovered.

## Files changed in RE-01

| Area | Paths |
|---|---|
| Detector/fixture/campaign | `backend/ml/detector.py`, `backend/scanner/history_walker.py`, `backend/services/fixture_generator.py`, `backend/services/cp2_campaign.py`, `scripts/recovery_history.py` |
| Metrics and artifact guard | `backend/evaluation_rates.py`, `backend/evaluation_metrics.py`, `backend/ml_filter/evaluate.py`, `backend/ml_filter/train.py`, `backend/services/benchmark_engine.py`, `src/shd/dataset.py`, `src/shd/metrics.py` |
| ML containment | `backend/ml/xgboost_rigour.py`, `scripts/generate_poster_evaluation.py`, `frontend/src/pages/Cp1WorkbenchPage.tsx` |
| Regression coverage | `tests/integration/test_metrics.py`, `tests/test_cp1_extras.py`, `tests/test_cp2_campaign.py`, `tests/test_o2_modules.py` and `tests/test_phase_c_supply_chain.py` |
| Documentation and evidence | `README.md`, `docs/evaluation-methodology.md`, `docs/eval/metrics_report.md`, and the six files in this RE-01 report directory |

Suggested commit message

```text
fix: correct historical token detection and withdraw invalid ML evidence
```
