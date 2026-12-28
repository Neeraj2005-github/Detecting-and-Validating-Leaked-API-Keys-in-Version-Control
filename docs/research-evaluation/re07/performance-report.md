# Development performance and correctness

Three paired timing repetitions per arm used the same generated repository input within each workload. The reference arm runs the pre-integration P1 HEAD and history helpers. The integrated arm measures ingestion, P1, SQLite persistence and reading each finding detail. Scanner stage time excludes the following persistence and detail readback. Aggregate working set is a process-tree sample every 10 ms. CPU measurements cover the Python process only. Fixture creation is outside the timed regions. Results apply to this Windows development environment and synthetic workload mix.

| Workload | Commits | Distinct current paths | Eligible historical matched | Eligible current matched | Reference median | Integrated scanner median | Integrated complete-path median | Integrated max sampled working set |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Small | 2 | 7 | 8/8 | 7/7 | 1.79 s | 1.03 s | 1.13 s | 92.34 MiB |
| Medium | 20 | 32 | 32/32 | 31/31 | 6.75 s | 4.59 s | 5.62 s | 92.87 MiB |
| Distinct paths | 100 | 108 | 108/108 | 107/107 | 9.28 s | 19.50 s | 20.50 s | 93.05 MiB |

The current coordinate set also included one deliberate duplicate path in the two larger workloads. It produced an additional occurrence without a new credential identity. The 100-commit workload persisted 108 unique findings and 217 surface-specific occurrences. Median metadata ingestion on that workload was 8.59 s. CPU and stage timing samples remain available individually. The fixture runs exercised the distinct-path defect condition without meeting the provisional five-second wall-time target. The hardened scanner avoids per-finding Git lookups and reads current content in one batch. The large-workload slowdown and host transfer remain open. [Raw paired samples](../../../runtime/experiments/v1/re07-development-20261228T042641159946Z-_hg9huyf/scan-samples.json) · [Provisional resource contract](../../o1_engineering_contract.md)

Thirteen lifecycle checkpoints across seven synthetic cases met their expected state and closure outcome. There were zero unsafe accepts among ten incomplete checkpoints and three correct accepts among three complete checkpoints. Median evaluation wall time was 34.60 ms, including persistence and readback. These are nested scripted checks under one isolated issuer. [Raw lifecycle samples](../../../runtime/experiments/v1/re07-development-20261228T042641159946Z-_hg9huyf/lifecycle-samples.json)
