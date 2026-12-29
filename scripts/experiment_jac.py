"""Run the original native Jac service, login and client in isolated processes."""

import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from uuid import UUID, uuid4

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
NATIVE = SCRIPTS / "native"
sys.path[:0] = [str(NATIVE), str(SCRIPTS)]
from cluster import cycle
from measurement_client import Client
from workflow import login, run_workflows
import runtime
import diagnostics

P = Path.cwd()
assert P.parent == ROOT / "out" and __debug__
assert re.fullmatch(r"vw_trial_[a-f0-9]{24}", os.environ["PGDATABASE"])
JOB = json.load(sys.stdin)
APP = JOB["app"]
WRITE = JOB["mutation"]
JS = JOB["mode"] in ("sequelize", "reformulator", "dbridge")
assert JS or JOB["mode"] in runtime.MODES
ACTOR = JOB["actor"]
AUTH = JOB.pop("auth")
SECRET = JOB.pop("jwt_secret")
OBSERVERS = [
    "compact_observer",
    "background_observer",
    "wire_observer",
    "wait_observer",
    "protocol_observer",
    "native_profile",
]


def config(mode):
    settings = (ROOT / "experiments/modes" / (mode + ".toml")).read_text()
    (P / "jac.toml").write_text(
        '[project]\nname="visitweave-block-wait"\nentry-point="server.jac"\n'
        + settings
        + "\n[serve]\nprofile=false\n[scale.jwt]\nsecret="
        + json.dumps(SECRET)
        + '\nalgorithm="HS256"\nexp_delta_days=1\n'
    )


@contextmanager
def storage():
    import jaclang

    assert Path(jaclang.__file__).resolve().parent == ROOT / "jac/jaclang"
    from jaclang.data.store import PgStore
    from jaclang.server.session import conninfo_from_url

    store = PgStore(
        conninfo=conninfo_from_url(os.environ["JAC_DB_URL"]), use_pool=False
    )
    try:
        yield store
    finally:
        store.close()


def provision():
    """Restore the identity linked to an existing root without minting another node."""
    with storage() as store:
        from jaclang.scale.identity.identity_storage import (
            IdentityStorage,
            PgIdentityStorage,
        )
        from jaclang.data.store import TxnIsolation

        ids = PgIdentityStorage(store=store)
        name = AUTH["username"]
        rows = store.rows(
            "SELECT id FROM anchors WHERE id=CAST(:actor AS uuid) AND arch_type='Root' AND root_id IS NULL",
            dict(actor=ACTOR),
        )
        assert len(rows) == 1
        if not ids.find_user_by_identity(name):
            now = datetime.now(timezone.utc).isoformat()
            password_hash = IdentityStorage.hash_password(AUTH["password"])
            store.begin(TxnIsolation.SERIALIZABLE)
            ids._store_user(
                dict(
                    user_id=str(uuid4()),
                    status="active",
                    root_id=ACTOR,
                    role="user",
                    profile={},
                    identities=[
                        dict(
                            type="username",
                            value_raw=name,
                            value_normalized=name,
                            verified=True,
                            is_recovery=False,
                        )
                    ],
                    credentials=[dict(type="password", password_hash=password_hash)],
                    created_at=now,
                    updated_at=now,
                )
            )
            store.commit()
        assert ids.find_user_by_identity(name)["root_id"] == ACTOR


def verify_graph():
    subprocess.run(
        ["node", SCRIPTS / "check_trial.js"],
        input=JOB["verification"],
        text=True,
        check=True,
        timeout=240,
    )


def check_write(value):
    with storage() as store:
        [(data,)] = store.rows(
            "SELECT props->'archetype' FROM anchors WHERE id=CAST(:target AS uuid)",
            dict(target=WRITE["id"]),
        )
        fields = json.loads(data) if isinstance(data, str) else data
        assert fields[WRITE["field"]] == value
    return dict(passed=True)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def short_error(log):
    lines = log.read_text(errors="replace").splitlines()
    return "\n".join(
        x[:350]
        for x in lines[-18:]
        if not any(
            word in x.lower()
            for word in (
                "password",
                "token",
                "jwt",
                "secret",
                "authorization",
                "postgresql://",
                "bearer",
                "identity",
                "credential",
            )
        )
    )


