"""Offline invariants of the two-host controller. No PostgreSQL required."""

import csv
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
import database
from trial import union_ms
from requests_vw import workload, recipe_for, GENERATORS


class TestTypedSeed(unittest.TestCase):
    def test_erp_fixture_and_wire_types(self):
        app = "erpnext_cost_rollup"
        spec = database.plan(database.catalog()[app], "paper")
        self.assertEqual(spec["database"], "vw_erpnext_cost_rollup_typed_paper")
        # JSONB numeric equality cannot detect a lost decimal point.
        message = json.loads(database.encode_plan(spec))
        for key, copies in (("seed", 1), ("component", 1), ("samples", 2)):
            rows = json.loads(message[key])
            fields = [r["props"]["archetype"] for r in rows]
            for name, count in (("operating_cost", 255), ("quantity", 255), ("stock_qty", 634)):
                values = [f[name] for f in fields if name in f]
                self.assertEqual(len(values), count * copies)
                self.assertTrue(all(type(v) is float for v in values))
            self.assertTrue(all(type(f["position"]) is int for f in fields if "position" in f))



class TrialTests(unittest.TestCase):
    def test_plot_keeps_process_data_and_writes_only_charts(self):
        from trial_plot import plot_run

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "complete.json").write_text('{"passed":true}')
            data = (
                "app,study,point,metric,mode,protocol_ms,server_ms,exchanges\n"
                "jdrive,main,1,protocol,off,10,5,3\n"
                "jdrive,main,1,protocol,off,14,7,5\n"
            )
            (directory / "processes.csv").write_text(data)
            with patch("check_receipts.check") as check:
                plot_run(directory)
            check.assert_called_once_with(directory)
            self.assertEqual((directory / "processes.csv").read_text(), data)
            self.assertEqual(
                {p.name for p in directory.iterdir()},
                {"complete.json", "processes.csv", "protocol.svg", "server_ms.svg", "exchanges.svg"},
            )
            self.assertIn(">12.000</text>", (directory / "protocol.svg").read_text())

    def test_native_sources(self):
        base = Path(__file__).parent / "native"
        files = json.loads((base / "sources.json").read_bytes())
        self.assertEqual(
            set(files),
            {
                str(p.relative_to(base))
                for p in base.rglob("*")
                if p.suffix in (".py", ".js")
            },
        )
        for name, item in files.items():
            self.assertEqual(
                hashlib.sha256((base / name).read_bytes()).hexdigest(),
                item["sha256"],
                name,
            )
            if name not in (
                "compact_observer.py",
                "workflow.py",
                "ready.py",
                "js_client.py",
                "jac_side.py",
            ):
                self.assertEqual(item["sha256"], item["source_sha256"], name)

    def test_paper_references(self):
        self.assertEqual(run.alias_for("jdrive", "dbridge"), "sequelize")
        self.assertEqual(run.alias_for("openfga_check", "dbridge"), "sequelize")
        self.assertEqual(run.alias_for("openmrs_concept_set", "dbridge"), "dbridge")
        with tempfile.TemporaryDirectory() as d:
            primary = Path(d) / "primary"
            out = Path(d) / "supp"
            out.mkdir()
            source = primary / "jdrive-main-main-protocol-0-sequelize"
            source.mkdir(parents=True)
            (primary / "plan.json").write_text(
                json.dumps(dict(action="main", scale="paper", restart=True))
            )
            (primary / "complete.json").write_text(json.dumps(dict(passed=True)))
            phases = ["cold", "warmup", "warmup"] + ["evaluation"] * 8
            payload = "".join(
                json.dumps(
                    dict(phase=phase, http_ns=0, events=[[0, n * 1000000, False]])
                )
                + "\n"
                for n, phase in enumerate(phases)
            )
            (source / "rows.jsonl").write_text(payload)
            run.reuse(
                out,
                primary,
                "jdrive",
                "main",
                "main",
                [("protocol", 0, "dbridge", phases[:6])],
            )
            with (out / "processes.csv").open() as f:
                (row,) = csv.DictReader(f)
            self.assertEqual(float(row["protocol_ms"]), 4)
            self.assertEqual(
                json.loads((out / "reuse.jsonl").read_bytes())["source_mode"],
                "sequelize",
            )

    def test_guard(self):
        import pg_cycle

        with tempfile.TemporaryDirectory() as d:
            data = Path(d).resolve()
            (data / "postmaster.pid").write_text(f"1\n{data}\n111\n5432\n\n\n\nready\n")
            with self.assertRaises((AssertionError, FileNotFoundError)):
                pg_cycle.check(data, "5432")
            (data / "VISITWEAVE_DEDICATED").write_text(
                "allow exclusive restart on 1234"
            )
            with self.assertRaises(AssertionError):
                pg_cycle.check(data, "5432")
            if os.geteuid():
                (data / "VISITWEAVE_DEDICATED").write_text(
                    "allow exclusive restart on 5432"
                )
                self.assertEqual(pg_cycle.check(data, "5432"), 1)

    def test_overlap(self):
        # Third exchange is contained, fourth is disjoint.
        events = [(20, 40, True), (10, 30, False), (14, 18, True), (50, 60, False)]
        self.assertEqual(union_ms(events), 40 / 1e6)

    def test_schedule(self):
        cells = list(run.schedule("main", run.MODES, "both"))
        self.assertEqual(len(cells), 33)
        for metric, repeat, mode, phases in cells:
            self.assertEqual(phases.count("evaluation"), 8)
            self.assertEqual(phases[:3], ["cold", "warmup", "warmup"])
            self.assertIn(repeat, range(3))
            if metric == "http":
                self.assertIn(mode, run.JAC)
        modes = [m for m in run.MODES if m != "base"]
        self.assertEqual(len(list(run.schedule("supplemental", modes, "protocol"))), 18)

    def test_no_local_fallback(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            p = Path(d) / "config"
            p.write_text('host="127.0.0.1"\nport=5432\nuser="vwreview"')
            with self.assertRaises(ValueError):
                run.connection(p)
            p.write_text('host="192.0.2.20"\nport=5432\nuser="vwreview"')
            private = p.with_name("pgpass")
            private.write_text("192.0.2.20:5432:*:vwreview:example\n")
            os.environ["PGPASSFILE"] = str(private)
            private.chmod(0o644)
            with self.assertRaises(PermissionError):
                run.connection(p)
            private.chmod(0o600)
            self.assertEqual(run.connection(p)["PGHOST"], "192.0.2.20")

    def test_inputs(self):
        self.assertEqual(len(run.APPS), 21)
        self.assertEqual(
            sum(len(workload(a, "main", "main")["requests"]) for a in run.APPS), 62
        )
        for app in GENERATORS:
            actors = set()
            for point in recipe_for(app, "request")["sizes"]:
                task = workload(app, "request", str(point))
                actors.add(task["actor"])
                self.assertTrue(
                    all(row["expected"] is not None for row in task["requests"])
                )
            self.assertEqual(len(actors), 3)


if __name__ == "__main__":
    unittest.main()
