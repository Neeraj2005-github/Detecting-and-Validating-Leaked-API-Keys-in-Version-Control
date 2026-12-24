# CP2-RECOVERY-01 recovery and evidence report

**Gate decision: HOLD.** The recovery work restored the scanner integration paths and stopped the recorded CP1 and CP2 runs from replacing their frozen evidence. The controlled historical comparison remains at 1/5, and formal review and approval are open. No provider or production credential was used.

## Artifact recovery

The starting worktree had an existing gitlink change at `artifacts/synthetic_repo_v1`. The index recorded `a0e95dc`; the nested repository was at `05cd533`. That state was preserved. No staging, commit, push, restore, or checkout of the project was performed.

I compared working-file and committed digests, inspected reachable revision and reflog history, enumerated unreachable objects without modifying Git, looked up both filenames in VS Code and Cursor local-history indexes, and inspected archived rotation versions and available local SQLite caches read-only. The older tracked versions are available at `b0ab7d9` and earlier. The versions at `0f65bcf` were recorded after the overwrite. The current `f3188af` rotation artifact contains invalid JSON from a merge conflict. Its bytes were preserved. An unreferenced scan blob contained six findings, but lacked provenance tying it to the lost working copy. The archived rotation snapshots and SQLite rows likewise did not establish that identity. **Neither overwritten working copy was verifiably recovered.** No candidate was promoted as recovered evidence.

CP1 artifact persistence, the CP2 command, O1 reproduction, O2 fixture generation, ML regression runs, baseline comparison, test failures, and review-media exports use unique run paths under `runtime/experiments/v1/`. Explicit scan and campaign exports refuse an existing file. The generated fixture builder refuses an existing repository. SQLite continues to serve as mutable application state, separate from versioned run evidence. The local filesystem does not provide independent immutable custody.

## Regression investigation

The previous turn reported 79 setup errors and three failures. Its original raw suite log was not retained. A read-only export of `f3188af` plus copied fixtures reproduced the setup problem under the default Windows temp directory. The new run produced **80 setup errors**, all grouped under access to pytest's `pytest-of-sakal` base directory. With a writable base, the exported revision produced **zero setup errors and four failures**. These are distinct runs and counts.

| Cause | Finding and repair |
|---|---|
| Shared pytest temp and database | The default pytest temp root was inaccessible to the sandbox account. An integration module also set `DATABASE_URL` during collection, after other modules could already import the database engine. Configure a fresh workspace base and SQLite URL before collection. Failure logs now include setup, call, and teardown phases. |
| Three original zero-result or downstream failures | On the workspace copies, the restricted Gitleaks child environment stripped the Git ownership context. Git refused those fixtures. Native Gitleaks 8.18.4 logged the Git error, reported zero findings, and exited 0. The ordinary child environment found 6 demo and 17 seeded findings on the same fixtures. Reject native error diagnostics and use generated, owned fixtures in regression tests. No global Git trust setting was changed. |
| API historical/current regressions exposed once setup worked | The CP2 change removed the fingerprint helper imported by historical persistence. Three API integration tests failed with the missing import. The helper now supports the scope-specific key while retaining historic callers. |
| Git history and background execution | Close the GitPython reader before Windows removes its temporary fixture. Background scan coordination now waits outside the worker pool and preserves the timed-out substep. Generated fixture history advances its own ref and index without resetting a user checkout. |
| Dependencies | Python 3.12.7, pytest 9.2.0, GitPython 3.2.1, FastAPI 0.135.1, httpx2 2.13.0, SQLAlchemy 2.0.53, scikit-learn 1.5.2, XGBoost 2.1.4, detect-secrets 1.5.0, Gitleaks 8.18.4, Node 24.8.0. `pip check` found no broken requirements. The frozen legacy RandomForest model was serialized under scikit-learn 1.8.0 and raises a compatibility warning under 1.5.2. Its prior validity claims are not extended by this run. |

The complete backend rerun passed 176 tests with no setup errors. The frontend passed all three tests and built successfully. The Vite bundle-size warning, scikit-learn compatibility warning, and upstream deprecation warnings remain. Raw logs and JUnit files are available in the local [run directory](../runtime/rec-v1-a5iusdj9/). The [regression evidence](evidence/cp2-recovery-01/regression.json) summarizes the separate runs.

## Historical detection analysis

The experiment ran the frozen CP1 reference at `c1a6f45` and the current CP2 detector over a single generated repository and exact same oracle. Model digests matched. The walker saw and confirmed the committed line at every labeled location. A match required the same commit, path, and line. Neither detector had an unlabeled detection. The earlier CP1 counts and this direct comparison are reported separately from the Gitleaks API regression.

