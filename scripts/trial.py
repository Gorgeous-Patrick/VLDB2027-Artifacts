"""Validate the remote endpoint, manage disposable databases and run isolated workers."""

import csv
from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
from cluster import cycle
from diagnostics import KINDS
import statistics
import subprocess
import sys
import tempfile
import tomllib

from database import catalog, database_name
from runtime import SELECTORS
from trial_route import route

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
JAC = {value: key for key, value in SELECTORS.items()}
MODES = ["sequelize", "reformulator", "dbridge", *JAC]
APPS = catalog()
OUT = ROOT / "out"
PYTHON = Path(os.environ.get("VW_PYTHON", ROOT / ".venv-ft/bin/python")).absolute()


def connection(path):
    """No implicit localhost, no credentials in config or command arguments."""
    config = tomllib.loads(path.read_text())
    control = config.pop("cluster", None)
    if control is not None:
        if set(control) != {"ssh", "pgdata", "pg_ctl"} or not re.fullmatch(
            r"[a-zA-Z0-9_][a-zA-Z0-9_@.-]*", control["ssh"]
        ):
            raise ValueError("Expected cluster.ssh, pgdata and pg_ctl")
        if not all(Path(control[k]).is_absolute() for k in ("pgdata", "pg_ctl")):
            raise ValueError("Use absolute paths on the dedicated database host")
    if set(config) != {"host", "user", "port"}:
        raise ValueError("Use host, port and user only. See experiment.example.toml")
    host = ipaddress.IPv4Address(config["host"])
    if host.is_loopback or host.is_unspecified or host.is_multicast:
        raise ValueError("Supply the remote database IPv4 address")
    user, port = config["user"], config["port"]
    if not re.fullmatch("[a-z_][a-z_0-9]*", user) or not 0 < port < 65536:
        raise ValueError("Invalid role or port")
    password = os.getenv("PGPASSWORD")
    if not password:
        pgpass = Path(os.getenv("PGPASSFILE", Path.home() / ".pgpass"))
        if pgpass.stat().st_mode & 0o077:
            raise PermissionError("Use chmod 600 on the password file")
        prefix = f"{host}:{port}:*:{user}:"
        password = next(
            (
                line[len(prefix) :]
                for line in pgpass.read_text().splitlines()
                if line.startswith(prefix)
            ),
            "",
        )
    if not re.fullmatch("[A-Za-z0-9._~-]+", password):
        raise ValueError(
            "Use a URL-safe PGPASSWORD or host:port:*:user:password in .pgpass"
        )
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PG", "JAC_", "VW_", "TTG_"))
    }
    env.update(PGHOST=str(host), PGUSER=user, PGPORT=str(port), PGPASSWORD=password)
    if control:
        env["VW_CLUSTER"] = json.dumps(dict(control, host=str(host), port=port))
    env["no_proxy"] = env["NO_PROXY"] = "127.0.0.1,localhost"
    return env


def admin(env, *args):
    return json.loads(
        subprocess.check_output(
            ["node", SCRIPTS / "db_admin.js", *args], env=env, timeout=1800
        )
    )


def prepare(app, scale, study, env, out):
    family = APPS[app]["database_id"]
    master = database_name(family, scale, study)
    info = admin(env, "inspect", master)
    action = "verify" if info["present"] else "build"
    print(action, master, info["client"], "->", info["server"], flush=True)
    receipt = subprocess.check_output(
        [
            sys.executable,
            "-B",
            SCRIPTS / "database.py",
            action,
            family,
            "--scale",
            scale,
            "--study",
            study,
        ],
        env=env,
        timeout=14400,
    )
    record = dict(connection=info, action=action, graph=json.loads(receipt))
    (out / (master + ".json")).write_text(json.dumps(record, indent=2))
    return master


def union_ms(events):
    end = elapsed = 0
    for start, stop, _ in sorted(events):
        assert stop >= start >= 0
        elapsed += max(0, stop - max(start, end))
        end = max(end, stop)
    return elapsed / 1e6


