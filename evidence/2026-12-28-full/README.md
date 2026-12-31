# VisitWeave primary and sensitivity experiments, December 28, 2026

The two studies use the same runtime snapshot. All 1,711 distinct archives
come from this round.

- [Detailed measurements and field definitions](measurements/README.md) · [Protocol time and exchanges by workflow](measurements/protocol-workflows.csv) · [Prediction observations](measurements/prediction-events.jsonl.gz) · [Prefetch use](measurements/usage-workflows.csv) · [HTTP requests](results/operations.csv)
- [Sensitivity methods and results](supplemental/README.md) · [Six series](dbridge/supplemental-6.csv) · [Process records](supplemental/process.csv) · [DBridge sources](dbridge/supplemental-process.csv) · [RTT probes](supplemental/probes.csv)
- [Protocol time](summary/protocol-ms.csv) · [Exchanges](summary/ready.csv) · [Summed PostgreSQL processing time](summary/pg-ms.csv) · [SQL statements](summary/sql.csv)
- [Process measurements](protocol/protocol-process.csv) · [Foreground exchanges](protocol/protocol-fg.csv) · [Background exchanges](protocol/protocol-bg.csv) · [Database populations](workloads.csv)
- [HTTP latency](summary/e2e-ms.csv) · [Exchange categories](dbridge/main-7.csv) · [Block versus Sequelize](summary/base-vs-sequelize.csv) · [Read groups](graph-counts/graph-counts.csv) · [Prediction](results/prediction.csv) · [Prefetching](results/usage.csv) · [DBridge rules](dbridge/RULES.md)

## Design and configuration

The primary study has 1,279 archives, including 247 pilots. The other 1,032
cover 441 protocol processes, 30 original Deep10 JavaScript cross-checks,
252 separate HTTP processes, 42 dynamic grouping runs, 15 prediction runs
and 252 prefetch utilization runs.

The 21 workloads use 19 databases of approximately 6.5 GB each. Each
read/write variant shares its parent's image. Each configuration uses three
independent processes. Each process runs one cold workflow, two warmups
and eight evaluation workflows. We average the evaluations within each
process and then weight the three means equally. Each table entry covers
a complete workflow, which may contain multiple HTTP requests.

The 441 protocol measurements exclude the pilots and the 30 extra Deep10
cross-checks. For Deep10, Sequelize and Reformulator use the paired inputs
after helper extraction. DBridge is a manual reproduction of selected
published rules. We did not run the official compiler. In the tables, Seq
means Sequelize, Reform means Reformulator, Base means VW Block and One
means VW Assume One.

The implementation starts from jac-ttg revision
`c470832bff05c1cea1294c201362fc83bbcf8a65` with the frozen runtime, post4,
the Atlas fix, native execution for single-read Base blocks, two-hop support
and compact projection. The wait point is enabled and capacity is 16,384.
Prepared statements and origin-based reuse are disabled. Native caching
remains enabled. Read-only Jac workloads use a fixed identity and owner-only
access with no concurrent writes. Entry-root loading, type mapping and
transaction control are combined. Read/write workloads retain native
transactions. Contao and TYPO3 project sets of `parent_id` values. The study
does not establish snapshot equivalence under concurrent writes.

## Verification and retries

Run `python3 -B verify.py` in this directory to check digests, protocol phases,
HTTP timing, dynamic grouping replay and process means. To regenerate all
current manuscript figures with the plotting environment, run
`.venv/bin/python -B scripts/replay.py out/replay` from the repository root
with a fresh destination. The original command `python3 -B rebuild.py NEW_OUTPUT_DIR`
in this directory reproduces the archived round.

A local port conflict ended a JDrive RW precheck before any business request.
After confirming database shutdown, we retried that cell with the same
configuration. A read-only JDrive counting precheck encountered a copy
previously used by the write variant. No business measurement had started.
We isolated the JDrive and OpenFGA read-only diagnostics from the write
variants, restored separate copies of the original images and repeated the
failed cell. Protocol and HTTP results were unchanged. Archive counts include
only successful cells.

## Metrics

