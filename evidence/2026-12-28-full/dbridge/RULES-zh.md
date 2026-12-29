> Source paths refer to VisitWeave/experiments/dbridge/frozen-v1.

# DBridge (manual reproduction) · 改写规则冻结版 v1

冻结日期为 2026-12-25。适用于 21 个 Sequelize 输入 (`../../../baselines`) 的这一版手工改写。输入所在的 VisitWeave 仓库基线为 a96428795f75591ce2d18e46fef5cb7c58e036ea。该提交号不包含之后新增的改写文件，实际文件以本目录 lock.json (`lock.json`) 的 SHA-256 为准。冻结时已看过先导及部分大库短测，不能称为事前注册。冻结对象是静态改写及其具体实现，未冻结性能结论。

建议图例 **DBridge (manual reproduction)**。建议图注 *We manually applied selected published DBridge rewrites to the same Sequelize inputs. We used inline IN batches and manually checked local read independence in two recursive routines. We did not run the DBridge compiler or asynchronous runtime.*

## 输入、选择和执行

1. 从原始 Sequelize 业务文件出发。Deep10 固定使用和 Reformulator 相同的已提取 helper 的版本，保留原调度器。禁止用 Reformulator 输出、Jac 的 visit、SQLBlock、动态轨迹、实际键集合或测得的性能决定改写。模型、视图、索引、权限、租户、输入和请求级缓存的语义保持不变。
2. 每处先确定调用位置、绑定来源、守卫、结果消费者、重复与顺序语义，检查跨迭代真依赖、异常和写入。允许的范围仅为下列清单已审查的局部片段。选项互斥，不在新生成的代码上再次寻找机会。没有证据时保留原程序。已有的批处理不拆开，未命中的站点不代表 DBridge 原理上不支持。
3. 不跨动态工作队列、递归层、生成器挂起点、未求值的权限或提前退出条件合并。条件本身不构成禁止理由，已进入的受保护片段仍能局部改写。不得预知下一次是否命中缓存。写入、事务和请求边界不可跨越。不增加客户端缓存、整表装载、异步并发、递归 CTE 或应用专用的遍历规则。提前提交本身不算融合。
4. 运行入口见 current/manifest.json (`../current/manifest.json`) 的 entry。调用时传入 actor、input、当前 transaction，保留 beforeFind 事务钩子。原生查询用同一事务。读写变体保留读、写、再读及其失效行为。对外披露静态改写、物理编码与人工证明的区别。不得根据实测胜负切换回原版。

## 已选规则与拒绝边界

### 局部相关联合 · local-combine

