"""Run VisitWeave from the application host against a dedicated PostgreSQL host."""

import argparse
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from database import STUDIES
from diagnostics import KINDS, PRED
from requests_vw import GENERATORS, recipe_for, seed_rows, workload
from trial import (
    APPS,
    MODES,
    JAC,
    OUT,
    connection,
    prepare,
    preflight,
    trial_database,
    measure,
    alias_for,
    reuse,
)


def schedule(action, modes, metric):
    repeats = 1 if action == "quick" else 3
    phases = (
        ["cold"]
        + ["warmup"] * (1 if action == "quick" else 2)
        + ["evaluation"] * dict(quick=2, main=8, supplemental=3)[action]
    )
    layers = (
        ["protocol", "http", *KINDS]
        if metric == "all"
        else ["protocol", "http"]
        if metric == "both"
        else [metric]
    )
    for layer in layers:
        if layer == "counts":
            for m in ("off", "base"):
                yield layer, 0, m, ["evaluation"]
            continue
        if layer == "prediction":
            for r in range(repeats):
                yield layer, r, "adaptive", phases
            continue
        arms = [m for m in modes if layer == "protocol" or m in JAC]
        for repeat in range(repeats):
            shift = repeat % max(1, len(arms))
            for mode in arms[shift:] + arms[:shift]:
                yield layer, repeat, mode, phases