def archive_http(tmp, result):
    # The native client fsyncs each response before parsing and draining.
    # Relocate evidence after shutdown. Never export service configs or login bodies.
    source = Path(tmp) / "http-raw.jsonl"
    if not source.exists():
        return
    with source.open() as lines, (result / "http-raw.jsonl").open("x") as target:
        for line in lines:
            row = json.loads(line)
            for field in ("raw_response", "output"):
                ref = row.get(field)
                if isinstance(ref, dict) and "path" in ref:
                    body = Path(ref["path"])
                    assert body.parent == Path(tmp) and re.fullmatch(
                        r"response-body-\d+-\d+\.bin", body.name
                    )
                    if body.exists():
                        shutil.move(body, result / body.name)
                    ref["path"] = body.name
            print(json.dumps(row), file=target)


def run_cell(task, mode, metric, phases, db, env, result, credentials, state):
    jac = mode in JAC
    job = dict(task, mode=JAC.get(mode, mode), metric=metric, phases=phases)
    url = "postgresql://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/".format(**env) + db
    auth, secret = credentials
    job.update(verification=state, auth=auth, jwt_secret=secret)
    cmd = [PYTHON, "-I", "-B", SCRIPTS / "experiment_jac.py"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        try:
            with subprocess.Popen(
                cmd,
                env=dict(env, JAC_DB_URL=url, DATABASE_URL=url, PGDATABASE=db),
                cwd=tmp,
                stdin=subprocess.PIPE,
                start_new_session=True,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            ) as proc:
                try:
                    output, _ = proc.communicate(json.dumps(job), timeout=3600)
                except BaseException:
                    for sig, grace in [(signal.SIGTERM, 100), (signal.SIGKILL, 15)]:
                        try:
                            os.killpg(proc.pid, sig)
                        except ProcessLookupError:
                            break
                        try:
                            proc.communicate(timeout=grace)
                            break
                        except subprocess.TimeoutExpired:
                            pass
                    raise
            log = output.replace(env["PGPASSWORD"], "[redacted]")
            for text in (auth["password"], auth["username"], secret):
                log = log.replace(text, "[redacted]")
            (result / "worker.log").write_text(log)
            if proc.returncode:
                raise RuntimeError(
                    f"Worker failed ({proc.returncode}) in {result}\n" + log[-1150:]
                )
        finally:
            for name in (
                "rows.jsonl",
                "ledger.jsonl.gz",
                "diagnostic.json.gz",
                "wire.jsonl.gz",
                "*-proof.json",
                "e2e-overlay.json",
                "restart.jsonl",
                "js-response-*.bin",
                "js-stopped.json",
            ):
                for f in Path(tmp).glob(name):
                    shutil.move(f, result / f.name)
            archive_http(tmp, result)
    if metric in KINDS:
        assert json.loads((result / "post-proof.json").read_bytes())["verified"]
        assert all(
            (result / n).stat().st_size > 0
            for n in ("diagnostic.json.gz", "ledger.jsonl.gz")
        )
        return {"captured": metric}
    rows = [
        json.loads(line) for line in (result / "rows.jsonl").read_text().splitlines()
    ]
    assert [row["phase"] for row in rows] == phases
    if jac:
        proof = json.loads((result / "native-proof.json").read_bytes())
        assert (
            proof["verified_dispatch"]
            and proof["ready_verified"]
            and proof["login_root_matches"]
        )
        assert proof["requests"] == len(job["requests"]) * len(phases)
        assert json.loads((result / "post-proof.json").read_bytes())["verified"]
        assert json.loads((result / "e2e-overlay.json").read_bytes())["keys"]
        for name in ("skip-proof.json", "flat-proof.json"):
            assert (result / name).exists() == (mode == "base")
        assert json.loads((result / "packed-proof.json").read_text())["reuse"] is False
        if mode == "base":
            proof = json.loads((result / "flat-proof.json").read_text())
            assert (
                proof["leased"] and not proof["directed"] and not proof["outstanding"]
            )
            assert proof["arm"] == "both"
            stats = proof["stats"]
            assert stats["decoded"] + stats["rejected"] == stats["selected"]
            usage = proof["usage"]
            assert (
                usage.get("begin", 0) == usage.get("cleanup", 0)
                and not usage.get("abort")
                and not usage.get("cleanup_error")
            )
        if job["mutation"]:
            assert not (result / "root-proof.json").exists()
        else:
            calls = len(job["requests"]) * len(phases)
            assert json.loads((result / "root-proof.json").read_text()) == {
                "pair": calls,
                "reset": calls,
            }
    else:
        assert json.loads((result / "js-stopped.json").read_bytes())[
            "sequelize_close_acknowledged"
        ]
        assert json.loads((result / "js-proof.json").read_bytes())["requests"] == len(
            phases
        ) * len(job["requests"])
    return summarize(rows, metric)


EXTRA = [
    "server_ms",
    "missing_durations",
    "statements",
    "id",
    "payload",
    "combined",
    "control",
    "write",
    "unknown",
]


def summarize(rows, metric):
    samples = [r for r in rows if r["phase"] == "evaluation"]
    if metric == "http":
        assert all(r["http_ns"] > 0 and not r["events"] for r in rows)
        return {"http_ms": statistics.mean(r["http_ns"] for r in samples) / 1e6}
    assert all(r["events"] and not r["http_ns"] for r in rows)
    extra = {}
    if "server_ms" in samples[0]:
        extra["missing_durations"] = sum(w["missing_durations"] for w in samples)
        extra["server_ms"] = (
            None
            if extra["missing_durations"]
            else statistics.mean(w["server_ms"] for w in samples)
        )
        extra["statements"] = statistics.mean(
            sum(q["statement_slots"] for q in w["requests"]) for w in samples
        )
        for k in EXTRA[3:]:
            extra[k] = statistics.mean(w["categories"].get(k, 0) for w in samples)
        assert all(
            sum(w["categories"].get(k, 0) for k in EXTRA[3:]) == len(w["events"])
            for w in samples
        )
    return dict(
        **extra,
        protocol_ms=statistics.mean(union_ms(r["events"]) for r in samples),
        exchanges=statistics.mean(len(r["events"]) for r in samples),
        background=statistics.mean(sum(e[2] for e in r["events"]) for r in samples),
    )


def preflight(jobs, env):
    if not shutil.which("node") or not (ROOT / "baselines/node_modules/pg").is_dir():
        raise SystemExit(
            "Install Node and run npm ci --prefix baselines --ignore-scripts"
        )
    if jobs:
        if not PYTHON.is_file():
            raise SystemExit(
                "Install the bundled Jac in .venv-ft before starting. See README.md"
            )
        subprocess.run(
            [
                PYTHON,
                "-I",
                "-B",
                "-c",
                "import sys,jaclang,pathlib; assert not sys._is_gil_enabled(); "
                "assert pathlib.Path(jaclang.__file__).resolve().parent==pathlib.Path(sys.argv[1])",
                ROOT / "jac/jaclang",
            ],
            check=True,
            env=env,
            cwd=ROOT,
            timeout=180,
        )


@contextmanager
def trial_database(app, master, out, env):
    trial = "vw_trial_" + secrets.token_hex(12)
    oid = admin(env, "create", master, trial)["oid"]
    record = out / (trial + ".json")
    receipt = dict(database=trial, oid=oid, source=master, app=app, retired=False)
    try:
        record.write_text(json.dumps(receipt))
        yield trial
    finally:
        admin(env, "retire", master, trial, oid)
        record.write_text(json.dumps(dict(receipt, retired=True)))


def measure(task, study, point, jobs, trial, state, env, out):
    app = task["app"]
    delay = point if study == "rtt" else None
    control = json.loads(env.get("VW_CLUSTER", "null"))
    credentials = (
        dict(username="vwvol_" + secrets.token_hex(12), password=secrets.token_hex(24)),
        secrets.token_hex(32),
    )
    for layer, repeat, mode, phases in jobs:
        name = f"{app}-{study}-{point}-{layer}-{repeat}-{mode}"
        print(name, flush=True)
        path = out / name
        path.mkdir()
        with route(env, trial, delay, path) as routed:
            cycle(
                control,
                layer,
                path / "cluster.jsonl",
                "preverification",
                env,
            )
            try:
                values = run_cell(
                    task, mode, layer, phases, trial, routed, path, credentials, state
                )
            finally:
                if control and layer == "protocol":
                    cycle(control, "idle", path / "cluster.jsonl", "end_logging", env)
        subprocess.run(
            ["node", SCRIPTS / "check_trial.js"],
            env=env,
            input=state,
            text=True,
            check=True,
            timeout=240,
        )
        if layer == "protocol":
            from server_time import join

            records = path / "rows.jsonl"
            rows = join(
                path,
                list(map(json.loads, records.read_text().splitlines())),
                control,
                trial,
            )
            records.write_text("".join(json.dumps(w) + "\n" for w in rows))
            values = summarize(rows, layer)
        print(values, flush=True)
        if layer in KINDS:
            continue
        write_result(out, app, study, point, layer, repeat, mode, values)


def write_result(out, app, study, point, layer, repeat, mode, values):
    row = dict(
        app=app,
        study=study,
        point=point,
        metric=layer,
        repeat=repeat,
        mode=mode,
        **values,
    )
    with (out / "processes.csv").open("a", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "app",
                "study",
                "point",
                "metric",
                "repeat",
                "mode",
                "protocol_ms",
                "exchanges",
                "background",
                "http_ms",
                *EXTRA,
            ],
        )
        if not f.tell():
            writer.writeheader()
        writer.writerow(row)