依据 [SIGMOD 2012 §§5.2–5.3，图 11](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/prefetch-sigmod12.pdf#page=8)。生产查询在循环之前。循环完整消费每一外行，在有效只读输入的正常路径上每轮必做目标查询，变化绑定直接来自外行，其他参数不变。不存在改写会越过的写入或后续绑定修改。不能把存在 break 或依赖前轮结果决定是否查的循环一概套入。

用 PostgreSQL LEFT JOIN LATERAL 表达相关外连接，保留原谓词和关联条件。按生产关系的 edge_id 恢复每次外行出现；没有匹配时恢复空列表。不能按目标节点 ID 合并不同出现。保留原查询约定的顺序、基数检查与业务计算。DayTrader 原查询未指定顺序，核对时按 holding_id 对齐。重复报价仍逐持仓计入。

- DayTrader，portfolio 第 6、11 行。持仓与报价在一次调用内联合。
- OpenMRS，expand 第 15、20 行。仅本次成员列表和对应概念联合。保留 sort_weight、seen、is_set 与递归顺序。
- ERPNext，collect 第 14、20 行。仅本次已提交项目和目标 BOM 联合。保留 seq、edge_id、seen、递归和后续 assemble。

**保留的假设一**。后两项会早于前一个兄弟的递归返回取到本层后续兄弟的目标数据。只在验证过的只读、不并发修改、绑定不变且正常返回的业务契约下允许。该局部独立性由人工审查，不能声称官方分析器穿越或证明了递归。参见 [SIGMOD 2012 §4.2](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/prefetch-sigmod12.pdf#page=6) 和 [SIGMOD 2017 §2.2](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/dbridge-tosql-sigmod2017.pdf#page=3)。

### 固定兄弟集合批处理 · local-batch

依据 [PVLDB 2008 §2.1、§4](https://www.vldb.org/pvldb/vol1/1453975.pdf#page=6) 和 [ICDE 2011 §II](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/DBridgeICDE2011demo.pdf#page=2)。采用带参数键的多行批量结果和循环分裂的思路，不能将限定单元组的 Rule 1B/1C 直接套在 findAll 上。

仅在一个 loader 恢复执行、原 yield 已完成、空集合守卫已通过、siblings 固定后处理。每个读仅依赖 member.id 及不变参数，原循环只把返回行追加进 next，追加结果不反馈给读取。每个关系站点独立收集去重键，执行一条 IN，保留 owner、条件及 seq、edge_id 排序。按原 member 出现顺序、原语句顺序和每个 member 的结果顺序重放，包含重复键和空结果。禁止把多种关系做笛卡尔积。

**保留的假设二**。使用 Sequelize 内联 IN 传递参数，未复现文献中的参数表传输成本。禁止将实际测得的交换数当作原系统实现的交换数。Assembly BOM 的边界是 loadSubassembly 第 35、37 行各一批，按每次符合条件的恢复计算。第 10、29、44 行保持原样，不能汇集多个挂起任务或整层 frontier 的键。

### 局部集合与字段投影 · local-set、local-projection

依据 [SIGMOD 2016 §4.2、§5.1，图 6–7](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/equivsql-sigmod2016.pdf#page=7) 和 [SIGMOD 2017 §2.1](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/dbridge-tosql-sigmod2017.pdf#page=2)。检查累加变量切片、外部用途和循环依赖。只对原位置的现有查询改写。空集合起步、只插入键、仅观察成员关系、数据库文本相等与 JS 键相等一致时才可用 DISTINCT。按顺序或次数消费的列表不能去重。

- Contao，expand 第 36 行。批量探测原候选页面的下级。T2 下推 published 为真和 hidden IS NOT TRUE，保留 JS 对空值的取反语义。T1.2 返回 DISTINCT parent_id。不得改变直接展示页面的 hidden = false、排序、深度、继承权限及递归条件。
- TYPO3，display 第 27 行。原有 enabled 过滤保持，T1.2 只返回 DISTINCT parent_id。仅去掉不观察次序的探测排序，保留直接子页面排序、根路径、show_substate、未探测与探测为空的区别。
- Keycloak，workflow 第 33 行。用户属性只取 key、value，仍按 position 排序，保留重复值和两份有序列表。不能改组属性查询、负缓存、父链访问或短路行为。第 48 行 MemberGroup 保持原样。

## 覆盖和审计

冻结站点表 (`sites.csv`) 记录 122 个静态 ORM 位置，包括写操作。39 个批处理站点、3 对联合生产者和消费者、2 个集合站点、1 个有序投影、74 个原样保留。静态位置数不等于执行次数、SQL 条数或协议交换。原始 current/sites.csv (`../current/sites.csv`) 的 scope 沿用最近声明的函数名，未处理嵌套函数退出。冻结表仅将 Keycloak 第 33、48 行的 scope 从 groupValues 校正为 workflow，原业务代码和站点决策未变。

| 类别 | 应用及边界 |
|---|---|
| 局部联合 3 | daytrader、openmrs_concept_set、erpnext_cost_rollup |
| 固定批 10 | assembly_bom、clinical_rounds、curriculum_modules、energy_distribution、escalation_org、incident_causality、legal_evidence、network_faults、supply_provenance、watershed_reaches |
| 集合 2 | contao_navigation、typo3_menu |
| 投影 1 | keycloak_attribute_inheritance |
| 保留 5 | atlas_lineage 的递归可能填充后续缓存；jdrive 的队列动态增长；openfga_check 的授权短路、缓存及 DFS 会改变需求；jdrive_rw、openfga_rw 另有写屏障 |

## 使用与变更

从 VisitWeave 根目录运行。校验只读取已固定的文件，重新演算改写结果并逐字节比对。导出时必须使用新目录。

~~~sh
python3 -B experiments/dbridge/frozen-v1/verify.py
python3 -B experiments/dbridge/frozen-v1/verify.py --stage contao_navigation out/ct-frozen
~~~

清单固定原始 JS、模型、视图、依赖锁、改写器、两个阶段的决策和程序、差异文件及正确性检查代码。数据镜像、测量脚本和性能数据不在这份规则冻结的范围内。业务验证方法见说明 (`../README.md`)。任何实质变更另建版本，保存差异、说明原因并重新验证受影响组。保留本版，不就地更新其散列来通过检查。
