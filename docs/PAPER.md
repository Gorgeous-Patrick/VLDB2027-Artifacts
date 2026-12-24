# Evaluation crosswalk

The numbering follows the December 23 evaluation. From the root run
`python3 scripts/verify.py` to check the archived observations, then
`.venv/bin/python scripts/replay.py` to process and render all rows below.
Paths in the data column start at results/current-large-db/ unless marked
with R/ for results/. Outputs go to out/. Figures are PDF, SVG and PNG.
The diagrams and introductory examples outside the evaluation do not use
the captured measurements.

| Item | Question | Scope and collection | Source or analysis under scripts/ | Data | Output stem |
|---|---|---|---|---|---|
| Table 2 | Setup | 21 workflows, 19 databases | tables.py | workload-sizes/workloads.csv | workloads.csv (counts) |
| Table 3 | RQ2 | 21 JS input/output pairs | check_apps.js and tables.py | baselines/ in repository root | workloads.csv (change indicator) |
| Table 4 | RQ3 | 21 × four Jac modes | generate_e2e_table.py | R/current-e2e-performance.json, results/e2e-process.csv | e2e-workflows-table.tex |
| Figure 4 | RQ1 | 21, dynamic demand groups | plot_read_grouping.py | graph-counts/graph-counts.csv, graph-counts/assignments.jsonl.gz | access-fusion |
| Figure 5 | RQ2 | 21 × six modes | plot_protocol_comparison.py | R/2026-12-23-deep-dbtime/all21/results.csv, dbtime-process.csv in same directory | client-protocol-time |
| Figure 6 | RQ2 | same paired comparison | plot_protocol_comparison.py | same table and exchanges-process.csv | database-exchanges |
| Figure 7 | RQ3 | MRS, KC, FGA, T3, CT | plot_current_results.py | R/current-count-prediction-summary.csv, results/prediction-process.csv | recursive-call-prediction |
| Figure 8 | RQ3 | conditional utilization | plot_prefetch_utilization.py | R/current-prefetch-utilization.csv, results/usage-eval-workflows.csv | prefetch-utilization |
| Figure 9 | Sensitivity | JD, MRS, FGA × three dimensions × three settings × five modes | plot_large_db_sensitivity.py | supplemental/metrics-all-phases.csv, supplemental/process.csv | sensitivity-combined |

Table 3's assessment of remaining dependencies requires reading the paired
business modules and workload walkers. A file comparison checks only the
13 changed and eight unchanged inputs. The 13 include ten workloads with
a shared source restructuring in both JS arms. Reader checks for the
representative DayTrader case are `.venv-ft/bin/python -I scripts/catalog.py daytrader`
and `node scripts/check_apps.js` for all pairs.

## Collection protocol

The application, HTTP client and worker shared one machine. PostgreSQL 18.6
was on a separate machine over a direct connection. The 19 databases
occupy about 6.5 decimal GB each including indexes. Scale the number of
disjoint components independently from the size of a request. Preserve
root ownership and graph order during remapping. datasets/clone_layout.py
shows the serialized row transformation. Select the mapped root of one
component for business requests.

experiments/modes contains the four original run sections. Off disables
prefetch. Base enables fused background SQL. Adaptive enables learned region
expansion. adaptive-one-wait uses constant_one. All enabled arms use one
worker, demand waiting and a 16,384 limit. scripts/runtime.py supplies
the common cache and query settings. The experiment kept native caching
enabled and disabled origin caching and named prepared statements.

Rotate modes across three fresh processes per cell. Each process runs
one cold and two warmup workflows before eight evaluation workflows.
Keep protocol and HTTP instrumentation separate. Main figures use equal
process means and show ranges where applicable. The headline ratios are
medians across workloads. Off/Adaptive HTTP uses a geometric mean. Queries
continuing after response and drain intervals must not be added to HTTP
duration. Retain cancellation and missing duration indicators.

Sensitivity uses all modes except Base. Keep the 5.25, 6.50 and 9.50 GB
sweep separate from the selected-size sweep (JD 256/1024/4096, MRS and
FGA 63/255/1023). Added RTT is 0/1/3 ms. Route both application and
prefetch connections through the same delay path and start learning
from scratch under each setting. Report client protocol time using
three evaluation workflows per process. The center database-size group
uses the first three evaluation workflows from the matching main run.
See supplemental/probes.csv and point-proofs.json.

The recorded batch spans about 15.5 hours including pilots and analysis.
Allow at least 124 GB just for 19 restored main databases, plus images,
additional scales, WAL, temporary files and logs. Hardware and free space
can change both runtime and physical database sizes. The remote controller
and complete end-to-end deployment are outstanding work.