Protocol, HTTP and utilization measurements came from separate runs. All
times below are in milliseconds per workflow. Client protocol time (`cpt`)
is the union of foreground and background intervals from client send to
PostgreSQL ReadyForQuery. Server time (`pg`) sums PostgreSQL log durations.
Exchange counts equal foreground plus background ReadyForQuery counts.
One exchange can carry several successful SQL statements (`sql`).

The [protocol data](protocol/) cover seven configurations. The HTTP study
covers four Jac modes. Dynamic grouping uses paired Off and Base logical
events for the same workflow. It retains unmerged reads as singletons and
allows a single SQL block to form a region. Background launches and
protocol exchanges have separate counters.

Prediction results cover five conditional workloads. Both estimators use
the same scored observations. Unscored observations remain separate.
The [workflow utilization records](results/usage-eval-workflows.csv)
distinguish relationships from payloads. Let P denote prefetched units, D
demanded units and U units actually consumed from prefetch. Accuracy is
|P ∩ D| / |P|, coverage is |P ∩ D| / |D|, effective utilization is |U| / |D|
and the overfetch fraction is (|P| − |U|) / |P|. Undefined ratios are blank.

Speedup divides the comparison mean by the Adaptive mean for each workload.
Geometric means give each workload equal weight. Values below one indicate
slower Adaptive execution. Point estimates alone do not establish statistical
significance.

## Client protocol time

|Workload|Seq|Reform|DBridge|Off|Base|Adaptive|One|
|---|---:|---:|---:|---:|---:|---:|---:|
|JDrive|99.73|99.37|99.55|94.08|12.07|12.86|12.80|
|DayTrader|55.70|3.30|3.31|47.98|9.73|9.70|9.49|
|Watershed reaches|1215.38|893.33|880.23|1111.26|127.15|127.58|125.05|
|Assembly BOM|592.68|343.58|333.75|584.70|87.88|88.85|84.47|
|Escalation org|159.30|159.52|159.24|151.30|47.46|46.76|47.95|
|Curriculum modules|745.37|598.06|590.40|730.48|158.52|155.54|158.16|
|Clinical rounds|224.92|198.60|190.40|234.22|75.14|73.49|75.80|
|Supply provenance|793.19|643.49|648.86|740.29|101.66|101.11|98.77|
|Network faults|369.28|339.80|337.38|340.31|57.74|55.38|56.41|
|Legal evidence|554.79|551.79|557.94|502.47|71.34|70.86|71.01|
|Energy distribution|932.48|621.04|608.95|891.04|137.77|140.16|142.96|
|Incident causality|347.59|350.23|352.90|325.18|63.72|63.05|63.11|
|OpenMRS|746.51|386.77|352.99|771.73|378.06|120.70|120.70|
|Keycloak|799.92|765.48|775.64|741.37|747.72|291.18|296.41|
|ERPNext|577.25|424.21|391.45|507.39|79.86|77.72|77.58|
|OpenFGA|1370.48|1369.74|1361.40|1238.26|1215.69|334.35|148.83|
|Atlas lineage|117.13|122.30|118.50|130.17|29.36|28.22|28.74|
|JDrive RW|159.37|152.37|156.63|146.09|25.99|26.87|25.50|
|OpenFGA RW|858.87|864.11|863.38|794.09|837.86|232.75|110.33|
|TYPO3|166.64|166.99|154.76|169.28|166.88|76.86|168.21|
|Contao|211.59|216.70|222.19|236.00|220.36|117.39|195.06|

| Comparison | Workloads with lower Adaptive mean | Geometric mean speedup |
|---|---:|---:|
| Seq | 21/21 | 4.952× |
| Reform | 20/21 | 3.775× |
| DBridge | 20/21 | 3.718× |
| Off | 21/21 | 4.742× |
| Base | 16/21 | 1.339× |
| One | 11/21 | 0.986× |

## Protocol exchanges per workflow

