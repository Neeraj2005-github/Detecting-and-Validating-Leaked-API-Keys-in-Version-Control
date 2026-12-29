# Paper figure captions and data

Each figure has PDF and SVG vector exports and matching CSV and JSON source tables. Charts use an accessible palette with distinct line styles, markers or axis labels, and single-column or two-column proportions. The paired effect sizes are exploratory. RE-08 same-team holdout and RE-07 development scaling appear under their respective scopes.

| Figure | Caption |
|---|---|
| [System architecture](system-architecture.pdf) | Tracked Git passes through P1 to masked operator findings. Local issuer facts feed operational EGLR and its journal, with offline research scoring on a separate sealed catalog. |
| [EGLR state transitions](eglr-state.pdf) | Initial evaluation may produce either eligibility state. A subsequent accepted-to-ineligible evaluation reopens, ineligible-to-accepted recovers, and same-eligibility requests are reevaluated when new. |
| [Evidence reconciliation](eglr-workflow.pdf) | A scoped prefix is authenticated, checked for time and reconciled across evidence sources before comparing eligibility and atomically appending a transition. |
| [Historical detection](historical-detection.pdf) | Exact matched historically planted coordinates across 56 controlled positives in 56 repositories for archived CP1, Gitleaks and P1. |
| [Recall versus clean alarm rate](recall-versus-clean-controls.pdf) | Held-out paired historical occurrence recall over 56 positives versus the fraction of 70 predeclared clean coordinates that were flagged. |
| [Candidate confusion matrices](ml-confusion-matrices.pdf) | Each matrix scores 896 positives and 1,344 negatives at preserved operating points. Positive and negative labels come from the same sealed candidates for M1 through M4. |
| [Precision–recall](ml-pr.pdf) | Locked model scores on 2,240 candidates. The 0.40 horizontal reference is the positive fraction. |
| [ROC](ml-roc.pdf) | True-positive versus false-positive rate over model scores on the sealed candidate population. |
| [Calibration](ml-calibration.pdf) | Mean model score versus observed positive fraction across occupied equal-width bins, with per-bin counts in the source. |
| [Threshold recall](ml-threshold-recall.pdf) and [threshold F1](ml-threshold-f1.pdf) | Frozen scores on the same-team holdout under an exploratory threshold grid. The .98 recall reference is the prespecified selection floor. |
| [Unsafe closure](lifecycle-unsafe.pdf) | First-checkpoint unsafe fractions relative to 220 applicable incomplete cases for L1 through L4. |
| [Correct acceptance](lifecycle-acceptance.pdf) | First-checkpoint acceptance relative to 60 applicable complete cases for L1 through L4. |
| [Ablation unsafe closure](ablation-unsafe.pdf), [reopening](ablation-reopen.pdf) and [decision time](ablation-decision-time.pdf) | Diagnostic arms evaluate 128 nested checkpoints including 88 incomplete and eight required reopenings. Timings aggregate five calls per checkpoint before taking the median across checkpoints. |
| [History timing](scanner-runtime.pdf) and [sampled memory](scanner-memory.pdf) | History median wall time and maximum sampled process-tree RSS for eight first observations or 16 repeats across the same eight repositories. |
| [Lifecycle timing](lifecycle-runtime.pdf) | Median milliseconds over 380 checkpoints for the simple reference, pure EGLR and local persisted journal operation. |
| [Development scaling](development-scaling.pdf) | Median warm scan seconds from the preserved RE-07 paired packed templates at 10, 50, 100, 500 and 1,000 commits. |
| [Paired effects](paired-effect-sizes.pdf) | Percentage-point differences and exploratory percentile 95% intervals for the three prespecified comparisons, with 8 topology, 112 candidate and 11 lifecycle clusters. |
