# Implementation provenance

## January 1 retest

The measured artifact was `e4529076eafdfc21556869e40f4ab62a950b14f1`
with [one source patch](../evidence/2027-01-01-visit-limit/audit/limit.patch).
This checkout already includes the patch. The recursive SQL in
[ttg_visit_region_sql.py](../jac/jaclang/runtime/ttg_visit_region_sql.py)
admits at most 16,384 cumulative distinct visit origins, including the root.
The previous limit was 2,048. The candidate query reads up to 16,385
distinct IDs so overflow rejects a whole level. This constant is independent
of the existing profile limits and of the 4,096-activation feedback cap in
[ttg_visit_region_runtime.py](../jac/jaclang/runtime/ttg_visit_region_runtime.py).
The secondary diagnostic that raised the feedback cap is excluded from all
paper outputs.

The [current source hashes](runtime.sha256) cover the retested code.
The December receipts in checks.json remain tied to their original manifest.
After checking the current files, scripts/verify.py checks that restoring
the single earlier SQL module digest reconstructs the historical manifest
hash. See the [data release](../evidence/2027-01-01-visit-limit/README.md)
for measured and reused cells. A fresh full run uses the current code for
every cell.

## December 28 implementation

The formal December 28 controller used a frozen Jac tree identified by
`ac94e56a7b44c01809ef97f58591aad6161793d78c01dc800b609d9ef3f297b2`
(the source manifest SHA-256). Its source label c470832b predates the
e1ce9e385 checkpoint. Neither revision alone describes the execution.
Six files differ from the later commit. Of 2,307 snapshot entries, 2,306
paths are present. Two have the configuration-only update described below.
The excluded executable is the bundled Bun client binary, unused by the
Python backend and the Node workloads. This release does not build the UI.

Three additional compiler modules, ttg_call_hops.py, ttg_flat_pair.py and
ttg_ordered_pair.py, came from the controller's list of supplementary files.
The original importer extended the runtime path to find these modules. The
main runtime search path took precedence for ttg_recursive_call_sql.py.
We keep that module from the snapshot and place the three new modules in
the same directory. The checks in scripts/verify.py reconstruct the original
directory literals in pair_overlay.py and declared_install.py before checking
the overlay hashes. No SQL templates or decisions are changed by relocation.

## Configuration profiles

The December 28 measurements used the explicit profiles in
[recorded-modes](../experiments/recorded-modes). Their original hashes
remain in [run.json](run.json). For the complete pre-selector checkout,
use Git revision `5886a391a890ece4e15cfaf56694a8e8c03a6f86`.
The selector change alone left the original measurement files intact.

The December 29 configuration check used two updated Jac files,
`jac/jaclang/project/config.jac` and
`jac/jaclang/project/impl/config.impl.jac`. This checkout uses those
same files. Their hashes appear in [runtime.sha256](runtime.sha256).
The [short profiles](../experiments/modes) select a preset at configuration
load time. The compiler, worker and SQL paths still consume the same settings.
The legacy explicit settings remain available when the selector is absent.
The two legacy keys `topology_index` and `cross_root_resolve` in the original
TOMLs are outside RunConfig and had no effect on its fields.

Each preset sets a 16,384 limit and one thread worker. Off disables
prefetch and block waits. All three enabled presets use fused background
SQL with block waits. Only Adaptive and Assume One enable region prediction.
The launcher keeps owner-only access, the default query cache, no extra
origin cache, pooling and the same mode-specific overlays. The selector
rejects conflicting settings. Use a fresh process when switching modes.

The regression suite loads both versions of every profile and compares
all 33 pre-existing RunConfig fields. The two-host runner repeats this check on the
configuration actually loaded by each Jac business process. The hash check in
`scripts/verify.py` also runs offline without importing Jac.

## One business process

The entry is scripts/runtime.py. It verifies the local Jac path, uses
the owner-only default and calls the following hooks in the recorded order.

1. The post4 and Atlas code in overlay/probe123.py installs the projection,
   worker and post-write paths with shape 1m and unnamed statements.
2. declared_install selects indexed validation, row reuse and key preparation.
3. Only VW Block installs native_checkpoint. Single-read shortcuts do not
   remove the corresponding graph groups from the counts.
4. inline_rows installs the fused-row decoder. Only VW Block additionally
   installs pair_overlay with both specializations, a leased reader and
   the generic edge-direction contract.
5. wire_record installs the packed and scalar wire representations.
6. Only the 19 read-only workflows install root_txn. Each business request
   pairs root resolution and transaction cleanup. Both RW programs retain
   the ordinary write path.

The [two-host runner](TWO-HOST.md) uses the original native Jac CLI, user
login, signed JWT, middleware and HTTP client. The [source manifest](../scripts/native/sources.json)
lists original and packaged hashes. The compact observer resolves its sibling
modules locally. The controller extracts the original login, workflow loops,
JS client and ReadyForQuery checks from larger files. The original protocol
observer is imported before wire_record in the business process. The inactive
shim in overlay is used only for independent import checks. The JS services
verify the token from the Jac login and execute the measured Sequelize code.

