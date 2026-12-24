# VisitWeave

VisitWeave fuses dependent database reads in Jac traversals and prefetches
across conditional continuations. This initial local snapshot contains the
December 23 measurements and their offline evaluation pipeline.

## Replay the archived evaluation

From the repository root, use Python 3.12 and run

    python3 scripts/verify.py
    python3 -m venv .venv
    .venv/bin/python -m pip install -r scripts/requirements.txt
    .venv/bin/python scripts/replay.py

After dependency installation the replay runs offline, without PostgreSQL.
It writes six figures in PDF, SVG and PNG and the workflow table in LaTeX
to out/. See [the data guide](results/README.md) for the measurement units,
trial populations, inclusion rules and archive boundaries.

## Local functionality checks

Use Linux x86-64, free-threaded CPython 3.14 (tested with 3.14.6t), Node
18.20.8 and PostgreSQL 18.6. Keep plotting in the separate Python 3.12
environment. The Jac environment needs no third-party Python packages for
these checks. Run all commands from a clean checkout root. Use a directory
without a parent Jac project. Do not set PYTHONPATH or enable user plugins.

    python3.14t -I -m venv --without-pip .venv-ft
    export XDG_CACHE_HOME="$PWD/.build/cache"
    .venv-ft/bin/python -I -B scripts/install.py
    .venv-ft/bin/python -I -B scripts/runtime.py
    .venv-ft/bin/python -I -B scripts/catalog.py daytrader
    .venv-ft/bin/python -I -B scripts/catalog.py
    .venv-ft/bin/python -I -B -m unittest discover -s jac/tests/runtimelib -p 'test_ttg_*.py'
    python3 -I scripts/fixtures.py
    node scripts/check_apps.js
    sha256sum -c docs/inputs.sha256 --quiet

The runtime loader checks the resolved module paths and overlay installation.
The catalog lists each requested application walker and its traversal walker
when they differ. A wrapper can have zero blocks. Compare static templates
with the archived dynamic observations only after accounting for calls,
workflow operations and singleton groups. The fixture test regenerates the
selected components at seed 42. It compares 18 saved read-only references,
checks JDrive traversal cardinality and checks the two before/after oracles
offline. The Node check validates syntax and local imports in both arms.
To install the JS libraries independently use `npm ci --prefix baselines --ignore-scripts`.

For a database check install the server binaries including initdb and pg_ctl.
On a host with PostgreSQL 18 available, select its bin directory explicitly.
The test requires an unprivileged account with permission to listen on
loopback. It ignores existing database URLs, initializes an isolated cluster,
runs compiled queries over temporary tables, rolls back, and stops its server.

    export PG_BIN=/usr/lib/postgresql/18/bin
    .venv-ft/bin/python -I -B scripts/smoke.py

Expect 14 checks and a new out/postgres-*.json receipt. No shared server or
existing database is needed. Leave room for compiler caches and the temporary
cluster. These checks exercise compiler plans, predictions, waiting and SQL
semantics separately. They do not run the full HTTP measurement harness.

## Navigation

* [Source and experiment provenance](docs/PROVENANCE.md)
* [Paper evaluation map](docs/PAPER.md)
* [Release status and outstanding work](docs/STATUS.md)
* [Jac license](jac/LICENSE)

The full multi-host deployment is not yet packaged. This local snapshot is
suitable for offline evaluation and the scoped checks above.
