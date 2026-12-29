# 大库主实验明细 · 2026-12-28

运行 `python3 -B measurements/verify.py`（从上一级目录）。只需要 Python 标准库。文件中的时间均以列名标注单位。下表按数据用途列出入口。

|数据|文件|粒度与范围|
|---|---|---|
|七组协议时间、服务端时间、交换与语句数|[protocol-workflows.csv](protocol-workflows.csv)|21 应用 × 7 模式 × 3 进程 × 11 次工作流，共 4,851 行|
|11 个非 Deep 应用的协议细项|[external-workflows.jsonl.gz](external-workflows.jsonl.gz) 和 [external-requests.jsonl.gz](external-requests.jsonl.gz)|6 个非 DBridge 对照，198 个进程，2,178 个业务工作流、6,336 个业务请求，另有 264 个 Jac RW 重置请求|
|Deep10 六组专项|[deep/workflows.csv](../deep/workflows.csv)|180 进程，1,980 次工作流。helper 为辅助重构后的 Sequelize，reformulator 为其配对重写|
|DBridge 规则复现|[dbridge/workflows.csv](../dbridge/workflows.csv)|63 进程，693 次工作流。只使用此次手工复现，不代表官方工具实测|
|单独的 HTTP E2E 测量|[results/operations.csv](../results/operations.csv)|四种 Jac 模式，252 个进程，8,184 个请求，含冷启动与预热|
|访问次数预测|[prediction-events.jsonl.gz](prediction-events.jsonl.gz)|5 应用、15 进程，213,213 条原始观测。按 app、repeat 和请求定位，保留所有阶段、未评分原因与实际计数|
|预取数据使用|[usage-workflows.csv](usage-workflows.csv)|每个 workflow 分 relationship 与 payload 记录，两种单位分开统计。含冷启动与预热的 5,544 行，评估阶段 4,032 行|
|动态分组|[输入](../graph-counts/input.jsonl.gz) 和 [逐次归属](../graph-counts/assignments.jsonl.gz)|按动态 Access 回放，21 个工作流共 22,784 次读取|
|来源|[sources.csv](sources.csv) 与 [主清单](../audit.csv)|411 个用于追加明细的原始成员及所属压缩归档的 SHA-256。成员摘要对应原文件，导出表经标准化，包内文件摘要另见根目录 SHA256SUMS|

## 取数规则

- `workflow_index` 从 0 开始。业务工作流 0 为冷启动，1–2 为预热，3–10 为评估。比较时只取 `phase=evaluation`，先按进程平均，再按三个进程等权平均。重置阶段会复用序号，不能只用序号连接。
- 七组表中 `cpt_ms` 是应用端协议时间，`pg_ms` 是服务端日志时间之和。不要把背景、前台、等待、服务端或 HTTP 时间相加。请求级文件保留标量测量和请求标识，省略嵌套跟踪与初步分类。最终分类以 [exchanges-process](../results/exchanges-process.csv) 和 [DBridge 交换](../dbridge/exchanges-process.csv) 为准。
- 预测以实际评分集合计算均方误差，常数 1 和学习估计使用相同观测。519 条评估观测因无可用预测不计入误差，不补零。访问次数的准确性不能直接替代延迟或利用率。
- 本目录提供论文分析所需的测量明细。原始数据库镜像、现场日志、带认证上下文的运行目录保留在实验存储，未推送。失败启动及预跑不作为正式重复，审计清单单列预跑。
