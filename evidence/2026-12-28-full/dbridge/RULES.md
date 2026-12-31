# DBridge manual reproduction, frozen rewrite rules v1

We froze the rewrite decisions and their implementations on December 25,
2026 for [21 Sequelize inputs](../../../baselines). The input repository
revision was `a96428795f75591ce2d18e46fef5cb7c58e036ea`. It predates the
additional rewrite files. The SHA-256 entries in [lock.json](../../../experiments/dbridge/frozen-v1/lock.json)
identify the actual files. We had seen pilot results and some short runs
on large databases before the freeze. The selection was not preregistered.
Performance conclusions remain open to evaluation.

Use **DBridge (manual reproduction)** in legends. The caption should describe the manual steps.

> We manually applied selected published DBridge rewrites to the same
> Sequelize inputs. We used inline IN batches and manually checked local
> read independence in two recursive routines. We did not run the DBridge
> compiler or asynchronous runtime.

## Inputs, decisions and execution

1. Start from the original Sequelize business program. For Deep10, use the
   same extracted helpers supplied to Reformulator and retain the original
   scheduler. Never select rewrites using Reformulator output, Jac visits,
   SQL blocks, execution traces, observed key sets or measured performance.
   Preserve models, views, indexes, permissions, tenant boundaries, inputs
   and request-local cache semantics.
2. Identify the call site, binding sources, guards, consumers, duplicates
   and order requirements. Check loop-carried dependencies, exceptions
   and writes. Restrict changes to the reviewed local fragments below.
   Choose at most one alternative per fragment. Do not look for further
   rewrites in generated code. Keep the original when evidence is incomplete.
   Preserve existing batches. An unchanged site establishes no general limit
   on the DBridge approach.
3. Do not combine across dynamic queues, recursion levels, generator
   suspension, unevaluated permission checks or early-exit guards. Local
   rewriting is allowed inside a branch after its guard succeeds. Never
   assume a future cache hit. Respect writes, transactions and requests.
   Do not introduce client caches, full-table loading, asynchronous
   concurrency, recursive CTEs or application-specific traversal rules.
   Early submission alone does not count as fusion.
4. Use the `entry` in the [program manifest](../../../experiments/dbridge/current/manifest.json).
   Supply the actor, input and current transaction. Keep the `beforeFind`
   transaction hook and use that transaction for raw queries. Preserve the
   read, write, reread and invalidation behavior of the read/write variants.
   Distinguish the static transformation, its physical implementation and
   any manual reasoning. Never switch back to the original based on timing.

## Local correlated combination (`local-combine`)

