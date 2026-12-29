"""Run the complete two-host study, then build the paper figures from that run."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, required=True, help="New private directory"
    )
    parser.add_argument("--config", type=Path, default=ROOT / "experiment.toml")
    args = parser.parse_args()
    if not __debug__ or not args.config.is_file():
        parser.error("Use assertions and a configured two-host deployment")
    import matplotlib  # noqa: F401 - check dependency before starting services

    os.umask(0o077)
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    summary = {}

    def call(*argv):
        cmd = [sys.executable, "-B", *map(str, argv)]
        print(*cmd, flush=True)
        subprocess.run(cmd, cwd=ROOT, check=True)

    for name, expected in [("main", (693, 0, 309)), ("supplemental", (384, 102, 0))]:
        d = dest / name
        primary = ["--primary", dest / "main"] if name == "supplemental" else []
        call(
            "run.py",
            name,
            "--config",
            args.config.resolve(),
            "--all",
            "--output",
            d,
            *primary,
        )
        result = json.loads((d / "complete.json").read_bytes())
        assert (
            result["passed"]
            and tuple(result[k] for k in ("timed_fresh", "timed_reused", "diagnostics"))
            == expected
        )
        summary[name] = result
        call("run.py", "plot", d)
    call(
        "scripts/live_figures.py",
        dest / "main",
        dest / "figures",
        "--supplemental",
        dest / "supplemental",
    )
    (dest / "complete.json").write_text(
        json.dumps(dict(passed=True, **summary), indent=2)
    )
    print("Verified", dest)


if __name__ == "__main__":
    main()
