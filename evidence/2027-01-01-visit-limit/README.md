# VisitWeave visit-region capacity retest · January 1, 2027

This is a **merged data release**. It replaces every retimed cell and retains the other December 28 cells. It does not represent a fresh run of all 21 applications. The default [artifact replay](../../scripts/replay.py) uses these merged inputs. The December archive remains independently verifiable.

From the artifact repository root, use the first command to validate the retest using only Python 3.12. For the second, install the plotting environment as described in the [root README](../../README.md).

```sh
python3 -B evidence/2027-01-01-visit-limit/replay.py
.venv/bin/python -B scripts/replay.py out/replay
```

The output directory must be new. The first command checks hashes, recomputes the retest process means and checks the merged files against the December archive. The second also renders the manuscript outputs and auxiliary plots. See the [paper crosswalk](../../docs/PAPER.md) for the reference checksums.

| Target | Inputs | Coverage |
|---|---|---|
| Figure 4 | [Read groups](graph-counts/graph-counts.csv) | Unchanged December grouping data |
| Figure 5 | [Protocol processes](protocol/protocol-process.csv) | 441 rows, 42 replacements. CPT and PostgreSQL time in ms per workflow, exchanges and statements separate |
| Figure 6 | [Sensitivity](dbridge/supplemental-6.csv) | 162 points, both OpenFGA strategies replaced across all nine settings. Actual byte counts for new points come from the corresponding master image receipts |
| Figure 7 | [Prediction](../2026-12-28-full/results/prediction.csv) and [utilization](../2026-12-28-full/results/usage-eval-workflows.csv) | December data only. Neither diagnostic was rerun for this release |
| Table 4 | [E2E processes](results/e2e-process.csv) and [means](results/e2e.csv) | 252 processes, 42 replacements. The reduced schema omits counters that were not retimed |

## Configuration and audit

Artifact base e4529076eafdfc21556869e40f4ab62a950b14f1 with [the SQL change](audit/limit.patch). The cumulative visit frontier budget rises from 2,048 to 16,384 distinct origins. The feedback trace stays at 4,096 activations per scope. The threshold, history window and mode selection stay unchanged. Identical guard constants apply to both strategies. The timing comparison is across dates, so small timing differences cannot be assigned to the change alone.

The primary retest covers Adaptive and Assume One on OpenFGA, OpenFGA RW, TYPO3, Contao, ERPNext and Atlas, plus Base on ERPNext and Atlas. Protocol and HTTP were measured separately. Each combination has three fresh processes, one cold workflow, two warmups and eight evaluations. The sensitivity retest uses three evaluations. The 6.5 GB sweep point reuses the first three evaluations of the new main processes, as in the original study. Each process receives equal weight. [Image records](audit/images.csv) distinguish full verification from a reduced recheck of schema, row counts, seed and first/last copies using prior fully verified images. Physical sizes can differ. Isolated database copies, output oracles, working-graph checks and post-response drains were retained.

[132 independent processes and six references](audit/paired-processes.csv) cover 114 new runs plus the earlier 18 request-scale runs at the same settings. All 4,320 business responses passed. [Stage receipts](audit/receipts.json) and [workflow records](audit/workflows.jsonl.gz) include cold and warm phases. The records omit endpoint paths and retain hashes of the local raw evidence. CPT is the union of client protocol intervals in ns converted to ms. E2E sums HTTP times in its own campaign. The prior reproduction used for comparison takes ERPNext from its corrected typed image. The normalized recursive SQL template counts match in all 90 protocol-process pairs. Only six pairs differ in request exchange sequences, all at OpenFGA 1,023. The package does not include private raw logs or credentials.

## Interpretation

- [All retimed means and ranges](audit/comparison.csv) · [Main comparisons](audit/main-impacts.txt) · [Study-wide outcomes](audit/outcomes.txt). The comparison CSV uses `paper_ms` for the published December archive and `old_repro_ms` for the separate reproduction. Neither is pooled into a retimed cell.
- Adaptive remains ahead of both rewrites in CPT and exchanges on 20/21 workloads. Median CPT speedups over Reformulator, the DBridge reproduction and Off are 4.12×, 4.03× and 5.16×. Adaptive beats Off on E2E on 21/21, geometric mean 1.45×. Its mean CPT remains below both rewrites at all 27 sensitivity settings.
- Relative to Assume One, Adaptive reduces E2E by 31.04% on TYPO3 and 22.61% on Contao and increases it by 18.73% on OpenFGA. Atlas Adaptive E2E rose 5.16% relative to the archived mean. All three Atlas modes retain 15 exchanges.
- At OpenFGA 1,023, Adaptive and Assume One each drop from 1,573 to 20 exchanges, with CPT of 604.64 and 602.90 ms. In a separate diagnostic the long requests exceeded the [4,096-activation trace capacity](diagnostics/feedback-4096.csv). No training samples were committed from those scopes. The effective estimate fell back to one. This result cannot establish a benefit from learning. An excluded [Adaptive-only diagnostic](diagnostics/adaptive-only-16384.csv) with the [trace capacity also raised](diagnostics/feedback-16384.csv) gave 4,167.60 ms and 8,484 exchanges. Its records do not enter any figure or table.
