# Slide-wise speaker notes

## 1. SecretGuard
Open with the problem of deciding when a leaked credential incident may responsibly be closed. Identify Team B99 and KL University. State that this is a controlled study. Source: corrected RE-09 contribution and institutional project records.

## 2. Git exposure and remediation
Describe an API key that disappears from a file but remains in reachable history. Separate source presence, original validity and verified remediation. Sources: Meli et al. (NDSS 2019), El Yadmani et al. (IEEE S&P 2025).

## 3. Prior work and the research question
GitHub documents periodic validity checks. AWS and Vault manage credential lifecycles. GitGuardian documents closure upon revocation and reopening when occurrences recur. The contribution is the explicit policy and paired evaluation of changes in its eligibility. Sources: GitHub validity, GitGuardian playbooks and incident statuses, AWS rotation, Vault leases.

## 4. Objectives and scope
Contrast the CP1 objectives (bounded exposure discovery and masking) with CP2 (issuer observation, closure eligibility and audit). Explain that completion of a local prototype and formal approval are separate statuses. Sources: engineering contract and final RE-09 university requirements.

## 5. System architecture
Trace authorized local Git input to P1, then to masked findings and the workbench. Place the issuer in its own lab store. Research catalog and scoring are separate from workbench policy. Source: frozen RE-09 system-architecture figure and RE-07 architecture.

## 6. The deterministic scanner
Define tracked HEAD and reachable added-line history. Explain occurrence identity using commit, path and line, and distinguish it from the repository-scoped credential. Keep plaintext values off-screen. Sources: RE-08 baseline configuration and RE-09 detection error analysis.

## 7. EGLR algorithm
Describe resolving scoped observations, verifying time and revision, checking original and successor, migration and receipt, and comparing previous eligibility. A reevaluated withdrawal can reopen. The workbench uses a local journal tail and signs logical roles inside one lab authority boundary. Source: corrected RE-09 predicate and implementation model.

## 8. Datasets and pairing
Use the three cohort units and their denominators. RE-08 is sealed same-team synthetic evidence; RE-09 ablation is a separate post-hoc workload. Mention the 320 initial versus 380 nested observation distinction. Source: RE-08 dataset audit and protocol.

## 9. Lifecycle outcomes
Walk through 0/220 vs 106/220 incomplete and 60/60 each complete. State −48.18 percentage points and the exploratory family-resampled interval [−75.45, −20.91]. All 20 reopenings are one evaluated withdrawal family. L3 is a minimal internal comparator. Source: final RE-09 paired verification.

## 10. Detection and negative ML findings
P1 and Gitleaks both found the same 42 identities and 21 history-only locations. Seven extra rename paths explain the occurrence difference. Note 63/70 versus 7/70 control alarms. RF missed its 98% floor at 87.83% and flagged 505/581 vs 472/581 lookalikes, supporting the choice to retain rules. Source: final RE-09 detection and suppression claims.

## 11. Ablation and local cost
Explain why removing a guard exposes a designed failure. A8 only drops a diagnostic transition flag. Note 0.687 s first RE-08 median across eight repositories for P1, then the different RE-07 packed and distinct-path cases. No performance comparison here observes provider or analyst activity. Sources: RE-09 diagnostic arms and RE-07/08 runtime reports.

## 12. Authorized demonstration
Scan the synthetic alias. Verify active/hold, issuer rotation verified, remediation verified after migration, and reopening on withdrawal. Show the timeline and sanitized export. Keep capability tokens and lab config out of recordings. Source: RE-07 clean-environment runbook.

## 13. Validity limitations
The interval expresses sensitivity over authored families. Zero observed unsafe decisions is a finite result. The same team authored cases, L3 is minimal, the isolated issuer does not observe provider operations, and control alarms do not estimate live triage time. Source: final RE-09 limitations register.

## 14. Conclusion and next steps
Use the precise contribution statement. Discuss independently curated cases, matched evidence processing across credible policies, more reopening mechanisms, authorized production-like consumer observations and a precision/triage study. Source: final RE-09 claims and evidence-needed register.

## 15. References and questions
Direct the audience to the cited publications and product sources in the manuscript and the saved replay. Distinguish tested claims, external evaluation and pending formal acceptance. Sources: manuscript references and RE-10 supplementary evidence inventory.
