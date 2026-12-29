# Post-hoc EGLR component ablation

This is a designed diagnostic workload, created after RE-08. Its purpose is fault isolation. The versioned run froze 14 scenario families × eight distinct subjects (112), 128 checkpoints, the default policy, arm definitions and the fixture digest before execution. The 128 checkpoints contain 88 incomplete and 40 complete decisions, plus eight required reopenings and eight neutral updates. Each timing cell contains five decision calls. This produces 1,536 decision records and 7,680 timing calls across the 12 arms. Those repetitions do not enlarge the population of failures. [Frozen diagnostic configuration](../../../runtime/experiments/v1/re09-validation-20261229T040756236662Z-9rofzlyo/ablation-configuration.json)

| Arm and removed check | Unsafe / 88 | Correct / 40 | Incorrect blocking | Correct reopening / 8 | False reopening | Scenario driving the difference |
|---|---:|---:|---:|---:|---:|---|
| A0 full policy | 0 | 40 | 0 | 8 | 0 | Reference |
| A1 original inactive | 16 | 40 | 0 | 0 | 0 | Still active (8), authorization withdrawal (8) |
| A2 successor active | 8 | 40 | 0 | 8 | 0 | Expired successor |
| A3 linked successor | 8 | 40 | 0 | 8 | 0 | Unlinked successor |
| A4 same owner | 8 | 40 | 0 | 8 | 0 | Wrong replacement owner |
| A5 migration | 8 | 40 | 0 | 8 | 0 | Missing migration |
| A6 bound receipt | 16 | 40 | 0 | 8 | 0 | Missing receipt (8), stale receipt (8) |
| A7a freshness | 8 | 40 | 0 | 8 | 0 | Stale receipt |
| A7b conflict veto | 8 | 40 | 0 | 8 | 0 | Contradictory exposure state |
| A7c evidence authenticator | 8 | 40 | 0 | 8 | 0 | Invalid receipt attestation |
| A8 reopen signal | 0 | 40 | 0 | 0 | 0 | Eligibility still changes, emitted notification is suppressed |
| A9 required history | 8 | 40 | 0 | 8 | 0 | Missing required history scan |

A0 agrees with the genuine persistent journal on acceptance and reopening across all 128 checkpoints. The harness uses the production issuer contract, collector and decisions. It uses built-in research switches where present, adjusts only the applicable resolved flag for A7b and verifies that guarded source edits for A1/A6 remove exactly one top-level guard in an isolated in-memory copy. A8 drops the externally observed transition signal only. Its attribution is to notification behavior after reevaluation. No deployed code or evidence was patched. Overlapping effects (A6 and A7a on stale receipts, A1 on interpreted withdrawal) are directly visible. Effects from the separate rows cannot be added together. [Harness](../../../backend/research/re09_ablation.py) · [Counts and timing summaries](paper-figures/ablation-unsafe.csv)

Per-arm latency is the median of checkpoint-level medians. The quantitative figure source records times in nanoseconds, with five raw calls for each arm and checkpoint in the versioned run. A7c bypasses authenticator verification on the controlled prefix and has the lowest median in this run. The short isolated calls do not estimate service throughput, and fine differences between other arms may reflect execution noise. [Raw decisions and timing](../../../runtime/experiments/v1/re09-validation-20261229T040756236662Z-9rofzlyo/ablation-predictions.json) · [Reopening figure](paper-figures/ablation-reopen.pdf)