def alias_for(app, mode):
    if mode == "dbridge" and app in ("openfga_check", "jdrive"):

        def snapshot(program):
            path = ROOT / "baselines" / app / program
            return {
                f.relative_to(path): f.read_bytes()
                for f in path.rglob("*")
                if f.is_file()
            }

        original = snapshot("sequelize")
        assert Path("business.js") in original and original == snapshot("dbridge")
        return "sequelize"
    return mode


def reuse(out, primary, app, study, point, jobs):
    """Replay the published references without counting them as independent processes."""
    if study == "main":
        plan = json.loads((primary / "plan.json").read_bytes())
        assert plan["action"] == "main" and plan["scale"] == "paper" and plan["restart"]
        assert json.loads((primary / "complete.json").read_bytes())["passed"]
    for metric, repeat, mode, phases in jobs:
        target = alias_for(app, mode)
        if study != "main" and target == mode:
            continue
        base = primary if study == "main" else out
        ref = base / f"{app}-{study}-{point}-protocol-{repeat}-{target}" / "rows.jsonl"
        payload = ref.read_bytes()
        rows = [json.loads(line) for line in payload.splitlines()]
        assert (
            metric == "protocol"
            and phases == ["cold", "warmup", "warmup"] + ["evaluation"] * 3
        )
        assert [r["phase"] for r in rows] == phases + ["evaluation"] * (
            5 if study == "main" else 0
        )
        values = summarize(rows[: len(phases)], metric)
        entry = dict(
            app=app,
            study=study,
            point=point,
            mode=mode,
            repeat=repeat,
            reference=os.path.relpath(ref, out),
            sha256=hashlib.sha256(payload).hexdigest(),
            source_mode=target,
            evaluations=[3, 4, 5],
        )
        with (out / "reuse.jsonl").open("a") as f:
            print(json.dumps(entry), file=f)
        write_result(out, app, study, point, metric, repeat, mode, values)
