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
