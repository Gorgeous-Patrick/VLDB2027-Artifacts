"""Render Table 4 using the same graph counts as Figure 4."""
import csv
from math import isfinite
from pathlib import Path
from statistics import geometric_mean

from plot_read_grouping import ABBREVIATIONS, graph_records

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/2026-12-28-full"
MODES = ("off", "base", "adaptive-one", "adaptive")


def speedup_cell(value):
    return "$" + f"{value:.2f}" + r"\times$"


def render_cells(cells, graph_dir=ARCHIVE):
    if set(cells) != {(app, mode) for app in ABBREVIATIONS for mode in MODES}:
        raise ValueError("Expected one latency per workload and mode")
    if not all(isfinite(t) and t > 0 for t in cells.values()):
        raise ValueError("Workflow times must be finite and positive")

    with (graph_dir / "graph-counts/graph-counts.csv").open(newline="") as source:
        records = graph_records(list(csv.DictReader(source)))
    multi = {label for label, _, _, blocks, regions in records if blocks > regions}
    comment = (
        "% December 28 HTTP measurements: results/operations.csv; groups: graph-counts/graph-counts.csv."
        if graph_dir == ARCHIVE
        else "% Live HTTP measurements: main/processes.csv; groups: main/graph-counts/graph-counts.csv."
    )
    if graph_dir.name == "2027-01-01-visit-limit":
        comment = "% Generated from the merged January 1 E2E measurements and graph counts."
    lines = [comment, r"""\begin{table}[t]
\centering
\caption{End-to-end workflow time. For each workload and configuration, we average three process means, each over eight measured workflows. Speedup is mean VW~Off time divided by the configuration's mean time. Geometric means weight workloads equally. Abbreviations follow Table~\ref{tab:eval-apps}.}
\label{tab:e2e-workflows}
\small
\setlength{\tabcolsep}{2pt}
\begin{tabular*}{\columnwidth}{@{\extracolsep{\fill}}lrrrr@{}}
\toprule
 & & \multicolumn{3}{c}{Speedup over VW~Off} \\
\cmidrule(l){3-5}
Workload & \shortstack[r]{VW~Off\\(ms)} & \shortstack[r]{VW\\Block} & \shortstack[r]{VW\\Assume One} & \shortstack[r]{VW\\Adaptive} \\
\midrule"""]

    def mean_row(ratios, overall=False):
        title = "Overall geometric mean" if overall else "Geometric mean"
        values = [speedup_cell(geometric_mean(column)) for column in zip(*ratios)]
        if overall:
            values[-1] = r"{\boldmath" + values[-1] + "}"
        lines.append(" & ".join([r"\multicolumn{2}{@{}l}{" + title + "}", *values]) + r" \\")

    all_ratios = []
    for flag, title in [(False, "Only single-block regions"), (True, "With multi-block regions")]:
        apps = [app for app, label in ABBREVIATIONS.items() if (label in multi) == flag]
        if not apps:
            continue
        heading = f"{title} ({len(apps)} workloads)"
        lines.append(r"\multicolumn{5}{@{}l}{\textit{" + heading + r"}} \\")
        ratios = []
        for app in apps:
            off = cells[app, "off"]
            row = [off / cells[app, mode] for mode in MODES[1:]]
            ratios.append(row)
            values = [ABBREVIATIONS[app], f"{off:,.1f}", *map(speedup_cell, row)]
            lines.append(" & ".join(values) + r" \\")
        mean_row(ratios)
        all_ratios.extend(ratios)
        lines.append(r"\midrule")
    mean_row(all_ratios, overall=True)
    lines.extend([r"\bottomrule", r"\end{tabular*}", r"\end{table}"])
    return "\n".join(lines) + "\n"
