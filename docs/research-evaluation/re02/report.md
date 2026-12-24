# RE-02 research infrastructure readiness

**SecretGuard · CYBER-137 · Team B99**

RE-02 implements local dataset registration, transactional ingestion, checksum verification, group-aware split freezing, a training-readiness gate and an append-only experiment registry. All three research contracts and the 14-feature registry are versioned. The implementation retains SQLite and opens a separately marked research database. Formal CP1 and CP2 acceptance remains **HOLD**.

## Capacity measurements

One child process and one fresh database per size. Import includes strict validation, checksum construction, inserts and transaction commit. Query values are medians of 21 indexed candidate/annotation lookups within that database. Peak RSS is the worker's process high-water mark and includes the Python runtime, temporary input representations and integrity verification. Measurements ran locally on Windows. They do not establish operational concurrency or production SLAs.

| Capacity records | Import time | Database bytes | Median lookup | Worker peak RSS bytes |
|---:|---:|---:|---:|---:|
| 2,000 | 0.490 s | 1,855,488 | 0.0064 ms | 77,111,296 |
| 10,000 | 2.054 s | 8,687,616 | 0.0064 ms | 136,126,464 |
| 25,000 | 5.323 s | 21,454,848 | 0.0085 ms | 253,325,312 |

Each database returned the expected sample, annotation and vector counts. Each independently reconstructed its dataset checksum, passed SQLite integrity and foreign-key checks, and rejected a duplicate with zero rows left in the failed import. These are **capacity-only numeric and identifier fixtures**. The research split and training gates reject capacity imports. [Capacity evidence](capacity.json)

## Verification and preservation

The [architecture guide](architecture.md) covers migration decisions, schema ownership, dataset and feature contracts, data handling and operator commands. Tests exercise the three families, failure rollback, operational database refusal, legacy one-class holdout rejection, connected grouping, feature-label separation, scoped predictions, finalized run protection, and non-overwriting evidence export. A CLI smoke run independently exercised initialization through training readiness on 12 synthetic controls. [CLI smoke evidence](../../../runtime/experiments/v1/re02-operator-smoke-20261224T044301168884Z-8j333fxo/cli-smoke.json)

- **193 backend tests passed**, with zero errors, failures or skips, in 225.32 seconds. The three legacy cases that fit a model were deliberately deselected to honor the no-training rule. This includes the old evaluation test whose shared fixture fits a model.
- Three frontend tests and the production build passed.
- The preflight inventory includes tracked datasets, frozen evidence, models and the existing local operational database files. All **104** starting file hashes, including **7** existing operational database files, matched after the run.
- Archival and operational data remain separate from the research catalog. New app blob rows contain constant redaction markers. The API redacts legacy blob responses, and earlier database bytes are preserved.

[Backend log](../../../runtime/experiments/v1/re02-backend-20261224T044037764075Z-6a1lopko/backend.log) · [Backend JUnit](../../../runtime/experiments/v1/re02-backend-20261224T044037764075Z-6a1lopko/backend.xml) · [Frontend test log](../../../runtime/experiments/v1/re02-frontend-20261224T044037719077Z-gggeya65/test.log) · [Frontend build log](../../../runtime/experiments/v1/re02-frontend-20261224T044037719077Z-gggeya65/build.log) · [Frozen file hashes](../../../runtime/experiments/v1/re02-backend-20261224T044037764075Z-6a1lopko/frozen-sha256.json)

## Remaining review decisions

- Assign a held-out test custodian and enforce file-level access. Direct access to a local SQLite file bypasses operator commands. Cross-source or cross-version family IDs and sanitized feature provenance require custodian validation.
- Approve the eventual data sources and independently authored lifecycle and history oracles. This milestone establishes contracts and implementation. It produces neither the expanded corpus nor a model for research acceptance.
- Preserve the RE-01 limits on the original workload and legacy ML claims. The new infrastructure does not close the historical recall or generalization gap.

## Modified files

- `backend/research/` — package initialization, schema, database transactions, input contracts, feature registry, ingestion, partitioning, experiment registry, CLI and capacity runner.
- `src/shd/cli.py`, `src/shd/walker_db.py`, `src/shd/walker_api.py` — CLI routing and operational blob protection.
- `tests/test_research_infrastructure.py` — research and privacy regression tests.
- `docs/research-evaluation/re02/` — architecture and operator guide, machine-readable feature schema, capacity evidence and this readiness report.

Suggested commit message

```text
feat: add isolated research dataset and experiment infrastructure
```
