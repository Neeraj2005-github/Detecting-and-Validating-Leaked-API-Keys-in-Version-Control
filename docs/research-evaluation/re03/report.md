# RE-03 research corpus readiness

**SecretGuard · CYBER-137 · Team B99**

The three synthetic research corpora are registered as v1 in a dedicated RE-02 SQLite catalog. Corpus generation and structural verification are ready for project review. Independent evaluation, external validation, and formal CP1 and CP2 acceptance remain **HOLD**.

## Corpus manifest

| Corpus | Registered | Eligible for proposed split | Unique credential or control IDs | Repository groups | Generation families |
|---|---:|---:|---:|---:|---:|
| SG-Detection | 10,000 | 10,000 | 10,000 | 200 | 50 |
| SG-History | 230 | 220 | 200 | 100 | 10 |
| SG-Lifecycle | 1,000 | 1,000 | 1,000 | 150 | 50 |

- **SG-Detection** includes 3,000 positive candidates and 7,000 negative candidates. Each of the five synthetic credential types contributes 600 positives and 600 matched-format negatives. The remaining 4,000 negatives cover UUIDs, checksums, random identifiers, documentation examples, test placeholders, environment references, content hashes, benign encodings and high-entropy non-secrets. Each category contributes 445 rows apart from random identifiers, which contribute 440.
- **SG-History** includes 100 repos across ten topology families, 130 planted locations and 100 public control locations. Of the 100 planted identities, 90 are reachable and 10 have an omitted commit in a shallow clone. The catalog records 120 exposed occurrences, 10 excluded occurrences and 100 clean control locations. Ten repositories are wholly clean. Of the 130 authored exposure coordinates, 80 have the same credential at the same path in the checkout. Multiple coordinates can refer to one planted credential.
- **SG-Lifecycle** includes 1,000 unique original case identities across 13 scenarios. The issuer records 230 active, 618 revoked, 76 expired, and 76 absent cases. Expected validation gives 154 active, 617 inactive, 152 unknown and 77 blocked. Expected remediation gives 78 complete, 770 hold and 152 not applicable. The 233 issuer-level rotations include 155 cases with incomplete consumer or audit evidence. These are fixture oracle counts. System predictions, independent reviews and independent test executions each total zero.

The local custodian package contains the corpus manifests, provenance and catalog. [Detection manifest](../../../runtime/experiments/v1/re03-corpus-20261224T050104118129Z-h4pmdwoa/custodian-handoff/sg-detection-manifest.json) ? [History manifest](../../../runtime/experiments/v1/re03-corpus-20261224T050104118129Z-h4pmdwoa/custodian-handoff/sg-history-manifest.json) ? [Lifecycle manifest](../../../runtime/experiments/v1/re03-corpus-20261224T050104118129Z-h4pmdwoa/custodian-handoff/sg-lifecycle-manifest.json) ? [Provenance registers and catalog](../../../runtime/experiments/v1/re03-corpus-20261224T050104118129Z-h4pmdwoa/custodian-handoff) For per-category counts, checksum values, source and policy digests, import timings and each proposed partition's class counts, see [aggregate evidence](evidence.json). For replay instructions and oracle construction, see [methodology](methodology.md).

## Quality and group isolation

| Measure | Detection | History | Lifecycle |
|---|---:|---:|---:|
| Exact duplicate records | 0 | 0 | 0 |
| Related recipe groups with more than one record | 3,455 | 20 | 342 |
| Rows in those groups | 8,278 | 230 | 684 |
| Rows beyond the first in each group | 4,823 | 210 | 342 |

Detection positives and hard negatives share the same length-bin, entropy-bin, path, syntax, assignment and prefix-bucket distributions at the reported granularity. Positive lengths span 20–103 characters and negative lengths span 15–104. All positive length bins and 81.29% of negative rows are in shared length bins. All 10,000 rows are in shared entropy bins. Negative-only lexical buckets describe some benign templates and may make those strata easier. All source values are unique within this run. Of 9,953 distinct feature vectors, 43 occur more than once, 20 have both labels, and 12 occur across proposed partitions. These collisions result from coarse numeric observables. The checked source recipe and identity groups have zero cross-partition overlap.

