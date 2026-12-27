# Dataset reconciliation

Each count was reconciled against the pinned RE-03 registration, canonical manifest and isolated SQLite catalog. The RE-04 catalog was reopened, the registered datasets and split digests were recomputed, and the previous package was preserved. [Machine-readable ledger](dataset-reconciliation.json) · [Frozen development partitions](frozen-development-partitions.json)

| Detection cohort | Catalog version | Candidates and identities | Classes | Repository groups / generator families | Exact record duplicates / repeated numeric vectors | Rows in related recipe groups |
|---|---:|---:|---|---|---|---:|
| Pilot | 2, separate diagnostic catalog | 2,000 | 600 positive, 1,400 negative | 320 / 80 | 0 / 1 | 1,200 |
| Expanded | 2 | 10,000 | 3,000 positive, 7,000 negative | 320 / 80 | 0 / 17 | 7,114 |

Both detection cohorts have zero missing labels, missing or invalid vectors, and excluded rows. No pilot sample ID or exact source value appears in the expanded cohort, but they share all 80 generation families and ten normalized source skeletons. The pilot remains diagnostic and contributes zero records to the development freeze. Exact feature collisions are grouped transitively for the expanded partition.

SG-History has 100 repositories, 124 planted occurrences and 100 labeled synthetic public controls. Eighteen exclusions are part of the 124 planted occurrences. The supported denominator is 106 occurrences across 82 credential identities and 76 repositories with supported exposure. Of these occurrences, 67 are current at the authored path and 39 reach historical scope without appearing at that path in the checkout. The latter represent 27 credentials wholly absent from the checkout within their repository. Across all planted occurrences, 118 are reachable, 79 are present at the corresponding path in the checkout and 100 credential identities are represented. Six shallow rows are unreachable within the staged shallow snapshot. Six binary and six multiline rows remain structurally verified but excluded from baseline eligible scope. Encoded cases remain opt-in at tool level. One control is labeled for each repository and no negative control is inferred from a tool output or repo-wide secret absence.

The full Git structure replay reproduced all 224 registered history rows, all repository identities and the complete provenance digest. Histories use locally authored deterministic fixtures under the project workspace. Every labeled public control is an independently located non-secret synthetic identifier. No third-party repo/code or uncontrolled public credential was needed. [Ground-truth procedure](ground-truth-validation.md)

The lifecycle catalog originally contained 1,000 cases, 28 scenario families and 1,070 timed checkpoints. V3 holds 1,140 distinct original identities across 35 scenario families and 1,250 timed checkpoints. Multiple checkpoints share a subject and stream. They describe time or access changes, not additional independent credential instances. [Lifecycle coverage](lifecycle-state-coverage.md)

Expanded detection and generated history share no exact inert credential values or sample identities in the replay. Their generic assignment syntax overlaps. The lifecycle streams use opaque issuer identities and distinct runtime contracts plus documented shared abstract semantics. There is no custody-held corpus against which to certify zero held-out overlap. [Verification and limits](feature-leakage-verification.md)
