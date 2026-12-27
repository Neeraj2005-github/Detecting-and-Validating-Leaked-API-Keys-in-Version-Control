# RE-03 conference corpus readiness

**Detecting and Validating Leaked API Keys in Version Control · KL University · B99 · CYBER-137**

## A. Overall readiness

The v2 synthetic development corpora, descriptive audit and reproducibility package are ready for manual review. Final scoring, model training authorization, external validation and formal CP1/CP2 acceptance remain **HOLD**. The earlier RE-01, RE-02 and RE-03 v1 evidence remains in place. RE-02 is present in committed ancestor `99081ab`. This extension uses those contracts and their separate SQLite catalog.

## B. SG-Detection

| Profile | Generated and accepted | Positive | Negative | Unique candidate identities | Repository groups | Generation families |
|---|---:|---:|---:|---:|---:|---:|
| Diagnostic pilot | 2,000 | 600 | 1,400 | 2,000 | 320 | 80 |
| Expanded development | 10,000 | 3,000 | 7,000 | 10,000 | 320 | 80 |

The expanded corpus has 3,000 matched-format hard negatives, 4,000 other benign candidates, zero exact source and record duplicates, and 7,114 rows in 3,304 shared recipe groups. These groups reflect related observations. They are not independent test units. The pilot and expanded builds share recipes and are kept separate. [Generated profiles and audit](conference-evidence.json)

## C. SG-History

The 100 repositories cover 16 scenario families. Git inspection checked 124 planted occurrences for 100 unique credential identities. It found 118 authored occurrences reachable in the declared ref scope and 79 present at their authored paths in the checkout. The catalog has 106 eligible exposures across 82 credential identities, 100 labeled public controls, and 18 excluded exposures. The exclusions are six each for binary, split/multiline and shallow-boundary cases. Six repositories are entirely clean. Encoded cases have opt-in scope. Repositories span 1–15 reachable commits and 1–26 tracked paths. Larger functional variants remain small performance workloads. [Generated history counts and scope](conference-evidence.json)

## D. SG-Lifecycle

The isolated issuer set has 1,000 original case identities across 28 scenario families, 1,000 distinct identity-bound streams, and 23 distinct delivery profiles when grouped by producer, event type and observed value. The corpus contains 4,395 deliveries and 1,070 expected checkpoints, including 35 recovery sequences and 35 withdrawal sequences. The expected projected validity distribution is 108 active, 607 inactive, 249 unknown and 36 blocked. Intrinsic issuer facts preserve 179 active, 715 revoked, 36 expired, 35 invalid and 35 absent separately. Checkpoint expectations are 177 complete, 786 hold and 107 not applicable. Structural checks validated the authored issuer and temporal fault specifications. Zero system executions scored these streams. [Lifecycle oracle and trace inventory](conference-evidence.json)

## E. Data quality and partitions

The feature registry measured all candidates and rejected missing or invalid feature inputs. Path and language distributions match within the positive/lookalike pairing. Positive and lookalike distributions overlap in every occupied length bin and have 98.67% overlap on the chosen entropy bins. All positive candidates and 98.66% of all negatives fall in shared entropy bins. Seventeen feature vectors are shared by different source rows, including five groups with both labels. All exact feature groups stay inside a single proposed partition. The aggregate audit preserves per-feature distributions and statistics and flags lexical patterns that are unique to some benign templates. Hand-authored role labels and inert synthetic formats limit field generalization. [Descriptive audit and exclusions](conference-evidence.json)

| Corpus | Train proposal | Validation proposal | Local rehearsal proposal | Readiness limitation |
|---|---:|---:|---:|---|
| Detection | 7,000 | 1,500 | 1,500 | All three contain positives and negatives. Independent test families require separate custody. |
| History | 142 | 32 | 32 | Each contains exposures and finite controls. Whole scenario families remain together, so per-surface comparisons require separately approved coverage. |
| Lifecycle | 716 | 142 | 142 | Each contains active and inactive. The rehearsal part lacks unknown and blocked cases, and blocked is confined to one authored family. Multi-state scoring stays on HOLD. |

The allocator joins repeated identities, repository groups, issuer and scenario families, related recipes, paired templates and identical numeric vectors transitively. It reports zero crossings for tracked groups. Counts use eligible data only. The local rehearsal proposal is visible development data. [Partition checks](conference-evidence.json)

## F. Database and preservation

The expanded isolated catalog registered all three version 2 datasets under contract 1. It occupies 10,579,968 bytes. Registration, import and immediate validation took 5.55 s for detection, 0.10 s for history and 0.40 s for lifecycle in the reference build. These stage times omit the shared commit. A fresh catalog reimport and a separate repeated generation reproduced the import checksums. All 116 inventoried files, including seven operational SQLite files, matched their preflight SHA-256 values. [Versioned build summary](../../../runtime/experiments/v1/re03-conference-build-20261227T144331816750Z-ff8y1ooo/summary.json) No capacity records, frozen splits or scored runs are present in the development catalog. The report's integrity record contains the frozen and operational hash comparison. [Database and preservation evidence](conference-evidence.json)