[SIGMOD 2012, §§5.2–5.3, Figure 11](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/prefetch-sigmod12.pdf#page=8)
describes the relevant combination. The producer precedes the loop. The
loop consumes every outer row and performs the target query on every
iteration of the normal path for valid read-only inputs. The variable
binding comes directly from the outer row. Other parameters are invariant.
The transformation must not cross writes or changes to later bindings.
A loop with a break or a query guarded by an earlier iteration's result
requires separate justification.

Use PostgreSQL `LEFT JOIN LATERAL` with the original predicates and join
conditions. Reconstruct each outer occurrence using the producer relation's
`edge_id`. Restore an empty list for an unmatched row. Do not merge distinct
occurrences by target node ID. Preserve order requirements, cardinality
checks and business calculations.

- DayTrader, `portfolio` lines 6 and 11. Combine holdings and quotes within
  one invocation. The source leaves order unspecified. Compare by
  `holding_id` and account for a shared quote once per holding.
- OpenMRS, `expand` lines 15 and 20. Combine only this membership list with
  its concepts. Preserve `sort_weight`, `seen`, `is_set` and recursion order.
- ERPNext, `collect` lines 14 and 20. Combine only the submitted items of
  this call with their target BOMs. Preserve `seq`, `edge_id`, `seen`,
  recursion and the subsequent `assemble` phase.

**Manual independence assumption.** The last two rewrites can read later
siblings' targets before recursion on an earlier sibling returns. The
review assumes normal completion, stable bindings, read-only inputs and
no concurrent modification. We checked this local independence by hand.
We make no claim that the official analyzer traverses or proves recursion.
See [SIGMOD 2012, §4.2](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/prefetch-sigmod12.pdf#page=6)
and [SIGMOD 2017, §2.2](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/dbridge-tosql-sigmod2017.pdf#page=3).

## Fixed sibling batches (`local-batch`)

[PVLDB 2008, §§2.1 and 4](https://www.vldb.org/pvldb/vol1/1453975.pdf#page=6)
and [ICDE 2011, §II](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/DBridgeICDE2011demo.pdf#page=2)
motivate parameter-keyed, multirow results and loop splitting. The
single-tuple restrictions of Rules 1B and 1C prevent applying them directly
to `findAll`.

Work within one resumed loader, after the original yield completes and the
empty-set guard passes, with the sibling list fixed. Each read depends only
on `member.id` and invariant parameters. The original loop appends rows
to `next` without feeding them back into the reads. Collect distinct keys
per relationship site. Issue one `IN` query per site, preserving ownership,
predicates and ordering by `seq` and `edge_id`. Replay in member occurrence
order, original statement order and result order within each member.
Restore duplicate keys and empty results. Avoid Cartesian products across
relationships.

**Physical implementation assumption.** Sequelize uses inline `IN` lists.
This excludes the parameter-table transport costs in the literature.
Exchange counts apply to this reproduction only. In Assembly BOM,
`loadSubassembly` lines 35 and 37 each form a separate batch per eligible
resumption. Lines 10, 29 and 44 remain unchanged. Never pool keys across
suspended tasks or across a whole frontier.

## Local sets and projections (`local-set` and `local-projection`)

See [SIGMOD 2016, §§4.2 and 5.1, Figures 6–7](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/equivsql-sigmod2016.pdf#page=7)
and [SIGMOD 2017, §2.1](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/dbridge-tosql-sigmod2017.pdf#page=2).
Check the accumulator slice, external uses and loop dependencies. Rewrite
the existing query in place. Use `DISTINCT` only when the set starts empty,
updates only insert keys, consumers observe membership alone and database
text equality matches JavaScript key equality. Preserve lists whose order
or multiplicity matters.

- Contao, `expand` line 36. Probe children of the original page candidates
  in a batch. T2 pushes down `published = true` and `hidden IS NOT TRUE`
  to retain JavaScript negation on nulls. T1.2 returns `DISTINCT parent_id`.
  Preserve the direct display query's `hidden = false`, ordering, depth,
  inherited permissions and recursive guards.
- TYPO3, `display` line 27. Retain the enabled filter. T1.2 returns only
  `DISTINCT parent_id`. Drop ordering only for the order-insensitive probe.
  Preserve direct child order, root path, `show_substate` and the distinction
  between an unissued probe and an empty result.
- Keycloak, `workflow` line 33. Project user attributes to key and value.
  Preserve position order, duplicates and both ordered lists. Leave group
  attribute queries, negative caching, parent traversal and short circuits
  unchanged. Retain the `MemberGroup` query at line 48.

## Coverage and audit

The [frozen ledger](../../../experiments/dbridge/frozen-v1/sites.csv) covers 122 static ORM sites including writes.
It records 39 batch sites, 3 producer/consumer pairs, 2 set sites, 1 ordered
projection and 74 unchanged sites. These counts describe code locations.
Executions, SQL statements and protocol exchanges have separate counts.
The [original ledger](../../../experiments/dbridge/current/sites.csv) kept the most recently declared
function name after a nested function ended. The frozen ledger corrects
only the scopes at Keycloak lines 33 and 48 from `groupValues` to `workflow`.
The business code and decisions remain unchanged.

| Decision | Workloads and boundaries |
|---|---|
| Local combination (3) | daytrader, openmrs_concept_set, erpnext_cost_rollup |
| Fixed batch (10) | assembly_bom, clinical_rounds, curriculum_modules, energy_distribution, escalation_org, incident_causality, legal_evidence, network_faults, supply_provenance, watershed_reaches |
| Set (2) | contao_navigation, typo3_menu |
| Projection (1) | keycloak_attribute_inheritance |
| Unchanged (5) | Recursion in atlas_lineage may populate a later cache entry. The jdrive queue grows dynamically. Authorization short circuits, caching and DFS affect demand in openfga_check. Writes add barriers in jdrive_rw and openfga_rw. |

## Verification and changes

Run these commands from a clean VisitWeave checkout before installing npm
dependencies. Verification replays the rewrites and compares the resulting
bytes. Use a fresh directory for each export.

~~~sh
python3 -B experiments/dbridge/frozen-v1/verify.py
python3 -B experiments/dbridge/frozen-v1/verify.py --stage contao_navigation out/ct-frozen
~~~

The lock covers original JavaScript, models, views, dependency lockfiles,
generators, both stages of decisions and programs, diffs and correctness
checks. Database images, measurement scripts and performance results fall
outside this freeze. See the [validation procedure](../../../experiments/dbridge/README.md). Give
substantive changes a new version, document each difference and its rationale,
and repeat the affected checks. Keep the prior version and its digests.
