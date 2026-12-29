# Evidence-Gated Credential Lifecycle Reconciliation

## Observables and eligibility

Let an incident be $i=(f,c,o,s,m)$, where $f$ identifies the finding, $c$ the original credential, $o$ the owner scope, $s$ the optional successor, and $m$ rotation or permanent revocation. Each observation carries a source, kind, value, revision, effective/observed/received times, policy digest, provenance digest, and keyed authenticator. Events carry successive evidence prefixes at an evaluation time $t$. The default policy requires searched history, uses a 300 s freshness bound, and sets clock uncertainty to zero. [Implementation](../../../backend/services/lifecycle_evidence.py)

Define $R_t(k)$ as the current resolved observation for kind $k$. The collector discards exact duplicates, verifies allowed source-kind-value, finding/original/owner scope, policy binding, authenticator, monotone event times at $t$, and whether the source may assert the given issuer state. An unrelated subject is rejected locally. Other rejected inputs set an invalid-evidence veto. Per channel (kind × source), highest revisions win provided equally revised facts agree and lower revisions do not assert a later effective time. Supported conflicting sources and equivocal event IDs set the conflict veto. Freshness requires $t-t_{\mathrm{observed}}+\delta\leq F$. A resolved denied, withdrawn or unsupported scope fact does not age out and can be superseded by a later ordered scope revision. Missing facts stay missing.

Let $V$ be issuer state interpreted through scope (denied → BLOCKED, withdrawn/unsupported → UNSUPPORTED, otherwise current original state or UNKNOWN). Let $G=\neg\mathrm{invalid}\land\neg\mathrm{conflict}$ and $H=\neg\mathrm{historyRequired}\lor R_t(\mathrm{history})=\mathrm{searched}$. Write $B(k,x,s)$ for a resolved fact of kind $k$ with value $x$ and successor identity $s$. Define the rotation predicate as

$$
I = G \land H \land V\in\{\mathrm{REVOKED},\mathrm{EXPIRED},\mathrm{INVALID}\}
\land(s\ne\varnothing \land s\ne c)
\land B(\mathrm{lineage},\mathrm{linked},s)
\land B(\mathrm{ownership},\mathrm{match},s) \land R_t(\mathrm{ownership}).\mathrm{replacementOwner}=o
\land B(\mathrm{replacementState},\mathrm{ACTIVE},s).
$$

Rotation accepts precisely if $I\land B(\mathrm{migration},\mathrm{confirmed},s)\land B(\mathrm{receipt},\mathrm{bound},s)$. Permanent revocation accepts if $G\land H\land V=\mathrm{REVOKED}\land R_t(\mathrm{migration})=\mathrm{noneRequired}\land B(\mathrm{receipt},\mathrm{bound},s)$. The permanent branch has no distinct or active successor requirement. It compares the receipt binding with the incident's optional successor, which is empty in the controlled permanent-revocation cases. It does not require successor binding on the no-migration fact. Current, removed, historical and unknown exposure remain an independent output. The implementation checks the receipt's authenticated source, subject, policy and successor fields. It relies on the audit service for the semantics of the receipt's `bound` claim. [Evaluator](../../../backend/services/lifecycle_evidence.py) · [Workflow figure](paper-figures/eglr-workflow.pdf)

## Journal state transitions

| Prior recorded eligibility | Current eligibility | Appended transition |
|---|---|---|
| None | Either | INITIAL |
| Eligible | Ineligible | REOPENED |
| Ineligible | Eligible | RECOVERED |
| Eligible or ineligible | Same evaluated eligibility | REEVALUATED |
| Previously stored request with identical scoped prefix and evaluation clock | Same request | Return existing decision without append |

For a nonaccepted result, interpreted BLOCKED takes priority. A rotation passing $I$ may emit ISSUER_ROTATION_VERIFIED and remain ineligible because migration or receipt is insufficient. All other nonaccepted states emit HOLD. A REOPENED journal transition requires a new evaluation. Expiration in wall-clock time alone does not generate a journal action. [Journal implementation](../../../backend/services/lifecycle_journal.py) · [State diagram](paper-figures/eglr-state.pdf) · [System architecture](paper-figures/system-architecture.pdf)

```text
begin atomic journal update
verify previous chain and optional independently trusted tail
require unchanged incident identity and nondecreasing decision clock
insert unique incoming observations and verify stored evidence digests
if an identical scoped policy, clock and evidence-prefix request exists:
    return its recorded decision
resolve trusted facts, evidence conflicts and freshness gaps
compute exposure, interpreted validity and the applicable eligibility predicate
compare previous and current eligibility to classify the transition
append decision with the previous chain digest and commit
```

## Code-derived invariants and empirical scope

- Accepted rotation implies all terms of the rotation predicate at the evaluated time. No exposure value, unknown status or authorization-denied state can satisfy original inactivity by itself.
- Deletion from Git does not assert issuer revocation. An inactive original does not suffice for rotation. A missing receipt or migration fact blocks acceptance even if issuer-side rotation passes.
- Unresolved contradictory evidence or a recognized evidence integrity failure vetoes eligibility. Effective authorization withdrawal remains in force until superseded. An unrelated input is ignored without independently vetoing valid evidence.
- The journal binds immutable incident identity, prevents clock regression, de-duplicates a stored request, and applies each update atomically. Its digest chain is verified against the optional trusted tail when supplied.

These invariants follow from the implemented branches and their assumptions. Tests and finite synthetic traces demonstrate specific observable outcomes. There is no machine-checked proof, general Byzantine failure guarantee, economic or organizational proof of ownership, proof that every independent consumer migrated, or guarantee against a privileged actor rewriting storage when no trusted external anchor exists. Signed assertions remain limited by the trustworthiness and scope of their sources.

## Measured safety and validity

Initial cohorts contain 220 incomplete, 60 complete and 40 inapplicable cases (320). Across time they contain 240 incomplete, 100 complete and 40 inapplicable checkpoints (380). V2 validity includes the inapplicable cases and matched 320/320 initial and 380/380 all labels, versus V1 280/320 and 320/380. The initial V2 diagonal counts are 20 ACTIVE, 154 REVOKED, 14 EXPIRED, 12 INVALID, 80 UNKNOWN, 20 BLOCKED, and 20 UNSUPPORTED. Of these 200 were decisive. Initial remediation outputs are 60 verified, 60 issuer-verified only, 180 HOLD, and 20 BLOCKED.

L4 and L3 both had zero incorrect blocking on 60 complete initial cases and on 100 complete checkpoints. L4 had zero unsafe initial closures versus L3 106/220, and zero unsafe nested closures versus 126/240. The differences are −48.18 and −52.50 pp, and both give a 100% relative observed reduction. L4 had 20/20 required reopenings, 0/20 false reopenings in neutral updates and 20/20 recoveries. L3 had 0/20, 0/20 and 20/20 respectively. Evidence obligations were complete at 100 accepted checkpoints. The paired uncertainty and scope qualifications appear in the methods. [Lifecycle outcomes](paper-tables/lifecycle-outcomes.csv) · [Seven-state matrices and transitions](../re08/lifecycle-evaluation.md) · [Uncertainty](statistical-methodology.md)
