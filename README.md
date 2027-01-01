# VisitWeave

VisitWeave optimizes dependent PostgreSQL reads in Jac applications. A SQL block
groups reads that can be issued together. A SQL region can cross conditional
continuations. Adaptive estimates execution counts at runtime to decide how far to
prefetch. Assume One uses the same mechanism with a constant estimate.

This checkout reproduces the **January 1 evaluation**. The
[merged measurements](evidence/2027-01-01-visit-limit/README.md) replace
selected timings from the [December 28 archive](evidence/2026-12-28-full/README.md).
The repository includes the compiler and runtime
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

The last step needs a new output path. Expect Figures 4–7 in PDF, SVG and PNG,
Table 4 in LaTeX, and workloads.csv. Four additional plots expose the
individual protocol, prediction and utilization results. See the
[evaluation map](docs/PAPER.md) for filenames and reference checksums. No database or network is needed after
installation. The January retest covers six workloads in the main study and
OpenFGA in the sensitivity study. Figures 4 and 7 retain the December data.
Check the four manuscript PNGs and Table 4 on Linux with
`(cd out/replay && sha256sum -c ../../docs/paper-outputs.sha256)`.

## 2. Run a two-host experiment

Use a dedicated PostgreSQL 18.6 host and a separate Linux application host.
Only the application host needs the checkout. The [two-host guide](docs/TWO-HOST.md)
covers database access, installation, measurement and troubleshooting. The
application host uses SSH to restart only the dedicated, explicitly marked
PostgreSQL instance. Database traffic goes directly over TCP.

After setup, run these commands on the application host from the repository root.

```sh
python3 -B run.py prepare --app contao_navigation
python3 -B run.py quick --app contao_navigation --metric all --output out/first
python3 -B scripts/check_receipts.py out/first
python3 -B run.py plot out/first
```

Look for `complete.json`, `processes.csv`, `protocol.svg` and `http.svg` in
`out/first`. A quick run uses the complete business requests with two
additional background components. The launcher checks existing images or
builds missing ones. Each app uses a disposable copy on the database host.

## 3. Run the full study on two hosts

Follow the [two-host installation](docs/TWO-HOST.md) first. From the checkout
on the application host, install the plotting environment and use a fresh path.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python -B scripts/full.py --output out/round
```

The driver prepares the databases, runs all 21 workloads, verifies the
measurement records and runs all three sensitivity sweeps. It uses the bundled
Jac in the separate free-threaded environment. Expect 1,002 primary cells
and 486 sensitivity entries, including 102 documented references. Inspect
`out/round/complete.json` and `out/round/figures/`. Each experiment writes
new measurements under the output directory. Keep that directory private.

For individual stages, commands, counts and validation limits, see the
[live measurement guide](docs/TWO-HOST.md#full-run). Reserve space for
[database populations](docs/DATABASES.md), working copies, WAL, raw
responses and server logs before launching. Allow a long uninterrupted run.

## 4. Study the full experiment

* [System source and runtime composition](docs/PROVENANCE.md)
* [Paper crosswalk, statistics and execution protocol](docs/PAPER.md)
* [Per-application source identities](docs/workload-sources.csv) and [check receipts](docs/checks.json)
* [Application inputs](workloads/), [generators](datasets/), [JS programs](baselines/)
* [Frozen DBridge rules](experiments/dbridge/frozen-v1/RULES.md)
* [Jac license](jac/LICENSE) and upstream notices in the relevant workloads
