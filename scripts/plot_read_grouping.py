"""Figure 4: read grouping per workflow."""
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
    ("Native reads", "#48677e"),
    ("Within-call groups", "#78a89a"),
    ("Base block starts", "#bd602f"),
    ("Adaptive region starts", "#8064a2"),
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


def plot(evidence, output, *, log_scale=True, graph_rows):
    series = list(SERIES)
    records = graph_records(graph_rows)
    series[1] = ("Within-invocation groups", SERIES[1][1])
    series[2] = ("SQL blocks", SERIES[2][1])
    series[3] = ("SQL regions", SERIES[3][1])
    stem = "access-fusion"
    plt.rcParams.update({"font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none"})
    height = 2.15
    fig, ax = plt.subplots(figsize=(8.1, height), layout="constrained")
    for index, (name, color) in enumerate(series):
        values = [record[index + 1] for record in records]
        positions = [i + (index - 1.5) * .225 for i in range(len(records))]
        ax.bar(positions, values, width=.217, color=color, label=name)
        for pos, v in zip(positions, values):
            if v == 0:
                ax.annotate("0", (pos, 0), xytext=(0, 1), textcoords="offset points",
                            ha="center", va="bottom", color=color, fontsize=7)
    ax.set_xticks(range(len(records)), [row[0] for row in records], rotation=30,
                  ha="right", rotation_mode="anchor")
    ax.set_xlim(-.6, len(records) - .4)
    ax.margins(y=.16)
    if log_scale:
        ax.set_yscale("log")
        ax.set_ylim(bottom=.5, top=1.2 * max(4000, max(max(r[1:]) for r in records)))
        ax.set_yticks([1, 10, 100, 1000, 4000], ["1", "10", "100", "1,000", "4,000"])
        ax.set_ylabel("Count (log scale)")
    elif log_scale:
        ax.set_yscale("symlog", linthresh=1)
        ax.set_ylim(bottom=0)
        ticks = [0, 1, 10, 100, 1000, 4000]
        ax.set_yticks(ticks, [f"{value:,}" for value in ticks])
        ax.set_ylabel("Count (linear to 1, then log scale)")
    else:
        ax.set_ylim(bottom=0)
        ax.set_ylabel("Count")
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linewidth=.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=4, frameon=False,
              columnspacing=.9, fontsize=8, borderaxespad=0)

    output.mkdir(parents=True, exist_ok=True)
    for extension in ("pdf", "svg", "png"):
        fig.savefig(output / f"{stem}.{extension}")
    plt.close(fig)
