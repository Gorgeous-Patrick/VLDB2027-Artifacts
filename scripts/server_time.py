"""Match business Ready boundaries to PostgreSQL durations after process shutdown."""

from collections import defaultdict, Counter
import gzip, hashlib, json, re, shlex, subprocess, sys
from pathlib import Path
from observers.pg_records import fingerprint
from observers import (
    combined_shapes,
    classification_extension,
    exchange_rules,
    rw_shapes,
)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "overlay"))
VIEWS = json.loads((HERE / "observers/view_categories.json").read_bytes())
VIEWS.update(
    vw_menu_child={"category": "combined"}, vw_menu_page={"category": "payload"}
)
LATERAL = {
    canonical_sql
    for path in (HERE.parent / "baselines").glob("*/dbridge/business.js")
    for part in path.read_text().split("query(`")[1:]
    if "LEFT JOIN LATERAL"
    in (
        canonical_sql := " ".join(part.split("`")[0].split())
        .replace(":origin", "'?'")
        .replace(":actor", "'?'")
    )
}


def original(sql, views):
    return classification_extension.classify_exchange(
        sql,
        views,
        legacy_classifier=exchange_rules.legacy,
        statement_classifier=exchange_rules.classify_statement,
    )


classify = combined_shapes.wrap(original)


def canonical(sql):
    return re.sub(r"\s+", " ", re.sub(r"'(?:''|[^'])*'", "'?'", sql)).strip()


def category(sql):
    from shape import MAPSQL

    key = hashlib.sha256(json.dumps(sql).encode()).hexdigest()
    if len(sql) == 1 and (
        sql[0] in LATERAL
        or sql[0].startswith(
            'SELECT DISTINCT("parent_id") AS "parent_id" FROM "vw_menu_child" AS "Child" WHERE '
        )
    ):
        return "combined"
    if key in rw_shapes.RW:
        return rw_shapes.RW[key][0]
    if sql in (
        [canonical("SELECT " + MAPSQL)],
        [canonical("SELECT pg_export_snapshot(), " + MAPSQL)],
    ):
        return "control"
    writes = [
        s
        for s in sql
        if re.match(r'^(?:INSERT INTO|UPDATE|DELETE FROM) "?anchors"?\b', s, re.I)
    ]
    try:
        if writes:
            rest = [s for s in sql if s not in writes]
            if rest:
                classify(rest, VIEWS)
            return "write"
        if (
            len(sql) == 6
            and combined_shapes.entry_shape(sql[-1])
            and all(classify([s], VIEWS)[0] == "control" for s in sql[:-1])
        ):
            return "combined"
        return classify(sql, VIEWS)[0]
    except (ValueError, AssertionError):
        return "unknown"


def wire(rid, pid, start, bg, sql, status):
    assert pid and len(sql) == len(status) > 0
    return dict(
        request=rid,
        pid=int(pid),
        start=int(start),
        background=bg,
        sql=[canonical(s) for s in sql],
        hashes=[fingerprint(s) for s in sql],
        statuses=status,
    )


def save_wire(items):
    with gzip.open("wire.jsonl.gz", "wt", compresslevel=2) as f:
        for e in sorted(items, key=lambda e: e["start"]):
            print(json.dumps(e), file=f)


