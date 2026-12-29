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


def check(directory):
    assert (
        __debug__ and json.loads((directory / "complete.json").read_bytes())["passed"]
    )
    plan = json.loads((directory / "plan.json").read_bytes())
    assert plan["restart"]
    aliases = {}
    if (directory / "reuse.jsonl").exists():
        for a in lines(directory / "reuse.jsonl"):
            aliases[
                (a["app"], a["study"], str(a["point"]), str(a["repeat"]), a["mode"])
            ] = a
    count = business = 0
    seen = set()
    with (directory / "processes.csv").open() as f:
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
                assert float(r[key]) == value, (name, key)
    assert seen and not aliases
    assert all(
        json.loads(p.read_bytes())["retired"] for p in directory.glob("vw_trial_*.json")
    )
    print(
        directory.name,
        len(seen),
        "rows,",
        count,
        "fresh cells,",
        business,
        "business responses verified",
    )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit("python3 -B scripts/check_receipts.py RUN_DIRECTORY [...]")
    for arg in sys.argv[1:]:
        check(Path(arg))
