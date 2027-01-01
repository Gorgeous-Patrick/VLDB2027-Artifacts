"""Figure 4: read grouping per workflow."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ABBREVIATIONS = {
    "daytrader": "DT",
    "jdrive": "JD",
    "assembly_bom": "BOM",
    "clinical_rounds": "CR",
    "curriculum_modules": "CM",
    "energy_distribution": "ED",
    "escalation_org": "EO",
    "incident_causality": "IC",
    "legal_evidence": "LE",
    "network_faults": "NF",
    "supply_provenance": "SP",
    "watershed_reaches": "WR",
    "openmrs_concept_set": "MRS",
    "keycloak_attribute_inheritance": "KC",
    "erpnext_cost_rollup": "ERP",
    "openfga_check": "FGA",
    "atlas_lineage": "ATL",
    "typo3_menu": "T3",
    "contao_navigation": "CT",
    "jdrive_rw": "JD-RW",
    "openfga_rw": "FGA-RW",
}
SERIES = (
    ("Logical reads", "#48677e"),
    ("Within-invocation groups", "#78a89a"),
    ("SQL blocks", "#bd602f"),
    ("SQL region entries", "#8064a2"),
)


def graph_records(rows):
    if len(rows) != len(ABBREVIATIONS) or {r["app"] for r in rows} != set(ABBREVIATIONS):
        raise ValueError("Expected one row for each workload")
    records = []
    for row in rows:
        raw, within, blocks, regions = (int(row[k]) for k in
                                         ("accesses", "within_call", "sqlblocks", "sqlregions"))
        if not raw >= within >= blocks >= regions > 0:
            raise ValueError(row["case_id"])
        records.append((ABBREVIATIONS[row["app"]], raw, within, blocks, regions))
    return records


def plot(evidence, output, *, log_scale=True, graph_rows=None):
    if graph_rows is None:
        with (evidence / "graph-counts/graph-counts.csv").open(newline="") as source:
            graph_rows = list(csv.DictReader(source))
    records = graph_records(graph_rows)
    series = SERIES
    titles = ("(a) Fusion only across invocations",
              "(b) Fusion within and across invocations",
              "(c) Cross-block prefetching opportunities")
    partitions = [[], [], []]
    for row in records:
        label, reads, within, blocks, entries = row
        if within > blocks:
            partitions[int(reads > within)].append(row)
        elif blocks > entries:
            partitions[2].append(row)
        else:
            raise ValueError(f"{label} does not match a Figure 4 group")
    groups = list(zip(titles, partitions))
    stem = "access-fusion"
    plt.rcParams.update({"font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, axes = plt.subplots(1, len(groups), sharey=True, figsize=(8.1, 1.78),
                             width_ratios=[len(panel) for _, panel in groups])
    fig.subplots_adjust(left=.079, right=.991, bottom=.223, top=.74, wspace=.19)

    for ax, (title, panel) in zip(axes, groups):
        for index, (name, color) in enumerate(series):
            values = [record[index + 1] for record in panel]
            positions = [i + (index - 1.5) * .225 for i in range(len(panel))]
            ax.bar(positions, values, width=.217, color=color, label=name)
            for pos, v in zip(positions, values):
                if v == 0:
                    ax.annotate("0", (pos, 0), xytext=(0, 1), textcoords="offset points",
                                ha="center", va="bottom", color=color, fontsize=7)
        ax.set_xticks(range(len(panel)), [row[0] for row in panel], rotation=30,
                      ha="right", rotation_mode="anchor")
        ax.set_xlim(-.6, len(panel) - .4)
        ax.margins(y=.16)
        ax.tick_params(axis="x", length=0)
        ax.grid(axis="y", linewidth=.5, color="#d6dce0")
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        if title:
            heading = title.replace("across invocations", "\nacross invocations")
            heading = heading.replace("prefetching opportunities", "\nprefetching opportunities")
            ax.set_title(f"{heading.strip()} ({len(panel)})", fontsize=8, pad=2, linespacing=.98)
            if ax is not axes[0]:
                ax.tick_params(axis="y", which="both", left=False)
                ax.spines["left"].set_visible(False)

    ax = axes[0]
    if log_scale:
        ax.set_yscale("log")
        ax.set_ylim(bottom=.5, top=1.2 * max(4000, max(max(r[1:]) for r in records)))
        ax.set_yticks([1, 10, 100, 1000, 4000], ["1", "10", "100", "1,000", "4,000"])
        ax.set_ylabel("Count (log scale)")
    else:
        ax.set_ylim(bottom=0)
        ax.set_ylabel("Count")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.53, 1), borderaxespad=0,
               ncol=4, frameon=False, columnspacing=1.4, fontsize=8)

    output.mkdir(parents=True, exist_ok=True)
    for extension in ("pdf", "svg", "png"):
        fig.savefig(output / f"{stem}.{extension}")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "figures")
    parser.add_argument("--log-scale", action=argparse.BooleanOptionalAction, default=True, help="Use a logarithmic count axis.")
    args = parser.parse_args()
    plot(ROOT / "evidence", args.output_dir, log_scale=args.log_scale)
