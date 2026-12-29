# CP2 EGLR and validity evaluation

Primary closure scoring uses the first checkpoint from each of 320 distinct original credentials. The full timeline contains 380 nested checkpoints. Both analyses exclude not-applicable opportunities from closure denominators and keep them in validity denominators.

| Unit | Policy | Unsafe / incomplete | Correct / complete | Incorrect blocking | Inapplicable |
|---|---|---:|---:|---:|---:|
| first checkpoint | L0 | Unsupported | Unsupported | — | 40 |
| first checkpoint | L1 | 220/220 | 60/60 | 0 | 40 |
| first checkpoint | L2 | 146/220 | 60/60 | 0 | 40 |
| first checkpoint | L3 | 106/220 | 60/60 | 0 | 40 |
| first checkpoint | L4 | 0/220 | 60/60 | 0 | 40 |
| all checkpoints | L0 | Unsupported | Unsupported | — | 40 |
| all checkpoints | L1 | 240/240 | 100/100 | 0 | 40 |
| all checkpoints | L2 | 166/240 | 100/100 | 0 | 40 |
| all checkpoints | L3 | 126/240 | 100/100 | 0 | 40 |
| all checkpoints | L4 | 0/240 | 100/100 | 0 | 40 |

Seven-state validity matched 320/320 first checkpoints with EGLR's V2, and 280/320 with the latest-observation V1. V2 made 200 decisive state calls on that population. V0 is unsupported. V2's unknown and blocked diagonals are 80/80 and 20/20. Full confusion counts are in the paired raw evidence.

| Policy | Correct / required reopenings | False / neutral opportunities | Correct / recoverable |
|---|---:|---:|---:|
| L1 | 0/20 | 0/20 | 20/20 |
| L2 | 0/20 | 0/20 | 20/20 |
| L3 | 0/20 | 0/20 | 20/20 |
| L4 | 20/20 | 0/20 | 20/20 |

The pure engine and persistent journal agreed at every checkpoint. Exactly repeated policy decisions and transitions: **yes**. Accepted evidence obligations were complete and free of blocking conflicts at 100 checkpoints. Per-run signing keys differ by design. The preserved result compares new synthesized cases, not provider-side validity or independently authored scenario families.

[Raw lifecycle predictions](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/lifecycle-predictions-primary.json) · [Semantic repeat](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/lifecycle-predictions-repeat.json) · [Adjudicated lifecycle cases](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/lifecycle-adjudicated.json) · [Confusion figure](paper-figures/lifecycle-validity-matrix.svg) · [Unsafe closure](paper-figures/unsafe-closure.svg) · [Correct acceptance](paper-figures/correct-acceptance.svg)
