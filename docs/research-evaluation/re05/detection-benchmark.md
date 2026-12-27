# Detection architecture, matching and safety

There are three evaluation levels. Level A classifies authored candidate rows, Level B applies different policies to identical P1 candidates with a defined oracle subset, and Level C scans complete frozen Git histories. Level C counts eligible exposures which produced no candidate. The project evaluates current-source exact matches, native reachable history, identity aggregation and finite negative controls separately. [Historical benchmark evidence](evidence.json)

## Engineering changes

Tracing development-training fixtures identified two source-grain blind spots in the legacy path. Default Git diff output can omit merge-introduced lines and represent a rename without an added new-path line. The enhanced walker explicitly uses first-parent merge differences and emits the newly named file as additions while keeping only objects reachable from local refs. It retains baseline compatibility by using explicit policy selection. The candidate layer adds bounded whole-assignment parsing for common configuration and source syntaxes, explicit reference/placeholder exclusions, canonical delimiters, and review candidates for opaque high-entropy configuration values. Encoded material is bounded and treated as explicit opt-in during benchmarking. Empty/binary files, unbounded line sizes, and uncovered surfaces remain coverage limitations.

The improved scanner records opaque HMAC identity, coordinate, masked value and a decision state. Recovered and ambiguous syntax candidates remain reviewable. Duplicate coordinate/identity rows collapse before findings are emitted. Benchmark match keys are fixture, commit, normalized path and one-based line. Unique counts aggregate known oracle identities among matched coordinates. Native redaction and analysis do not establish an independent token-value match on every arm; exact coordinates are the primary comparable unit. Unmatched scanner locations are unresolved, including inherited or contradictory observations outside the finite oracle. They are never used as implicit false positives or true negatives.

## Scanner and comparison scope

B0 and B3 use authorized HEAD snapshots. B4 is fixed regex/entropy, B5 uses the archived CP1 detector revision and pinned model under the matched legacy walker, and B6 is corrected RE-01 deterministic rules. B1 is stock Gitleaks 8.18.4 without local configuration changes. B2 reports unavailable. B3 is local detect-secrets 1.5.0 with verification disabled. The P1/P2 comparisons reuse the same candidate vectors. P2 runs the chosen model and preserves review-band rows in the candidate list while suppressing lower scores. Reports preserve upstream, covered-but-missed and policy-level errors. Metrics use common scope separately from opt-in encoded rows. The benchmark never sends credentials to an issuer or makes a rotation decision. [Versioned flags and stored outputs](evidence.json)

The prior original fixture and structurally controlled RE-01 comparison remain as published. They are separate workloads and cannot be averaged into the new 100-history corpus. [Historical frozen analysis](../re01/historical-analysis.md)

## Application use

The existing CLI and CP1 scan API accept the explicit policy `re05-deterministic` alongside prior requests. The optional path runs the enhanced detector over authorized refs without requiring a Gitleaks prefilter, and sends masked findings and review status through the existing response pipeline. The experimental model can be loaded only in the trusted development benchmark after verification of its digest, schema and threshold. Missing, corrupt or incompatible artifacts fall back to deterministic review and emit a sanitized warning. Retained findings still require credential-owner review. Classifier confidence remains separate from exposure validity and lifecycle closure.

```powershell
python -m src.shd.cli scan <authorized-local-repository> --detector re05-deterministic --format json
```

For the CP1 scan endpoint set `detection_policy` to `re05-deterministic` alongside the existing authorized target parameters. The independent acceptance and production deployment decisions remain separate.
