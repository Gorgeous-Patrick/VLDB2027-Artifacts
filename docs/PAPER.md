# Evaluation crosswalk

The reference manuscript revision is `66f1a14f94f0f43850e1e47b11a71ded1de24664`.
Archive paths in the table use **Dec** for the [December 28 full study](../evidence/2026-12-28-full/)
and **Jan** for the [January 1 merged release](../evidence/2027-01-01-visit-limit/).
The latter keeps December cells outside the retest. Each replacement uses
three process means from the new configuration. See the
[retest ledger](../evidence/2027-01-01-visit-limit/audit/paired-processes.csv)
for their sources, including six references to primary runs.
Run `python3 -B scripts/verify.py` and then
`.venv/bin/python -B scripts/replay.py out/replay` from the repository root.
The latter builds all the items below into a fresh destination.
To compare the archived replay with the manuscript files on Linux, run
`(cd out/replay && sha256sum -c ../../docs/paper-outputs.sha256)`.
These checksums cover the four manuscript PNGs and the LaTeX table.
Font and rendering library versions can affect PNG hashes. PDF metadata
and SVG identifiers can vary. Live measurements have their own values
and should not be checked against these hashes.

| Item | Scope | Source and archived input | Output |
|---|---|---|---|
| Table 2, workloads | 21 workflows on 19 databases | scripts/tables.py, Dec/workloads.csv, [database reconstruction](DATABASES.md) | workloads.csv |
| Table 3, rewrites | 21 original and 42 comparison programs | scripts/check_dbridge.py, scripts/tables.py, baselines/, Dec/dbridge/programs.json, Dec/dbridge/sites.csv | workloads.csv and the reviewed site ledger |
| Figure 4, RQ1 | One dynamic workflow for each application | Dec/graph-counts/replay.py, Dec/graph-counts/graph-counts.csv, scripts/plot_read_grouping.py | access-fusion |
| Figure 5, RQ2 | 21 workflows, seven series | Jan/protocol/protocol-process.csv, Jan/graph-counts/graph-counts.csv, scripts/plot_protocol_comparison.py | protocol-comparison, client-protocol-time, database-exchanges |
| Figure 6, sensitivity | Three applications × three axes × three settings × six series | Jan/dbridge/supplemental-6.csv, Jan/audit/paired-processes.csv, Dec/supplemental/process.csv (retained points), scripts/plot_large_db_sensitivity.py | sensitivity-combined |
| Figure 7, RQ3 | Five conditional workloads, count MSE and two consumption fractions | Dec/measurements/prediction-events.jsonl.gz, Dec/results/prediction.csv, Dec/results/usage-eval-workflows.csv, scripts/plot_rq3.py | rq3-prediction-utilization |
| Table 4, HTTP | 21 workflows, four Jac modes | Jan/results/e2e-process.csv, Jan/results/e2e.csv, Jan/graph-counts/graph-counts.csv, scripts/generate_e2e_table.py | e2e-workflows-table.tex |

The individual plots `client-protocol-time`, `database-exchanges`,
`recursive-call-prediction` and `prefetch-utilization` remain available
for inspection. Use `scripts/replay.py` for the full set. The checksummed
December 28 rebuild script predates the combined RQ3 figure.

### Which measurements changed?

For Figures 5 and 6 and Table 4, the January replay checks the source
digests, reconstructs the retimed cells from
[workflow records](../evidence/2027-01-01-visit-limit/audit/workflows.jsonl.gz)
and checks the complete merged CSVs. Use the `source` column of each
process or sensitivity file to identify replacements. Graph memberships
and the prediction and utilization data in Figures 4 and 7 were retained.
No new prediction or utilization campaign is implied by the timing update.

At 1,023 groups in OpenFGA, the SQL frontier can grow past the old limit.
A separate [feedback check](../evidence/2027-01-01-visit-limit/diagnostics/feedback-4096.csv)
found scopes exceeding the 4,096-activation recording limit. Those scopes
contributed no training samples. The resulting fallback estimate of one
means the 20 exchanges for each strategy do not establish a learning gain.
See [implementation provenance](PROVENANCE.md#january-1-retest).

## Population and metrics

The HTTP client, server and worker ran on the application host, with PostgreSQL
18.6 on the second host. The primary databases are approximately 6.5 decimal GB
each including indexes. The two write variants share the corresponding read-only
image. Runs start from known state. Each primary configuration uses three fresh
processes. Each runs one cold workflow, two warmups and eight evaluations.
Average within process before averaging the three means. A workflow can contain
multiple HTTP requests. E2E and protocol time come from separate campaigns.

Client protocol time unions foreground and background intervals through
ReadyForQuery. An interval shared by two connections counts once. The server
time column sums PostgreSQL processing durations. Neither value is added to
HTTP latency. Exchange counts differ from SQL statements and logical accesses.
Figure 4 includes demanded reads served by caches and singleton groups.
Figure 7 uses consumed prefetched units divided by prefetched units. Coverage
uses demand in the denominator and answers a different question.

The sensitivity matrix covers JDrive, OpenMRS and OpenFGA. It varies total
database size (5.25, 6.5, 9.5 GB), selected component size (256/1024/4096
for JDrive, 63/255/1023 for the others), or added RTT (0/1/3 ms). A component
size does not measure actual visits. Each new process warms at its own setting
and contributes three evaluation workflows. The 6.5 GB reference points take
the first three evaluations from the main study. This matrix omits VW Block.
The unchanged JDrive and OpenFGA DBridge programs share the original Sequelize
observations here. Do not count those entries as independent runs. Inspect the
[December reuse ledger](../evidence/2026-12-28-full/dbridge/supplemental-process.csv)
and the January retest ledger above.

The evidence package identifies archives by digest and includes per-workflow
and per-process exports. Workload labels are the stable join keys. A digest
alone cannot reconstruct an absent server log. A [new two-host run](TWO-HOST.md#full-run) has a separate
output tree. To render its figures, use scripts/live_figures.py.

| Paper output | New measurements under the round directory | Computation |
|---|---|---|
| Table 2 | main/vw_*.json | figures/populations.csv uses new database receipts. Selected subgraph counts are properties of the unchanged workload fixtures. |
| Table 3 | baselines/, experiments/dbridge/ | Run scripts/check_dbridge.py to regenerate and check the frozen transformations. The site ledger and source counts are static. |
| Figure 4 | main/graph-counts/ | Recompile each program, reconcile paired demand traces and replay each grouping. |
| Figure 5 | main/processes.csv, main/graph-counts/ and cell wire and server logs | Group three protocol processes by workload and arm. Plot means and ranges in Figure 4 group order. |
| Figure 6 | supplemental/processes.csv, reuse.jsonl and measured database sizes | Build figures/sensitivity.csv with 162 means and process ranges. |
| Figure 7 | main/prediction-process.csv, main/prediction.csv, main/usage-eval-workflows.csv | Use the same eligible native observations for both MSEs. Sum U and P within each process before averaging the three U/P ratios. |
| Table 4 | main/processes.csv, metric http, and main/graph-counts/ | Divide the Off mean by each mode mean. Group by whether SQL blocks outnumber region entries. Compute geometric means from unrounded speedups with equal workload weights. |

The live renderer uses the same plotting functions as the offline replay.
Only the latter verifies exact archived numbers. A repeat run will have its
own timings, database sizes, predictions and scheduling outcomes.
