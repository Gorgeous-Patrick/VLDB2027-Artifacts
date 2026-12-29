"""Audit the workload and rewrite columns for Tables 2 and 3."""

import csv
import json
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUND = ROOT / "evidence/2026-12-28-full"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    if not __debug__:
        raise SystemExit("Assertions are required.")
    sizes = list(csv.DictReader((ROUND / "workloads.csv").read_text().splitlines()))
    inputs = list(
        csv.DictReader((ROOT / "docs/workload-sources.csv").read_text().splitlines())
    )
    assert (
        len(inputs) == len(sizes) == 21 and len({r["database_id"] for r in sizes}) == 19
    )
    assert len({r["app"] for r in inputs}) == 21
    programs = json.loads((ROUND / "dbridge/programs.json").read_text())
    rows = []
    for case, source in zip(sizes, inputs):
        app = case["app"]
        w = ROOT / "workloads" / app
        b = ROOT / "baselines" / app
        assert app == source["app"]
        assert len(json.loads((w / "operations.json").read_bytes())) == int(
            source["operations"]
        )
        assert sha(w / "server.jac") == source["server_sha256"]
        fixture = w / "dataset/fixture.json"
        assert sha(fixture) == source["fixture_sha256"]
        graph = json.loads(fixture.read_bytes())
        assert len(graph["nodes"]) == int(case["selected_nodes"])
        for name in ("sequelize", "reformulator", "dbridge"):
            assert sha(b / name / "business.js") == source[name + "_sha256"]
        changed = {
            arm: source["sequelize_sha256"] != source[arm + "_sha256"]
            for arm in ("reformulator", "dbridge")
        }
        assert changed["dbridge"] == (programs[app]["decision"] != "unchanged")
        rows.append(
            {
                **case,
                "operations": source["operations"],
                **changed,
                "dbridge_rule": programs[app]["decision"],
            }
        )
    assert [sum(r[k] for r in rows) for k in ("reformulator", "dbridge")] == [13, 16]
    return rows


def export(out):
    rows = build()
    with (out / "workloads.csv").open("x") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