## G. Research readiness

- RQ1 has distinct current-source and historical fixture truth and a scope-qualified comparison plan.
- RQ2 has a paired classification corpus, feature lineage and a group-safe proposal. Experimental model/threshold decisions require authorized development access and a prespecified recall margin.
- RQ3 has issuer state, observer access and projected outcomes. Multi-state benchmarking needs independently supported fault strata.
- RQ4 has timed observable evidence separated from expected decisions, including recovery and withdrawal. The specific contribution remains an untested hypothesis about incorrect closures under incomplete or changing evidence.
- RQ5 has functional workload variation and instrumentation requirements. A representative resource workload and approved envelope are required for target claims.

Related work already covers secret detection, source-context learning, static asset linkage, issuer validation and staged rotation. The project's narrower question concerns cross-source corroboration over time and the trade-off between unsafe acceptance and delayed or incorrect rejection. The proposed custodian is Kanajam Sai Varshith. Appointment, access isolation, blind review and external benchmark approval remain pending. [Related work and external request draft](related-work-matrix.md) · [Experimental protocol](research-protocol.md) · [Methods draft](dataset-methodology.md)

## H. University traceability

The requirement matrix records O1–O5, KPI-1–KPI-6, AC-1–AC-4, NT-1–NT-5, functional/non-functional controls, D1–D7 and pending W definitions. Fixture creation supplies coverage. The guide's rubric, acceptance corpus, resource envelope and actual stakeholder review provide separate approval evidence. [University traceability](university-traceability.md)

## I. Verification and paper artifacts

The backend suite passed **209 tests** in 357.17 s, including five new v2 tests, with no failures, errors or skips. [Backend log](../../../runtime/experiments/v1/re03-conference-backend-20261227T144329650953Z-3n9i7e7w/backend.log) ? [JUnit result](../../../runtime/experiments/v1/re03-conference-backend-20261227T144329650953Z-3n9i7e7w/backend.xml)

Three tests were deliberately deselected to keep the run free of model fitting.

- `test_train_script_generates_model_and_metrics` fits through its shared legacy fixture.
- `test_evaluate_main_generates_report_and_metrics` requests the same fitting fixture.
- `test_offline_model_training_smoke` directly trains a model.
 Frontend code was outside the extension's changed surfaces. The paper exporter produced nine CSV tables and eight figures in vector PDF and SVG from the verified development artifacts, along with the source digest index. [Paper artifact index](../../../runtime/experiments/v1/re03-conference-paper-20261227T145249851838Z-s5bauft3/paper-index.json) ? [Test and paper checksums](conference-evidence.json)

## J. Created and modified files

- `backend/research/corpus_conference.py`, `corpus_detection_v2.py` and `corpus_lifecycle_v2.py` implement the versioned workflow and source/issuer recipes.
- `backend/research/corpus_history.py`, `corpus_audit.py` and `partition.py` extend Git fixtures and connected grouping while retaining v1 entry points.
- `tests/test_research_conference.py` exercises reproducibility, feature lineage, Git boundaries, temporal faults and package tamper detection.
- `scripts/re03_paper.py` exports vector figures and CSV tables from verified data.
- `docs/research-evaluation/re03/` adds the conference report, aggregate evidence, related-work matrix, protocol, methodology and traceability. The local runtime package contains row-level manifests, numeric observations and lifecycle evidence as indexed in the aggregate.

## K. Limits and L. outstanding blockers

Synthetic grammar and balanced prevalence remain generation effects. Near-duplicate membership uses declared structural relationships. Unmeasured semantic similarity can still connect apparently distinct cases. The proof marker models corruption in controlled data and does not establish real issuer authentication. User and provider behavior, revoked-secret persistence in field data, and independent precision/recall remain unverified. The cohort shows substantial functional variation within modest Git trees. Guide-approved rubrics and resource thresholds, broader independent lifecycle fault support, test-custodian access controls, external permissions and formal stakeholder review remain blockers for acceptance. No university or conference acceptance decision is recorded.

## M. Suggested commit message

```text
feat(research): extend RE-03 development corpora and protocol
```

## N. Handoff for RE-04

1. Review the source and oracle methods and approve or adjudicate a blinded label sample. Record individual reviewer decisions and disagreement evidence.
2. Appoint the proposed custodian or an authorized alternative. Create an independent acceptance dataset with different generation lineages, publish immutable digests only, and enforce filesystem access controls before any development model is selected. Audit overlap across corpus versions and sources.
3. Review withheld, encoded, unsupported and shallow coverage and require independent unknown and blocked lifecycle support, plus a policy-digest drift case. Approve classification margin, rubrics, branch/ref matching, temporal observation contract and resource envelope.
4. Freeze tool and model references, configuration and data access before custodian execution. Grant guide approval for accessing any sanitized external derivative separately. Obtain the formal review decision before beginning the next milestone. [Custody requirements](handoff.md)
