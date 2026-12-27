# Proposed KPI-1 and KPI-3 scoring rubrics

**Status: provisional development rubric. Guide approval and two independent raters pending.**

Each criterion uses a bounded score from 0 to 100. Score a verified opportunity as satisfied when the required observable evidence is present and correct. Divide by prespecified eligible obligations, retaining the counts. These are anchor points with interpolation between them, not separate versions of the scoring scale.

| Anchor | Observable interpretation |
|---:|---|
| 0 | Zero of the required eligible obligations verified, or the observed result directly contradicts every obligation. |
| 50 | Half of eligible obligations independently verifiable and correct. Scope, identity and timing checks depend on the criterion. |
| 80 | Four fifths of eligible obligations verified at the prespecified grain. Mandatory safety failures are adjudicated separately. |
| 100 | Every eligible obligation verified under the same approved input scope, with its required evidence attached. |

Record UNVERIFIED when the required oracle or evidence does not exist, and NOT_SUPPORTED when the approved scope excludes the entire criterion. Preserve both reasons and avoid automatic weight redistribution. The full weighted score requires all criteria under a guide-approved common scope. Report occurrence recall separately from the weighted score.

## KPI-1 historical secrets found

| Criterion | Weight | Evidence and unit |
|---|---:|---|
| Supported exact placement recognition | 30 | One oracle coordinate per repository, commit, file, line/span and matched alert. Denominator is supported planted occurrences. |
| Unique credential recognition | 20 | Opaque canonical identity and repository grouping, verified across repeat, rename and merge. Denominator is supported distinct identities. |
| Ref and reachability scope | 20 | Verified refs, investigated commit sets and scope failure disposition. Denominator is declared eligible corpus ref/surface obligations. |
| Current versus history-only evidence | 15 | Independently validated HEAD and historical placement labels. Denominator is eligible expected source-state decisions. |
| Traceability and safe reproducibility | 15 | Version/config, observable coordinate, redacted artifact and replay receipt for each required package item. Denominator is the approved evidence checklist. |

## KPI-3 rotation completion

| Criterion | Weight | Evidence and unit |
|---|---:|---|
| Original verified inactive on authorized issuer evidence | 20 | Retired subject and applicable current validity observed before closure. Denominator is eligible completed cases requiring original retirement. |
| Replacement active and linked to original | 20 | Authoritative successor reference, observed active validity and correct lifecycle identifier. Denominator is eligible linked replacement obligations. |
| Ownership and authorization | 20 | Matching owner and authorization scope with verified evidence provenance. Denominator is approved owner/authorization obligations. |
| Consumer migration verified | 20 | Authorized downstream acknowledgement or validation scoped to expected consumers. Denominator is required consumer-group migrations. |
| Complete fresh and intact audit | 20 | Timestamp, provenance, subject and consistency of the receipts, including expected hold/withdrawal. Denominator is preregistered receipt and closure obligations. |

Provisional charter interpretation is at least 80/100 and at least five points over the comparable reference where that comparison is supported. Keep scope and uncertainty explicit. An unsafe or unauthorized closure fails the separate zero guardrail. Rotation may lack comparable CP1 baseline support. Obtain written guide interpretation and waiver disposition before any official percentage or pass decision. [Prior formal-target interpretation](../reconstruction-plan.md)

Two qualified reviewers independently receive the same blinded IDs, configuration commitment, evidence packet, eligibility roster and rubric. Each records the raw criterion numerator/denominator, score or status, evidence reference, timestamp and rationale before seeing the other's result. Report agreement on obligation judgments with observed agreement and Cohen's kappa for two annotators when actual paired labels exist. For rubric numeric scores also report absolute differences, exact anchor agreement and weighted kappa on ordered anchor categories where appropriate. Resolve disagreements through documented adjudication by an independent guide or agreed third reviewer. Preserve original scores. There are no scored independent rater forms for this milestone.

The provisional development worksheet applies the supported criterion populations to existing local evidence. Unsupported or missing criteria leave the overall score undefined. [Provisional development worksheet](provisional-rubric-evaluation.json)
