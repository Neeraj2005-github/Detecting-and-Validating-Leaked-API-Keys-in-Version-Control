# SecretGuard RE-02 research dataset architecture

**CYBER-137 · Team B99**

This catalog supports future research data and benchmark evidence. SQLite remains the storage engine. The CLI builds on the existing Secrets History Detector entry point and uses the existing exclusive JSON writer and versioned run directories. The operational SQLite database, ORM and evidence archive stay outside this catalog.

## Storage, schema and ownership

| Record | Key and relationship | Authority |
|---|---|---|
| Dataset version and provenance | Unique family + positive version. One provenance row and one immutable import receipt per version. The receipt stores count, digest and UTC import time. | Local dataset custodian verifies the source, approval, authorized scope and policy hash. |
| Repository groups and samples | Dataset-scoped IDs. A unique repository group + location ID prevents duplicate occurrences. Credential identity, credential family and fixture family link related samples across repository groups. | The approved source custodian supplies stable opaque equality IDs. |
| Annotations and features | Separate rows keyed by dataset + sample. The annotation is the canonical adjudicated label plus reviewer ID. Feature rows are numeric-only, versioned and carry the extractor hash. | Oracle reviewer supplies adjudicated labels. Feature pipeline supplies measurements under the pinned extraction policy. |
| History and lifecycle scenarios | At most one scenario row of the relevant family per sample. History has source commit, line and ref/lifecycle scope. Lifecycle has an issuer-group ID and separate expected rotation state. | Authorized fixture authors or custodians establish ground truth before a scanner or issuer adapter runs. |
| Frozen splits and members | Dataset + split version identifies a manifest and algorithm. Each member has exactly one partition and a connected-component digest. | A custodian freezes membership before any research training or tuning. |
| Models | Unique model ID and artifact digest, bound to an eligible detection dataset and frozen split. | Registry records external artifact references only. It does not fit, import or load model artifacts. |
| Experiment runs, predictions, results and metrics | Run ID binds task, dataset and split, partition, tool/model digest, config, Git commit/dirty flag, seed, environment and start time. Predictions reference the specified split member. Final status, resources, metrics and finish time are stored separately. | Runner supplies sanitized observations. Metrics are derived from the stored oracle. Expected outcomes stay in the oracle tables and are referenced by immutable version and checksum. |

The separate database defaults to `runtime/research.sqlite3`. The schema uses strict tables, foreign keys, uniqueness, format and state checks, and indexes on identity, family and partition. The loader refuses unrecognized databases and future schema versions. Version 1 initializes atomically using SQLite application ID and schema version. There was no existing research migration chain. Add future migrations explicitly, with a transactional upgrade test. Opening the catalog never loads the operational ORM or rewrites existing application data.

Imports, freeze operations and result finalization are transactions. Import duplicates roll back even when an operator catches the error within a connection. A registered version can accept exactly one successful import. A sealed dataset cannot receive new samples. Run finalization is append-only and new predictions/metrics cannot be added to a finalized run. A running row remains visible after an interrupted process. The operator can finalize it with a supported failure code and optional sanitized partial predictions. These are local integrity controls. Protect the database and run directory with filesystem permissions and independently retained digests when reviewer custody is required.

## Three dataset contracts, revision 1

All inputs are local JSON. Opaque pseudonyms are `id_` followed by 32 lowercase hexadecimal characters. Use randomly assigned, stable IDs or custodian-produced keyed pseudonyms within the study scope. The same credential must receive the same identity across its occurrences. Reserve the family IDs for related representations and near-duplicate template lineages. Never use a raw secret, raw repository path, email, or account name in a research field. Digests use lowercase SHA-256 hexadecimal. Categories are `provider_token`, `database`, `password`, `key_material`, `generic` and `other`.

| Dataset | Fields beyond the shared sample and annotation | Independent unit and quality checks |
|---|---|---|
| **SG-Detection** | Feature schema version, extractor digest and exactly 14 named numeric features. Labels are positive, negative, ambiguous or excluded. Eligible rows require features. | Repository/credential/fixture connected component. Positive and negative labels required in all three partitions. Keep this candidate-level dataset separate from end-to-end history outcomes. |
| **SG-History** | Independently recorded commit object ID (40 or 64 lowercase hex), positive line number and scope head, deleted, branch, tag, reflog or clean. The sample location ID represents the opaque occurrence coordinate. Labels are exposed, clean, ambiguous or excluded. | Repository-family connected component. Require exposed and clean controls in each partition. Reject a clean scope declared as exposed, and vice versa. Verify actual Git reachability against the authorized source upstream of import. The catalog does not clone or inspect repositories. |
| **SG-Lifecycle** | Issuer group and expected rotation complete, hold or not applicable. Validity label is active, inactive, unknown, blocked, ambiguous or excluded. | Issuer/owner lifecycle groups linked through credential and fixture family. Require active and inactive examples in each partition. Unknown and blocked are distinct explicit outcomes. A rotation experiment excludes the not-applicable cases. Presence of all operational rotation conditions still requires reviewer approval. |

Every accepted row has a dataset-local sample ID, repository group, opaque credential identity, credential family, fixture family, location ID, category and canonical annotation. Dataset purpose is research or capacity. Provenance requires a source ID and policy digest. Sanitized imports also require an approval ID. Approval is a reference to a real custodian record, not proof of permission by itself. No external data was accessed for RE-02.

