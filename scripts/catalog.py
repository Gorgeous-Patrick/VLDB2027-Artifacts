"""Compile business walkers and inspect static plans without a database."""
import csv
import json
import sys
from pathlib import Path
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan

ROOT = Path(__file__).resolve().parents[1]


def inspect(app):
    base = ROOT / "workloads" / app
    program = JacProgram()
    module = program.compile(str(base / "server.jac"), no_cgen=True)
    if program.errors_had:
        raise ValueError([str(e) for e in program.errors_had])
    ops = json.loads((base/"operations.json").read_text())
    types = {a.name.value: a for a in module.get_all_sub_nodes(u.Archetype)}
    names = {op["walker"] for op in ops}
    # The HTTP walker can delegate traversal to a separate walker.
    traversals = {"typo3_menu":"TypoMenuVisit", "contao_navigation":"NavigationVisit",
                  "erpnext_cost_rollup":"CostCollect", "openfga_check":"PermissionVisit",
                  "openfga_rw":"PermissionVisit", "atlas_lineage":"AtlasLineageCollect",
                  "jdrive_rw":"VisibleFolderTree"}
    if app in traversals:
        names.add(traversals[app])
    counts = {}
    for name in sorted(names):
        plan = compile_checkpoint_plan(types[name])["access_plan"]
        counts[name] = {"blocks": len(plan.get("sql_blocks", {})),
                        "regions": len(plan.get("sql_regions", {}))}
    print(app, counts, flush=True)
    return counts


if __name__ == "__main__":
    with (ROOT/"results/current-large-db/workload-sizes/workloads.csv").open() as f:
        apps = [r["app"] for r in csv.DictReader(f)]
    selected = sys.argv[1:] or apps
    if not set(selected).issubset(apps):
        raise SystemExit("Unknown workload")
    results = {app: inspect(app) for app in selected}
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "out/catalog.json").write_text(json.dumps(results, indent=2)+"\n")
