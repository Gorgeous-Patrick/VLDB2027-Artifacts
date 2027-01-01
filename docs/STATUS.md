# Validation and boundaries

## Current experiment interface

Use [run.py](TWO-HOST.md) for all live experiments. The local matrix
mentioned in the earlier checks below was retired after revision
`92b3aa3`. Its archived receipts remain available. See the two-host guide
for the authenticated two-host checks and the distinction between historical
direct invocation tests and the native HTTP path used by the current runner.

## January 1 capacity retest and replay

The [retest](../evidence/2027-01-01-visit-limit/README.md) covers 132 independent
processes with 4,320 checked responses and six references to primary processes.
The retest replaces 42 primary protocol rows, 42 primary HTTP rows and
18 sensitivity means. Some masters used a reduced image recheck, recorded
in [the image ledger](../evidence/2027-01-01-visit-limit/audit/images.csv).
This release keeps the standard two-host image verification procedure.

Offline checks passed for the two archives, all 21 grouping replays and
15 controller tests. A fresh CPython 3.14t virtual environment verified
the 2,330 source entries and loaded the local module with the 16,384 limit.
An offline dispatch check matched the documented retest commands against
all 138 entries by workload, study, point, metric, repeat and mode.
The four PNGs and Table 4 matched the reference
[checksums](paper-outputs.sha256). The January replay does not run PostgreSQL
or repeat the other December measurements.

## Live campaign checks, December 29

The [development check log](live-checks.json) identifies 19 completed
two-host smoke runs across 11 workloads with PostgreSQL 18.6. The runs
cover 31 timing cells, 32 diagnostic cells and 728 business responses.
The log records digests of private local outputs. It is separate from the
published measurement data. Some early diagnostic folds were invoked
separately during development. All listed directories passed the receipt
checker after integration.

* Contao completed the integrated quick schedule, including 7 protocol,
  4 HTTP, 2 grouping, 1 prediction and 4 usage cells. The 330 responses
  passed the oracles. The fresh count vector was 363 / 363 / 363 / 186.
  OpenMRS produced 1,531 / 384 / 384 / 3. Both match the archived vectors.
* All five prediction workloads returned scored and unscored observations.
  Tested both write variants and representative applications including
  Assembly BOM, Atlas and DayTrader. Only Contao ran all five campaigns in
  a single smoke invocation.
* Tested JDrive at all three injected RTTs, OpenMRS at 63, 255 and 1,023
  request sizes, and the db525 and db950 recipe paths with two extra copies.
  These are small databases. No 5.25 or 9.5 GB image was built for this check.
* Earlier diagnostic failures exposed a hidden .jac directory, reset SQL on
  reused connections, and a difference between named templates and rendered
  simple SQL. The corrected checks use regular files and match complete
  backend streams with the actual transmitted SQL. A temporary host session
  terminated mid-sweep. An alternate port timed out. The interrupted sweep
  was rerun from the first setting on a fresh instance on the reachable
  port. Only complete runs are listed.
* Recompiled all 21 programs and replayed their archived assignments. Tested
  the paper plot adapters separately on archived process records, including
  all 162 sensitivity means and ranges. These offline checks do not establish
  end-to-end performance or live data at full scale.
* The full dispatch test replaces the services and checks the unique job and
  reference keys. The complete 1,386-process study, including all 21 large
  workload runs, had not been rerun with this launcher as of December 29. Reserve dedicated
  storage and keep long runs independent of interactive terminal lifetimes.

Recheck the controller and the archived grouping evidence from the checkout.

```sh
python3 -B scripts/test_trial.py
python3 -B scripts/test_live.py
.venv-ft/bin/python -I -B scripts/check_grouping.py
```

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
  and 162 sensitivity groups. With Matplotlib 3.10.5 the four manuscript
  PNGs and Table 4 match the December 30 paper working copy byte for byte.
  See [the evaluation map](PAPER.md) for the revision and hash check.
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
