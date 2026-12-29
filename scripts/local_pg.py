"""Run the selected workload on a disposable loopback PostgreSQL."""

import os, json
import secrets
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    if os.geteuid() == 0 or sys._is_gil_enabled() or not __debug__:
        raise SystemExit("Use a non-root CPython 3.14t venv with assertions enabled")
    pg = Path(os.environ["PG_BIN"]).resolve()
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    app, mode = sys.argv[1:3]
    assert app in {p.name for p in (ROOT / "workloads").iterdir() if p.is_dir()}
    ops = json.loads((ROOT / "workloads" / app / "operations.json").read_bytes())
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp)
        os.environ["LC_ALL"] = "C"
        db = path / "data"
        pw = path / "password"
        password = secrets.token_hex(24)
        pw.write_text(password + "\n")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        def run(*argv, timeout=90, **kwargs):
            subprocess.run(argv, check=True, timeout=timeout, **kwargs)

        run(
            pg / "initdb",
            "-D",
            db,
            "-U",
            "vwtest",
            "--auth-host=scram-sha-256",
            "--auth-local=trust",
            "--no-locale",
            "-E",
            "UTF8",
            "--pwfile",
            pw,
        )
        pw.unlink()
        with (db / "postgresql.conf").open("a") as f:
            f.write(
                f"\nlisten_addresses='127.0.0.1'\nunix_socket_directories=''\nport={port}\n"
            )
        ctl = [pg / "pg_ctl", "-D", db, "-w", "-t", "45"]
        try:
            run(*ctl, "-l", path / "postgres.log", "start")
            database = "postgres"
            if "--rebuilt" in sys.argv:
                from database import catalog, database_name

                database = database_name(catalog()[app]["database_id"])
                run(
                    sys.executable,
                    "-B",
                    ROOT / "scripts/database.py",
                    "build",
                    app,
                    env=dict(
                        os.environ,
                        PGHOST="127.0.0.1",
                        PGPORT=str(port),
                        PGUSER="vwtest",
                        PGPASSWORD=password,
                    ),
                )
            os.environ["JAC_DB_URL"] = (
                f"postgresql://vwtest:{password}@127.0.0.1:{port}/{database}"
            )
            run(
                sys.executable,
                "-I",
                "-B",
                ROOT / "scripts/exercise.py",
                *sys.argv[1:],
                cwd=path,
                timeout=360,
            )

            def load(name):
                return json.loads((path / (name + ".json")).read_bytes())

            proof = {"app": app, "mode": mode, "operations": len(ops)}
            assert (
                load("packed-proof")["reuse"] is False and load("e2e-overlay")["keys"]
            )
            if app.endswith("_rw"):
                assert not (path / "root-proof.json").exists()
            else:
                proof["roots"] = load("root-proof")
                assert proof["roots"] == {"pair": len(ops), "reset": len(ops)}, proof
            if mode == "base-wait":
                pair = load("flat-proof")
                assert (
                    pair["leased"] and not pair["directed"] and not pair["outstanding"]
                )
                u = pair["usage"]
                assert (
                    u.get("begin", 0) == u.get("cleanup", 0)
                    and not u.get("abort")
                    and not u.get("cleanup_error")
                )
                proof["pair_selected"] = pair["stats"]["selected"]
                proof["singletons"] = {
                    k: v for k, v in load("skip-proof").items() if k != "sha"
                }
            else:
                assert (
                    not (path / "flat-proof.json").exists()
                    and not (path / "skip-proof.json").exists()
                )
            print("CHECK", json.dumps(proof, sort_keys=True))
        finally:
            if (db / "postmaster.pid").exists():
                run(*ctl, "-m", "fast", "stop")
            os.environ.pop("JAC_DB_URL", None)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "scripts"))
    main()