@contextmanager
def service(client, mode):
    client.generation += 1
    n = client.generation
    config(mode)
    cfg = P / f"service-config-{n}.json"
    plan = P / "launch.json"
    entry, observers = (
        diagnostics.configure(JOB, OBSERVERS)
        if n == 2
        else (NATIVE / "serve.py", OBSERVERS)
    )
    plan.write_text(
        json.dumps(
            dict(
                python_paths=[str(NATIVE), str(SCRIPTS), str(P), str(diagnostics.OBS)],
                observer_installers=[dict(module=m) for m in observers],
                control_module="control_server",
            )
        )
    )
    cfg.write_text(
        json.dumps(
            dict(
                plan=dict(
                    path=str(plan), sha256=hashlib.sha256(plan.read_bytes()).hexdigest()
                )
            )
        )
    )
    env = dict(os.environ)
    env.update(runtime.FLAGS)
    env.update(
        TTG_ACCURACY_SERVICE_CONFIG=str(cfg),
        TTG_HTTP_PORT=str(client.port),
        TTG_PERF_CONTROL_PORT=str(client.control),
        TTG_PERF_DIR=str(P),
        TTG_PERF_CELL_ID=P.name,
        TTG_PERF_TRIAL_ID=P.name,
        TTG_PERF_SERVER_GENERATION=str(n),
        TTG_PERF_CLOCK_DOMAIN="local-perf_counter_ns;remote-PG-not-synchronized",
        TTG_PERF_POSTGRES_INSTANCE_ID=env["PGDATABASE"],
        TTG_DATASET=str(P / "dataset"),
        POSTGRES_URL=env["JAC_DB_URL"],
        VW_PROFILE=mode,
        VW_WRITE=str(int(bool(WRITE))),
    )
    if n == 2 and JOB["metric"] == "utilization":
        env.update(
            VW_UTILIZATION_DIAGNOSTIC="1", VW_UTIL_DISPATCH_DIR=str(P / "dispatch")
        )
    log = P / f"service-{n}.log"
    with log.open("x") as stream:
        child = subprocess.Popen(
            [sys.executable, "-I", "-B", entry],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 300
            while child.poll() is None:
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{client.port}/openapi.json", timeout=1
                    ) as res:
                        if res.status == 200:
                            break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError("Jac readiness")
                    time.sleep(0.1)
            else:
                raise RuntimeError("Native server exited: " + short_error(log))
            yield child.pid
        except BaseException:
            print(short_error(log), file=sys.stderr)
            raise
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=90)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                    raise
        if child.returncode:
            raise RuntimeError("Native shutdown: " + short_error(log))


def business_fields(value):
    if isinstance(value, list):
        return [business_fields(x) for x in value]
    if isinstance(value, dict):
        meta = {"_jac_id", "_jac_type", "_jac_archetype"}
        omitted = meta if meta <= value.keys() else set()
        return {k: business_fields(v) for k, v in value.items() if k not in omitted}
    return value


class Prepared:
    operations = [dict(r, op_id=r["id"]) for r in JOB["requests"]]

    ordinal = 0

    def invoke(self, client, op, ctx, phase):
        if JOB["metric"] in diagnostics.KINDS:
            diagnostics.dispatch(JOB, client, op, self.pid, self.ordinal, phase)
            self.ordinal += 1
        return client.walker(op["walker"], op["body"], target=op["target"], phase=phase)

    def compare(self, client, op, envelope, ctx):
        data = envelope.get("data", envelope)
        assert not data.get("diagnostics") and not data.get("error")
        reports = business_fields(data.get("result", data)["reports"])
        if WRITE:
            assert len(reports) == (3 if APP == "jdrive_rw" else 1)
            result = reports[-1]["vw_rw_result"]
            if APP == "jdrive_rw":
                for report, field in zip(reports[:2], ["before", "after"]):
                    assert report == dict(
                        id=op["target"], entries=op["expected"][field]
                    )
        else:
            (result,) = reports
        assert json.dumps(result, sort_keys=True, allow_nan=False) == json.dumps(
            op["expected"], sort_keys=True, allow_nan=False
        ), op["id"]


def reset(client, ctx):
    start = time.perf_counter_ns()
    reply = client.walker(
        "VolumeReset", dict(target_id=WRITE["id"]), target=ACTOR, phase="reset"
    )
    data = reply.get("data", reply)
    assert data.get("result", data)["reports"] == [
        dict(target_id=WRITE["id"], value=WRITE["old"])
    ]
    check_write(WRITE["old"])
    return dict(
        request_id=client.requests[-1]["request"],
        start_ns=start,
        end_ns=time.perf_counter_ns(),
        excluded_from_business_timer=True,
    )


