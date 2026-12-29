"""Offline integrity, per-workload and numerical checks for this release."""

from pathlib import Path
import json, hashlib, subprocess, sys, tomllib

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence/2026-12-28-full"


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
    for name in ["runtime", "inputs"]:
        assert (
            hashlib.sha256(
                (ROOT / "docs" / (name + ".sha256")).read_bytes()
            ).hexdigest()
            == checks[name + "_sha256"]
        )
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


if __name__ == "__main__":
    check()
