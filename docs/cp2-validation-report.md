# CP2 validation report

**Gate decision: HOLD.** The synthetic rehearsal exercises the complete exposure-to-rotation decision. Formal acceptance requires review of the fixtures, scoring rubrics, resource envelope, and evidence custody by an independent reviewer and the named KL stakeholder.

## Reproduce the rehearsal

From the repository root, use the Python environment described in the [installation guide](installation-guide.md). Git must be on PATH.

```powershell
python -m src.shd.cli cp2 --trials 3
python -m pytest tests/test_cp2_campaign.py
```

The command creates and removes an isolated Git fixture under `runtime/`. Each run writes evidence under a unique `runtime/experiments/v1/` directory. Without an explicit export path the command also writes JSON to standard output. Explicit exports require an unused path. Exit code 0 means the synthetic rehearsal met its oracle, and exit code 1 indicates a mismatch. A setup failure exits with an error. The JSON field `formal_acceptance` records the gate decision separately from the command exit status.

The fixture generates a current-source case and a committed database URI whose file is later removed from HEAD. The existing O2 walker and detector search the generated history. The synthetic issuer receives only fixture record IDs. Its SQLite database is in memory, and the command makes no credential-provider calls. The database URI uses a reserved `.invalid` hostname.

## Objective and deliverable traceability

| Deliverable | Evidence | Status |
|---|---|---|
| D1 / O1 | [Problem charter](o1_problem_charter.md), [engineering contract](o1_engineering_contract.md), [Git reproduction](o1_reproduction_log.md), [threat model](threat-model.md) | Problem reproduced locally. Named stakeholder sign-off is pending. |
| D2 / O2 | [Reference reproduction](../scripts/reproduce_o2.py), [comparison](comparison.md), [resource profile](resource-profile.md) | Reusable reference. The CP2 workload adds one issuer-owned exposure to the existing generated fixture for both arms. |
| D3 / O3 | [Synthetic issuer](../backend/services/synthetic_credentials.py), [versioned oracle](../fixtures/cp2_oracle.json), [rehearsal results](../artifacts/cp2_rehearsal.json) | Separately testable owner-side state checks for active, inactive, unknown, and timeout conditions. Timeout is simulated deterministically. |
| D4 / O4 | [Campaign](../backend/services/cp2_campaign.py), [CLI](../src/shd/cli.py) | Current source, Git history, validity, rotation, hold reasons, and recovery run together. |
| D5 / O5 | [Campaign tests](../tests/test_cp2_campaign.py), [rehearsal results](../artifacts/cp2_rehearsal.json) | AC-1 and AC-2 exercised on synthetic data. AC-3 and formal AC-4 remain open. |
| D6 | [Installation](installation-guide.md), [evidence manifest](evidence-manifest.json), reproduction above | JSON records the fixture version and commit IDs, oracle digest, tool versions, configuration digest, trial outcomes, and recovery data. |
| D7 | This validation report, [poster](../artifacts/cp2_poster.png), [portfolio case study](cp2-case-study.md), [demonstration video](../artifacts/cp2_demo.avi), and [video log](cp2-demo-log.md) | The video presents the generated trial evidence. Named individual contribution and viva records are pending. |

OWASP provides the rationale for credential lifecycle controls and audit trails. The project-local Git reproduction supplies evidence that a deleted fixture remains in reachable commits. The in-memory issuer supplies evidence of the controlled rotation scenario. [OWASP Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)

## Decisions and recovery

The CLI holds closure when the configuration differs, a history finding is missing, an audit receipt fails validation, the issuer times out, or an issuer record is unavailable. Closure requires an inactive original credential, an active replacement, and a replacement record linked to the original. An unlinking of the source file or a newly issued unrelated credential leaves the exposure open. The replacement and old-credential retirement are committed in one SQLite transaction.

| Condition | Expected hold reason | Recovery exercised |
|---|---|---|
| NT-1 deletion treated as remediation | `original_still_active` | Rotate the original at the synthetic issuer and verify both records. |
| NT-2 history evidence omitted | `history_evidence_missing` | Rerun Git history detection before attempting closure. |
| NT-3 a replacement exists while the original is active | `original_still_active` | Create a linked replacement and verify retirement. |
| NT-4 the audit log is truncated | `audit_evidence_invalid` | Regenerate evidence from the observed finding and verify against a fresh receipt. |
| NT-5 the policy fingerprint differs | `configuration_changed` | Recheck the current fingerprint against the rehearsal snapshot before rotation. |

The audit verifier checks each stored link and can require an independently retained final hash. The rehearsal holds the expected receipt in memory and records it in the report. The local JSON remains editable. Formal AC-3 requires independent receipt custody and immutable evidence storage.

## Measured rehearsal results

| Measure | O2 reference | CP2 candidate | Formal status |
|---|---|---|---|
| KPI-1 historical detection | 1 of 5 historical fixtures detected | 1 of 5 | Same detector in both arms. Required improvement remains unshown. |
| KPI-2 validity | 0 of 7 scored cases per trial. O2 abstains on issuer state. | 7 of 7 per trial | Synthetic cases only. The repeats use the same seven cases and provide no independent-sample uncertainty estimate. |
| KPI-3 rotation | No issuer evidence | 3 verified initial rotations over 3 trials | Approved rubric and independent raters pending. |
| KPI-4 unsafe closures | O2 has no closure capability | 0 of 30 case executions closed unsafely | Local guardrail met. |
| KPI-5 detection or prevention | O2 supplies no condition-specific closure diagnosis | 15 of 15 negative cases diagnosed and recovered | Local rehearsal counts. Comparative acceptance rate pending. |
| KPI-6 false-positive rate | 0 of 4 labeled decoys per trial | 0 of 4 per trial | Small shared corpus. Independent critical-condition evaluation pending. |

Both arms share the same Git scan per trial to isolate the contribution of issuer-side evidence. The report includes per-trial timings on the run machine. AC-4 still requires an approved resource budget and independent workload execution. The frozen holdout, stakeholder approval, independent security review, two raters, and evidence retention are release conditions. This report records no production validity or revocation result.
