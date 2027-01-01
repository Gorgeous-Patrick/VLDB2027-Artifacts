"""Render the merged January evaluation and auxiliary charts to a new directory."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/2026-12-28-full"
RETEST = ROOT / "evidence/2027-01-01-visit-limit"


def main(target):
    if target.exists():
        raise SystemExit(f"Choose a new output directory: {target}")
    subprocess.run([sys.executable, "-B", ARCHIVE / "verify.py"], check=True)
    subprocess.run(
        [sys.executable, "-B", RETEST / "replay.py", "--render", target], check=True
    )
    import plot_protocol_comparison as protocol
    import plot_current_results as prediction
    import plot_prefetch_utilization as utilization
    import tables

    for exchanges in (False, True):
        protocol.draw(target, exchanges=exchanges, directory=RETEST / "protocol")
    results = ARCHIVE / "results"
    prediction.plot_count_error(target, results / "prediction.csv")
    utilization.draw(utilization.workflow_means(results / "usage-eval-workflows.csv"), target)
    tables.export(target)
    print("Replayed into", target)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "out/replay")
