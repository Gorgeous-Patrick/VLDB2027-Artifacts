# Primary measurements, December 28, 2026

From the parent directory, run `python3 -B measurements/verify.py`. This check
uses only the Python standard library. Timing column names include the units.

| Measurement | File | Unit and scope |
|---|---|---|
| Client protocol time, server time, exchanges and statements | [protocol-workflows.csv](protocol-workflows.csv) | 21 workloads × 7 configurations × 3 processes × 11 workflows = 4,851 rows |
| Protocol details for the 11 workloads outside Deep10 | [Workflows](external-workflows.jsonl.gz) and [requests](external-requests.jsonl.gz) | Six configurations excluding DBridge, 198 processes, 2,178 business workflows, 6,336 business requests and 264 separate Jac read/write reset requests |
| Six configurations for Deep10 | [deep/workflows.csv](../deep/workflows.csv) | 180 processes and 1,980 workflows. The helper variant is the refactored Sequelize input. Reformulator uses the corresponding rewrite. |
| DBridge manual reproduction | [dbridge/workflows.csv](../dbridge/workflows.csv) | 63 processes and 693 workflows. We applied the rules manually and did not run the official tool. |
| Separate HTTP end-to-end measurements | [results/operations.csv](../results/operations.csv) | Four Jac modes, 252 processes and 8,184 requests including cold and warmup phases |
| Access-count predictions | [prediction-events.jsonl.gz](prediction-events.jsonl.gz) | 5 workloads, 15 processes and 213,213 observations across all phases. Use the application, repeat and request to locate a record. Each record includes the actual count and any reason for exclusion. |
| Prefetch use | [usage-workflows.csv](usage-workflows.csv) | Separate relationship and payload records for each workflow. There are 5,544 rows across all phases and 4,032 evaluation rows. |
| Dynamic groups | [Input](../graph-counts/input.jsonl.gz) and [assignments](../graph-counts/assignments.jsonl.gz) | Replay the assignments of 22,784 dynamic reads in 21 workflows. |
| Provenance | [sources.csv](sources.csv) and [archive inventory](../audit.csv) | SHA-256 digests for 411 source members used to export details and their containing archives. Member hashes cover the original files. The [round manifest](../SHA256SUMS) covers the normalized exports. |

## How to interpret the records

- Business workflows use a zero-based `workflow_index`. Index 0 is cold, 1–2 are warmups and 3–10 are evaluations. Filter on `phase=evaluation`, average within each process, then average the three process means with equal weights. Reset records can reuse indices, so include the phase in joins.
- In the seven-configuration table, `cpt_ms` measures client protocol time and `pg_ms` sums the server log durations. Foreground, background, wait, server and HTTP intervals can overlap. Do not add them. Request exports retain scalar measurements and identifiers but omit nested traces and preliminary classifications. See the final exchange classifications for [six configurations](../results/exchanges-process.csv) and [DBridge](../dbridge/exchanges-process.csv).
- Both the learned estimator and the constant-one estimator use the same eligible observations for mean squared error. The 519 evaluation observations with no available prediction remain unscored. Do not replace them with zero. Count accuracy alone cannot establish latency or utilization.
- The release includes the measurements used in the analysis. Database images, host logs and run directories containing authentication context remain in experiment storage. Failed launches and pilots do not count as formal repeats. The inventory identifies pilots separately.
