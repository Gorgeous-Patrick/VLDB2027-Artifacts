"""Draw the RQ2 figures from the verified 21-workload protocol delivery."""
import csv
from math import isclose
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

from plot_read_grouping import graph_records
from plot_large_db_time import APPS, ARMS, DBRIDGE, DBRIDGE_STYLE, ROOT

DATA = ROOT / "evidence/2026-12-25-dbridge"
PARENT = ROOT / "evidence/current-large-db/results"
WORKLOADS = {
    **APPS,
    "assembly_bom": "BOM", "clinical_rounds": "CR", "curriculum_modules": "CM",
    "energy_distribution": "ED", "escalation_org": "EO", "incident_causality": "IC",
    "legal_evidence": "LE", "network_faults": "NF", "supply_provenance": "SP",
    "watershed_reaches": "WR",
}
MODES = {
    "sequelize_original": ARMS["sequelize_original"],
    "reformulator": ARMS["reformulator"],
    DBRIDGE: DBRIDGE_STYLE,
    **{arm: style for arm, style in ARMS.items() if arm.startswith("jac-")},
}
FAMILIES = {"sequelize_helper": "sequelize_original", "reformulator_helper": "reformulator"}


def read_csv(path):
    with path.open(newline="") as source:
        return list(csv.DictReader(source))


def legacy_points(*, exchanges, data, parent):
    metric = "ready_messages" if exchanges else "protocol_union_ms"
    process_file = "exchanges-process.csv" if exchanges else "dbtime-process.csv"
    processes = {}
    for row in read_csv(parent / process_file) + read_csv(data / process_file):
        key = row["app"], row["arm"], int(row["repeat"])
        if key in processes:
            raise ValueError(f"Duplicate process {key}")
        processes[key] = float(row[metric])
    rows = read_csv(data / "main-7.csv")
    cells = {(r["app"], FAMILIES.get(r["arm"], r["arm"])): r for r in rows}
    if len(rows) != len(cells) or set(cells) != {(a, m) for a in WORKLOADS for m in MODES}:
        raise ValueError("Incomplete or duplicate workload/mode combination")

    grouped = {}
    for (app, mode), row in cells.items():
        points = [processes[app, row["arm"], k] for k in range(3)]
        avg = float(row[metric])
        if not isclose(avg, mean(points), abs_tol=1e-8):
            raise ValueError(f"Process mean mismatch for {app}, {mode}")
        if exchanges:
            classified = sum(float(row[k]) for k in ("id", "payload", "combined", "control", "write"))
            if not isclose(avg, classified, abs_tol=1e-8):
                raise ValueError(f"Exchange total mismatch for {app}, {mode}")
        grouped[app, mode] = points
    return grouped


def protocol_points(directory, *, exchanges):
    metric = "exchanges" if exchanges else "cpt"
    points = {}
    for row in read_csv(directory / "protocol-process.csv"):
        mode = DBRIDGE if row["arm"] == "dbridge" else row["arm"]
        key = row["app"], mode, int(row["rep"])
        if key in points:
            raise ValueError(f"Duplicate process {key}")
        points[key] = float(row[metric])
    expected = {(app, mode, rep) for app in WORKLOADS for mode in MODES for rep in range(3)}
    if points.keys() != expected:
        raise ValueError("Expected three processes per workload and mode")
    return {(app, mode): [points[app, mode, rep] for rep in range(3)]
            for app in WORKLOADS for mode in MODES}


