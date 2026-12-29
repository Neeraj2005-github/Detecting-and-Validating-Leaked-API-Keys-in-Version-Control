# SecretGuard viva questions and answers

Answers use the frozen definitions and the corrected claim boundary. Pair a result with its denominator and study scope when answering aloud. [Claim register](../../re09/final-review/corrected-research-claims.md) · [Method and evidence](../../re09/final-review/manuscript-evidence-map.md)

## Motivation and contribution

1. **What problem does SecretGuard address?** It finds credential exposures in tracked files and reachable Git history, then assesses whether a reported incident meets a declared remediation policy using scoped evidence.
2. **Why does deleting a file fail to settle the incident?** Older reachable Git commits may retain it. The issuer's credential status is also separate from where the secret appears.
3. **What is genuinely new in EGLR?** The project specifies, implements and evaluates a combined closure predicate over time-scoped issuer, identity, ownership, migration and audit evidence, and journals evaluated loss of eligibility. Its contribution also includes the reproducible paired comparison and diagnostic gate investigation.
4. **How does this differ from GitGuardian?** GitGuardian already documents revocation-based incident resolution and configurable occurrence-based reopening. EGLR studies a specific obligation predicate over observed credential timelines. The experiment does not compare commercial product performance.
5. **How does this differ from Gitleaks?** Gitleaks is a pinned comparator for Git secret detection. EGLR is evaluated downstream on closure decisions. P1 and Gitleaks matched the same credential identities in the tested cohort.
6. **Why is this research as well as engineering?** The study tests separate hypotheses, freezes inputs and comparators, publishes denominators and raw-output lineage, reports negative outcomes, and draws conclusions limited to measured cases.
7. **How were CP1 and CP2 divided?** CP1 concerns scoped detection, masking and historical evaluation. CP2 concerns controlled issuer validity and evidence-gated remediation. Their reported outcomes use different units.
8. **Which results should lead a defense?** Lead with EGLR versus L3 on initial incomplete cases and equal measured acceptance of complete cases. Then explain where attribution and learned suppression fell short.

## Architecture and algorithms

9. **What does tracked HEAD mean?** It is the tracked tree at the current selected commit, rather than every file on the machine or untracked working changes.
10. **What history does P1 scan?** It processes the declared reachable Git history with resource and surface limits. Unsupported or partial coverage is reported explicitly.
11. **What is a historical occurrence?** An adjudicated report location identified by repository, surface, commit, normalized path and one-based line.
12. **What is a credential identity?** An opaque repository-scoped identity that can occur at multiple locations or commits. Equality is evaluated within the specified oracle and scope.
13. **Why did renames change occurrence counts?** Under the configured added-line and rename handling, P1 attributed the same credentials to seven new destination coordinates that Gitleaks did not emit. Both scanners found the same 42 distinct eligible identities.
14. **How are findings presented safely?** The workbench exposes masked findings and opaque metadata. Sanitized exports omit plaintext, issuer proofs, source lines and provider tokens.
15. **Why isolate the credential issuer?** It provides reproducible authorized state changes and fault scenarios without authenticating leaked real credentials or depending on provider availability.
16. **What are the seven validity states?** ACTIVE, REVOKED, EXPIRED, INVALID, UNKNOWN, UNSUPPORTED and BLOCKED. The last three are nondecisive for original inactivity.
17. **What is a successor relation?** An authorized observation ties a specific replacement identity to the original. Replacement activity and matching owner are separate evidence checks.
18. **What closes a rotation case?** Trusted, consistent evidence must establish the applicable searched-history requirement, original inactivity, a distinct linked active successor with matching owner, confirmed migration and a bound receipt.
19. **How does permanent revocation differ?** The mode requires resolved REVOKED, the applicable history and trust conditions, a no-migration-required observation and a bound receipt. It does not require an active replacement.
20. **What does issuer rotation verified mean?** The issuer-side rotation conditions can be met while complete remediation remains ineligible because migration or receipt obligations are unresolved.
21. **How is evidence freshness checked?** After selecting the appropriate revision, EGLR compares observation time to evaluation time under policy. The default threshold is 300 seconds with zero uncertainty margin. Denials and withdrawals are durable until superseded.
22. **How are contradictions handled?** Invalid evidence and conflicts that satisfy the collector’s conditions veto closure. Different revisions and timestamps are resolved before current facts are accepted.
23. **Does a scope withdrawal erase earlier evidence?** It changes interpreted eligibility. Earlier observations and decisions remain in the journal, which can record a reopening after reevaluation.
24. **What causes a reopening?** An evaluated previously eligible case becomes ineligible. Waiting alone does not create a journal entry.
25. **What is an audit anchor?** A trusted digest of a journal tail used to compare against a retained record. This workbench stores the tail locally; independent anchoring would require separate retention.
26. **Does the receipt prove every customer switched credentials?** It is the bound assertion of the approved local attestor. Actual consumer behavior beyond the isolated experiment was not observed.
27. **What if the caller lacks assessment capability?** The local API distinguishes operator and assessor capabilities. Requests without issuer-assessment permission cannot obtain issuer observations.
28. **What if issuer evidence is unavailable?** A current unknown or missing observation cannot establish inactivity, so EGLR can hold the case instead of treating silence as remediation.
29. **How does retry behavior stay consistent?** When a scoped request matches the same policy, evaluation time and evidence, the journal can return the earlier decision. Observations and decisions are saved transactionally.

## Datasets, baselines and methods

