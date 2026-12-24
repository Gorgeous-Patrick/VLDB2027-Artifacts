"""Draw the RQ2 figures from the verified 21-workload protocol delivery."""
import csv
from math import isclose
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

from plot_large_db_time import APPS, ARMS, ROOT

DATA = ROOT / "results/2026-12-23-deep-dbtime/all21"
WORKLOADS = {
    **APPS,
    "assembly_bom": "BOM", "clinical_rounds": "CR", "curriculum_modules": "CM",
    "energy_distribution": "ED", "escalation_org": "EO", "incident_causality": "IC",
    "legal_evidence": "LE", "network_faults": "NF", "supply_provenance": "SP",
    "watershed_reaches": "WR",
}
MODES = {"sequelize" if arm == "sequelize_original" else arm: style for arm, style in ARMS.items()}


def read_csv(name):
    with (DATA / name).open(newline="") as source:
        return list(csv.DictReader(source))


def draw(output, *, exchanges):
    metric = "ready_messages" if exchanges else "all_protocol_union_ms"
    process_file = "exchanges-process.csv" if exchanges else "dbtime-process.csv"
    process_metric = "ready_messages" if exchanges else "protocol_union_ms"
    processes = {}
    for row in read_csv(process_file):
        key = row["app"], row["arm"], int(row["repeat"])
        if key in processes:
            raise ValueError(f"Duplicate process {key}")
        processes[key] = float(row[process_metric])
    rows = read_csv("results.csv")
    cells = {(row["app"], row["family"]): row for row in rows}
    if len(rows) != len(cells) or set(cells) != {(a, m) for a in WORKLOADS for m in MODES}:
        raise ValueError("Incomplete or duplicate workload/mode combination")

    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(10.4, 2.75))
    fig.subplots_adjust(left=.075, right=.995, top=.82, bottom=.23)
    for i, app in enumerate(WORKLOADS):
        for j, (mode, (label, color)) in enumerate(MODES.items()):
            row = cells[app, mode]
            points = [processes[app, row["arm"], k] for k in range(3)]
            avg = float(row[metric])
            if not isclose(avg, mean(points), abs_tol=1e-8):
                raise ValueError(f"Process mean mismatch for {app}, {mode}")
            x = i + (j - 2.5) * .14
            if exchanges:
                classified = sum(float(row[k]) for k in ("id", "payload", "combined", "control", "write"))
                if not isclose(avg, classified, abs_tol=1e-8):
                    raise ValueError(f"Exchange total mismatch for {app}, {mode}")
            ax.bar(x, avg, .132, color=color, label=label if i == 0 else None)
            ax.vlines(x, min(points), max(points), color="#262626", linewidth=.65)
            ax.hlines([min(points), max(points)], x-.032, x+.032, color="#262626", linewidth=.65)

    ax.set_xlim(-.55, len(WORKLOADS)-.45)
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xticks(range(len(WORKLOADS)), WORKLOADS.values(), fontsize=8)
    ax.set_ylabel("Protocol exchanges / workflow" if exchanges else "Client protocol time (ms / workflow)")
    ax.grid(axis="y", linewidth=.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    fig.legend(loc="upper center", ncol=len(MODES), frameon=False)
    fig.text(.51, .017, "BOM–WR: both JavaScript series use the same restructured input, before and after Reformulator.",
             ha="center", fontsize=8)
    output.mkdir(parents=True, exist_ok=True)
    stem = "database-exchanges" if exchanges else "client-protocol-time"
    for ext in ("pdf", "svg", "png"):
        fig.savefig(output / f"{stem}.{ext}", dpi=180)
    plt.close(fig)
