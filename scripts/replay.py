"""Regenerate the six evaluation figures and E2E LaTeX table from the archive."""
from pathlib import Path
import os
os.environ.setdefault("MPLBACKEND", "Agg")
from verify import DATA, SUPP, verify, read
from tables import build
import matplotlib.pyplot as plt
from plot_read_grouping import plot as grouping
from plot_protocol_comparison import draw as comparison
from plot_prefetch_utilization import plot as utilization
from plot_current_results import plot_count_error
from plot_large_db_sensitivity import draw as sensitivity
from generate_e2e_table import render


def main():
    verify()
    out = DATA.parent / "out"
    out.mkdir(exist_ok=True)
    build(out)
    with plt.rc_context():
        grouping(DATA, out)
    for exchanges in [False, True]:
        with plt.rc_context():
            comparison(out, exchanges=exchanges)
    plot_count_error(out)
    utilization(DATA / "current-prefetch-utilization.csv", out,
                DATA / "current-large-db/results/usage-eval-workflows.csv")
    with plt.rc_context({"font.size": 7, "pdf.fonttype": 42, "svg.fonttype": "none",
                         "axes.linewidth": .55, "xtick.major.size": 2.5, "ytick.major.size": 2.5}):
        sensitivity([r for r in read(SUPP / "metrics-all-phases.csv") if r["phase"] == "evaluation"],
                    out / "sensitivity-combined")
    (out / "e2e-workflows-table.tex").write_text(render(DATA / "current-e2e-performance.json"))
    print("Wrote figures and workflow table to", out)


if __name__ == "__main__":
    main()
