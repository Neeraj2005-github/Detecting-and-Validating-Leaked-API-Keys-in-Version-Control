# Development performance and correctness

## Final paired scanner benchmark

The benchmark recovered 137 trials and completed the remaining 13. Before importing any trial, the runner checked the baseline SHA-256, Python and Git versions, scanner source timestamps, the stored commit histories, and every fixture's Git object integrity. The final workbench keeps the timed P1 kernel in its operational module. The freeze check compares the relocated function definitions and constants with the timed source and reruns attribution checks on all five fixtures. [Resume configuration](../../../runtime/experiments/v1/re07-scale-resumed-20261228T114449367611Z-0cifvh7a/resume-configuration.json) · [All 150 raw samples](../../../runtime/experiments/v1/re07-scale-resumed-20261228T114449367611Z-0cifvh7a/paired-samples.jsonl) · [Machine-readable comparison](../../../runtime/experiments/v1/re07-scale-resumed-20261228T114449367611Z-0cifvh7a/paired-summary.json)

| Commits | Regime | Median before → after (s) | P95 before → after (s) | Median commits/s before → after | Peak sampled MiB before → after | Median reduction |
|---:|---|---:|---:|---:|---:|---:|
| 10 | Cold | 1.432 → 0.937 | 1.886 → 2.023 | 7.0 → 10.7 | 88.0 → 87.8 | 34.5% |
| 10 | Warm | 1.121 → 0.839 | 1.292 → 4.494 | 8.9 → 11.9 | 90.3 → 90.2 | 25.2% |
| 50 | Cold | 1.212 → 0.996 | 3.824 → 1.701 | 41.2 → 50.2 | 88.3 → 87.8 | 17.8% |
| 50 | Warm | 1.181 → 0.791 | 1.698 → 1.501 | 42.4 → 63.4 | 93.8 → 94.0 | 33.1% |
| 100 | Cold | 1.747 → 0.831 | 14.340 → 1.384 | 57.3 → 120.4 | 88.4 → 88.0 | 52.4% |
| 100 | Warm | 1.752 → 1.204 | 7.892 → 3.456 | 57.1 → 83.1 | 99.7 → 99.8 | 31.3% |
| 500 | Cold | 2.930 → 1.733 | 3.579 → 3.136 | 170.6 → 288.6 | 94.2 → 94.1 | 40.9% |
| 500 | Warm | 2.021 → 1.646 | 3.124 → 2.101 | 247.6 → 303.9 | 119.4 → 119.3 | 18.5% |
| 1,000 | Cold | 2.061 → 1.162 | 2.193 → 1.388 | 485.3 → 860.2 | 111.8 → 110.5 | 43.6% |
| 1,000 | Warm | 1.727 → 0.924 | 4.428 → 2.873 | 579.2 → 1084.1 | 176.0 → 175.9 | 46.5% |

All 150 scans completed and matched their authored occurrence coordinates, including commit IDs, keyed path locators and line numbers. Coverage manifests matched between arms at every size and regime. The optimized scanner met the provisional five-second target on the packed 100-commit fixture at both the median and measured P95. The 10-commit P95 increased in both regimes, despite lower medians. The earlier 19.50-second baseline used a different fixture and execution envelope. The paired data above establish the measured improvement on these packed development fixtures. [Paired summary](../../../runtime/experiments/v1/re07-scale-resumed-20261228T114449367611Z-0cifvh7a/paired-summary.json)

Cold means a fresh Python worker with timing after imports. Warm means successive scans in one process. The filesystem cache was not purged. There were five cold and ten warm observations per arm and size. The reported P95 uses inclusive interpolation and is descriptive at these sample sizes. Process-tree RSS and child CPU were sampled, so short peaks and short-lived child CPU can be missed. The 1,000-commit cell crosses an interruption and should be interpreted with that timing variability in mind. The benchmark used Windows 11, Python 3.12.7 and Git 2.50.1, with 12 logical cores and approximately 15.7 GiB RAM. [Environment and baseline digest](../../../runtime/experiments/v1/re07-scaling-20261228T060910879256Z-rv324c6i/environment.json) · [Original CPU profile](../../../runtime/experiments/v1/re07-scaling-20261228T060910879256Z-rv324c6i/before-profile.txt)

## Earlier integrated development measurements

Three paired timing repetitions per arm used the same generated repository input within each workload. The reference arm runs the pre-integration P1 HEAD and history helpers. The integrated arm measures ingestion, P1, SQLite persistence and reading each finding detail. Scanner stage time excludes the following persistence and detail readback. Aggregate working set is a process-tree sample every 10 ms. CPU measurements cover the Python process only. Fixture creation is outside the timed regions. Results apply to this Windows development environment and synthetic workload mix.

| Workload | Commits | Distinct current paths | Eligible historical matched | Eligible current matched | Reference median | Integrated scanner median | Integrated complete-path median | Integrated max sampled working set |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Small | 2 | 7 | 8/8 | 7/7 | 1.79 s | 1.03 s | 1.13 s | 92.34 MiB |
| Medium | 20 | 32 | 32/32 | 31/31 | 6.75 s | 4.59 s | 5.62 s | 92.87 MiB |
| Distinct paths | 100 | 108 | 108/108 | 107/107 | 9.28 s | 19.50 s | 20.50 s | 93.05 MiB |

The current coordinate set also included one deliberate duplicate path in the two larger workloads. It produced an additional occurrence without a new credential identity. The 100-commit workload persisted 108 unique findings and 217 surface-specific occurrences. Median metadata ingestion on that workload was 8.59 s. CPU and stage timing samples remain available individually. The fixture runs exercised the distinct-path defect condition without meeting the provisional five-second wall-time target. The hardened scanner avoids per-finding Git lookups and reads current content in one batch. The large-workload slowdown and host transfer remain open. [Raw paired samples](../../../runtime/experiments/v1/re07-development-20261228T042641159946Z-_hg9huyf/scan-samples.json) · [Provisional resource contract](../../o1_engineering_contract.md)

Thirteen lifecycle checkpoints across seven synthetic cases met their expected state and closure outcome. There were zero unsafe accepts among ten incomplete checkpoints and three correct accepts among three complete checkpoints. Median evaluation wall time was 34.60 ms, including persistence and readback. These are nested scripted checks under one isolated issuer. [Raw lifecycle samples](../../../runtime/experiments/v1/re07-development-20261228T042641159946Z-_hg9huyf/lifecycle-samples.json)
