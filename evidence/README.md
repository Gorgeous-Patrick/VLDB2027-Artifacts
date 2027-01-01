# Evaluation data

This directory holds one result per workload, configuration and repetition.
The files stand alone. Verification and plotting require neither Git history
nor a local experiment directory. From the repository root, run
`python3 -B scripts/verify.py` and follow the [replay instructions](../README.md).
The [paper crosswalk](../docs/PAPER.md) identifies the inputs to each figure.

| Measurement | Input to the paper | Evidence checked during replay |
|---|---|---|
| Workload sizes and rewrites | [Workloads](workloads.csv), [DBridge programs](dbridge/programs.json), [sites](dbridge/sites.csv) | Source identities and deterministic database recipes |
| Read grouping | [Counts](graph-counts/graph-counts.csv) | 22,784 dynamic reads, their assignments and [replay](graph-counts/replay.py) |
| Protocol | [441 processes](protocol/protocol-process.csv) | [4,851 workflows](measurements/protocol-workflows.csv) across 21 workloads and seven arms |
| HTTP | [84 cells](results/e2e.csv) | [252 processes](results/e2e-process.csv) and [8,184 requests](results/operations.csv) |
| Sensitivity | [162 cells](supplemental/aggregate.csv) | [486 entries](supplemental/process.csv), [384 independent sequences](supplemental/workflows.csv) and [144 RTT probe pairs](supplemental/probes.csv) |
| Prediction | [Five workloads](results/prediction.csv) | 213,213 observations in measurements/prediction-events.jsonl.gz, including cold and warm phases |
| Prefetch use | [4,032 evaluation records](results/usage-eval-workflows.csv) | [5,544 records across all phases](measurements/usage-workflows.csv) |

## Interpreting the records

Protocol and HTTP have separate processes. Each main process runs one cold
workflow, two warmups and eight evaluations. Compute each process mean first.
For client protocol time (`cpt` in ms), take the union of foreground and
background intervals through ReadyForQuery. PostgreSQL time (`pg`) sums
server durations. Exchange counts (`fg` and `bg`) and statements (`sql`) are
separate. Table 4 sums request times per workflow and excludes drain.

Each sensitivity process contributes three evaluations. At 6.5 GB, use the
first three evaluations of the corresponding main process. On JDrive and
OpenFGA, DBridge uses the unchanged Sequelize program, so its sensitivity
entries refer to the Sequelize observations. The 102 references consist
of 48 primary processes and 54 aliases. The verifier resolves each alias,
including those at 6.5 GB. No reference counts as an independent repetition.

## Coverage and limits

The source tags identify the measurements used for each result. The January 1
runs cover Adaptive and Assume One on OpenFGA, OpenFGA RW, TYPO3, Contao,
ERPNext and Atlas, Block on ERPNext and Atlas, and both region strategies
on all nine OpenFGA sensitivity points. Other cells, graph grouping and
prediction and utilization records come from December 28. No cell mixes
processes from different dates. See the [runtime settings](../docs/PROVENANCE.md).

The [process ledger](audit/processes.csv) identifies 132 independent runs
and six references from this targeted measurement. The [stage receipts](audit/receipts.json)
cover 4,320 business responses. The verifier uses audit/workflows.jsonl.gz
to recompute the protocol interval unions and check HTTP request times.
The retained measurements use workflow summaries. Detailed request exports
are also available for 156 protocol processes in measurements/external-*.jsonl.gz.
These include separate RW resets. Archive digests identify original captures,
while rows_sha256 identifies a raw observer stream. Private server logs are
not distributed.

[Image checks](audit/images.csv) distinguish full verification from checks of
schema, counts, seed and first and last copies of previously verified images.
Physical sizes can differ across rebuilds. The [feedback check](diagnostics/feedback-4096.csv)
documents the active 4,096 limit on OpenFGA. Its observations do not enter
timing means. No alternate feedback setting contributes to the paper.
