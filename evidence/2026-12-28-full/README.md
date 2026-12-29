# VisitWeave · 2026-12-28 · 主实验与扩展实验

本轮共 1,711 份独立归档。主实验与扩展实验使用相同的运行时快照。未混入其他轮次的观测。

**[全量测量明细与字段说明](measurements/README.md)** · [七组逐工作流协议时间和交换](measurements/protocol-workflows.csv) · [预测观测](measurements/prediction-events.jsonl.gz) · [预取利用率逐工作流](measurements/usage-workflows.csv) · [HTTP 逐请求](results/operations.csv)

**[扩展实验方法和结果](supplemental/README.md)** · [六组对照](dbridge/supplemental-6.csv) · [逐进程](supplemental/process.csv) · [DBridge 来源](dbridge/supplemental-process.csv) · [RTT 探针](supplemental/probes.csv)

主实验含 1,279 份独立归档，含预跑 247 份。剩余 1,032 份包括协议主测 441、Deep 原始 JS 交叉核对 30、独立 HTTP 252、动态计数 42、预测 15 和利用率 252 份。

- [协议时间](summary/protocol-ms.csv) · [协议交换](summary/ready.csv) · [PostgreSQL 日志处理时间之和](summary/pg-ms.csv) · [SQL 条数](summary/sql.csv)

- [逐进程数据](protocol/protocol-process.csv) · [前台交换](protocol/protocol-fg.csv) · [后台交换](protocol/protocol-bg.csv) · [数据库规模](workloads.csv)

21 个 workload，19 份约 6.5 GB 的数据库，RW 变体共用母应用镜像。每组 3 个独立进程，每进程 1 次冷启动、2 次预热和 8 次评估。表中每行对应完整 workflow 的均值，先取进程内评估均值，再等权平均 3 个进程。441 条结果不含预跑和额外 30 条原始 Deep JS 交叉校验。Deep10 的 Seq 与 Reform 使用辅助重构后的配对输入。DBridge 为已发表规则的手工复现，未运行官方编译器。各阶段分时测量。One 为 Assume One。

Client Protocol Time (cpt) 单位为毫秒，合并客户端前后台发送到 PostgreSQL Ready 的重叠区间。pg 为 PostgreSQL 记录的处理时长之和。exchanges 按 Ready 计数，等于前台 fg 与后台 bg 之和。sql 为成功执行语句数。同一次交换可含多条 SQL。以上列均为每 workflow 数值。

版本采用 jac-ttg c470832bff05c1cea1294c201362fc83bbcf8a65 加冻结运行时与 post4、Atlas、单读取 Base 原生回退、两跳适配和压缩投影，等待点开启，容量 16384。关闭 prepared statements 和按 origin 复用，保留原生缓存。只读 Jac 固定身份、owner-only、无并发写，入口根对象、类型映射和事务控制合并，RW 保留原生事务。Contao、TYPO3 使用 parent_id 字段集合投影。此设置不验证并发写时提前取得业务快照的等价性。

[独立 E2E](summary/e2e-ms.csv) · [七组协议分类](dbridge/main-7.csv) · [Base 与 Sequelize](summary/base-vs-sequelize.csv) · [动态分组](graph-counts/graph-counts.csv) · [预测](results/prediction.csv) · [预取](results/usage.csv) · [DBridge 规则](dbridge/RULES-zh.md)

本目录运行 `python3 -B verify.py` 检查归档摘要、协议阶段一致性、HTTP 计时、动态分组重放和进程均值。使用论文绘图环境运行 `python3 -B rebuild.py NEW_OUTPUT_DIR` 可在新目录生成主实验图表。JDrive RW 的一次预校验因本机端口占用退出，业务请求数为零。确认数据库已停后按相同配置从该单元重试。归档数仅计成功单元。时间均为 ms/workflow。点估计不代表统计显著性。

只读 JDrive 计数首次预校验遇到已用于 RW 的副本，未进入业务测量。续跑将 JDrive、OpenFGA 的只读诊断与 RW 隔离，按原镜像恢复独立副本，重做该失败单元。协议与 E2E 测量值未变。

## 统计口径与复核

协议、E2E 与利用率取自各自的独立采集。协议图用 protocol/ 下的七组数据。E2E 只包含四种 Jac 模式。动态计数使用同一工作流的 Off 与 Base 逻辑事件，保留未合并的单次读取，单个 SQLBlock 也可以自成 SQLRegion。后台启动次数和协议交换数单独统计。

预测表只含五个条件应用。在同一可评分集合比较访问次数估计与常数 1 的均方误差，未评分记录单列。利用率按关系和对象分开，P 为预取，D 为需求，U 为实际使用。accuracy = intersection/P，coverage = intersection/D，effective = U/D，overfetch_fraction = (P − U)/P。分母为零的比率留空。按 workflow 复核请使用 [逐工作流数据](results/usage-eval-workflows.csv)。

七组协议的比较以各应用的三进程均值为单位。加速比为对照时间除以 Adaptive 时间，各应用等权取几何平均。比值小于 1 表示 Adaptive 较慢。

## Client Protocol Time

|应用|Seq|Reform|DBridge|Off|Base|Adaptive|One|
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

相对 Seq，Adaptive 均值较低的应用占 21/21，几何平均加速比为 4.952×。

相对 Reform，Adaptive 均值较低的应用占 20/21，几何平均加速比为 3.775×。

相对 DBridge，Adaptive 均值较低的应用占 20/21，几何平均加速比为 3.718×。

相对 Off，Adaptive 均值较低的应用占 21/21，几何平均加速比为 4.742×。

相对 Base，Adaptive 均值较低的应用占 16/21，几何平均加速比为 1.339×。

相对 One，Adaptive 均值较低的应用占 11/21，几何平均加速比为 0.986×。

## 协议交换次数

|应用|Seq|Reform|DBridge|Off|Base|Adaptive|One|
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

## 独立 HTTP E2E

|应用|Off|Base|Adaptive|One|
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

相对 Off，Adaptive 均值较低的应用占 21/21，几何平均加速比为 1.457×。

相对 Base，Adaptive 均值较低的应用占 18/21，几何平均加速比为 1.109×。

相对 One，Adaptive 均值较低的应用占 13/21，几何平均加速比为 1.016×。

[OpenMRS 前台拆分](summary/openmrs-foreground.csv) · 按模式、进程、类型归并 8 个评估 workflow，单位为每 workflow。两组均无后台与重叠。remainder_ms 是客户端协议时间减服务端日志时间，不等于网络耗时。sent_bytes 仅计发送。

OpenMRS 的 1,540 次交换中，1,531 次业务读取的客户端协议时间为 Sequelize 743.32 ms、Jac Off 766.94 ms。其余 9 次为 3 次入口加载和 6 次事务控制。业务读取解释了总差距 25.22 ms 中的 23.62 ms。业务读取的服务端日志耗时却是 Jac Off 较短，现有埋点无法继续分解客户端协议时间中余下的驱动、传输及调度成本。