| Corpus | Training | Validation | Proposed held out | Components in those partitions |
|---|---:|---:|---:|---|
| SG-Detection | 7,000 (70%) | 1,600 (16%) | 1,400 (14%) | 35 / 8 / 7 |
| SG-History | 160 (72.73%) | 30 (13.64%) | 30 (13.64%) | 6 / 2 / 2 |
| SG-Lifecycle | 700 (70%) | 160 (16%) | 140 (14%) | 35 / 8 / 7 |

Percentages use the eligible counts above. All proposed partitions contain the family-specific required classes. Each history partition includes just a subset of the ten topology families. Related records remain useful for regression coverage, and family count limits the effective number of independent comparisons. SG-Detection uses preselected candidate occurrences, and the corpus profile does not estimate scanner discovery recall. Source recipes and issuer states do not establish real-world prevalence or model and provider generalization.

## Ingestion and evidence integrity

All three contract imports committed and separately reconstructed their stored checksums after reopening the catalog. SQLite integrity and foreign-key checks passed. The transaction probe verified rejection of an exact duplicate and an invalid row, zero partial rows after each rejection, and successful reimport of a valid row. There are zero capacity datasets, zero frozen splits and zero registered scoring experiments in the catalog. The RE-02 training gate remains closed. Local per-record labels and candidate assignments await custodian-controlled storage.

The final generation ran twice in distinct output directories and with different Python hash seeds. The comparison includes the generated feature and label data, no-plaintext provenance, Git fixture manifests, dataset checksums and proposed row memberships. Preservation checks cover 107 starting files, including seven existing runtime SQLite files, and the tracked fixture gitlink. The handoff and decision gates are in [custodian handoff and external access](handoff.md).

## Test evidence

The backend run passed **204 tests**, including 11 new corpus tests, in 168.96 seconds. The corpus tests cover deterministic generation and replay, feature-input isolation, the entropy edge case, safe source handling, oracle checks, versioned evidence, broken-link lifecycle safety, group isolation, eligibility and transactional ingestion. Three legacy tests were deselected because they fit a model directly or through a shared fixture.

- `tests/test_ml_filter.py::test_train_script_generates_model_and_metrics`
- `tests/test_ml_filter.py::test_evaluate_main_generates_report_and_metrics`
- `tests/test_phase_c_supply_chain.py::test_offline_model_training_smoke`

All three frontend tests passed and the production build completed. The build reported a bundle-size warning. Test totals, evidence locations and reproduction checks are recorded in [aggregate evidence](evidence.json).

## Remaining approval gates

| Item | Status |
|---|---|
| Synthetic dataset generation, registration and reproduction | PASS |
| Authored ground truth and independent structural verification | PASS |
| Initial group-safe proposals and required class coverage | PASS |
| Independent label review, custodian isolation and final split approval | HOLD |
| External sanitized derivatives, held-out scoring and real-world generalization | UNVERIFIED |
| Formal CP1 and CP2 acceptance | HOLD |

## Modified files

- `backend/research/corpus.py`, `corpus_identity.py`, `corpus_detection.py`, `corpus_history.py`, `corpus_lifecycle.py` and `corpus_audit.py` implement generation, structural checks, ingestion, auditing and proposals.
- `backend/research/features.py` corrects normalized entropy roundoff at the research boundary.
- `tests/test_research_corpus.py` adds eleven corpus regression tests.
- `docs/research-evaluation/re03/report.md`, `methodology.md`, `handoff.md` and `evidence.json` record readiness, methods, custody and aggregate evidence.

Suggested commit message

```text
feat: add reproducible synthetic research corpora
```
