"""PostgreSQL duration parser from the scale study. Stream only per-PID SQL digests and timing evidence."""

from collections import Counter, defaultdict
import hashlib, json, math, os, re, sys, gzip
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value, name):
    require(
        type(value) in (int, float) and math.isfinite(value) and value >= 0,
        "Invalid nonnegative number: " + name,
    )
    return value


def signature(sql):
    sql = re.sub(r"(?<!:):[A-Za-z_][A-Za-z_0-9]*|\$[0-9]+", "?", sql)
    return re.sub(r"\s+", " ", sql).strip().rstrip(";")


def sql_hash(sql):
    return hashlib.sha256(sql.encode()).hexdigest()


def complete_sum(values):
    values = list(values)
    return None if any(value is None for value in values) else sum(values)


def postgres_records(stream, selected_pids=None):
    """Read streamed log messages, preserving server timestamps and line numbers."""
    bypid = defaultdict(list)
    current = None
    duration_pids = Counter()
    pending_errors = {}

    def finish(row):
        if row is None:
            return
        match = re.search(
            r"duration:\s+([0-9.]+) ms\s+"
            r"(?:(parse|bind|execute) [^:]+:|statement:)\s*(.*)",
            row["text"],
            re.S,
        )
        if match:
            duration_pids[row["pid"]] += 1
            if selected_pids is None or row["pid"] in selected_pids:
                bypid[row["pid"]].append(
                    dict(
                        ms=finite(float(match[1]), "server duration"),
                        kind=match[2] or "statement",
                        sql=match[3],
                        time=row["time"],
                        database=row["database"],
                        line=row["line"],
                    )
                )
        elif selected_pids is None or row["pid"] in selected_pids:
            error = re.match(r"ERROR:\s*(.*)", row["text"], re.S)
            statement = re.match(r"STATEMENT:\s*(.*)", row["text"], re.S)
            if error:
                require(row["pid"] not in pending_errors, "Unpaired PostgreSQL errors")
                pending_errors[row["pid"]] = dict(
                    message=error[1],
                    time=row["time"],
                    database=row["database"],
                    line=row["line"],
                )
            elif statement and row["pid"] in pending_errors:
                bypid[row["pid"]].append(
                    dict(
                        kind="error",
                        sql=statement[1],
                        ms=None,
                        time=row["time"],
                        database=row["database"],
                        line=row["line"],
                        error=pending_errors.pop(row["pid"]),
                    )
                )

    for number, line in enumerate(stream, 1):
        match = re.match(r"^VW\|([^|]+)\|(\d+)\|([^|]*)\|\s*(.*)$", line.rstrip("\n"))
        if match:
            finish(current)
            current = dict(
                time=match[1],
                pid=int(match[2]),
                database=match[3],
                text=match[4],
                line=number,
            )
        elif current is not None:
            current["text"] += "\n" + line.rstrip("\n")
    finish(current)
    require(not pending_errors, "PostgreSQL error lacks its exact STATEMENT record")
    grouped = {}
    for pid, records in bypid.items():
        completed, pending = [], []
        for row in records:
            if row["kind"] in ("parse", "bind"):
                pending.append(row)
            else:
                require(
                    all(
                        signature(item["sql"]) == signature(row["sql"])
                        for item in pending
                    ),
                    f"Backend {pid}: parse/bind SQL mismatch",
                )
                recorded = sum(x["ms"] for x in pending) + (
                    row["ms"] if row["ms"] is not None else 0
                )
                completed.append(
                    dict(
                        sql=row["sql"],
                        ms=None if row["kind"] == "error" else recorded,
                        recorded_ms=recorded,
                        status="error" if row["kind"] == "error" else "completed",
                        components=pending
                        if row["kind"] == "error"
                        else [*pending, row],
                        error=row.get("error"),
                    )
                )
                pending = []
        require(not pending, f"Backend {pid}: uncompleted server statement")
        grouped[pid] = completed
    return grouped, duration_pids


def fingerprint(sql):
    return sql_hash(signature(sql))


def export():
    data, db, log = sys.argv[1:]
    data = Path(data)
    assert (
        data.is_absolute()
        and data.resolve(strict=True) == data
        and data.stat().st_uid == os.geteuid() != 0
    )
    assert (data / "VISITWEAVE_DEDICATED").is_file()
    assert re.fullmatch("visitweave-[0-9a-f]{24}.log", log)
    path = data.parent / log
    assert path.resolve(strict=True) == path and path.stat().st_uid == os.geteuid()
    pids = set(map(int, os.environ["VW_BACKENDS"].split()))
    with path.open() as f:
        rows, _ = postgres_records(f, pids)
    assert pids == set(rows)
    with gzip.GzipFile(fileobj=sys.stdout.buffer, mode="wb", compresslevel=2) as stream:
        for pid, items in rows.items():
            for i, r in enumerate(items):
                parts = r["components"]
                assert all(c["database"] == db for c in parts)
                if r["error"]:
                    assert r["error"]["database"] == db
                event = dict(
                    pid=pid,
                    ordinal=i,
                    signature=fingerprint(r["sql"]),
                    ms=r["ms"],
                    status=r["status"],
                    components=[[c["kind"], c["ms"], c["line"]] for c in parts],
                )
                stream.write((json.dumps(event) + "\n").encode())


if __name__ == "__main__":
    export()