def jac_wire(units, statements, ids, resets):
    # One pooled PG connection can run a reset and then a measured request.
    # Match the entire wire stream before excluding the setup operations.
    pids = {
        u["backend_pid"] for u in units if u["identity"].get("origin_request_id") in ids
    }
    grouped = defaultdict(list)
    for s in statements:
        grouped[id(s["identity"])].append(s)
    # The scalar transport can replace the driver's named template with
    # rendered simple-query SQL. Read the post-render event, never guess it.
    sent = defaultdict(list)
    for path in Path.cwd().glob("server-2-process-*.events.jsonl"):
        with path.open() as stream:
            for e in map(json.loads, stream):
                if (
                    e["kind"] == "db_protocol_exchange"
                    and e["send_ns"] is not None
                    and e["backend_pid"] in pids
                ):
                    sent[e["backend_pid"]].append(e)
    for stream in sent.values():
        stream.sort(key=lambda e: e["send_ns"], reverse=True)

    def items():
        for u in sorted(units, key=lambda v: v["start"]):
            i = u["identity"]
            rid = i.get("origin_request_id")
            if u["backend_pid"] not in pids:
                continue
            assert str(i["server_generation"]) == "2" and (
                rid in ids or rid in resets or rid is None
            ), rid
            rows = grouped.pop(id(i))
            e = sent[u["backend_pid"]].pop()
            assert (
                e["origin_request_id"] == rid
                and len(e["sqls"]) == len(rows)
                and e["batch"] == (u["kind"] == "batch")
            )
            sql = [s["sql"] for s in rows] if e["batch"] else e["sqls"]
            yield wire(
                rid if rid in ids else None,
                u["backend_pid"],
                u["start"],
                i["role"] == "background_prefetch",
                sql,
                [s["status"] for s in rows],
            )
        assert not any(sent.values())

    save_wire(items())


def js_wire(requests):
    save_wire(
        wire(
            r["request_id"],
            e["backend_pid"],
            e["send_ns"],
            False,
            e["sqls"],
            ["completed"] * len(e["sqls"]),
        )
        for r in requests
        for e in r["server_record"]["protocol_exchanges"]
    )


def read_server(control, db, path, pids):
    log = json.loads((path / "restart.jsonl").read_bytes())["log"]
    args = [
        "env",
        "VW_BACKENDS=" + " ".join(str(int(p)) for p in sorted(pids)),
        "python3",
        "-",
        control["pgdata"],
        db,
        log,
    ]
    result = path / "server.jsonl.gz"
    with result.open("xb") as stream:
        subprocess.run(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
                control["ssh"],
                shlex.join(args),
            ],
            input=(HERE / "observers/pg_records.py").read_bytes(),
            stdout=stream,
            check=True,
            timeout=300,
        )
    return result


def join(path, rows, control=None, db=None):
    with gzip.open(path / "wire.jsonl.gz", "rt") as f:
        events = list(map(json.loads, f))
    pids = {e["pid"] for e in events}
    target = (
        read_server(control, db, path, pids) if control else path / "server.jsonl.gz"
    )
    server = defaultdict(list)
    with gzip.open(target, "rt") as f:
        for r in map(json.loads, f):
            assert r["ordinal"] == len(server[r["pid"]])
            server[r["pid"]].append(r)
    assert set(server) == pids
    seen = Counter()
    by_request = defaultdict(list)
    classes = {}
    for e in events:
        pid = e["pid"]
        elapsed = 0
        missing = 0
        for h, status in zip(e["hashes"], e["statuses"], strict=True):
            if status == "skipped":
                continue
            idx = seen[pid]
            seen[pid] += 1
            rec = server[pid][idx]
            assert rec["signature"] == h and rec["status"] == status, (
                pid,
                idx,
                rec["status"],
                status,
                e["sql"][0][:90],
            )
            if rec["ms"] is None:
                missing += 1
            else:
                elapsed += rec["ms"]
        if e["request"] is None:
            continue
        k = tuple(e["sql"])
        if k not in classes:
            classes[k] = category(list(k))
        by_request[e["request"]].append((elapsed, missing, classes[k], e["background"]))
    assert seen == Counter({p: len(v) for p, v in server.items()}), (
        seen,
        {p: len(v) for p, v in server.items()},
    )
    for w in rows:
        group = []
        for q in w["requests"]:
            events = by_request.pop(q["request_id"])
            assert len(events) == q["exchanges"]
            group.extend(events)
        assert len(group) == len(w["events"]) and sum(x[3] for x in group) == sum(
            e[2] for e in w["events"]
        )
        missing = sum(x[1] for x in group)
        w.update(
            server_ms=None if missing else sum(x[0] for x in group),
            missing_durations=missing,
            categories=dict(Counter(x[2] for x in group)),
        )
    assert not by_request
    return rows