| Historical fixture | Expected | Reachability and scan scope | Candidate generation and classification | Deduplication and oracle join | Final outcome and root cause |
|---|---|---|---|---|---|
| `oracle-db-deleted` | Detect MySQL URI | Reachable from HEAD. Deleted file, added line walked. | Zero candidates. The planted literal is a placeholder and has no URI structure. | 0 retained, 0 joined. The oracle source line exists. | FN. Fixture format. |
| `oracle-branch-token` | Detect generic token | Branch and tag ancestry. Added line walked outside HEAD. | One generic assignment. Classified out as a variable reference. The planted all-uppercase underscore literal lacks digits. | 0 retained, 0 joined. The oracle source line exists. | FN. Existing suppression policy applied to a placeholder-shaped fixture. |
| `oracle-tagged-token` | Detect generic token | Tag commit also reachable through the retained branch. Added line walked. | Zero candidates for the plain `TAGGED_TOKEN` assignment carrying a placeholder. | 0 retained, 0 joined. The oracle source line exists. | FN. Existing rule scope and fixture format. This fixture does not isolate tag-only reachability. |
| `oracle-rewritten` | Detect generic token | Reflog-only. Invisible to the ref set, visible to this walker. Added line walked. | Zero candidates for the plain `REWRITTEN_TOKEN` assignment carrying a placeholder. | 0 retained, 0 joined. The oracle source line exists. | FN. Existing rule scope and fixture format. The walker includes this reflog entry. |
| `cp2-db-deleted` | Detect synthetic MySQL URI | Reachable from HEAD. Deleted file, added line walked. | One MySQL URI candidate, retained. | 1 eligible, 1 unique location, 1 exact oracle match. | TP. |

Before and after each produced **1 TP, 6 FN, 0 FP and 4 TN** over all 11 labeled locations. The historical-positive slice was **1 TP and 4 FN (20% recall)** for each arm. The remaining two misses were HEAD positives, including malformed base64. Labeled-decoy FPR was **0/4** per arm. Oracle labels and suppression rules were held fixed. The repairs address genuine scan failure, persistence, and cleanup paths. They do not treat the four placeholder misses as recovered detections. [Per-location evidence](evidence/cp2-recovery-01/historical-comparison.json)

## Validity, rotation, and denominators

The fixture manifest specifies expected outcomes separately from the verifier. The harness seeds a new in-memory issuer per scenario and the verifier reads stored issuer state by opaque fixture ID. It does not infer validity from Git. The same project authors control the SQLite fixture and expected outcomes. This is a separately supplied synthetic reference state, with no independent holdout or assessor. Timeouts are simulated. Closed-database unavailability is exercised explicitly.

Deletion leaves an active original open. An inactive original without a replacement and an inactive original with an unrelated active replacement both hold closure. A linked replacement is verified from a single SQLite query. An intact receipt for a different finding, a truncated journal, skipped history, policy drift, and an unavailable issuer hold closure. The SQLite fixture models one issuer scope. It cannot establish cross-owner assignment or application migration. Issuer revocation is the original becoming inactive. Issuer replacement adds an active linked row. Full rotation additionally requires evidence that the intended consumers use the replacement successfully.

| Expected issuer outcome | Candidate active | Candidate inactive | Candidate unknown | O2 abstained |
|---|---:|---:|---:|---:|
| Active | 9 | 0 | 0 | 9 |
| Inactive | 0 | 6 | 0 | 6 |
| Unknown | 0 | 0 | 6 | 6 |

The campaign used **10 unique scenarios, 3 repetitions, and 0 independent evaluation cases**. There were **30 initial case executions** and **15 recovery executions**. Seven unique scenarios were eligible for issuer-status scoring, giving **21 scored initial executions**. The other three unique scenarios blocked the issuer check. Of the scored executions, **15** had active/inactive ground truth and **6** tested fail-closed unknown classification. The candidate matched **15/15** binary issuer states and correctly abstained on **6/6** unknown cases. O2 produced **21 abstentions**, so its coverage was **0/21** and its conditional accuracy is undefined. The campaign's all-case baseline scoring convention counts those abstentions as zero matches.

Initial issuer-side rotation verified **3/3 eligible attempts**. All five mandatory negative cases held in **15/15 initial executions** and verified issuer recovery in **15/15 recovery executions**. Unsafe initial closures were **0/30**. Across the repeated fixture runs the labeled-decoy FPR was **0/12 executions**, representing four unique decoys. These repeated counts provide no independent-sample generalization estimate. [Campaign and confusion matrices](evidence/cp2-recovery-01/rehearsal.json)

## Reproduction and remaining blockers

```powershell
python -m pytest -q -p no:cacheprovider
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
python scripts/recovery_history.py
python -m src.shd.cli cp2 --trials 3
```

[KPI and deliverable traceability](cp2-recovery-traceability.md) records the outstanding approval and validation conditions. In particular, KPI-1 improvement, a representative approved fixture and rubric, independent evidence custody, stakeholder sign-off, an approved resource comparison, consumer migration, W-1 and W-2 definitions, and contribution/viva records remain open.

Suggested commit message

```text
fix: isolate regression runs and preserve capstone experiment evidence
```
