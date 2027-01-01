"""Verify and render the paper evaluation to a new directory."""

import csv
from pathlib import Path
import subprocess
import sys

DATA = Path(__file__).resolve().parents[1] / "evidence"


def rows(name):
    with (DATA / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


def main(target):
    if target.exists():
        raise SystemExit(f"Choose a new output directory: {target}")
    subprocess.run([sys.executable, "-B", DATA / "verify.py"], check=True)
    import generate_e2e_table as table
    import plot_current_results as prediction
    import plot_large_db_sensitivity as sensitivity
    import plot_prefetch_utilization as utilization
    import plot_protocol_comparison as protocol
    import plot_read_grouping as grouping
    import plot_rq3
    import tables

    target.mkdir(parents=True)
    results = DATA / "results"
    grouping.plot(DATA, target)
    protocol.draw_combined(target)
    with sensitivity.plt.rc_context({
        "font.size": 7, "pdf.fonttype": 42, "svg.fonttype": "none",
        "axes.linewidth": .55, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    }):
        sensitivity.draw(rows("supplemental/aggregate.csv"), target / "sensitivity-combined")
    plot_rq3.draw(results, target)
    cells = {(r["app"], r["mode"]): float(r["e2e_ms"]) for r in rows("results/e2e.csv")}
    (target / "e2e-workflows-table.tex").write_text(table.render_cells(cells))
    tables.export(target)

    for exchanges in (False, True):
        protocol.draw(target, exchanges=exchanges)
    prediction.plot_count_error(target, results / "prediction.csv")
    usage = utilization.workflow_means(results / "usage-eval-workflows.csv")
    utilization.draw(usage, target)
    print("Replayed into", target)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DATA.parent / "out/replay")
