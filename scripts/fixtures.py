"""Regenerate selected components. The synthetic UUIDs are for offline oracle checks only."""

import csv
from importlib import import_module
import json
from pathlib import Path
import sys
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from datasets import jdrive
from datasets.deep.catalog import CATALOG


def build(app):
    if app == "jdrive":
        return jdrive.jdrive_fixture(), jdrive.jdrive_expected
    if app in ("contao_navigation", "typo3_menu"):
        port = import_module(f"datasets.{app}.fixture")
        return port.adapter(
            scale="departments" if app == "contao_navigation" else "moderate"
        ).fixture, port.reference
    suite = "deep" if app in CATALOG else app
    maker = import_module(f"datasets.{suite}.fixtures").make_fixture
    oracle = import_module(f"datasets.{suite}.oracle").reference
    if suite == "deep":
        return maker(app, "larger", 42), oracle
    return maker("holdings100" if app == "daytrader" else "larger", 42), oracle


def verify(row):
    app = row["app"]
    src = ROOT / "workloads" / app
    fixture, oracle = build(row["database_id"])
    actual = json.loads((src / "dataset/fixture.json").read_text())
    assert fixture == actual, (app, "fixture")
    operations = json.loads((src / "operations.json").read_text())
    if app in ("contao_navigation", "typo3_menu"):
        from_port = import_module(f"datasets.{app}.fixture")
        assert operations == from_port.operations(
            "departments" if app == "contao_navigation" else "moderate"
        )
    mapping = {n["id"]: UUID(int=i).hex for i, n in enumerate(fixture["nodes"], 1)}
    if app in ("jdrive_rw", "openfga_rw"):
        if app == "jdrive_rw":
            key, field, value = "folder:1", "trashed", True
            read = lambda: oracle(fixture, mapping)["reports"][0]["entries"]
        else:
            (key,) = [
                n["id"]
                for n in fixture["nodes"]
                if n["type"] == "DirectGrant"
                and n["fields"]["subject"] == "bob"
                and n["fields"]["not_before"] <= 100 < n["fields"]["expires"]
            ]
            field, value = "expires", 50
            read = lambda: oracle(fixture, operations[0])
        before = read()
        next(n for n in fixture["nodes"] if n["id"] == key)["fields"][field] = value
        after = read()
        assert before != after
        print(app, "offline mutation oracle", key)
        return
    if app == "jdrive":
        result = oracle(fixture, mapping)
        assert len(result["reports"][0]["entries"]) == result["unique_folder_origins"]
        return
    if app == "daytrader":
        output = oracle(fixture)
    elif app in CATALOG:
        output = [dict(operation=o, report=oracle(fixture, o)) for o in operations]
    else:
        output = {o["op_id"]: oracle(fixture, o) for o in operations}
    assert json.loads(json.dumps(output)) == json.loads(
        (src / "expected.json").read_text()
    ), (app, "oracle")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with (ROOT / "evidence/2026-12-28-full/workloads.csv").open() as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        verify(row)
    print("Verified", len(rows), "workload fixtures.")