def draw_panel(ax, *, exchanges, data, parent, directory, workloads=WORKLOADS, modes=MODES):
    grouped = (protocol_points(directory, exchanges=exchanges) if directory is not None
               else legacy_points(exchanges=exchanges, data=data, parent=parent))
    spacing = .86 / len(modes)
    for i, app in enumerate(workloads):
        for j, (mode, (label, color)) in enumerate(modes.items()):
            points = grouped[app, mode]
            avg = mean(points)
            x = i + (j - (len(modes) - 1) / 2) * spacing
            ax.bar(x, avg, .94 * spacing, color=color, label=label if i == 0 else None)
            ax.vlines(x, min(points), max(points), color="#262626", linewidth=.65)
            ax.hlines([min(points), max(points)], x-.032, x+.032, color="#262626", linewidth=.65)

    ax.set_xlim(-.55, len(workloads)-.45)
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xticks(range(len(workloads)), workloads.values(), fontsize=8)
    ax.set_ylabel("Protocol exchanges / workflow" if exchanges else "Client protocol time (ms / workflow)")
    ax.grid(axis="y", linewidth=.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)


def draw(output, *, exchanges, directory=None):
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(10.4, 2.45))
    fig.subplots_adjust(left=.075, right=.995, top=.798, bottom=.135)
    draw_panel(ax, exchanges=exchanges, data=DATA, parent=PARENT, directory=directory)
    fig.legend(loc="upper center", ncol=len(MODES), frameon=False, fontsize=8.5, columnspacing=1.05, handlelength=1.4)
    output.mkdir(parents=True, exist_ok=True)
    stem = "database-exchanges" if exchanges else "client-protocol-time"
    for ext in ("pdf", "svg", "png"):
        fig.savefig(output / f"{stem}.{ext}", dpi=180)
    plt.close(fig)

def draw_combined(output, *, data=None, parent=None, directory=None):
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none"})
    archive = directory.parent if directory is not None else parent.parent
    records = graph_records(read_csv(archive / "graph-counts/graph-counts.csv"))
    groups = [[], [], []]
    for label, reads, within, blocks, entries in records:
        if within > blocks:
            group = 0 if reads == within else 1
        elif blocks > entries:
            group = 2
        else:
            raise ValueError(f"{label} does not match a Figure 4 group")
        groups[group].append(label)
    by_label = {label: app for app, label in WORKLOADS.items()}
    workloads = {by_label[label]: label for group in groups for label in group}
    separators = (len(groups[0]) - .5, len(groups[0]) + len(groups[1]) - .5)
    modes = dict(MODES)
    modes["jac-adaptive-wait"] = modes.pop("jac-adaptive-wait")

    fig, axes = plt.subplots(2, 1, figsize=(10.4, 3.12), sharex=True)
    fig.subplots_adjust(left=.095, right=.995, top=.865, bottom=.084, hspace=.20)
    for ax, exchanges, title in zip(axes, (False, True), ("(a)", "(b)")):
        draw_panel(ax, exchanges=exchanges, data=data, parent=parent, directory=directory,
                   workloads=workloads, modes=modes)
        if exchanges:
            ax.set_ylim(1, max(4000, ax.get_ylim()[1]))
            ax.set_yscale("log")
            ax.set_yticks([1, 10, 100, 1000])
            ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            ax.minorticks_off()
        label = "Database exchanges\nper workflow" if exchanges else "Client protocol time\nper workflow (ms)"
        ax.set_ylabel(label, fontsize=8.5)
        ax.set_title(title, loc="left", fontsize=9, pad=1)
        for position in separators:
            ax.axvline(position, color="#8c979e", linewidth=.55, linestyle=":")
        ax.tick_params(axis="y", labelsize=8, pad=2, length=2)
        ax.tick_params(axis="x", bottom=exchanges, pad=1.5, length=2)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=len(modes), frameon=False,
               fontsize=8.5, columnspacing=1.05, handlelength=1.4)
    output.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(output / f"protocol-comparison.{ext}", dpi=180)
    plt.close(fig)

if __name__ == "__main__":
    directory = ROOT / "evidence/2027-01-01-visit-limit/protocol"
    output = ROOT / "figures"
    draw(output, exchanges=False, directory=directory)
    draw(output, exchanges=True, directory=directory)
    draw_combined(output, directory=directory)
