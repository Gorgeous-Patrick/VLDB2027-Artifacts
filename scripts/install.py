"""Install the pinned sources into an isolated venv without a package resolver."""
from pathlib import Path
import hashlib
import sys
import sysconfig

ROOT = Path(__file__).resolve().parents[1]
if sys.prefix == sys.base_prefix or sys.version_info[:2] != (3,14) or sys._is_gil_enabled():
    raise SystemExit("Use a clean CPython 3.14t venv with the GIL off")
lib = Path(sysconfig.get_path("purelib"))
if (lib / "jaclang").exists():
    raise SystemExit("Unexpected Jac installation in environment")
entries = (ROOT / "docs/runtime.sha256").read_text().splitlines()
for line in entries:
    digest, path = line.split("  ",1)
    if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError(path)
(lib / "visitweave.pth").write_text(str(ROOT / "jac")+"\n")
print(f"Checked {len(entries)} files. Linked {ROOT/'jac'} into {lib}")
