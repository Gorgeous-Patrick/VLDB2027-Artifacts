"""Use a fresh destination for each replay, preserving prior results."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence/2026-12-28-full"
if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out/replay"
    subprocess.run(
        [sys.executable, "-B", DATA / "rebuild.py", target.resolve()], check=True
    )
    sys.path.insert(0, str(ROOT / "scripts"))
    import tables

    tables.export(target)
    print("Replayed into", target)
