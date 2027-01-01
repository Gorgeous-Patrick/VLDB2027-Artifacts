"""Offline integrity, per-workload and numerical checks for this release."""

from pathlib import Path
import json, hashlib, subprocess, sys, tomllib

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence/2026-12-28-full"
RETEST = ROOT / "evidence/2027-01-01-visit-limit"


def check_historical_runtime(checks):
    # The older smoke receipts apply to the pre-retest compiler. Reconstruct
    # their manifest without relabeling them as a test of the new compiler.
    manifest = (ROOT / "docs/runtime.sha256").read_bytes()
    path = b"  jac/jaclang/runtime/ttg_visit_region_sql.py\n"
    current = b"72abb5067a52da4db24043d400b6d89cc18bbebced3b1a0266b4a97e6200a576"
    previous = b"f425d7541b4976a6dba3bc02d9576a06a9cd53463255dd2326dce5c0128b9263"
    assert manifest.count(current + path) == 1
    historical = manifest.replace(current + path, previous + path)
    assert hashlib.sha256(historical).hexdigest() == checks["runtime_sha256"]
    assert hashlib.sha256((ROOT / "docs/inputs.sha256").read_bytes()).hexdigest() == checks["inputs_sha256"]
    print("Confirmed the single runtime delta from the December check receipts")


def check():
    if not __debug__:
        raise SystemExit("Use Python without -O")
    for name in ["runtime", "inputs"]:
        lines = (ROOT / "docs" / f"{name}.sha256").read_text().splitlines()
        for line in lines:
            digest, path = line.split("  ", 1)
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, (
                path
            )
        print(name, len(lines), "verified")
    run = json.loads((ROOT / "docs/run.json").read_text())
    sys.path.insert(0, str(ROOT / "scripts"))
    import runtime

    assert set(run["modes"]) == set(runtime.MODES)
    for name, digest in run["modes"].items():
        original = ROOT / "experiments/recorded-modes" / (name + ".toml")
        compact = ROOT / "experiments/modes" / original.name
        assert hashlib.sha256(original.read_bytes()).hexdigest() == digest, name
        assert tomllib.loads(compact.read_text()) == {
            "run": {"visitweave": runtime.SELECTORS[name]}
        }, name
    print("Verified four compact selectors and four recorded profiles")
    checks = json.loads((ROOT / "docs/checks.json").read_text())
    assert (
        hashlib.sha256((DATA / "SHA256SUMS").read_bytes()).hexdigest()
        == run["round_sha256"]
    )
    check_historical_runtime(checks)
    for name, digest in run["overlay_upstream_sha256"].items():
        code = (ROOT / "overlay" / name).read_bytes()
        if name == "declared_install.py":
            code = code.replace(
                b"==Path(__file__).resolve().parent\n",
                b"==Path(__file__).resolve().parents[1]/'visitweave-full-20261228'\n",
            )
        if name == "pair_overlay.py":
            code = code.replace(
                b"parents[1] / 'jac/jaclang/runtime'",
                b"parents[2] / 'jac-ttg/jac/jaclang/runtime'",
            )
        assert hashlib.sha256(code).hexdigest() == digest, name
    import tables

    cases = tables.build()
    print("Verified per-app source and fixture identities for all 21 workloads")
    assert len(checks["checks"]) == 84
    assert {(r["app"], r["mode"], r["operations"]) for r in checks["checks"]} == {
        (row["app"], mode, int(row["operations"]))
        for row in cases
        for mode in run["modes"]
    }
    assert checks["js_checked_with_off"] == ["sequelize", "reformulator", "dbridge"]
    subprocess.run(
        [sys.executable, "-B", ROOT / "scripts/check_dbridge.py"], check=True
    )
    programs = json.loads((DATA / "dbridge/programs.json").read_bytes())
    assert len(programs) == 21
    for app, info in programs.items():
        for file, digest in info["files"].items():
            path = ROOT / "baselines" / app / "dbridge" / file
            assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    subprocess.run([sys.executable, "-B", ROOT / "scripts/fixtures.py"], check=True)
    subprocess.run(
        [sys.executable, "-B", ROOT / "scripts/database.py", "check"], check=True
    )
    subprocess.run([sys.executable, "-B", DATA / "verify.py"], check=True)
    subprocess.run([sys.executable, "-B", RETEST / "replay.py"], check=True)


if __name__ == "__main__":
    check()
