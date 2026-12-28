# RE-06 checkpoint denominator reconciliation

The RE-06 prediction file has 1,250 rows and matches the recorded SHA-256. Each prediction row is a checkpoint. The same credential can contribute multiple checkpoints. All checkpoint rows have adjudicated observable validity. The binary remediation outcome applies only when expected remediation is `complete` or `hold`.

| Partition | Unique credential cases | Checkpoints | Applicable and complete | Applicable and incomplete | Remediation not applicable | Validity scored |
|---|---:|---:|---:|---:|---:|---:|
| Training | 907 | 1,017 | 142 | 799 | 76 | 1,017 |
| Validation | 233 | 233 | 35 | 127 | 71 | 233 |
| Total | 1,140 | 1,250 | 177 | 926 | 147 | 1,250 |

The 76 training exclusions from remediation scoring consist of 20 expiry-boundary, 20 invalid-format receipt and 36 revoked-exposure observations. The 71 validation exclusions consist of 36 expired and 35 invalid observations. They are not additional recovered or reopened cases. The transition ledger separately records 35 recoveries, 35 reopenings and 40 other re-evaluations in training. Validation has 233 initial evaluations and no repeated transitions. Remediation results use 1,103 applicable checkpoints. [Machine-readable checkpoint reconciliation](../../../runtime/experiments/v1/re07-development-20261228T042641159946Z-_hg9huyf/denominators.json) · [Frozen RE-06 results](../re06/evidence.json)

RE-05 validation retains zero eligible history-only positives. The metric remains undefined. The RE-07 demonstration and timing fixtures add developer-visible history-only observations without changing the frozen population. They cannot serve as independent evidence. [RE-05 evidence](../re05/evidence.json)
