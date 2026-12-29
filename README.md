# VisitWeave

VisitWeave optimizes dependent PostgreSQL reads in Jac applications. A SQL block
groups reads that can be issued together. A SQL region can cross conditional
continuations. Adaptive estimates execution counts at runtime to decide how far to
prefetch. Assume One uses the same mechanism with a constant estimate.

This checkout accompanies the **December 28 evaluation**. It includes the
[measurements](evidence/2026-12-28-full/README.md), the compiler and runtime
with a [compact configuration selector](docs/PROVENANCE.md#configuration-profiles),
21 application workflows, and three executable JavaScript baselines per workflow.
The [evaluation map](docs/PAPER.md) connects each result to its data and code.

## 1. Inspect and reproduce the results offline

Use Python 3.12 from the repository root. The first command uses the standard library
only. It verifies the archived results, implementation hashes, selected fixtures,
recorded validation coverage and the DBridge rewrite decisions.

```sh
python3 -B scripts/verify.py
python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python -B scripts/replay.py out/replay
```

The last step needs a new output path. Expect seven plots (five manuscript
figures plus two separate protocol panels) in PDF, SVG and PNG, a LaTeX
workflow table, and workloads.csv. No database or network is needed after
installation. The main and sensitivity inputs both come from this round.

## 2. Check the applications against PostgreSQL

Tested on Linux x86-64 with free-threaded CPython 3.14.6, PostgreSQL 18.6,
Node 18.20.8 and npm 10. Use a normal user, a clean checkout outside other
Jac projects and a local filesystem. Allow loopback connections and at least
2 GiB of scratch space. The first invocation builds a compiler cache.
Use the PostgreSQL server binaries, including initdb and pg_ctl.

```sh
unset PYTHONPATH JAC_DB_URL JAC_ACCESS_POLICY JAC_BIND_LOGIN_ROOT VW_DIAG_BOUND_LOGIN
export PG_BIN="$(pg_config --bindir)"
export XDG_CACHE_HOME="$PWD/.build/cache"
python3.14t -I -m venv --without-pip .venv-ft
.venv-ft/bin/python -I -B scripts/install.py
.venv-ft/bin/python -I -B scripts/runtime.py --mode adaptive-wait
.venv-ft/bin/python -I -B scripts/catalog.py
.venv-ft/bin/python -I -B -m unittest discover -s jac/tests/runtimelib -p 'test_ttg_*.py'
.venv-ft/bin/python -I -B scripts/smoke.py
npm ci --prefix baselines --ignore-scripts
node scripts/check_apps.js
.venv-ft/bin/python -I -B scripts/matrix.py --apps daytrader
```

Set PG_BIN directly if pg_config is absent. The venv links this checkout's
Jac sources. It needs no PyPI distribution of Jac. Recreate it if you move
the checkout. The smoke test checks 14 SQL cases in a rolled-back transaction.
The matrix runner compares the resolved Jac settings with the recorded
experiment profile and verifies an entire workflow in each selected Jac mode.
Selecting Off also runs Sequelize, Reformulator and the DBridge reproduction
against the same seeded graph. Use the full matrix to check all 147 combinations.

```sh
.venv-ft/bin/python -I -B scripts/matrix.py
```

Logs and checks.jsonl go to a fresh directory printed on startup. To inspect
one mode, add e.g. `--apps openmrs_concept_set --modes base-wait`.

### Choose a Jac mode

The matrix selects a [profile](experiments/modes) and its matching runtime
hooks together. For example, the Adaptive profile contains just

```toml
[run]
visitweave = "adaptive"
```

| Matrix CLI mode | TOML selector | Behavior |
|---|---|---|
| `off` | `off` | Native Jac reads |
| `base-wait` | `base` | SQL blocks with the wait point |
| `adaptive-wait` | `adaptive` | SQL regions with learned counts |
| `adaptive-one-wait` | `assume_one` | SQL regions with a constant count of one |

Use one selector per process. Do not mix it with individual prefetch settings.
Use the matrix CLI for the complete evaluation environment, including the
post4 and Atlas hooks. A TOML selector alone does not install those hooks.

To check the recorded results of a complete local matrix, substitute its
printed directory for RUN below. If you split the run by mode, pass all
four directories to the same command.

```sh
python3 -B scripts/collect_checks.py RUN --output out/local-checks.json
```

Each case initializes an isolated loopback PostgreSQL cluster with a random
password and stops it on exit. The comparison covers the selected component,
business outputs, logical state and RW resets. Read [the validation notes](docs/STATUS.md)
for scope, diagnostics and limitations.

## 3. Rebuild a database

Preview the paper population offline or build a small persistent database
on PostgreSQL 18.6. The build requires the Node dependencies above and a
dedicated role with CREATEDB. Set PGHOST, PGPORT, PGUSER and a password
file as described in the [database guide](docs/DATABASES.md).

```sh
python3 -B scripts/database.py plan jdrive --scale paper
python3 -B scripts/database.py build jdrive
python3 -B scripts/database.py verify jdrive
```

The default `quick` scale keeps the entire selected graph and adds two
background copies. Pass `--scale paper` to build and verify the recorded
population. Existing database names are never overwritten. To check business
outputs on a disposable rebuilt graph, run the following after step 2.

```sh
.venv-ft/bin/python -I -B scripts/matrix.py --rebuilt --apps daytrader
```

## 4. Study the full experiment

* [System source and runtime composition](docs/PROVENANCE.md)
* [Paper crosswalk, statistics and execution protocol](docs/PAPER.md)
* [Per-application source identities](docs/workload-sources.csv) and [check receipts](docs/checks.json)
* [Application inputs](workloads/), [generators](datasets/), [JS programs](baselines/)
* [Frozen DBridge rules](experiments/dbridge/frozen-v1/RULES-zh.md)
* [Jac license](jac/LICENSE) and upstream notices in the relevant workloads

The archived measurements cover 19 large databases. The local harness
checks behavior on selected components. Reproducing the original two-host
timings from newly restored images still requires infrastructure outside
this checkout. See [release limits](docs/STATUS.md).
