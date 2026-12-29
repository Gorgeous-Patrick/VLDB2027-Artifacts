"""Independently check completed live process records, including the HTTP and PG lifecycle."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from trial import JAC, summarize, alias_for


def lines(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)


def check(directory, *, before_seal=False):
    assert __debug__ and (
        before_seal or json.loads((directory / "complete.json").read_bytes())["passed"]
    )
    plan = json.loads((directory / "plan.json").read_bytes())
    assert plan["restart"]
    aliases = {}
    if (directory / "reuse.jsonl").exists():
        for a in lines(directory / "reuse.jsonl"):
            key = (a["app"], a["study"], str(a["point"]), str(a["repeat"]), a["mode"])
            assert key not in aliases and a["evaluations"] == [3, 4, 5]
            assert a["source_mode"] == alias_for(a["app"], a["mode"])
            assert a["study"] == "main" or a["source_mode"] != a["mode"]
            aliases[key] = a
    from fold_live import fold

    diagnostics = fold(directory, True)
    from diagnostics import KINDS, PRED

    diagnostic_business = 0
    for app in plan["apps"]:
        for layer, rep, mode, phases in plan["jobs"]:
            if layer not in KINDS or layer == "prediction" and app not in PRED:
                continue
            cell = directory / f"{app}-main-main-{layer}-{rep}-{mode}"
            requests = list(lines(cell / "http-raw.jsonl"))
            assert requests[0]["path"] == "/user/login"
            for r in requests:
                assert (
                    r["http_status"] == 200 and r["post_response_drain"]["pending"] == 0
                )
                if r["path"] == "/user/login":
                    continue
                ref = r["raw_response"]
                assert (
                    sha256((cell / ref["path"]).read_bytes()).hexdigest()
                    == ref["sha256"]
                )
                if r["phase"] != "reset":
                    assert r["server_generation"] == 2
                    diagnostic_business += 1
    count = business = 0
    seen = set()
    from contextlib import nullcontext

    file = directory / "processes.csv"
    with file.open() if file.exists() else nullcontext([]) as f:
        for r in csv.DictReader(f):
            app, study, point, metric, rep, mode = (
                r[k] for k in ("app", "study", "point", "metric", "repeat", "mode")
            )
            name = f"{app}-{study}-{point}-{metric}-{rep}-{mode}"
            assert name not in seen
            seen.add(name)
            path = directory / name
            alias = aliases.pop((app, study, point, rep, mode), None)
            if alias:
                source = directory / alias["reference"]
                assert (
                    source.parent.name
                    == f"{app}-{study}-{point}-protocol-{rep}-{alias['source_mode']}"
                )
                assert sha256(source.read_bytes()).hexdigest() == alias["sha256"]
                rows = list(lines(source))[:6]
            else:
                count += 1
                pg = list(lines(path / "cluster.jsonl"))
                (restart,) = lines(path / "restart.jsonl")
                assert (
                    pg[0]["stage"] == "preverification"
                    and restart["stage"] == "business"
                )
                assert pg[0]["new_pid"] == restart["old_pid"] != restart["new_pid"]
                assert restart["log_min_duration_statement"] == (
                    0 if metric == "protocol" else -1
                )
                if metric == "protocol":
                    assert (
                        pg[1]["stage"] == "end_logging"
                        and pg[1]["old_pid"] == restart["new_pid"]
                    )
                proof = json.loads(
                    (
                        path / ("native-proof.json" if mode in JAC else "js-proof.json")
                    ).read_bytes()
                )
                post = json.loads((path / "post-proof.json").read_bytes())
                assert (
                    post["verified"]
                    and len(
                        {proof["login_pid"], proof["business_pid"], post["post_pid"]}
                    )
                    == 3
                )
                receipts = list(lines(path / "http-raw.jsonl"))
                assert (
                    receipts[0]["path"] == "/user/login"
                    and receipts[0]["server_generation"] == 1
                )
                native = {}
                for h in receipts:
                    assert (
                        h["http_status"] == 200
                        and h["post_response_drain"]["pending"] == 0
                    )
                    assert h["end_ns"] <= h["drain_start_ns"] <= h["drain_end_ns"]
                    if h["path"] == "/user/login":
                        assert h["input"] == h["output"] == "<private auth omitted>"
                    else:
                        ref = h["raw_response"]
                        assert (
                            sha256((path / ref["path"]).read_bytes()).hexdigest()
                            == ref["sha256"]
                        )
                        if h["phase"] != "reset":
                            assert h["server_generation"] == 2
                            native[h["request"]] = h
                rows = list(lines(path / "rows.jsonl"))
                assert proof["requests"] == sum(len(w["requests"]) for w in rows)
                business += proof["requests"]
                for w in rows:
                    if metric == "protocol":
                        assert sum(q["exchanges"] for q in w["requests"]) == len(
                            w["events"]
                        )
                    if metric == "http":
                        assert sum(q["http_ns"] for q in w["requests"]) == w["http_ns"]
                    for q in w["requests"]:
                        assert q["pending"] == 0
                        if mode in JAC:
                            h = native.pop(q["request_id"])
                            assert h["path"] == q["path"] and h["phase"] == (
                                "warmup" if w["phase"] == "warmup" else "workflow"
                            )
                            assert (
                                h["end_ns"] - h["start_ns"] == q["http_ns"]
                                and q["ready"] == q["exchanges"]
                            )
                        else:
                            assert (
                                sha256((path / q["body"]).read_bytes()).hexdigest()
                                == q["sha256"]
                            )
                assert not native
            if not alias and metric == "protocol" and "server_ms" in rows[0]:
                from server_time import join

                assert join(path, json.loads(json.dumps(rows))) == rows
            scheduled = [
                j[3] for j in plan["jobs"] if j[:3] == [metric, int(rep), mode]
            ]
            if not scheduled and plan["action"] == "supplemental" and study != "main":
                scheduled = [
                    j[3]
                    for j in plan["jobs"]
                    if j[:2] == [metric, int(rep)] and alias_for(app, j[2]) == mode
                ]
            (expected,) = scheduled
            assert [w["phase"] for w in rows] == expected
            for key, value in summarize(rows, metric).items():
                assert (float(r[key]) if r[key] else None) == value, (name, key)
    assert (seen or diagnostics) and not aliases
    from requests_vw import recipe_for

    expected = set()
    for app in plan["apps"]:
        for study in plan["studies"]:
            points = (
                [0, 1, 3]
                if study == "rtt"
                else recipe_for(app, study).get("sizes", ["main"])
                if study == "request"
                else ["main"]
            )
            for point in points:
                for metric, rep, mode, _ in plan["jobs"]:
                    if metric in KINDS:
                        continue
                    expected.add(f"{app}-{study}-{point}-{metric}-{rep}-{mode}")
    assert expected == seen, (sorted(expected - seen)[:3], sorted(seen - expected)[:3])
    print(
        diagnostics,
        "diagnostic cells,",
        diagnostic_business,
        "diagnostic business responses verified",
    )
    assert all(
        json.loads(p.read_bytes())["retired"] for p in directory.glob("vw_trial_*.json")
    )
    print(
        directory.name,
        len(seen),
        "rows,",
        count,
        "fresh timing cells,",
        business,
        "timed business responses verified",
    )
    return dict(
        diagnostics=diagnostics,
        timed=len(seen),
        timed_fresh=count,
        timed_reused=len(seen) - count,
        business_responses=business + diagnostic_business,
    )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit("python3 -B scripts/check_receipts.py RUN_DIRECTORY [...]")
    for arg in sys.argv[1:]:
        check(Path(arg))
