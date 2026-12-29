"""Control plane only. No SQL probes between the restart and the business server."""

import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess

HERE = Path(__file__).resolve().parent


def cycle(control, metric, receipt, stage, environment=None):
    if not control:
        return
    env = dict(
        environment or os.environ, PGHOST=control["host"], PGPORT=str(control["port"])
    )
    info = json.loads(
        subprocess.check_output(
            ["node", HERE / "db_admin.js", "idle", "vw_control_quick"],
            env=env,
            timeout=20,
        )
    )
    if not info.get("child"):
        raise RuntimeError(
            "Cannot verify checkpointer PID. Grant pg_read_all_stats on the dedicated instance."
        )
    if info["active"] != 0 or info["server"].split("/")[0] != control["host"]:
        raise RuntimeError("Expected an idle, dedicated PostgreSQL instance")
    args = [
        "python3",
        "-",
        control["pgdata"],
        control["pg_ctl"],
        str(control["port"]),
        info["child"],
        "0" if metric == "protocol" else "-1",
        secrets.token_hex(12),
    ]
    result = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            control["ssh"],
            shlex.join(args),
        ],
        input=(HERE / "pg_cycle.py").read_bytes(),
        stdout=subprocess.PIPE,
        timeout=220,
        check=True,
    )
    with receipt.open("a") as f:
        print(json.dumps(dict(stage=stage, **json.loads(result.stdout))), file=f)
