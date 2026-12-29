"""Plot the fraction of prefetched units subsequently used by native reads."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from plot_read_grouping import ABBREVIATIONS

ROOT = Path(__file__).resolve().parents[1]
MODES = {
    "adaptive": ("VW Adaptive", "#275a82"),
    "adaptive-one": ("VW Assume One", "#9ba7af"),
}
WORKLOADS = (
    "openmrs_concept_set", "keycloak_attribute_inheritance", "openfga_check",
    "typo3_menu", "contao_navigation",
)
UNITS = {"relationship": "(a) Relationship results", "payload": "(b) Object payloads"}


def workflow_means(path):
    """Pool eight workflows per process, then give each process equal weight."""
    runs = defaultdict(dict)
    arms = {f"jac-{mode}-wait": mode for mode in MODES}
    with path.open(newline="") as source:
        for row in csv.DictReader(source):
            if row["arm"] not in arms or row["app"] not in WORKLOADS:
                continue
            key = row["app"], arms[row["arm"]], row["unit"], int(row["repeat"])
            index = int(row["eval_index"])
            used, prefetched = int(row["U"]), int(row["P"])
            if row["complete"] != "1" or index in runs[key] or not 0 <= used <= prefetched:
                raise ValueError(f"Invalid workflow measurement: {key}, {index}")
            runs[key][index] = used, prefetched

    fractions = defaultdict(list)
    for (app, mode, unit, repeat), workflows in runs.items():
        if repeat not in range(3) or set(workflows) != set(range(8)):
            raise ValueError(f"Incomplete evaluation process: {app}, {mode}, {unit}, {repeat}")
        used, prefetched = map(sum, zip(*workflows.values()))
        if not prefetched:
            raise ValueError(f"Undefined consumption fraction: {app}, {mode}, {unit}, {repeat}")
        fractions[app, mode, unit].append(used / prefetched)

    cells = {}
    for app in WORKLOADS:
        for mode in MODES:
            for unit in UNITS:
                key = app, mode, unit
                if len(fractions[key]) != 3:
                    raise ValueError(f"Expected three evaluation processes: {key}")
                cells[key] = mean(fractions[key])
    return cells


def draw(cells, output):
    with plt.rc_context({"font.size": 7, "pdf.fonttype": 42, "svg.fonttype": "none"}):
        fig, axes = plt.subplots(1, 2, figsize=(3.35, 1.58), sharex=True, sharey=True)
        fig.subplots_adjust(left=.17, right=.96, bottom=.15, top=.73, wspace=.24)
        for ax, (unit, title) in zip(axes, UNITS.items()):
            for offset, (mode, (label, color)) in zip((-.18, .18), MODES.items()):
                positions = [i + offset for i in range(len(WORKLOADS))]
                fractions = [cells[app, mode, unit] for app in WORKLOADS]
                ax.barh(positions, fractions, height=.34, color=color, label=label)
            ax.set_title(title, fontsize=7, loc="left", pad=3)
            ax.set_xlim(0, 1.02)
            ax.set_xticks([0, .5, 1])
            ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
            ax.set_axisbelow(True)
            ax.grid(axis="x", linewidth=.5, color="#d9dfe2")
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(axis="y", length=0, pad=3)
            ax.tick_params(axis="x", length=2, pad=2)
        axes[0].set_yticks(range(len(WORKLOADS)), [ABBREVIATIONS[app] for app in WORKLOADS])
        axes[0].invert_yaxis()
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.5, 1),
                   ncol=2, frameon=False, fontsize=7, columnspacing=1)
        output.mkdir(parents=True, exist_ok=True)
        for ext in ("pdf", "svg", "png"):
            fig.savefig(output / f"prefetch-utilization.{ext}", dpi=200)
        plt.close(fig)