Strict parsing rejects unknown fields, unsupported labels, non-finite features, bad digests, malformed provenance and duplicate JSON keys. The importer stores no raw text, token, raw scanner JSON or free-form error messages. Canonical checksum includes ordered normalized samples and provenance. Validation recomputes the checksum from stored rows. Input order has no effect. Ambiguous and excluded rows remain in the import counts and are withheld from eligible splits and scoring. A related excluded row can still connect components so exclusions cannot hide leakage.

The operational history write path now retains blob metadata and a constant redaction marker rather than file contents. Legacy rows are preserved and the blob response redacts their contents. The change does not purge or attest to the privacy of data stored by earlier versions. The research layer never reads those legacy rows. Existing trusted scanners and generators keep their pre-existing transient processing boundaries; research imports and exports must use the sanitized contract.

## Partitioning, independent test custody and reporting

The splitter builds connected components from repository group, credential identity, credential family, fixture family and, where applicable, issuer group. Seeded assignment reserves both required labels for train, validation and test before balancing remaining eligible rows toward a 60/20/20 target. Realized sizes depend on component shape. A supplied manual assignment must cover exactly the eligible IDs, keep all related groups together and satisfy the same label checks. An infeasible workload is rejected. It cannot yield a successful benchmark via a one-class holdout.

The stored split binds the algorithm, seed, normalized input hash and a membership digest. The training readiness gate checks research purpose, family, coverage and split checksum. Development access returns separate feature and label arrays and accepts only train and validation. It does not return paths, identities or test labels as model inputs. For an independent study, the custodian must also control OS-level access to the catalog and run test scoring separately. A user with direct SQLite file access can read its tables. The gate is scoped to a single version; a future combined dataset must re-establish family IDs before splitting.

Versioned export is write-once and produces normalized prediction records and metrics, without exporting test oracle labels. Registration stores Git state as commit and dirty flag, not the file list. For candidate and history tasks the registry derives precision, recall, F1, FPR and FDR from the finite adjudicated partition. Validity reports known-state accuracy and unknown/blocked proportions. Rotation reports binary completion measures and unsafe closure rate. Zero denominators produce null. Completed runs require a decision for every eligible partition row. Failed or timed-out runs retain status and receipt without assigning performance scores.

## Feature schema version 1

The catalog reuses the existing 14-feature detector extractor. The extraction interface accepts token, path, context line and encoded status transiently, with no label argument. Approved imported vectors must already have been generated without access to expected labels. A numeric schema and extractor digest alone cannot attest to how a third party derived a vector. Missing or non-finite values are rejected. Zero carries the extractor's defined semantics and is not an imputation placeholder. The versioned machine contract includes names, types, limits and definitions. [Feature schema](feature-schema-v1.json)

| Features | Leakage and review notes |
|---|---|
| Entropy and normalized entropy | Can identify token format or synthetic generator. Approved sanitization may change them. |
| Token length, digit/upper/lower/symbol ratios and transition frequency | Often identify provider formats or templates. Keep related credential representations in the same component. |
| Positive/negative keyword counts | Label-dependent or deliberately truth-coded context would leak labels. Blind feature extraction to annotations. |
| Path risk score | Test or documentation path can encode a confound or authoring convention. Treat category enrichment separately and ablate after authorization. |
| Base64 status, assignment marker and line length | Extraction depends on candidate boundary and normalization. Do not supply oracle encoding/state as candidate metadata. Use extractor observations. |

## Operator workflow

Supply reviewed JSON manifests under your local approved custody. The examples use PowerShell and a new isolated catalog. A registration JSON supplies family, version, contract (1), purpose, source, source_id and policy_hash, plus approval_id for a sanitized source. An import JSON is an array of samples conforming to the selected family. Manual assignments are an object mapping eligible sample IDs to train, validation or test.

```powershell
$db = 'runtime/research.sqlite3'
python -m src.shd.cli research --db $db init
python -m src.shd.cli research --db $db register registration.json
python -m src.shd.cli research --db $db import SG-Detection 1 samples.json
python -m src.shd.cli research --db $db validate SG-Detection 1
python -m src.shd.cli research --db $db inventory
python -m src.shd.cli research --db $db features
python -m src.shd.cli research --db $db freeze SG-Detection 1 1 --seed 42
python -m src.shd.cli research --db $db training-check SG-Detection 1 1
python -m src.shd.cli research --db $db register-model SG-Detection 1 model-reference.json
python -m src.shd.cli research --db $db start-run SG-Detection 1 run.json
python -m src.shd.cli research --db $db finish-run $runId result.json
python -m src.shd.cli research --db $db export $runId
python -m backend.research.capacity
```

The model reference contains id, kind, artifact_hash and split_version. The run contains id, task (classification, history, validity or rotation), split_version, partition, scanner_version (digest), optional model_id, config_hash and seed. The CLI records Git state itself. The result contains status, wall_ms, optional peak_bytes, a controlled reason for failed or timed-out runs, and predictions with sample_id, decision and optional score. Export writes to a unique run directory and returns the file location. Capacity databases accept only capacity records and cannot pass training readiness. [RE-02 readiness and results](report.md)
