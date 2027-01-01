"""Draw prediction error and consumption fractions for the conditional workloads."""
import csv
from math import ceil, floor, isfinite, log10
from pathlib import Path

from plot_prefetch_utilization import MODES, WORKLOADS, workflow_means
from plot_read_grouping import ABBREVIATIONS
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


def draw(results, output):
    with (results / "prediction.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != len(WORKLOADS) or {r["app"] for r in rows} != set(WORKLOADS):
        raise ValueError("Expected one prediction score per workload and configuration")
    scores = {r["app"]: r for r in rows}
    keys = {"adaptive": "count_mse", "adaptive-one": "constant1_mse"}
    errors = [float(row[key]) for row in rows for key in keys.values()]
    if not all(isfinite(value) and value > 0 for value in errors):
        raise ValueError("The log axis requires positive finite MSE values")
    low = 10 ** floor(log10(min(errors)))
    high = 10 ** ceil(log10(max(errors)))
    fractions = workflow_means(results / "usage-eval-workflows.csv")

    with plt.rc_context({"font.size": 7, "pdf.fonttype": 42, "svg.fonttype": "none"}):
        fig, axes = plt.subplots(1, 3, figsize=(3.35, 1.55))
        fig.subplots_adjust(left=.095, right=.990, bottom=.20, top=.68, wspace=.46)
        for offset, (mode, (label, color)) in zip((-.19, .19), MODES.items()):
            positions = [i + offset for i in range(len(WORKLOADS))]
            values = [float(scores[app][keys[mode]]) for app in WORKLOADS]
            axes[0].bar(positions, [v - low for v in values], bottom=low,
                        width=.35, color=color, label=label)
            for ax, unit in zip(axes[1:], ("relationship", "payload")):
                ax.bar(positions, [fractions[app, mode, unit] for app in WORKLOADS],
                       width=.35, color=color)
        axes[0].set_yscale("log")
        axes[0].set_ylim(low, high * 1.04)
        axes[0].set_yticks([10 ** k for k in range(round(log10(low)), round(log10(high)) + 1)])
        axes[0].minorticks_off()
        for ax in axes[1:]:
            ax.set_ylim(0, 1.04)
            ax.set_yticks([0, .5, 1])
            ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axes[0].set_title("(a) Access counts", fontsize=7, loc="left", pad=3)
        for ax, title in zip(axes[1:], ("(b) Relationship results", "(c) Object payloads")):
            ax.set_title(title, x=.40, fontsize=7, pad=3)
        utilization_center = (axes[1].get_position().x0 + axes[2].get_position().x1) / 2
        mse_center = axes[0].get_position().x0 + axes[0].get_position().width / 2
        for center, heading in ((mse_center, "Mean squared error"),
                                (utilization_center, "Prefetch utilization (%)")):
            fig.text(center, .825, heading, ha="center", va="center", fontsize=7)
        for ax in axes:
            ax.set_xticks(range(len(WORKLOADS)), [ABBREVIATIONS[app] for app in WORKLOADS], rotation=65)
            ax.grid(axis="y", linewidth=.5, color="#d9dfe2")
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(axis="x", length=0, pad=2, labelsize=6)
            ax.tick_params(axis="y", length=2, pad=1, labelsize=6)
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, fontsize=7)
        output.mkdir(parents=True, exist_ok=True)
        for ext in ("pdf", "svg", "png"):
            fig.savefig(output / f"rq3-prediction-utilization.{ext}", dpi=240)
        plt.close(fig)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    draw(root / "evidence/2026-12-28-full/results", root / "figures")
