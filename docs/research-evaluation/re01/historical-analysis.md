# RE-01 historical detection investigation

The original checked-in fixture and its labels remain frozen. The structural-control workload changes the four disputed input representations while preserving scenario IDs and labels. It is a diagnostic workload, not a new research corpus or a measured improvement on the original fixture.

| Original fixture | Ingestion, refs and traversal | Candidate, features and filtering | Join and final result |
|---|---|---|---|
| `oracle-db-deleted` | Added on the mainline and removed from HEAD. Commit and line were visible in the original and corrected walker. | The supplied placeholder has no database URI structure. No candidate reached feature extraction. | No surviving location to deduplicate or match. Original fixture defect. On the structural control both SecretGuard arms and Gitleaks found the URI. |
| `oracle-branch-token` | Added on a retained branch outside HEAD. Ref enumeration and line coverage succeeded. | The suffixed assignment reached generic extraction. It produced a 14-feature candidate and was suppressed as a reference-shaped placeholder. | Suppressed before deduplication, no match. Both SecretGuard arms and Gitleaks detected the inert literal with valid structure. |
| `oracle-tagged-token` | Tag commit also reachable from the retained branch. This case does not isolate tag-only reachability. Walker confirmed the line. | Frozen rules lacked a generic token-key matcher. The corrected rule generates a candidate, computes features and still suppresses the placeholder. | Original remains missed. The structural control was found by corrected rules and Gitleaks, but missed by frozen SecretGuard. |
| `oracle-rewritten` | Commit is absent from refs and visible via reflog. The SecretGuard walker observed it. | Same generic-token rule gap and placeholder issue as the tag case. | Corrected rules find the structural control. Unchanged Gitleaks did not report this reflog-only location in its measured invocation. |
| `cp2-db-deleted` | Reachable mainline commit, removed from HEAD. Walker and committed source location agree. | Valid synthetic MySQL URI reaches candidate detection, feature extraction and filtering. | One retained occurrence matches the oracle in both SecretGuard arms and Gitleaks. |

The custom walker scores an exact (commit, path, line) after candidate extraction and rule filtering. It does not use the Gitleaks normalizer. The native reference was run on each same workload with the unchanged binary/configuration and its own normalization. Raw and normalized native location matches are recorded per row. No matching or deduplication failure explained the four original misses. A separate regression exercises a quoted non-ASCII Git path to verify that path decoding preserves coordinate matching. Candidate fingerprints and raw text are omitted from the comparison output.

| Workload | Unit | Frozen SecretGuard | Corrected deterministic SecretGuard | Native Gitleaks 8.18.4 |
|---|---|---:|---:|---:|
| Original | Historical occurrence | 1/5 | 1/5 | 1/5 |
| Structurally valid controls | Historical occurrence | 3/5 | 5/5 | 4/5 |

Both workloads contain seven labeled positives and four labeled decoys. Original SecretGuard arms had 1 TP, 6 FN, 0 FP and 4 TN. On structural controls the frozen arm had 3 TP, 4 FN, 0 FP and 4 TN. The corrected arm had 5 TP, 2 FN, 0 FP and 4 TN. The remaining two positives in each workload are HEAD placeholders outside this five-exposure comparison. The apparent historical improvement on the controls comes from generic token-key support including plain and suffixed keys. The unchanged comparison input within each row isolates the detector policy effect. The change of fixture between rows cannot be counted as recall improvement.

The reported comparison is occurrence-level. The CLI evaluator's deduplicated credential metric uses a declared credential oracle. Candidate-level reporting uses a finite labeled candidate population. FPR requires true negatives and is undefined in open-world evaluation. FDR uses emitted, labeled alerts. None of these three unit counts are interchangeable.

The workload does not establish coverage of Git objects absent from refs and reflog, reflogs unavailable in clones, shallow history, or content introduced only during merge resolution. The original tag case is shared with a retained branch. Those conditions require separate scope and oracle evidence.