RunConfig accepts the
prefetch flags, wait setting, estimator and capacity. The historical TOML
also contains topology_index and cross_root_resolve, which are outside this
version of RunConfig. Native query caching stays enabled and origin-partitioned
caching is off. The submission and recursive expansion limit is 16,384.

## Navigation

| Component | Entry points |
|---|---|
| Compiler | jac/jaclang/compiler/driver/program.jac, compiler/frontend, compiler/passes |
| Traversal analysis and execution | jac/jaclang/runtime/ttg_dependencies.jac, ttg_access_plan.py, ttg_visit_region_runtime.py |
| Prediction | jac/jaclang/runtime/ttg_call_prediction.py, ttg_sqlregion.py |
| Graph storage and protocol | jac/jaclang/data/store.jac, pgwire.jac, pgpool.jac, query_planner.jac and data/impl |
| Access and request state | jac/jaclang/data/ttg_acl.jac, jac/jaclang/server/session.jac and runtime/ |
| Applications | workloads/APP/server.jac, operations.json, dataset/fixture.json |
| External arms | baselines/APP/{sequelize,reformulator,dbridge}, nonmaterialized SQL view definitions |

## Source selection

The prepared server files include setup and inspection walkers. ERPNext uses
the corrected December 20 BOM fixture. The Contao departments and TYPO3
moderate graphs each contain 781 pages with five requests. The two RW
workflows share the data of their read-only counterparts. The recorded target_id fields are
native object identifiers from the captured setup. A new importer must bind
these to the new mapping for folder:1 and the unique active direct grant to
bob at time 100. Never use the captured ID for a new database.

The paired Deep10 inputs come from the December 23 helper and reformulator
directories. The other ports follow the external plans and the two current
menu selections. The archived toolchain references artifact
edf4bb3d88e6cac2acb133266667a5d5c067bd68, orm-refactoring
3b3e0985879072e6f9b9d15ab542d6dc030b677e and reformulator-analysis
0814180fc00794495f4027d2dd569cb199d9e28c. The generated JS is included.
A byte difference identifies changed source and does not by itself prove
semantic validity. The Reformulator toolchain was not rerun. The packaged DBridge reproduction was independently regenerated and checked.

## Application provenance

These are operation-level ports over constructed data. They do not contain
the upstream deployments or establish performance for those deployments.

| Project | Reference commit |
|---|---|
| WASdev/sample.daytrader7 | 643d04c100f75898003b5c98cde6b5f5015c613a |
| openmrs/openmrs-core | 9119330f2d6fe27c7ca4a2881f749093a26efdbc |
| keycloak/keycloak | 632f214aa2d668e8b59920c3dfcc449da68254a4 |
| frappe/erpnext | 377d04a36ce3e5f779d32641b709ebefe7a4ddc0 |
| openfga/openfga | d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1 |
| apache/atlas | 22797f8164eec37b847b2abd0c5729d133245e86 |
| TYPO3/typo3 | 244c59f8d96ef12cedd413fe2f0ff1d507f88a9c |
| contao/contao | 0f0fe825e59e1c0a726c2a013828a67a5aa9b673 |

JDrive is an author-developed Jac application. The ten synthetic workloads
are identified by datasets/deep/catalog.py. They use three operations per
workflow. The remaining two workloads are read/write extensions.

## Live observer provenance

[Observer manifest](../scripts/observers/sources.json) lists the 20 unchanged
source files copied from the research workspace. The original relative paths
are identifiers only. No file outside the checkout is loaded. In addition to
the native server manifest, the following pieces were extracted or adapted.

* compile_sites.py uses the audited projection from
  visitweave-full-20261228/graph_current.py. The controller compiles the
  current business source, including the recursive member map. The grouping
  function in replay_groups.py is the function from graph-counts/replay.py.
  The command scripts/check_grouping.py compares these plans against archived
  events in a separate offline regression.
* pg_records.py retains the duration parser and signature normalization from
  visitweave-scale-db-20261215/analyze_cell.py. Its SSH export selects the
  observed backend PIDs and transmits compressed digests and durations.
  server_time.py joins these with the local capture. The simple-query path
  uses the post-render SQL in the protocol event. Batch status and positional
  SQL come from the driver observer. The match ignores whitespace, trailing
  semicolons and parameter names, as in the study.
* exchange_rules.py extracts the statement and exchange rules from
  visitweave-cyclic-figures-20261213/exchanges/{plot_style,compose}.py.
  combined_shapes.py extracts the joined-output and entry shape checks from
  visitweave-full-20261228/{combined_shapes,replay_protocol}.py.
  view_categories.json keeps just the view names and categories from the
  scaling registry. The menu page and child views and the frozen DBridge
  lateral statements have explicit rules in server_time.py.
* diagnostics.py supplies the isolated server configuration, request identities
  and capture paths. fold_live.py checks the paired counts, compares forecasts
  on shared labels and reduces the per-unit usage ledgers. These replace
  the laboratory archive and machine-specific command wrappers.
