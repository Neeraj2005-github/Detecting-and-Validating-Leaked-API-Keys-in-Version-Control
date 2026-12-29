# Baseline configurations and scope

RE-08's IDs follow the new brief. For RE-05 cross-reference, its B5 maps to RE-08 B1, its B1 to RE-08 B2, and its B3 to RE-08 B3. P1 here is the committed RE-07 operational scanner. The new baseline IDs do not change the archived experiments.

| Arm | Frozen configuration | Current source | Reachable history |
|---|---|---|---|
| B1 CP1 | Verified original detector source and frozen XGBoost artifact via RE-05's archival loader and legacy history adapter. Legacy filtering remains enabled. | Tracked HEAD adapted to the legacy line contract. | Legacy added-line walker. The fixture contains only the declared local refs and authored histories. |
| B2 Gitleaks | Stock 8.18.4, native binary hashed, local sandbox with redacted reporting, 30-second runtime limit. | `detect --no-git` on the sealed HEAD content. | `detect --log-opts="--all HEAD"` on the same local repo. |
| B3 detect-secrets | Pinned 1.5.0 with `scan --no-verify`. | Native tracked snapshot. | Unsupported in this configuration. |
| B4 TruffleHog | No offline-qualified execution environment with pinned binary, safe flags, and verified egress block. | Unsupported. | Unsupported. |
| P1 | Frozen operational scanner, current-only and reachable-history modes. | HEAD text with the published file and blob limits. | Reachable added lines with the published ref and resource limits. |

All scanners use the same authored Git snapshots. Coordinate matching projects paths to local run-scoped opaque identifiers. The labeled finite opportunities supply denominators for recall and adjudicated precision/FPR. Unmatched alerts outside those opportunities remain unresolved. A tool's reported failure, missing scope, and absence of a finding are distinct observations. The experiments use no external credential-verification calls. [Gitleaks pinned manual](https://github.com/gitleaks/gitleaks/tree/v8.18.4) · [detect-secrets pinned manual](https://github.com/Yelp/detect-secrets/tree/v1.5.0) · [Published scope policy](../re04/scanner-benchmark-contract.md)

The candidate arms are keep-all M0, frozen deterministic filtering M1, model arms M2–M4 and an always-negative reference. The lifecycle uses the existing V0–V2 and L0–L4 definitions. The closure control L3 retains original inactivity, linkage and successor activity checks. EGLR uses the release policy, including history coverage, informative validity, freshness and evidence integrity. [RE-05 model evidence](../re05/evidence.json) · [RE-06 lifecycle definitions](../re06/methodology.md)
