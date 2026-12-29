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

## 2. Run a two-host experiment

Use a dedicated PostgreSQL 18.6 host and a separate Linux application host.
Only the application host needs the checkout. The [two-host guide](docs/TWO-HOST.md)
covers database access, installation, measurement and troubleshooting. The
application host uses SSH to restart only the dedicated, explicitly marked
PostgreSQL instance. Database traffic goes directly over TCP.

After setup, run these commands on the application host from the repository root.

```sh
python3 -B run.py prepare --app daytrader
python3 -B run.py quick --app daytrader --metric both --output out/first
python3 -B scripts/check_receipts.py out/first
python3 -B run.py plot out/first
```

Look for `complete.json`, `summary.csv`, `protocol.svg` and `http.svg` in
`out/first`. A quick run uses the complete business requests with two
additional background components. The launcher checks existing images or
builds missing ones. Each app uses a disposable copy on the database host.

## 3. Run at paper scale

```sh
python3 -B run.py main --all --output out/main
python3 -B run.py plot out/main
python3 -B run.py supplemental --all --primary out/main --output out/sensitivity
python3 -B run.py plot out/sensitivity
```

Reserve space for the [database populations](docs/DATABASES.md), a working
copy and WAL. Check [measurement differences](docs/TWO-HOST.md#measurement-boundaries)
before comparing new results with the paper. The live runner measures protocol
time and exchanges, then runs a separate native Jac HTTP campaign. Each
cell uses the original login, JWT, service and measurement client. The archived replay also covers
graph counts, prediction and utilization.

## 4. Study the full experiment

* [System source and runtime composition](docs/PROVENANCE.md)
* [Paper crosswalk, statistics and execution protocol](docs/PAPER.md)
* [Per-application source identities](docs/workload-sources.csv) and [check receipts](docs/checks.json)
* [Application inputs](workloads/), [generators](datasets/), [JS programs](baselines/)
* [Frozen DBridge rules](experiments/dbridge/frozen-v1/RULES-zh.md)
* [Jac license](jac/LICENSE) and upstream notices in the relevant workloads
