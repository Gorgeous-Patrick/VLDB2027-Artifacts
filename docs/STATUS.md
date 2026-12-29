# Validation and boundaries

## Current experiment interface

Use [run.py](TWO-HOST.md) for all live experiments. The local matrix
mentioned in the earlier checks below was retired after revision
`92b3aa3`. Its archived receipts remain available. See the two-host guide
for the authenticated two-host checks and the distinction between historical
direct invocation tests and the native HTTP path used by the current runner.

## Earlier checks

The December 29 local verification used the selected components of the
December 28 workloads. See [the mode-by-mode receipts](checks.json),
[per-application hashes](workload-sources.csv), [runtime hashes](runtime.sha256)
and [run identity](run.json). The files in the evidence directory retain
the paper exports and checksum list.

* Compared all 21 Jac programs, helper sources, fixture and expected-output
  files where present with their input plans. Compared the operation lists
  with the prepared inputs or menu generators. Two server files changed
  relative to the earlier artifact, Contao and TYPO3. The 21 programs
  match the new reference. No application code was tuned during packaging.
* Checked the 21 Sequelize inputs and 21 Reformulator outputs against their
  source directories. Regenerated the DBridge selection from the frozen rules
  and verified 122 sites and all 21 staged programs against the measured locks.
* Installed the local Jac source into a fresh 3.14t environment. Compiled
  all 21 business modules. Ran 62 regression tests and 14 SQL checks on
  PostgreSQL 18.6. An older test supplied an extra actor_text parameter to
  an owner-only template. The test now binds that parameter only for full
  ACL mode. The foreign-target visibility assertion remains in place.
* Compared each [compact mode](../experiments/modes) with the corresponding
  [December 28 profile](../experiments/recorded-modes). All 33 existing
  RunConfig fields matched for all four modes. The six selector tests cover
  profile equality, fixed settings, inheritance and file merges, conflicts,
  legacy configuration and the settings received by the worker.
* Ran the matrix on 21 applications, four Jac modes and three JS arms.
  The 84 Jac and 63 JS workflows cover 62 operations per mode, 434 operation
  comparisons in total. These are correctness checks, with no timed repetitions.
  Each fresh Jac case imported the actual fixture through SuiteImport. The
  Off cases also ran all three JS programs on that graph, using the existing
  SQL views and the transaction hook. The full JS output and order are checked
  using strict assertions. Jac dataclass reports are converted to records and
  compared by value with list order preserved. The oracle is regenerated
  independently by scripts/fixtures.py. Run it before changing any saved input.
* JDrive and both RW programs remap generated IDs at setup. The RW oracles
  independently compute reads before and after changing a folder's trashed flag
  or the expiration of an active grant. The check verifies the committed change,
  resets it and reads back the restored logical graph. Jac checks node and edge
  IDs, types, owners, application fields and endpoints. JS checks entire anchor
  rows with explicit allowance for version and timestamp updates on the target.
  Version counters need not rewind. Root-pair and cleanup counts match the
  request counts for the read-only cases. In the OpenMRS Block run the pair
  reader selected 384 operations.
* An early validation runner loaded a fresh graph without updating planner
  statistics. Its slow Block pass was stopped. The final harness runs ANALYZE
  after seeding, checks transaction receipts and verifies RW reset. All four
  modes were run from scratch with that harness. This does not change the
  archived measurements or add an index.
* Replayed 1,711 archived receipts, including 147 primary protocol groups
  and 162 sensitivity groups. With Matplotlib 3.10.5 the seven PNG files
  and the generated E2E LaTeX table match paper revision
  `0e2aaf64b960eff3c7047f5d4c907968c05155fc` byte for byte.
  Later manuscript layouts can differ.
  PDF metadata and SVG element identifiers can vary across runs.

## Reconstructed database checks

The separate [database workflow](DATABASES.md) was checked on PostgreSQL
18.6. These checks supplement the native-import receipts above.

* Checked the seed and replication inputs for 19 main and nine additional
  databases against the original build records, including ordered rows,
  clone paths, batch boundaries and exact population counts.
* Built and independently reopened all 28 quick databases. The verifier
  rejected a modified row. A second build with an existing name failed
  without replacing the data.
* Ran the former rebuilt Off matrix across the 21 workflows
  in two groups. All 62 registered operations passed for Jac Off and each
  of the three JavaScript baselines, including both RW resets. Also checked
  all three optimized modes on DayTrader and Adaptive on Atlas. Rechecked
  the default native-import workflow on DayTrader Off.
* No full-volume database was materialized during this verification. The
  remaining checks are full-size execution, storage consumption on the
  reviewer's server and two-host timing. The quick workflow checks cover
  the main selected actors. The request-size variants were checked at the
  data layer only.

## Limits

These checks cover the registered operations, selected fixtures, single-owner
policy and one local execution per mode. They do not prove equivalence for
arbitrary inputs, concurrent writers, multi-tenant authorization or every
possible learned state. The earlier local checks supplied an explicit actor
and tested business functions. They provide no HTTP or login evidence.
The current launcher exercises login and middleware in separate live tests.

The offline release does not include original multi-gigabyte database images,
private service identities, raw host logs or the lab-specific orchestration
system. The [database builder](DATABASES.md) and two-host runner supply graph
reconstruction, working copies, client observers and a stream delay relay.
The recorded measurements remain the source of the paper plots. The original
Reformulator analysis toolchain was not rerun.

For a permission error creating sockets, run on a host where an unprivileged
user may bind loopback. For an import error, check that the checkout has not
moved since installing the venv. For a slow initial run, allow the compiler
cache to populate. Inspect worker.log in each process directory
for a nonzero exit. A warning in ttg_access_plan.py about a return inside
finally is inherited from the pinned source. It does not imply a failed check.

## Menu regression against the previous artifact

The only application source changes since a96428795f75591ce2d18e46fef5cb7c58e036ea
are the two menu server.jac files. The December 28 programs collect parent_id
values using field_set for the existing child probes. The old code iterated
over child objects to collect the same values. This changes what can be
loaded from the database.

For a separate [paired check](menu-comparison.json) we ran the two versions
of each program under the December 28 runtime in all four Jac modes. Each
version used the same five operations, selected graph and expected reports.
All 80 operation results matched the oracle with list order preserved.
Neither program changed persisted business state. These extra checks are
excluded from the 434 primary comparisons. This checks observable results,
not equality of SQL, payload sizes, performance or the two runtime versions.

To repeat, use two clean copies of this release. In the second copy only,
before running the menu matrix, substitute the two older server files.
Use a clone containing the earlier commit.

```sh
for app in contao_navigation typo3_menu; do
    git show "a96428795f75591ce2d18e46fef5cb7c58e036ea:workloads/$app/server.jac" > "workloads/$app/server.jac"
done
```

Run the README setup in each copy and use
`python3 -B run.py quick --app contao_navigation typo3_menu` with the two-host configuration. The old files intentionally fail the current
source checksum check, so run the offline integrity check before substitution.
