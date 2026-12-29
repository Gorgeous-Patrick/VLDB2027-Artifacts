"""Combine completed local correctness runs. Supply one or more matrix-* directories."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUND = ROOT / "evidence/2026-12-28-full"
MODES = ["off", "base-wait", "adaptive-wait", "adaptive-one-wait"]
ARMS = ["sequelize", "reformulator", "dbridge"]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def summarize(roots):
    apps = [
        r["app"]
        for r in csv.DictReader((ROUND / "workloads.csv").read_text().splitlines())
    ]
    assert len(apps) == len(set(apps)) == 21
    checked = {}
    for path in roots:
        for line in (path / "checks.jsonl").read_text().splitlines():
            row = json.loads(line)
            app, mode = row["app"], row["mode"]
            assert app in apps and mode in MODES and (app, mode) not in checked
            proof = row["proof"]
            assert (
                row["passed"]
                and row["exit"] == 0
                and proof["app"] == app
                and proof["mode"] == mode
            )
            ops = len(
                json.loads((ROOT / "workloads" / app / "operations.json").read_bytes())
            )
            assert ops == proof["operations"]
            if app.endswith("_rw"):
                assert "roots" not in proof
            else:
                assert proof["roots"] == {"pair": ops, "reset": ops}
            log = (path / f"{app}.{mode}.log").read_text().splitlines()
            assert f"PASS Jac {app} {mode} {ops}" in log and "server stopped" in log
            assert [line for line in log if line.startswith("PASS JS ")] == (
                [f"PASS JS {app} {arm} {ops}" for arm in ARMS] if mode == "off" else []
            )
            checked[app, mode] = proof
    assert len(checked) == 84
    return [checked[app, mode] for app in apps for mode in MODES]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = summarize(args.runs)
    with args.output.open("x") as out:
        json.dump(
            {
                "scope": "Selected components, local PostgreSQL, one workflow per arm",
                "inputs_sha256": digest(ROOT / "docs/inputs.sha256"),
                "runtime_sha256": digest(ROOT / "docs/runtime.sha256"),
                "js_checked_with_off": ARMS,
                "checks": rows,
            },
            out,
            indent=2,
        )
        out.write("\n")
    print(
        "Verified 21 x 7 workflows,",
        sum(r["operations"] * (4 if r["mode"] == "off" else 1) for r in rows),
        "business operations",
    )
