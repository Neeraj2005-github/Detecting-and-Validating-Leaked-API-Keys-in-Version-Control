# Runtime and resource evidence

The controlled timing subset comprises one repository per topology. Each supported comparison has one first observation and two repeats, with OS cache uncontrolled. Each native command launches a separate process even on a repeat. CP1 and P1 are invoked inside the Python host. These data support first-versus-repeat comparisons and do not establish a uniformly cold host state. RSS and CPU are sampled across the process tree.

| Arm | Scope | Condition | n | Median s | P95 s | Median CPU s | Max RSS MiB | Commits/s |
|---|---|---|---:|---:|---:|---:|---:|---:|
| B1 | current | first | 8 | 0.489 | 0.730 | 0.531 | 301.1 | 2.0 |
| B1 | current | repeat | 16 | 0.417 | 0.595 | 0.461 | 301.0 | 2.4 |
| B1 | history | first | 8 | 0.976 | 1.258 | 1.164 | 323.6 | 2.0 |
| B1 | history | repeat | 16 | 0.968 | 1.109 | 1.250 | 323.6 | 2.1 |
| B2 | current | first | 8 | 0.128 | 0.165 | 0.211 | 277.3 | 7.8 |
| B2 | current | repeat | 16 | 0.126 | 0.173 | 0.164 | 276.5 | 8.0 |
| B2 | history | first | 8 | 0.310 | 0.372 | 0.406 | 293.3 | 6.5 |
| B2 | history | repeat | 16 | 0.282 | 0.373 | 0.422 | 293.2 | 7.1 |
| P1 | current | first | 8 | 0.431 | 0.675 | 0.469 | 288.6 | 2.3 |
| P1 | current | repeat | 16 | 0.373 | 0.539 | 0.469 | 288.6 | 2.7 |
| P1 | history | first | 8 | 0.687 | 0.764 | 0.812 | 288.8 | 2.9 |
| P1 | history | repeat | 16 | 0.528 | 0.678 | 0.648 | 289.2 | 3.8 |

| Lifecycle stage | Checkpoints | Median ms | P95 ms |
|---|---:|---:|---:|
| baseline_ns | 380 | 0.0067 | 0.0174 |
| eglr_ns | 380 | 0.6328 | 1.4666 |
| journal_ns | 380 | 1.8235 | 4.2542 |

The sealed catalog is 2,752,512 bytes. The primary append-only EGLR journal is 3,428,352 bytes. Journal timing includes packet reconciliation and decision persistence inside the local process. The isolated live issuer smoke records 70 requests and 10 unauthorized attempts. None of these timing paths includes provider network latency or a production remediation workflow.

[Paired scanner resource samples](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/scanner-timing-paired.json) · [Issuer smoke and timing records](../../../runtime/experiments/v1/re08-holdout-20261228T195440563/isolated-issuer-timing.json) · [RE-07 development scaling](paper-figures/re07-development-scaling.svg) · [Scanner timing figure](paper-figures/paired-repository-runtime.svg)
