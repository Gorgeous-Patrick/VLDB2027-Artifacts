"""Use the same stream relay for every RTT, including the zero control."""

from contextlib import contextmanager
import json
from pathlib import Path
import sys
import subprocess
import time

SCRIPTS = Path(__file__).resolve().parent


def probe(env, path):
    raw = subprocess.check_output(["node", SCRIPTS / "probe.js"], env=env, timeout=60)
    path.write_bytes(raw)
    result = json.loads(raw)
    assert result["passed"] and result["peer"] == [env["PGHOST"], int(env["PGPORT"])]


@contextmanager
def route(env, database, delay, directory):
    if delay is None:
        yield env
        return
    stats = directory / "proxy.json"
    cmd = [
        sys.executable,
        "-B",
        SCRIPTS / "delay_proxy.py",
        "--listen-port",
        "0",
        "--target-host",
        env["PGHOST"],
        "--target-port",
        env["PGPORT"],
        "--rtt-ms",
        str(delay),
        "--stats-path",
        stats,
        "--stats-interval",
        "10",
    ]
    with subprocess.Popen(cmd) as proxy:
        try:
            deadline = time.monotonic() + 15
            while not stats.exists():
                if proxy.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("RTT proxy startup failed")
                time.sleep(0.05)
            address, port = json.loads(stats.read_bytes())["listen_address"]
            routed = dict(env, PGHOST=address, PGPORT=str(port), PGDATABASE=database)
            probe(routed, directory / "before.json")
            yield routed
            probe(routed, directory / "after.json")
        finally:
            proxy.terminate()
            try:
                proxy.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proxy.kill()
                raise
    final = json.loads(stats.read_bytes())
    assert (
        proxy.returncode == 0
        and not final["errors"]
        and not final["failed_connections"]
    )
    assert final["total_connections"] >= 3 and not final["rejected_connections"]
