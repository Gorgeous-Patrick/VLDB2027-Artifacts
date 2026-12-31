"""Use the paper renderers with measured inputs from complete live runs."""

from collections import defaultdict
import argparse
import csv
import json
from pathlib import Path
from shutil import copyfile
from statistics import mean
from tempfile import TemporaryDirectory
from check_receipts import check
from database import VOLUMES, database_name
from fold_live import table
from trial import APPS, JAC, alias_for

ARM = {
    **{k: "jac-" + v for k, v in JAC.items()},
    "sequelize": "sequelize_original",
    "reformulator": "reformulator",
    "dbridge": "dbridge_manual_reproduction",
}


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def measured(d, action):
    plan = json.loads((d / "plan.json").read_bytes())
    if plan["action"] != action or plan["scale"] != "paper":
        raise ValueError("Use a full paper-scale run for " + action)
    check(d)
    return read(d / "processes.csv")


def primary(d, out):
    import generate_e2e_table as e2e
    import plot_read_grouping as grouping
    import plot_protocol_comparison as protocol
    import plot_current_results as prediction
    import plot_prefetch_utilization as prefetch
    import plot_rq3

    rows = measured(d, "main")
    assert len(rows) == 21 * 3 * 11
    data = [
        dict(
            app=r["app"],
            arm=ARM[r["mode"]],
            rep=int(r["repeat"]),
            cpt=r["protocol_ms"],
            exchanges=r["exchanges"],
            server_ms=r["server_ms"],
        )
        for r in rows
        if r["metric"] == "protocol"
    ]
    table(out / "protocol-process.csv", data)
    # The paper renderer reads sibling protocol/ and graph-counts/ inputs.
    # Stage only the two live CSVs, without falling back to archived counts.
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        (root / "protocol").mkdir()
        (root / "graph-counts").mkdir()
        copyfile(out / "protocol-process.csv", root / "protocol/protocol-process.csv")
        copyfile(d / "graph-counts/graph-counts.csv", root / "graph-counts/graph-counts.csv")
        protocol.draw_combined(out, directory=root / "protocol")
    for exchanges in (True, False):
        protocol.draw(out, exchanges=exchanges, directory=out)
    grouping.plot(d, out, graph_rows=read(d / "graph-counts/graph-counts.csv"))
    prediction.plot_count_error(out, d / "prediction.csv")
    usage = [dict(r, arm=ARM[r["mode"]]) for r in read(d / "usage-eval-workflows.csv")]
    table(out / "usage-eval-workflows.csv", usage)
    copyfile(d / "prediction.csv", out / "prediction.csv")
    plot_rq3.draw(out, out)
    prefetch.draw(prefetch.workflow_means(out / "usage-eval-workflows.csv"), out)
    cells = defaultdict(list)
    for r in rows:
        if r["metric"] == "http":
            cells[r["app"], JAC[r["mode"]].removesuffix("-wait")].append(
                float(r["http_ms"])
            )
    assert all(len(v) == 3 for v in cells.values())
    (out / "e2e-workflows-table.tex").write_text(
        e2e.render_cells({k: mean(v) for k, v in cells.items()}, graph_dir=d)
    )
    images = []
    for app, ref in APPS.items():
        g = image(d, ref["database_id"], "main")
        images.append(
            dict(
                app=app,
                **{
                    k: g[k]
                    for k in (
                        "databaseBytes",
                        "database_nodes",
                        "database_edges",
                        "runtime_roots",
                        "anchors_rows",
                    )
                },
            )
        )
    table(out / "populations.csv", images)


def image(d, app, layout):
    return json.loads(
        (d / (database_name(app, "paper", layout) + ".json")).read_bytes()
    )["graph"]


def sweep(main, d, out):
    import plot_large_db_sensitivity as sensitivity

    rows = measured(d, "supplemental")
    assert len(rows) == 486
    links = list(map(json.loads, (d / "reuse.jsonl").read_text().splitlines()))
    assert len(links) == 102
    for ref in links:
        if ref["study"] == "main":
            assert (d / ref["reference"]).resolve().is_relative_to(main.resolve())
    groups = defaultdict(list)
    for r in rows:
        a, m, study = r["app"], r["mode"], r["study"]
        assert r["metric"] == "protocol"
        dim = {"request": "request_scale", "rtt": "rtt"}.get(study, "database_total")
        point = {"main": 6500000000, **VOLUMES}.get(study, r["point"])
        groups[a, m, study, dim, int(point)].append(float(r["protocol_ms"]))
    points = []
    for (a, m, study, dim, point), values in groups.items():
        assert len(values) == 3
        volume = image(
            main if study == "main" else d, a, "main" if study == "rtt" else study
        )
        source = (
            "alias_unchanged_sequelize"
            if alias_for(a, m) != m
            else "primary"
            if study == "main"
            else "measured"
        )
        points.append(
            dict(
                app=a,
                arm=ARM[m],
                source=source,
                dimension=dim,
                point=point,
                actual_bytes=volume["databaseBytes"],
                protocol_union_ms=mean(values),
                min_ms=min(values),
                max_ms=max(values),
                processes=len(values),
            )
        )
    assert len(points) == 162
    table(out / "sensitivity.csv", points)
    with sensitivity.plt.rc_context(
        {"font.size": 7, "pdf.fonttype": 42, "svg.fonttype": "none",
         "axes.linewidth": .55, "xtick.major.size": 2.5, "ytick.major.size": 2.5}
    ):
        sensitivity.draw(points, out / "sensitivity-combined")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("primary", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--supplemental", type=Path)
    a = p.parse_args()
    if not __debug__:
        p.error("Assertions must be enabled")
    a.output.mkdir(parents=True, exist_ok=False)
    primary(a.primary, a.output)
    if a.supplemental:
        sweep(a.primary, a.supplemental, a.output)
    print(a.output)


if __name__ == "__main__":
    main()
