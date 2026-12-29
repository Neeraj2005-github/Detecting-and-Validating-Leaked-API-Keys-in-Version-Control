# Final contribution and implementation model

**Provisional title**

**Evidence-Gated Credential Lifecycle Reconciliation for Leaked API Keys in Version Control: A Controlled Empirical Study**

EGLR makes credential-remediation closure a decision over explicit obligations, including linked successor and ownership evidence, scoped migration and receipt attestations, and evidence validity at the evaluation time. It reevaluates that decision when new observations or a later evaluation time change eligibility and journals a transition from eligible to ineligible when one is observed. The research contribution is the implemented multi-evidence predicate and its reproducible, paired evaluation against a minimal internal comparator on shared synthetic credential timelines. Separate post-hoc component removals show how selected gates prevent specific designed failures. Detection identifies relevant exposure for this workflow. The detector trade-off and failed learned-suppression hypothesis remain secondary empirical findings. [Claims approved for use](corrected-research-claims.md) · [Related work and experimental evidence](manuscript-evidence-map.md)

## Eligibility and journal

Let $I=(f,c,o,s,m)$ be a finding, original credential, owner scope, optional successor and mode. Each observation declares the subject, source, kind, value, event ID, revision, effective/observed/received times, policy digest and authenticity evidence. For the standard production rule path, the collector discards exact duplicates, checks authorized source-kind-value, declared incident scope, policy digest, authenticator, allowed source authority and $t_{effective}le t_{observed}le t_{received}le t$. An event rejected as an unrelated subject is discarded without raising the invalid-evidence veto. Other rejection reasons can block the decision over the cumulative evidence prefix. [Collector implementation](../../../../backend/services/lifecycle_evidence.py#L130)

Within each kind and source, the collector chooses the highest revision subject to agreement and effective-time ordering. It evaluates freshness as $t-t_{observed}+deltaleq F$ after revision selection. The default $F$ is 300 s and $delta$ is zero. Scoped denied, withdrawn or unsupported facts are exempt from ordinary aging and can be superseded under the ordering rule. Conflicting event identities, revised facts or currently usable source assertions are recorded as conflicts under the collector’s checks. Freshness applies to the observation timestamp. An observation of a stored migration or receipt row does not date the underlying action. [Collector and policy defaults](../../../../backend/services/lifecycle_evidence.py)

Let $R(k)$ be the resolved fact of kind $k$ at evaluation time, or absent. $V$ is BLOCKED if resolved scope is denied, UNSUPPORTED if scope is withdrawn or unsupported, and otherwise the resolved original issuer state or UNKNOWN. Let $G$ require no invalid-evidence or conflict veto. Let $H$ require a resolved searched-history fact when history is required by policy. Let $B(k,v,s)$ require an available $R(k)$ with value $v$ and replacement identity $s$, including equality to the incident’s optional successor when it is absent. Define the rotation prerequisites:

$$
Q=G\land H\land V\in\{\mathrm{REVOKED},\mathrm{EXPIRED},\mathrm{INVALID}\}
\land(s\ne\varnothing\land s\ne c)
\land B(\mathrm{lineage},\mathrm{linked},s)
\land B(\mathrm{ownership},\mathrm{match},s)
\land (R(\mathrm{ownership}).\mathrm{replacementOwner}=o)
\land B(\mathrm{replacementState},\mathrm{ACTIVE},s).
$$

Rotation closure requires $Q\land B(\mathrm{migration},\mathrm{confirmed},s)\land B(\mathrm{receipt},\mathrm{bound},s)$. Permanent revocation requires $G\land H\land V=\mathrm{REVOKED}$, a resolved `none_required` migration observation and $B(\mathrm{receipt},\mathrm{bound},s)$. The permanent branch does not test successor activity or require identity binding on the no-migration declaration. A Git exposure state is a separate classification and does not supply issuer inactivity. A rotation passing $Q$ may yield `ISSUER_ROTATION_VERIFIED` while closure remains ineligible because further obligations fail. An ineligible decision yields `BLOCKED` when interpreted validity is blocked, `ISSUER_ROTATION_VERIFIED` when $Q$ holds, and `HOLD` otherwise. A successful closure yields `REMEDIATION_VERIFIED`. [Decision implementation](../../../../backend/services/lifecycle_evidence.py#L217)

```text
when the journal is invoked for an evaluation:
    begin a transaction savepoint
    verify previous chain and optional trusted tail
    require unchanged incident identity and nondecreasing evaluation time
    insert unique incoming observations and validate stored observation digests
    derive request identity from incident, policy, clock and stored evidence
    return the previous stored result if this admissible request already exists
    reconcile the accumulated observations and calculate current eligibility
    classify the transition from previous and current eligibility
    append the decision and retain its predecessor and chain digest
    release the savepoint, or roll back on failure
```

| Prior decision | Newly evaluated decision | Journal action |
|---|---|---|
| None | Either | INITIAL |
| Eligible | Ineligible | REOPENED |
| Ineligible | Eligible | RECOVERED |
| Same eligibility | Same eligibility | REEVALUATED when a new request is recorded |
| Admissible request already recorded | Identical scoped policy, clock and stored evidence | Returns the earlier result without appending |

Case reads or assessments can trigger workbench reevaluation, and the workbench records material changes or actionable assessments. Passing time alone does not emit a reopening. The local workbench signs logical issuer, owner-registry, consumer-attestor and audit-service assertions from one authorized SQLite issuer boundary. The engine verifies consistency with these assertions. It does not probe every consumer, perform live provider revocation or operate an alert-delivery service. The receipt assertion binds to the incident and successor fields, while its meaning depends on the attesting source. The workbench stores the current tail of its journal locally. Checking a chain against an independently retained tail would require that separate retention. [Journal source](../../../../backend/services/lifecycle_journal.py) · [Workbench evidence adapter](../../../../backend/services/workbench.py) · [Reviewer model audit](../critical-review/novelty-audit.md#model-against-shipped-code)

## Empirical claim boundary

The main evaluation instantiated rotation across shared authored evidence prefixes. Initial incomplete cases yielded 0/220 closures for EGLR and 106/220 for the minimal latest-delivered L3 comparator. Both accepted 60/60 complete cases. The paired effect is −48.18 percentage points with an exploratory family-resampled 95% interval of [−75.45, −20.91]. EGLR recorded 20/20 reopenings upon reevaluation of authorization withdrawal in one family. Quote these numbers with the family and cohort denominators. Permanent revocation is part of the implemented model and appears separately in diagnostic cases. The main comparison does not establish provider verification, full consumer migration, superiority to industrial workflows or zero unsafe-closure risk in new cases. [Lifecycle methods and outcomes](manuscript-evidence-map.md#lifecycle-method-and-results) · [Limitations](limitations-register.md)
