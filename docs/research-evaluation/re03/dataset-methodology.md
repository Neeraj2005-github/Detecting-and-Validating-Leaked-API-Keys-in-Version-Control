# RE-03 v2 dataset methodology and feature audit

## Manuscript methods draft

We generated three controlled corpora with a deterministic recipe manifest and a fixed seed. SG-Detection covers candidate classification, SG-History covers authorized local Git surfaces, and SG-Lifecycle covers issuer-state classification and remediation decision evidence. Each corpus uses distinct opaque identities and versioned RE-02 registration. The registrations, candidate observations and semantic annotations share stable join keys. Numeric vectors, Git and issuer sidecars, eligibility, and the proposed partitions were verified separately. Operational storage and prior published evidence were preserved.

SG-Detection crosses file syntax and source context. The authors assigned a semantic credential role, then measured values from independently rendered source. Paired hard negatives use the same value grammar, approximate lexical properties and matched source context under a public or unissued role. Other classes cover common benign formats. Positive values represent non-functioning fixture credentials. This sampling design specifies case mix for an experiment. It does not estimate natural prevalence. The profile-specific pilot and expanded builds have separate source IDs and separate catalogs. Because they share recipes, only the expanded dataset is eligible as the main development corpus. The pilot is a diagnostic and must not be concatenated with the expanded dataset as independent evidence.

SG-History uses fast-import to build isolated local repositories. Authored location and reachability expectations precede an independent traversal using ref closure, Git object queries, current checkout comparison and, where relevant, rename, merge and shallow assertions. Branches and tags are evaluated as separate surfaces. We use equivalent text reconstructions for controlled encoding and multiline positions before comparing to planted values. Labels are authored and structurally verified without measuring detector performance. Each repository has a labeled public candidate. The separately identified clean histories carry no planted exposure. A public decoy in an exposed repository contributes a finite candidate control. Repeated placements count as occurrences of one credential. Variant workloads differ in benign configuration content, prehistory, tracked files, placement, syntax and exposure density.

SG-Lifecycle uses a separate, process-local SQLite issuer. Issuer tables represent the true original, owner, lifecycle, replacement, revocation/expiry, consumers and receipts. A separate event table records the evidence visible to a future verifier. Authored expectations are stored independently of the observed stream. The sidecar verifies the evidence integrity marker, age, distinct event identity, arrival order and contradictory claim pattern. Synthetic source, issuer, registry, consumer, audit and policy authority producers have distinct roles. A receipt digest is a deterministic corruption marker, with no claim of authentic issuer signatures, external clock trust or real-provider checking. The experiment must feed only observable prefixes to the decision policy and keep oracle facts and checkpoint decisions outside its input.

## History and lifecycle scope

| Families | Development interpretation |
|---|---|
| H01–H03 | Current, removal from a retained file, deletion of file. Trace exact authored coordinates and separate Git presence from revocation. |
| H04–H09 | Branch, tag, rename, merge, repeated identity and multiple exposures. Use native verified scoped refs; held-out group selection retains a credential's related paths together. |
| H10–H12 | Clean repositories, shallow boundary and binary. Binary commits can be structurally reachable yet out of the allowed scanner surface. Shallow observations preserve source provenance and unavailable object classification. |
| H13–H16 | Controlled encoding, controlled multiline, movement between retained paths, and mixed exposures/decoys. Encoded is opt-in. The multiline control remains outside the default supported scope. |
| L01–L12 | Label exposure and issuer state separately, relate original and replacement, verify owner, lineage, and consumer evidence. Source removal never establishes revocation. |
| L13–L21 | Unavailable, timeout, denied, stale, contradictory, duplicate, out-of-order, audit incomplete and integrity failure. A failed observation cannot establish revocation. Duplicate delivery is an idempotence case and out-of-order arrival an ordering case. |
| L22–L28 | Interrupted, recovery on newly delivered evidence, later withdrawal, complete, explicit invalid, unsupported and unknown identity. The observable checkpoint contains a timestamp and arrival count. The oracle stores the expected transition. |

Corpus sizes, variants, categories, scenario counts, scope exclusions and file/run digests are produced from actual artifacts. The history functional workload strata do not establish performance scalability. Scenario families and connected recipe groups are effective clustering levels. The generated rows and event deliveries are not independent field observations.

## Feature lineage and schema

A row lineage record binds a canonical hash of the permitted observable tuple, the extractor code digest and the numeric vector digest. Source characters stay transient. The extractor receives exactly candidate string, relative path, surrounding line, and the observed representation flag. Labels and identifiers are joined separately. Matched parent IDs, semantic role and dataset category are metadata. An invariant test changes the expected label while keeping the observable tuple fixed.