30. **What is SG-History?** The sealed version uses 56 repositories in eight topology families with authored current and historical coordinates and labeled clean controls.
31. **What is SG-Detection?** A sealed set of 2,240 candidate decisions per arm, with 896 positives and 1,344 negatives across 112 context-by-representation cells.
32. **What is SG-Lifecycle?** 320 original credentials in 16 authored families, with 380 total checkpoints. Initial and later observations answer different questions.
33. **What was independent about the holdout?** Input sealing and development grouping reduce tested forms of overlap. The same team still authored the holdout, so it is a sealed synthetic evaluation without independent custody.
34. **Why use synthetic credentials?** They permit controlled positives, negatives, linked successors, warnings and fault injections under authorization. Synthetic results do not establish live provider validity.
35. **What makes the closure evaluation paired?** L3 and L4 see the same delivered observation prefix and share the same authored label for each initial case or checkpoint.
36. **Is L3 strong enough?** It is an interpretable minimal comparator that checks inactivity and a linked active successor. It omits EGLR's evidence handling and some obligations. It supports a bounded component and policy comparison, not a claim against best available industry systems.
37. **Why include the RE-06 tie?** The development validation found 0/127 unsafe and 35/35 complete for both. It shows that differences depend on which authored faults occur.
38. **Why are 380 checkpoints not 380 independent credentials?** Sixty are later observations of already counted original credentials. They share earlier evidence and are nested within cases and families.
39. **How are missing coverage and failed tools scored?** Unsupported configurations are visible in the execution ledger and not silently treated as successful clean scans. The saved selection policy defines the denominators of supported comparisons.
40. **How were old unsuitable results handled?** RE-01 marked legacy metrics with invalid partitions or other limitations as ineligible. They remain preserved for provenance and are excluded from current claims.

## Metrics and interpretation

41. **What is the main lifecycle result?** On 220 incomplete initial cases EGLR accepted zero and minimal L3 accepted 106. Both accepted 60 of 60 complete initial cases.
42. **How do you calculate −48.18 percentage points?** Use EGLR minus L3, or \((0-106)/220\). Multiply by 100 to state the difference in percentage points.
43. **What does the 95% interval mean here?** It is an exploratory percentile range from resampling the 11 authored incomplete-case families 2,000 times, preserving paired results. It describes sensitivity to how those families are weighted.
44. **Does this give a significant population result?** No population sampling design supports that interpretation. The effect qualifies the finite same-team synthetic comparison and its family reweighting.
45. **Does zero unsafe closure prove safety?** It establishes that no unsafe closure occurred among 220 incomplete first cases under those conditions. New faults, issuers, and workflows could behave differently.
46. **Can you claim noninferiority on correct acceptance?** Both methods accepted all 60 complete initial cases in three families. A general noninferiority test would require a declared margin and an appropriate sample.
47. **How many distinct reopening mechanisms were demonstrated in the headline count?** All 20 reported reopenings came from one authorization-withdrawal scenario family. Neutral updates and migration recoveries are different transition categories.
48. **Why does P1 flag more false alarms?** On the authored control set, many P1 alerts are opaque configuration literals and some are provider-shaped lookalikes. More permissive contextual and entropy cues can increase review burden. Actual operator time was not measured.
49. **What is the difference between FPR and FDR?** FPR uses known negatives as the denominator. FDR uses all declared positive alerts for that arm. A finite history control rate describes only the selected control coordinates.
50. **Why was machine learning unsuccessful?** The frozen random forest failed the required recall and paired margin and had lower F1 than rules. FDR improved only slightly in aggregate and RF flagged more difficult unissued lookalikes. Results also depend on synthetic representation and prevalence.
51. **Why retain P1 when its clean-control alarm rate is high?** P1 remained the deterministic workbench policy with review because the candidate suppression option did not demonstrate an acceptable recall/FDR trade-off. Reporting this decision makes the review burden visible.
52. **Does better ROC AUC justify changing the score cutoff?** AUC evaluates ranking across cutoffs. The deployment selection rule uses frozen operating-point recall and FDR. Retuning on the sealed holdout would change the experiment.
53. **How do the timing workloads differ?** RE-07 used development fixtures, including packed and distinct-path 100-commit runs. RE-08 first/repeat timings used eight short repositories and uncontrolled cache state. They do not represent the same workload.
54. **What does the A8 ablation show?** The diagnostic harness suppresses recorded reopening flags while leaving eligibility unchanged. It does not measure notifications or alert delivery.
55. **Why can ablation effects overlap?** Some failures affect more than one obligation. A stale receipt can be blocked by a freshness gate or by requiring a usable receipt. Counts across removed-gate arms are not additive.

## Limitations, security and assessment

56. **Can the claims generalize to production?** The current study measures local authored cases and scoped attestations. Independent cases, real authority boundaries and operational outcomes must be assessed separately.
57. **What are the principal threats to validity?** Same-team authorship, synthetic roles and family mix, a minimal comparator, limited withdrawal scenarios, provider isolation, finite control labels and unsupported baseline configurations.
58. **How would you improve the comparison with L3?** Use the same trusted evidence resolver and journal across policies, then vary the closure obligations. Use a preregistered new case mix and an independently authored oracle.
59. **What approval is still pending?** Independent evaluation, a formal university score and operational readiness are separate from measured technical success. The package has no approved weighted KPI or conference acceptance.
60. **What would be required to test a real issuer?** Obtain written permission and use scoped, authorized test accounts with clear custody, minimal egress and provider-safe evidence handling. Never test an unauthorized third-party secret.
