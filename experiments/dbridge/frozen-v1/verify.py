"""Read-only verification, with optional staging after all v1 checks pass."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE.parent
ROOT = DB.parents[1]
LOCK_SHA256 = "b53688d7fe3e8d0f642185edb86bc0fb364c8396eb2b20a9c82af95760ff4944"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    if not __debug__:
        raise SystemExit("Run without -O. The pinned generators require assertions.")
    lock = HERE / "lock.json"
    if digest(lock) != LOCK_SHA256:
        raise SystemExit("DBridge freeze v1: lock.json changed")
    data = json.loads(lock.read_bytes())
    for name, expected in data["sha256"].items():
        path = ROOT / name
        if path.resolve() != path or not path.is_file() or digest(path) != expected:
            raise SystemExit(f"DBridge freeze v1: missing or changed {name}")

    # Import the pinned generators only after checking their bytes.
    sys.path.insert(0, str(DB))
    import current
    records = current.generate()
    frozen = list(csv.DictReader((HERE / "sites.csv").read_text().splitlines()))
    original = list(csv.DictReader((DB / "current/sites.csv").read_text().splitlines()))
    for row in original:
        if (row["app"] == "keycloak_attribute_inheritance"
                and row["source"] == "business.js" and row["line"] in {"33", "48"}):
            assert row["scope"] == "groupValues"
            row["scope"] = "workflow"
    assert frozen == original
    assert len(records) == 21 and len(frozen) == 122
    assert Counter(r["decision"] for r in records.values()) == data["workloads"]
    assert Counter(r["decision"] for r in frozen) == data["sites"]
    for app, record in records.items():
        rows = [r for r in frozen if r["app"] == app]
        assert Counter(r["decision"] for r in rows) == record["sites"], app
        assert digest(DB / record["path"]) == record["program"], app
        for name, sha in record["files"].items():
            assert digest(ROOT / "baselines" / app / name) == sha, name
    print(f"DBridge freeze v1 OK: {len(records)} workloads, {len(frozen)} sites, "
          f"{len(data['sha256'])} pinned files")
    return current, records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", nargs=2, metavar=("APP", "NEW_DIR"))
    args = parser.parse_args()
    current, records = verify()
    if args.stage:
        app, dest = args.stage
        if app not in records:
            parser.error(f"Unknown workload: {app}")
        current.v1.stage(app, Path(dest), records)
        print(app, records[app]["entry"], records[app]["decision"], dest)
