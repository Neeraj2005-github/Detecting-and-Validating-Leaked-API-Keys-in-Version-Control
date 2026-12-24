# RE-03 synthetic corpus methodology

All three research registrations use contract v1, dataset v1 and seed 13703. The generator derives opaque IDs and recipe-local random streams from the fixed seed and explicit domains. The handoff includes the policy digest, generator digest, feature extractor digest, exact catalog checksums, and canonical row and provenance digests. The experiment directory and import timestamps vary by run. The outputs distinguish authored labels, structural observations and system predictions. The catalog contains no scored experiment runs.

## SG-Detection

The generator renders candidate occurrences as source fragments before calling the existing 14-feature extractor. It crosses ten syntaxes with five contexts and places examples in assignment, documentation, test, configuration and deployment paths. Source roles supply positive and negative labels separately from the extracted values. The extractor receives only candidate text, relative path, a surrounding line and the observed encoded flag. Opaque identifiers, oracle roles, category, and partition assignment are outside the feature vector.

Positive syntax includes reserved simulator token formats, database URI hosts under `.invalid`, tagged fixture passwords and generic tokens, and Base64-wrapped inert key-shaped material. The positive role describes what the value represents in a fixture. No value authenticates to a third-party service. Hard negatives reuse the same credential format, length, path, assignment names and surrounding template with a different value and a public or unissued role. Nine further negative categories broaden the corpus. Source paths, prefixes, entropy and lexical ratios are audited through joint class counts and per-bin distribution overlap. Source values are temporary, with strict shape checks and an in-memory exact duplicate check. The persistent manifest contains numeric features only alongside typed identities and an annotation that is stored separately in SQLite. The provenance register contains only metadata and opaque lexical buckets. The research adapter corrects floating-point roundoff just above the theoretical normalized entropy bound before strict validation.

The corpus is suitable for future testing of candidate classification. Candidate discovery recall, real-world positive prevalence, and generalization to unobserved credential formats require separate evidence. Some formats mark benign roles clearly, such as variable references. The paired controls measure the opposite case, where a plausible credential format alone cannot establish whether it represents issued material.

## SG-History

Ten deterministic Git recipes cover current source, deletion, non-default branch, tag-only reachability, rename, merge, repeated and distinct identities, clean repositories and shallow coverage. Variants change prehistory depth, fixture placement, line coordinates and credential category. The fixture author declares planted coordinates and states before Git reads them. The structural check inspects actual refs and their commit closures, current checkout files, committed bytes, rename detection, merge parents, and shallow boundaries. The generator uses local Git with an isolated configuration. The retained record identifies every authored placement and its opaque credential identity. Rows are authored occurrence coordinates, so a carried-forward line is not duplicated at every descendant commit. Ref reachability and current-source presence are tracked separately.

Every repository includes one specifically labeled public control location. The clean-repository stratum is counted separately. A shallow fixture records the planted coordinate from its source repository and independently checks that the exposed commit is absent from the shallow clone. These exposures are explicitly excluded from the eligible proposed split. The shallow checkout and original fixture can be inspected separately via replay. Ordinary corpus generation discards temporary Git trees after verification. No scanner output defines these labels or scope.

## SG-Lifecycle

An in-memory SQLite issuer has separate credential, successor link, consumer and audit tables. A unique original identity is assigned to each scenario. An unknown identity has no issuer credential row. Fifty issuer recipe families vary credential category, lease window, clocks, consumer counts and fault subtypes. Authored expected facts are compared with structural observations computed directly from issuer rows and injected access conditions. A blocked or unavailable request is accounted for separately from the intrinsic credential state. The expected validation fields are oracle outcomes for future comparison.

Inactivity covers expiry and revocation. Issuer-level rotation requires a revoked original and an active linked replacement with the correct owner, lineage, and issuance order. Complete remediation further requires consumer migration, matching audit receipts and available authorized validation. Wrong owner, wrong lineage, missing linkage, partial rollout and missing audit evidence remain visible as distinct faults. All checks are local. The corpus records unique original case identities, including unknown identities, and zero repeated system executions or externally independent evaluation cases.

## Duplicate accounting and partitioning

Exact duplicates are measured by row identity, complete canonical record and, for detection, transient candidate value. Feature-vector collisions are counted separately because unrelated source fragments can share the same 14 numbers. Near-duplicate groups are declared from source recipes using detection syntax, context, value grammar, assignment and length, history topology and credential slot, or lifecycle issuer profile, fault and scenario. This is a reproducible structural grouping rule. Semantic similarity beyond those rules remains unverified.

The proposed split uses the same connected grouping fields as RE-02 and also audits the related-recipe groups. Eligible rows stay together through repository, original credential, credential family, fixture family and issuer ties. Whole groups are assigned toward 70/15/15 and each partition must retain the required classes. SG-History keeps topology families intact, so some individual scenarios are confined to one partition. No final split is stored in the catalog. A different approved custodian can regenerate and review the proposal.

## Reproduction

Run from the repository root with the existing Python dependencies and Git available.

```powershell
python -m backend.research.corpus
python -m backend.research.corpus --fixture tag --variant 3
```

Each command allocates a new path under `runtime/experiments/v1`. The first produces a local summary and separate handoff directory. Compare the canonical manifest, provenance, dataset, history-fixture and proposed membership digests across runs. Treat timings, database bytes and timestamps as run-specific. The second produces a replay manifest and an inert Git checkout. For shallow scenarios, the replay manifest identifies `shallow` as the scan target and `source` holds the provenance for the omitted commit.

The aggregate inventory is suitable for review. Per-record registrations, features, labels, provenance and proposed assignments remain together in the local handoff package pending access controls. The catalog's application-level training gate requires a frozen split. Direct filesystem access requires operating-system custody controls separately.
