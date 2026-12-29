"""Offline regression checks for full two-host runs. No live services."""

import sys, unittest, io, gzip, json, tempfile
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from server_time import wire, join, category
from observers.pg_records import postgres_records
from fold_live import usage
from trial import summarize


class TestLive(unittest.TestCase):
    def test_dispatch_without_services(self):
        """Cover every scheduling branch without writing observations."""
        from contextlib import nullcontext
        from types import SimpleNamespace
        from unittest.mock import patch

        for action, expected in (("main", 1002), ("supplemental", 384)):
            fresh = set()
            references = set()

            def measure(task, study, point, jobs, *args):
                for layer, rep, mode, phases in jobs:
                    key = (task["app"], study, point, layer, rep, mode)
                    self.assertNotIn(key, fresh)
                    fresh.add(key)

            def reuse(out, primary, app, study, point, jobs):
                for layer, rep, mode, phases in jobs:
                    target = run.alias_for(app, mode)
                    if study == "main" or target != mode:
                        if study != "main":
                            self.assertIn(
                                (app, study, point, layer, rep, target), fresh
                            )
                        references.add((app, study, point, layer, rep, mode))

            args = SimpleNamespace(
                action=action,
                study="main",
                study_selected=False,
                scale="paper",
                primary=None,
                metric=None,
                app=None,
                modes=None,
            )
            with (
                tempfile.TemporaryDirectory() as d,
                patch.multiple(
                    run,
                    preflight=lambda *x: None,
                    prepare=lambda *x: None,
                    trial_database=lambda *x: nullcontext(),
                    seed_rows=lambda *x: ([], {}),
                    workload=lambda a, *x: dict(app=a),
                    measure=measure,
                    reuse=reuse,
                ),
                patch("fold_live.fold"),
                patch("check_receipts.check", return_value={}),
            ):
                run.execute(args, Path(d), {"VW_CLUSTER": "test"})
            self.assertEqual(len(fresh), expected)
            self.assertEqual(len(references), 102 if action == "supplemental" else 0)
            self.assertFalse(fresh & references)

    def test_reused_observers(self):
        import hashlib

        root = Path(__file__).resolve().parent / "observers"
        refs = json.loads((root / "sources.json").read_text())
        self.assertEqual(len(refs), 20)
        for path, ref in refs.items():
            self.assertEqual(
                hashlib.sha256((root / path).read_bytes()).hexdigest(),
                ref["sha256"],
                path,
            )

    def test_matrix(self):
        plan = list(run.schedule("main", run.MODES, "all"))
        cells = [
            (app, k, r, m)
            for app in run.APPS
            for k, r, m, p in plan
            if k != "prediction" or app in run.PRED
        ]
        self.assertEqual(len(set(cells)), 1002)
        self.assertEqual(
            Counter(c[1] for c in cells),
            dict(protocol=441, http=252, counts=42, prediction=15, utilization=252),
        )
        for k, r, m, p in plan:
            self.assertEqual(
                p,
                ["evaluation"]
                if k == "counts"
                else ["cold"] + ["warmup"] * 2 + ["evaluation"] * 8,
            )
            if k == "prediction":
                self.assertEqual(m, "adaptive")
        jobs = list(
            run.schedule(
                "supplemental", [m for m in run.MODES if m != "base"], "protocol"
            )
        )
        self.assertEqual(len(jobs) * 9 * len(run.GENERATORS), 486)
        self.assertEqual(
            8
            * sum(
                run.alias_for(app, m) == m
                for app in run.GENERATORS
                for _, _, m, _ in jobs
            ),
            384,
        )

    def test_usage(self):
        def row(unit):
            return dict(
                unit=unit,
                phase="evaluation",
                complete=True,
                unknown_reasons=[],
                observed_counts=dict(P=7, D=6, intersection=5, U=4, P_minus_U=3),
            )

        d = dict(workflows=[row("relationship"), row("payload")])
        a, b = usage(d, {}, 1, [])
        self.assertEqual(
            (a["accuracy"], a["coverage"], a["effective"], a["overfetch_fraction"]),
            (5 / 7, 5 / 6, 4 / 6, 3 / 7),
        )
        d["workflows"][0]["complete"] = False
        self.assertIsNone(next(usage(d, {}, 1, []))["accuracy"])

    def test_postgres(self):
        text = "".join(
            f"VW|time|110|test|LOG:  duration: {ms}.00 ms  {op} <unnamed>: SELECT $1\n"
            for ms, op in enumerate(["parse", "bind", "execute"], 1)
        )
        servers, _ = postgres_records(io.StringIO(text))
        self.assertEqual(servers[110][0]["ms"], 6)
        with self.assertRaises(ValueError):
            postgres_records(
                io.StringIO(
                    text.replace("bind <unnamed>: SELECT", "bind <unnamed>: DELETE")
                )
            )

    def test_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            events = [
                wire(None, 8, 1, False, ["BEGIN"], ["completed"]),
                wire("r", 8, 2, False, ["COMMIT"], ["completed"]),
            ]
            with (
                gzip.open(p / "wire.jsonl.gz", "wt") as f,
                gzip.open(p / "server.jsonl.gz", "wt") as g,
            ):
                for i, e in enumerate(events):
                    print(json.dumps(e), file=f)
                    print(
                        json.dumps(
                            dict(
                                pid=8,
                                ordinal=i,
                                signature=e["hashes"][0],
                                ms=i + 1,
                                status="completed",
                            )
                        ),
                        file=g,
                    )
            w = dict(
                phase="evaluation",
                http_ns=0,
                requests=[dict(request_id="r", exchanges=1, statement_slots=1)],
                events=[[0, 10, False]],
            )
            self.assertEqual(summarize(join(p, [w]), "protocol")["server_ms"], 2)
            events[1]["hashes"] = events[0]["hashes"]
            with gzip.open(p / "wire.jsonl.gz", "wt") as f:
                for e in events:
                    print(json.dumps(e), file=f)
            with self.assertRaises(AssertionError):
                join(p, [w])
            self.assertEqual(category(["SELECT undocumented_shape()"]), "unknown")


if __name__ == "__main__":
    unittest.main()
