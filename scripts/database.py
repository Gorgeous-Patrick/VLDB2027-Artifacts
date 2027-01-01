"""Build or verify one VisitWeave database on the configured PostgreSQL server."""

import argparse
import csv
import json
import subprocess

from graph_seed import ROOT, GENERATORS, digest, recipe_for, seed_rows
from datasets.clone_layout import layout, remap_row

EVIDENCE = ROOT / "evidence"
VOLUMES = {"db525": 5_250_000_000, "db950": 9_500_000_000}
STUDIES = ("main", *VOLUMES, "request")


def catalog():
    with (EVIDENCE / "workloads.csv").open() as stream:
        return {row["app"]: row for row in csv.DictReader(stream)}


def database_name(app, scale="quick", study="main"):
    suffix = "" if study == "main" else "_" + study
    if app == "erpnext_cost_rollup":
        suffix += "_typed"
    return f"vw_{app}{suffix}_{scale}"


def counts(rows, component, copies):
    def total(kind):
        return sum(r["kind"] == kind for r in rows) + copies * sum(
            r["kind"] == kind for r in component
        )

    roots = sum(r["arch_type"] == "Root" for r in rows) + copies
    return dict(
        database_nodes=total("NodeAnchor") - roots,
        database_edges=total("EdgeAnchor"),
        runtime_roots=roots,
        anchors_rows=len(rows) + copies * len(component),
    )


def check_population(record, study, recipe, rows, component):
    ends = recipe["batch_ends"]
    inputs = dict(namespace=recipe["namespace"], batch_ends=ends, layout=component)
    if digest(inputs, app=record["database_id"]) != recipe["clone_sha256"]:
        raise ValueError(
            f"{record['app']}: clone inputs differ from the recorded build"
        )
    assert ends == sorted(set(ends)) and ends[0] > 0
    expected = counts(rows, component, ends[-1])
    if study == "main":
        selected = counts(rows, component, 0)
        expected.update(
            instances=ends[-1] + 1,
            selected_nodes=selected["database_nodes"],
            selected_edges=selected["database_edges"],
        )
        for key, value in expected.items():
            assert value == int(record[key]), (record["app"], key, value, record[key])
        return int(record["database_bytes"])

    assert expected["anchors_rows"] == recipe["anchors_rows"]
    dimension = "request_scale" if study == "request" else "database_total"
    points = recipe["sizes"] if study == "request" else [VOLUMES[study]]
    with (EVIDENCE / "supplemental/aggregate.csv").open() as stream:
        measured = {
            (int(r["point"]), int(r["actual_bytes"]))
            for r in csv.DictReader(stream)
            if r["app"] == record["app"]
            # The Off measurement records the original image from the recipe.
            # Rebuilt copies for other arms may occupy different physical bytes.
            and r["arm"] == "jac-off"
            and r["dimension"] == dimension
            and int(r["point"]) in points
        }
    assert measured == {(p, recipe["database_bytes"]) for p in points}
    return recipe["database_bytes"]


def plan(record, scale, study="main"):
    """Keep the selected actors fixed. Only the number of background copies varies."""
    app = record["database_id"]
    recipe = recipe_for(app, study)
    rows, bindings = seed_rows(app, recipe)
    component = layout(rows, rows[4]["id"], app)
    recorded = check_population(record, study, recipe, rows, component)
    ends = [1, 2] if scale == "quick" else recipe["batch_ends"]

    # Generate independent references for the first and last copy in Python.
    samples = []
    for copy in (1, ends[-1]):
        for i, row in enumerate(component, start=1):
            clone = remap_row(row, copy, recipe["namespace"])
            clone["seq"] = len(rows) + (copy - 1) * len(component) + i
            samples.append(clone)

    return dict(
        app=app,
        database=database_name(app, scale, study),
        scale=scale,
        study=study,
        actors={k: v["actor"] for k, v in bindings.items()},
        namespace=recipe["namespace"],
        batches=ends,
        seed=rows,
        component=component,
        samples=samples,
        expected=counts(rows, component, ends[-1]),
        recorded_bytes=recorded if scale == "paper" else None,
    )


def encode_plan(spec):
    """Keep row JSON opaque to Node so 1.0 reaches PostgreSQL as 1.0."""
    message = dict(spec)
    for key in ("seed", "component", "samples"):
        message[key] = json.dumps(spec[key], separators=(",", ":"), allow_nan=False)
    return json.dumps(message)


def check_all(records):
    """Check every distinct recipe offline, including the large populations."""
    for app, record in records.items():
        if app != record["database_id"]:
            assert (
                records[record["database_id"]]["anchors_rows"] == record["anchors_rows"]
            )
            continue
        studies = STUDIES if app in GENERATORS else ("main",)
        for study in studies:
            spec = plan(record, "paper", study)
            print(
                "Verified recipe",
                spec["database"],
                spec["expected"]["anchors_rows"],
                "planned rows",
            )


def main():
    if not __debug__:
        raise SystemExit("Run without -O to enable fixture checks")
    records = catalog()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["list", "check", "plan", "build", "verify", "bindings"],
        help="list workloads, check all recipes offline, preview counts, build a new database, verify an existing one, or export object IDs",
    )
    parser.add_argument("app", nargs="?", metavar="APP")
    parser.add_argument(
        "--scale",
        choices=["quick", "paper"],
        default="quick",
        help="two extra copies (default) or the recorded population",
    )
    parser.add_argument(
        "--study",
        choices=STUDIES,
        default="main",
        help="main and RTT, 5.25 GB, 9.5 GB, or request-size study",
    )
    args = parser.parse_args()
    if args.action == "check":
        check_all(records)
        return
    if args.action == "list":
        print(f"{'Workload':32} {'Database family':32} Paper instances")
        for app, row in records.items():
            print(f"{app:32} {row['database_id']:32} {row['instances']:>6}")
        return
    if args.app not in records:
        parser.error("choose a workload from 'list'")
    if args.study != "main" and args.app not in GENERATORS:
        parser.error("supplemental studies cover " + ", ".join(GENERATORS))
    if args.action == "bindings":
        app = records[args.app]["database_id"]
        _, bindings = seed_rows(app, recipe_for(app, args.study))
        print(json.dumps(bindings, indent=2))
        return
    spec = plan(records[args.app], args.scale, args.study)
    if args.action == "plan":
        detail = {"seed", "component", "samples", "batches"}
        print(json.dumps({k: v for k, v in spec.items() if k not in detail}, indent=2))
        return
    if not (ROOT / "baselines/node_modules/pg").is_dir():
        raise SystemExit(
            "Install the database driver with npm ci --prefix baselines --ignore-scripts"
        )
    result = subprocess.run(
        ["node", ROOT / "scripts/load_graph.js", args.action],
        input=encode_plan(spec),
        text=True,
    )
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
