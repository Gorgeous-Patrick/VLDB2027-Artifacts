"""Replay the frozen transformations without altering the archive or counting node_modules."""

from pathlib import Path
import sys, tempfile, shutil, subprocess

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
    target = Path(d)
    for name in ["experiments/dbridge", "baselines"]:
        shutil.copytree(
            root / name,
            target / name,
            ignore=shutil.ignore_patterns("node_modules", "__pycache__"),
        )
    freezer = target / "experiments/dbridge/frozen-v1/verify.py"
    subprocess.run([sys.executable, "-B", freezer], check=True)
    sys.path.insert(0, str(freezer.parent.parent))
    import current

    records = current.generate()
    for app in records:
        dest = target / "staged" / app
        current.v1.stage(app, dest, records)

        def contents(folder):
            return {
                p.relative_to(folder): p.read_bytes()
                for p in folder.rglob("*")
                if p.is_file()
            }

        if contents(dest) != contents(root / "baselines" / app / "dbridge"):
            raise ValueError(app)
    print("DBridge reproduction matches all", len(records), "programs.")
