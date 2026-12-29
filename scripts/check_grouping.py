"""Offline regression only. Recompile each plan and replay the archived access sequence."""

import sys
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import diagnostics
from observers.replay_groups import replay


def main():
    import jaclang

    root = HERE.parent
    assert __debug__ and Path(jaclang.__file__).resolve().parent == root / "jac/jaclang"
    evidence = root / "evidence/2026-12-28-full/graph-counts"
    seen = set()
    with (
        gzip.open(evidence / "input.jsonl.gz", "rt") as records,
        gzip.open(evidence / "assignments.jsonl.gz", "rt") as assignments,
    ):
        for record, reference in zip(
            map(json.loads, records), map(json.loads, assignments), strict=True
        ):
            app = record["app"]
            assert app == reference["app"] and app not in seen
            seen.add(app)
            original = replay(record)
            record["plan"] = diagnostics.catalog(
                record["events"], root / "workloads" / app
            )
            measured = replay(record)
            assert (
                original == measured
                and json.loads(json.dumps(measured[1])) == reference["groups"]
            ), app
            print(app, measured[0]["accesses"], "group assignments checked")
    assert len(seen) == 21


if __name__ == "__main__":
    main()
