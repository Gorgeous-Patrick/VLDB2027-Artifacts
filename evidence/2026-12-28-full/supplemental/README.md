# Sensitivity experiments, December 28, 2026

The primary metric is client protocol time in milliseconds per workflow.
It measures the union of foreground and background intervals from client
send to PostgreSQL ReadyForQuery. We report the sum of server processing
durations and the exchange count separately. This study omits VW Block
and has no independent HTTP latency campaign.

The runtime matches the primary study. Read-only requests use a fixed
identity and a single transaction. Named prepared statements and per-origin
reuse are disabled. Native caching and the wait point are enabled. Capacity
is 16,384.

## Design and reuse

Each of the three sweeps covers three workloads, three settings and six
series. Each fresh configuration uses three independent processes. Each
process runs one cold workflow, two warmups and three evaluations at the
specified setting. We average evaluations within each process and then
give the three means equal weight. The [six-series summary](../dbridge/supplemental-6.csv)
reports process ranges in `min_ms` and `max_ms`. Small differences alone
do not establish statistical significance.

The 432 fresh runs include 48 pilots and 384 measured processes. The
486 process entries include 102 references to existing measurements.

- The 6.5 GB points reuse 45 primary processes for the first five series and
  three primary OpenMRS DBridge processes. Only the first three evaluations
  of each are included.
- The DBridge reproduction leaves JDrive and OpenFGA unchanged. Its 54
  entries for these workloads reference the Sequelize observations. Count
  each observation once. The 384 new measurements include 24 additional
  OpenMRS DBridge processes. See the [process mapping](../dbridge/supplemental-process.csv).

[First five series](process.csv) · [Workflows](workflows.csv) ·
[Fresh DBridge workflows](../dbridge/supplemental-workflows.csv) ·
[Reused workflows](../measurements/protocol-workflows.csv) ·
[RTT probes](probes.csv) · [DBridge probes](../dbridge/probes.csv) ·
[Archive inventory](audit.csv) · [DBridge receipts](../dbridge/receipts.csv)

Run `python3 -B verify.py` in the parent directory. With the plotting
dependencies installed, run `python3 -B rebuild.py NEW_OUTPUT_DIR` there
to produce `sensitivity-combined`. The current manuscript labels this Figure 6.

[Nine-panel PDF](sensitivity-combined.pdf) · [Summary CSV](../dbridge/supplemental-6.csv)

![Database size, request size and RTT sweeps](sensitivity-combined.png)

## Identifying the measurement round

The following checks distinguish the December 28 data from the earlier
December 25 second run. Only the December 28 round supplies the current
figure. The earlier summary is included here for identification. Differences
between rounds cannot be attributed to any single change.

| Workload and metric | December 25, second run | December 28 |
|---|---:|---:|
| OpenMRS Adaptive exchanges at each of the three request sizes | 42 | 15 |
| OpenMRS Adaptive protocol time in ms, request size 63 → 1023 | 54.51 → 603.89 | 42.21 → 559.45 |
| OpenMRS Adaptive summed server time in ms, request size 63 → 1023 | 40.17 → 561.75 | 32.09 → 516.51 |
| OpenMRS Adaptive speedup over Reformulator, added RTT 0 → 3 ms | 3.53× → 11.39× | 3.98× → 19.31× |
| OpenMRS Adaptive speedup over the DBridge reproduction, added RTT 0 → 3 ms | 2.84× → 6.38× | 3.40× → 10.89× |
| OpenFGA exchanges at each RTT, Assume One / Adaptive | 56 / 457 | 20 / 421 |

In each round, Adaptive had lower mean client protocol time than Reformulator
and the DBridge reproduction at all 27 settings. This comparison excludes
Assume One and makes no claim about statistical significance.

## Interpretation

At fixed request size, the largest and smallest Adaptive means across the
three database sizes differed by a factor below 1.08 for each workload.
This observation applies only to the sampled range. At the largest request
size, Adaptive speedups over Off were 9.41× for JDrive, 5.38× for OpenMRS
and 3.89× for OpenFGA.