|Workload|Seq|Reform|DBridge|Off|Base|Adaptive|One|
|---|---:|---:|---:|---:|---:|---:|---:|
|JDrive|196.00|196.00|196.00|196.00|5.00|5.00|5.00|
|DayTrader|103.00|4.00|3.00|103.00|4.00|4.00|4.00|
|Watershed reaches|2358.00|1671.00|1671.00|2358.00|12.00|12.00|12.00|
|Assembly BOM|1155.00|633.00|633.00|1155.00|12.00|12.00|12.00|
|Escalation org|297.00|297.00|297.00|297.00|12.00|12.00|12.00|
|Curriculum modules|1383.00|1062.00|1062.00|1383.00|12.00|12.00|12.00|
|Clinical rounds|438.00|339.00|339.00|438.00|12.00|12.00|12.00|
|Supply provenance|1521.00|1203.00|1203.00|1521.00|12.00|12.00|12.00|
|Network faults|699.00|639.00|639.00|699.00|12.00|12.00|12.00|
|Legal evidence|1047.00|1047.00|1047.00|1047.00|12.00|12.00|12.00|
|Energy distribution|1782.00|1116.00|1116.00|1782.00|12.00|12.00|12.00|
|Incident causality|684.00|684.00|684.00|684.00|12.00|12.00|12.00|
|OpenMRS|1540.00|777.00|393.00|1540.00|399.00|15.00|15.00|
|Keycloak|1662.00|1662.00|1662.00|1662.00|1662.00|430.00|430.00|
|ERPNext|1116.00|901.00|455.00|1116.00|15.00|15.00|15.00|
|OpenFGA|2705.00|2705.00|2705.00|2705.00|2705.00|421.00|20.00|
|Atlas lineage|202.00|202.00|202.00|202.00|15.00|15.00|15.00|
|JDrive RW|296.00|296.00|296.00|306.00|17.00|17.00|17.00|
|OpenFGA RW|1800.00|1800.00|1800.00|1810.00|1810.00|286.00|18.00|
|TYPO3|302.00|302.00|302.00|302.00|302.00|43.88|37.00|
|Contao|378.00|378.00|378.00|378.00|378.00|95.88|25.00|

## HTTP end-to-end time measured separately

|Workload|Off|Base|Adaptive|One|
|---|---:|---:|---:|---:|
|JDrive|186.08|110.45|109.13|109.72|
|DayTrader|111.28|76.23|76.94|77.56|
|Watershed reaches|2170.70|1300.01|1273.30|1285.85|
|Assembly BOM|1067.88|685.64|668.36|677.22|
|Escalation org|350.60|285.56|288.28|279.41|
|Curriculum modules|1704.82|1528.04|1506.61|1493.08|
|Clinical rounds|528.94|450.42|443.92|447.56|
|Supply provenance|1408.23|880.25|878.84|871.54|
|Network faults|645.52|400.95|392.00|399.44|
|Legal evidence|979.07|574.57|568.79|572.63|
|Energy distribution|1829.16|1332.43|1311.30|1319.39|
|Incident causality|600.75|335.26|344.12|341.00|
|OpenMRS|1565.87|1591.98|989.65|984.82|
|Keycloak|1234.25|1372.41|863.14|875.33|
|ERPNext|1011.25|647.15|634.82|633.44|
|OpenFGA|2307.02|2430.07|1576.47|1342.47|
|Atlas lineage|286.53|201.92|200.55|201.71|
|JDrive RW|273.27|158.69|154.19|154.87|
|OpenFGA RW|1374.12|1454.43|908.42|744.68|
|TYPO3|382.61|399.48|360.54|525.51|
|Contao|529.30|544.84|506.95|676.53|

| Comparison | Workloads with lower Adaptive mean | Geometric mean speedup |
|---|---:|---:|
| Off | 21/21 | 1.457× |
| Base | 18/21 | 1.109× |
| One | 13/21 | 1.016× |

## OpenMRS foreground breakdown

The [breakdown](summary/openmrs-foreground.csv) groups eight evaluation
workflows by mode, process and category and reports per-workflow means.
Neither configuration had background exchanges or overlapping intervals.
`remainder_ms` subtracts server log time from client protocol time. It
includes sources of delay beyond the network. `sent_bytes` covers outbound
traffic only.

Of 1,540 exchanges, 1,531 business reads took 743.32 ms in Sequelize and
766.94 ms in Jac Off. The other nine exchanges covered three entry loads
and six transaction controls. Business reads explain 23.62 ms of the
25.22 ms total difference. PostgreSQL logged less processing time for
Jac Off on those reads. The instrumentation cannot partition the remaining
client time among the driver, transport and scheduling.
