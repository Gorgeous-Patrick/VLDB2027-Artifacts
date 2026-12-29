"""One disposable local PostgreSQL and one fresh Jac process per case."""

import argparse, csv, sys, subprocess, json
from pathlib import Path
from tempfile import mkdtemp

root = Path(__file__).resolve().parents[1]
apps = [
    r["app"]
    for r in csv.DictReader((root / "evidence/2026-12-28-full/workloads.csv").open())
]
p = argparse.ArgumentParser()
p.add_argument("--apps", nargs="+", choices=apps, default=apps)
modes = ["off", "base-wait", "adaptive-wait", "adaptive-one-wait"]
p.add_argument("--modes", nargs="+", choices=modes, default=modes)
p.add_argument(
    "--rebuilt",
    action="store_true",
    help="validate a freshly rebuilt quick database instead of a native import",
)
opts = p.parse_args()
(root / "out").mkdir(exist_ok=True)
out = Path(mkdtemp(dir=root / "out", prefix="matrix-"))
print(out, flush=True)
failed = []
for mode in opts.modes:
    for app in opts.apps:
        key = f"{app}.{mode}"
        log = out / (key + ".log")
        with log.open("x") as stream:
            run = subprocess.run(
                [sys.executable, "-I", "-B", root / "scripts/local_pg.py", app, mode]
                + (["--rebuilt"] if opts.rebuilt else []),
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
        text = log.read_text()
        ok = (
            run.returncode == 0
            and f"PASS Jac {app} {mode} " in text
            and (mode != "off" or text.count("PASS JS ") == 3)
            and "server stopped" in text
        )
        if not ok:
            failed.append(key)
        proof = next(
            (
                json.loads(row[6:])
                for row in text.splitlines()
                if row.startswith("CHECK ")
            ),
            None,
        )
        print("PASS" if ok else "FAIL", key, flush=True)
        with (out / "checks.jsonl").open("a") as f:
            print(
                json.dumps(
                    dict(
                        app=app, mode=mode, passed=ok, exit=run.returncode, proof=proof
                    )
                ),
                file=f,
            )
if failed:
    sys.exit("See logs: " + ", ".join(failed))