In the RTT sweep, OpenFGA used 421 exchanges per workflow with Adaptive and
20 with Assume One. The Adaptive to Assume One protocol time ratios were
2.79, 5.02 and 8.19 at added delays of 0, 1 and 3 ms. This pattern is
consistent with additional serial communication. Exchange totals alone
cannot quantify its causal contribution. In the separate request-size sweep
at 1023, both modes used 1,573 exchanges and their process ranges overlapped.
At 3 ms added RTT, the two modes each used 5 exchanges on JDrive and 15 on
OpenMRS. Their process ranges overlapped for both workloads.

All three tables report mean client protocol time in ms per workflow.
Seq denotes Sequelize, Reform denotes Reformulator, DBridge denotes the
manual reproduction and One denotes VW Assume One.

## Actual database size in decimal GB with fixed requests

|Workload|Setting|Seq|Reform|DBridge|Off|Adaptive|One|
|---|---:|---:|---:|---:|---:|---:|---:|
|JDrive|5.250|107.96|102.87|107.96|93.49|13.97|12.48|
|JDrive|6.500|100.37|99.26|100.37|92.77|13.79|13.81|
|JDrive|9.500|100.91|97.70|100.91|91.10|13.86|13.16|
|OpenMRS|5.250|755.37|385.46|345.95|766.98|117.38|120.91|
|OpenMRS|6.498|744.25|387.64|355.00|765.71|120.04|123.14|
|OpenMRS|9.497|745.44|384.33|363.57|704.48|126.59|120.07|
|OpenFGA|5.252|1345.38|1353.50|1345.38|1234.68|329.54|154.50|
|OpenFGA|6.499|1350.22|1353.28|1350.22|1230.60|324.09|147.56|
|OpenFGA|9.502|1372.50|1363.20|1372.50|1254.05|326.78|153.51|

## Selected component size at approximately 6.5 GB

The setting gives the input size. Early exits and shared paths can change the
number of objects actually visited.

|Workload|Setting|Seq|Reform|DBridge|Off|Adaptive|One|
|---|---:|---:|---:|---:|---:|---:|---:|
|JDrive|256|46.82|47.83|46.82|43.65|7.81|7.25|
|JDrive|1024|120.29|121.32|120.29|115.59|15.44|16.13|
|JDrive|4096|319.57|312.95|319.57|295.70|31.42|32.00|
|OpenMRS|63|180.96|99.53|87.88|183.33|42.21|42.05|
|OpenMRS|255|736.22|388.68|360.49|742.58|118.62|121.72|
|OpenMRS|1023|3010.31|1591.73|1349.36|3008.15|559.45|562.11|
|OpenFGA|63|334.65|342.75|334.65|311.99|53.24|52.21|
|OpenFGA|255|1343.96|1347.99|1343.96|1282.95|324.76|150.26|
|OpenFGA|1023|5301.57|5253.78|5301.57|5047.18|1296.04|1303.52|

## Added RTT in ms

The zero setting retains the physical link latency.

|Workload|Setting|Seq|Reform|DBridge|Off|Adaptive|One|
|---|---:|---:|---:|---:|---:|---:|---:|
|JDrive|0|129.01|125.84|129.01|128.69|15.12|14.82|
|JDrive|1|352.88|360.04|352.88|361.71|18.08|19.26|
|JDrive|3|809.45|837.73|809.45|810.06|28.93|29.15|
|OpenMRS|0|925.58|497.35|424.98|981.12|124.99|125.36|
|OpenMRS|1|2700.68|1396.03|859.60|2798.82|139.11|140.89|
|OpenMRS|3|6421.39|3250.61|1833.10|6436.49|168.37|170.90|
|OpenFGA|0|1592.84|1675.89|1592.84|1675.50|431.37|154.51|
|OpenFGA|1|4820.25|4754.83|4820.25|4739.35|891.60|177.49|
|OpenFGA|3|11333.83|11284.20|11333.83|11256.96|1783.07|217.69|

Database probes follow the same path as the workload. We took a median
before and after each process, then the median across these records at
each setting. The measured medians were 0.385 ms at 0 ms added delay,
1.553 ms at 1 ms and 3.835 ms at 3 ms.