Let n be token length, k its alphabet cardinality, m line length and p relative path length. Integer features are stored as numeric whole values. Ratios use [0,1]. Bounds below describe the RE-02 schema. The extractor has defined empty-input behavior, while the research import rejects missing, non-finite or out-of-schema feature values. The research adapter also corrects insignificant floating-point roundoff at the theoretical normalized entropy limit.

| Feature | Observed definition | Type and range | Cost and leakage risk |
|---|---|---|---|
| entropy | Token Shannon entropy using code-point frequencies, zero when empty | Real, 0–21 | O(n+k), artificial alphabet |
| normalized_entropy | Entropy divided by log2 of alphabet cardinality, zero for k ≤ 1 | Real, 0–1 | O(n+k), grammar design |
| token_length | Length of observed token | Whole, 0–2³¹−1 | O(1) for an existing Python string, label-conditioned lengths |
| digit_ratio | Unicode digit count over max(1,n) | Real, 0–1 | O(n), synthetic number styles |
| uppercase_ratio | Uppercase count over max(1,n) | Real, 0–1 | O(n), generator casing |
| lowercase_ratio | Lowercase count over max(1,n) | Real, 0–1 | O(n), generator casing |
| symbol_ratio | Non-alphanumeric count over max(1,n) | Real, 0–1 | O(n), fixed delimiters |
| transition_frequency | Adjacent unequal characters over max(1,n−1) | Real, 0–1 | O(n), repetitive templates |
| positive_keyword_proximity | Distinct configured positive keyword substrings present near the token | Whole, 0–dictionary size | Line search and fixed keyword passes through the window, label-coded prose or token |
| negative_keyword_proximity | Same operation using the negative keyword set | Whole, 0–dictionary size | Same cost, artificial test/documentation vocabulary |
| file_path_risk_score | Test/docs path components take precedence, then config indicators, then neutral | Real enum 0.15, 0.5, 1 | O(p) with fixed pattern list, truth-coded directories |
| is_base64_encoded | Extractor input flag for observed Base64 representation | Whole 0 or 1 | O(1) at adapter, generator-conditioned encoding |
| assignment_operator_present | Marker present in the surrounding line | Whole 0 or 1 | O(m), template grammar |
| line_length | Length of the surrounding line | Whole, 0–2³¹−1 | O(1) for an existing Python string, truth-coded padding |

The keyword windows use up to 80 characters on either side, or the first 160 line characters when the candidate cannot be located. They count keyword presence. The QA computes class and hard-negative overlap by explicit named feature bins, population mean and SD, median, quartiles, ranges, point-biserial correlation, and generated source contexts. Path and prefix checks compare positive and lookalike strata. Bin overlap is descriptive and generally cannot rule out more complex synthetic artifacts. Exact raw candidate duplicates are rejected during generation. Feature equality and declared recipe similarities are independently tracked, linked transitively for partitioning and audited. [Extractor implementation](../../../backend/ml/detector.py) · [Contracted feature definitions](../re02/feature-schema-v1.json)

## Reproduction and handoff

Build in the repo root. Each generation and approved local reimport allocates a new evidence directory. "Approved" in the CLI is limited to the pinned local synthetic registration and verified metadata. It does not grant institutional permission.

```powershell
python -m backend.research.corpus_conference build --profile pilot
python -m backend.research.corpus_conference build --profile expanded
python -m backend.research.corpus_conference build --profile expanded --family SG-History
python -m backend.research.corpus_conference build --profile expanded --family SG-Lifecycle
python -m backend.research.corpus_conference fixture encoded 3
python -m backend.research.corpus_conference inventory <run_directory>
python -m backend.research.corpus_conference validate <run_directory>
python -m backend.research.corpus_conference import-approved <run_directory>
python -m scripts.re03_paper <run_directory>
```

A full build emits the numeric-only feature manifest, per-family proposals, manifests and sidecars, plus the local SQLite database and an aggregate audit. Compare the canonical data, policy, proposal and import digests across repeated builds. UTC timestamps, repository dirty-state provenance, runtime, output paths and physical SQLite bytes may differ across runs. Both v1 and v2 retain their output versions.

Team roles recorded in the brief are planned assignments. Sakala Neeraj owns protocol, literature and integration review. Madala Naina Sai Bhavana owns detection and feature audit review. Kotla Gopi Chand owns catalog and lifecycle review. Kanajam Sai Varshith is proposed for historical fixture review and acceptance custody. Individual contribution and sign-off require each member's actual record. The shared dataset and rehearsal proposal are development material. The independent custodian must generate separate acceptance families and restrict their identities, parameters, oracle and labels in controlled storage. [Custody controls](handoff.md)