def record(client, workflows, login_pid, business_pid):
    from collections import Counter
    from ready import summarize

    units, statements = summarize(P, None, os.environ["PGDATABASE"])
    ready = Counter(
        (
            r["identity"]["origin_request_id"],
            r["identity"]["role"] == "background_prefetch",
        )
        for r in units
    )
    sql = Counter(s["identity"]["origin_request_id"] for s in statements)
    events = {}
    dispatch = {}
    for f in P.glob("server-2-process-*.events.jsonl"):
        with f.open() as lines:
            for line in lines:
                e = json.loads(line)
                if e["kind"] == "native_dispatch_complete":
                    rid = e["origin_request_id"]
                    assert rid not in dispatch
                    dispatch[rid] = e["path"]
                if e["kind"] != "db_protocol_exchange" or not e["origin_request_id"]:
                    continue
                assert e["role"] in ("foreground", "background_prefetch")
                if e["send_ns"] is None:
                    assert e["ready_ns"] is None
                    continue
                assert e["ready_ns"] is not None and e["ready_ns"] >= e["send_ns"]
                events.setdefault(e["origin_request_id"], []).append(
                    [e["send_ns"], e["ready_ns"], e["role"] == "background_prefetch"]
                )
    lookup = {r["request"]: r for r in client.requests}
    with (P / "rows.jsonl").open("x") as out:
        for wf in workflows:
            spans = []
            elapsed = 0
            requests = []
            for req in wf["business_requests"]:
                rid = req["request_id"]
                row = lookup[rid]
                assert (
                    row["server_generation"] == 2
                    and row["http_status"] == 200
                    and row["drain_status"] == "passed"
                )
                assert row["post_response_drain"]["pending"] == 0 and events[rid]
                assert dispatch[rid] == row["path"]
                if JOB["mode"] == "off":
                    assert row["post_response_drain"]["observed_pool_futures"] == 0
                for background in (True, False):
                    assert ready[rid, background] == sum(
                        e[2] == background for e in events[rid]
                    ), (rid, background, ready[rid, background], len(events[rid]))
                elapsed += row["end_ns"] - row["start_ns"]
                spans.extend(events[rid])
                requests.append(
                    dict(
                        request_id=rid,
                        path=row["path"],
                        http_ns=row["end_ns"] - row["start_ns"],
                        drain_ns=row["drain_end_ns"] - row["drain_start_ns"],
                        pending=0,
                        exchanges=len(events[rid]),
                        statement_slots=sql[rid],
                        ready=ready[rid, True] + ready[rid, False],
                    )
                )
            http = JOB["metric"] == "http"
            print(
                json.dumps(
                    dict(
                        phase=wf["phase"],
                        http_ns=elapsed if http else 0,
                        events=[] if http else spans,
                        requests=requests,
                    )
                ),
                file=out,
            )
    if JOB["metric"] == "protocol":
        from server_time import jac_wire

        jac_wire(
            units,
            statements,
            {r["request_id"] for w in workflows for r in w["business_requests"]},
            {r["request"] for r in client.requests if r["phase"] == "reset"},
        )
    (P / "native-proof.json").write_text(
        json.dumps(
            dict(
                login_pid=login_pid,
                business_pid=business_pid,
                login="POST /user/login",
                login_root_matches=True,
                verified_dispatch=True,
                ready_verified=True,
                requests=sum(len(w["business_requests"]) for w in workflows),
                reset_requests=sum(r["phase"] == "reset" for r in client.requests),
                native_cli=True,
                observer_order=OBSERVERS,
            )
        )
    )


def main():
    from types import SimpleNamespace
    from workflow import workflows as rw_workflows

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    shutil.copytree(ROOT / "workloads" / APP, P, dirs_exist_ok=True)
    config("off")
    provision()
    port = free_port()
    control = free_port()
    while control == port:
        control = free_port()
    client = Client(P, port, control)
    with service(client, "off") as login_pid:
        login(client, AUTH)
        part = client.token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        assert UUID(claims["jac_login_root"]) == UUID(ACTOR)
        if WRITE:
            reset(client, None)
        verify_graph()
    cycle(
        json.loads(os.getenv("VW_CLUSTER", "null")),
        JOB["metric"],
        P / "restart.jsonl",
        "business",
    )
    if JS:
        from external import run_external

        client.generation = 2

        def before():
            with service(client, "off"):
                login(client, AUTH)
                reset(client, None)

        run_external(JOB, client.token, SECRET, login_pid, before, check_write)
    else:
        phases = JOB["phases"]
        counts = dict(
            cold=phases.count("cold"),
            warmup=phases.count("warmup"),
            evaluation=phases.count("evaluation"),
        )
        with service(client, JOB["mode"]) as pid:
            Prepared.pid = pid
            assert login_pid != pid
            args = (SimpleNamespace(client=client), Prepared(), None)
            if WRITE:

                class State:
                    def verify_value(self, value, phase):
                        return check_write(value)

                workflows = rw_workflows(
                    *args,
                    state=State(),
                    reset=reset,
                    spec={"after": WRITE["value"]},
                    **counts,
                )
            else:
                workflows = run_workflows(*args, **counts)
        if JOB["metric"] in diagnostics.KINDS:
            diagnostics.capture(JOB, workflows, pid)
        else:
            record(client, workflows, login_pid, pid)
    with service(client, "off") as post_pid:
        if WRITE:
            login(client, AUTH)
            reset(client, None)
        verify_graph()
    (P / "post-proof.json").write_text(
        json.dumps(dict(post_pid=post_pid, verified=True))
    )


if __name__ == "__main__":
    main()