def execute(args, out, env):
    scale = "quick" if args.action == "quick" else args.scale
    apps = args.app or list(
        GENERATORS if args.study != "main" or args.action == "supplemental" else APPS
    )
    modes = args.modes or [
        m for m in MODES if args.action != "supplemental" or m != "base"
    ]
    metric = args.metric or ("all" if args.action == "main" else "protocol")
    if args.action == "supplemental" and not args.study_selected:
        studies = (*STUDIES, "rtt")
    else:
        studies = [args.study]
    if (args.action == "supplemental" or args.study != "main") and not set(
        apps
    ) <= GENERATORS.keys():
        raise ValueError("Supplemental workloads: " + ", ".join(GENERATORS))
    if metric == "http" and not set(modes).intersection(JAC):
        raise ValueError("HTTP measures Jac modes only")
    if len(set(modes)) != len(modes) or len(set(apps)) != len(apps):
        raise ValueError("Duplicate app or mode")
    if metric in ("counts", "prediction", "all") and args.modes:
        raise ValueError("Use the fixed mode sets for counts, prediction and all")
    if metric in (*KINDS, "all") and (
        args.action == "supplemental" or args.study != "main"
    ):
        raise ValueError("Diagnostics use primary workload inputs")
    if metric == "prediction" and not PRED.intersection(apps):
        raise ValueError("No prediction workload selected")
    if metric == "utilization" and not set(modes).intersection(JAC):
        raise ValueError("Utilization needs Jac modes")
    jobs = (
        [] if args.action == "prepare" else list(schedule(args.action, modes, metric))
    )
    paper_supp = args.action == "supplemental" and scale == "paper"
    if paper_supp and (metric != "protocol" or "base" in modes):
        raise ValueError(
            "The published supplement measures protocol only and excludes Base"
        )
    if jobs and "VW_CLUSTER" not in env:
        raise ValueError(
            "Live measurements need a dedicated restartable cluster. See docs/TWO-HOST.md"
        )
    preflight(jobs, env)
    config = dict(
        action=args.action,
        apps=apps,
        studies=studies,
        scale=scale,
        jobs=jobs,
        restart="VW_CLUSTER" in env,
    )
    (out / "plan.json").write_text(json.dumps(config, indent=2))
    prepared = {}
    # Keep the protocol and HTTP campaigns in distinct working databases.
    campaigns = (
        [[j for j in jobs if j[0] == layer] for layer in ("protocol", "http", *KINDS)]
        if jobs
        else [[]]
    )
    for campaign in campaigns:
        if jobs and not campaign:
            continue
        for study in studies:
            layout = "main" if study == "rtt" else study
            for app in apps:
                if campaign and campaign[0][0] == "prediction" and app not in PRED:
                    continue
                if paper_supp and study == "main":
                    reuse(out, args.primary, app, study, "main", campaign)
                    continue
                family = APPS[app]["database_id"]
                key = (family, layout)
                if key not in prepared:
                    prepared[key] = prepare(app, scale, layout, env, out)
                if not jobs:
                    continue
                recipe = recipe_for(family, layout)
                points = [0, 1, 3] if study == "rtt" else recipe.get("sizes", ["main"])
                local = campaign
                if paper_supp:
                    local = [
                        (l, r, m, list(p))
                        for l, r, m, p in dict.fromkeys(
                            (l, r, alias_for(app, m), tuple(p))
                            for l, r, m, p in campaign
                        )
                    ]
                with trial_database(app, prepared[key], out, env) as trial:
                    seed, _ = seed_rows(family, recipe)
                    state = json.dumps(dict(database=trial, seed=seed))
                    for point in points:
                        task = workload(
                            app, layout, str(point) if study == "request" else "main"
                        )
                        task["scale"] = scale
                        measure(task, study, point, local, trial, state, env, out)
                        if paper_supp:
                            reuse(out, args.primary, app, study, point, campaign)
    from fold_live import fold

    if jobs:
        fold(out)
        from check_receipts import check

        summary = check(out, before_seal=True)
    else:
        summary = {"prepared": list(prepared.values())}
    (out / "complete.json").write_text(
        json.dumps({"passed": True, **summary}, indent=2)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    actions = dict(
        prepare="Build missing databases and validate existing ones",
        quick="Check complete inputs on small databases",
        main="Run primary workloads at paper scale",
        supplemental="Vary population, request size and RTT",
    )
    for name, help_text in actions.items():
        c = sub.add_parser(name, help=help_text, description=help_text)
        c.add_argument("--config", type=Path, default=ROOT / "experiment.toml")
        c.add_argument("--output", type=Path)
        group = c.add_mutually_exclusive_group(required=True)
        group.add_argument(
            "--app",
            nargs="+",
            choices=APPS,
            metavar="APP",
            help="One or more workloads. List with python3 scripts/database.py list",
        )
        group.add_argument(
            "--all", action="store_true", help="All workloads in the selected study"
        )
        if name == "supplemental":
            c.add_argument(
                "--primary",
                type=Path,
                default=OUT / "main",
                help="Completed primary run for the 6.5 GB reference",
            )
        if name != "main":
            c.add_argument(
                "--study",
                choices=(*STUDIES, "rtt"),
                help="Default: all studies for supplemental, main otherwise",
            )
        else:
            c.set_defaults(study=None)
        if name in ("prepare", "supplemental"):
            c.add_argument(
                "--scale",
                choices=["quick", "paper"],
                default="quick" if name == "prepare" else "paper",
            )
        else:
            c.set_defaults(scale="paper")
        if name != "prepare":
            c.add_argument(
                "--modes",
                choices=MODES,
                nargs="+",
                metavar="MODE",
                help=", ".join(MODES),
            )
            c.add_argument(
                "--metric", choices=["protocol", "http", "both", *KINDS, "all"]
            )
        else:
            c.set_defaults(metric=None, modes=None)
    plot = sub.add_parser("plot", help="Summarize a completed run and draw SVG charts")
    plot.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use Python without -O")
    if args.action == "plot":
        from trial_plot import plot_run

        return plot_run(args.directory)
    args.study_selected = args.study is not None
    args.study = args.study or "main"
    if not args.config.exists():
        parser.error(
            "Copy experiment.example.toml to experiment.toml and set the DB address"
        )
    env = connection(args.config)
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    out = args.output or OUT / (
        args.action + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    )
    out.mkdir(parents=True, exist_ok=False)
    print(out, flush=True)
    execute(args, out, env)


if __name__ == "__main__":
    main()
