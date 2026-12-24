"""Run the compiler's fused-SQL checks on a disposable loopback PostgreSQL."""
import os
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
    receipt = out / ("postgres-" + secrets.token_hex(6) + ".json")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp)
        db = path / 'data'
        pw = path / 'password'
        password = secrets.token_hex(24)
        pw.write_text(password + '\n')
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        def run(*argv, timeout=90, **kwargs):
            subprocess.run(argv, check=True, timeout=timeout, **kwargs)
        run(pg/'initdb', '-D', db, '-U', 'vwtest', '--auth-host=scram-sha-256',
            '--auth-local=trust', '--no-locale', '-E', 'UTF8', '--pwfile', pw)
        pw.unlink()
        with (db/'postgresql.conf').open('a') as f:
            f.write(f"\nlisten_addresses='127.0.0.1'\nunix_socket_directories=''\nport={port}\n")
        ctl = [pg/'pg_ctl', '-D', db, '-w', '-t', '45']
        try:
            run(*ctl, '-l', path/'postgres.log', 'start')
            import runtime
            runtime.install()
            from tests.runtimelib.fixtures.ttg_profile_sql_native_check import run as verify
            os.environ['JAC_DB_URL'] = f'postgresql://vwtest:{password}@127.0.0.1:{port}/postgres'
            verify(receipt)
        finally:
            if (db/'postmaster.pid').exists():
                run(*ctl, '-m', 'fast', 'stop')
            os.environ.pop('JAC_DB_URL', None)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / 'scripts'))
    main()
