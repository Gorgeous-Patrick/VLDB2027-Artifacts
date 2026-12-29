"""Aggregate only newly captured non-timing records. Preserve unknowns."""

import csv, gzip, json
from collections import Counter, defaultdict
from statistics import mean
from diagnostics import PRED, MENUS, KINDS
from observers.replay_groups import replay
from trial import APPS, JAC


def table(path, rows, verify=False):
    if not rows:
        return
    if verify:
        with path.open() as stream:
            assert list(csv.DictReader(stream)) == [
                {k: "" if v is None else str(v) for k, v in r.items()} for r in rows
            ], path
    else:
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def average(rows, keys):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    out = []
    for k, rr in groups.items():
        assert sorted(r["repeat"] for r in rr) == list(range(len(rr)))
        values = {
            field: mean(r[field] for r in rr)
            if all(r[field] != None for r in rr)
            else None
            for field in rr[0]
            if field not in (*keys, "repeat")
        }
        out.append({**dict(zip(keys, k)), "processes": len(rr), **values})
    return out


def paired(app, off, base):
    assert off["plan"] == base["plan"], app
    key = lambda row: row if app in MENUS else [row[0], *row[2:]]
    assert list(map(key, off["seq"])) == list(map(key, base["seq"])), app
    return dict(
        app=app,
        case_id=app,
        label=APPS[app]["label"],
        plan=base["plan"],
        off=off["trace"],
        base=base["trace"],
        events=[x[:5] for x in base["seq"]],
    )


def usage(d, meta, n, wf):
    for unit in ("relationship", "payload"):
        rows = [
            r
            for r in d["workflows"]
            if r["phase"] == "evaluation" and r["unit"] == unit
        ]
        assert len(rows) == n
        c = Counter()
        for i, r in enumerate(rows):
            c.update(r["observed_counts"])
            wf.append(
                dict(
                    **meta,
                    unit=unit,
                    eval_index=i,
                    complete=int(r["complete"]),
                    reason=json.dumps(r["unknown_reasons"]),
                    **r["observed_counts"],
                )
            )
        valid = all(r["complete"] for r in rows)
        assert (
            c["U"] <= c["intersection"] <= min(c["P"], c["D"])
            and c["P_minus_U"] == c["P"] - c["U"]
        )

        def ratio(x, y):
            return c[x] / c[y] if valid and c[y] else None

        yield dict(
            **meta,
            unit=unit,
            complete=int(valid),
            **{
                k: c[k] if valid else None
                for k in ["P", "D", "U", "intersection", "P_minus_U"]
            },
            accuracy=ratio("intersection", "P"),
            coverage=ratio("intersection", "D"),
            effective=ratio("U", "D"),
            overfetch_fraction=ratio("P_minus_U", "P"),
        )


def fold(directory, verify=False):
    plan = json.loads((directory / "plan.json").read_bytes())
    graphs = {}
    pred = []
    util = []
    wf = []
    terminal = []
    count = 0
    for app in plan["apps"]:
        for layer, r, mode, phases in plan["jobs"]:
            if layer not in KINDS or (layer == "prediction" and app not in PRED):
                continue
            path = directory / f"{app}-main-main-{layer}-{r}-{mode}"
            with gzip.open(path / "diagnostic.json.gz", "rt") as f:
                d = json.load(f)
            assert (app, layer, JAC[mode]) == (d["app"], d["metric"], d["mode"])
            assert json.loads((path / "post-proof.json").read_bytes())["verified"]
            assert (path / "ledger.jsonl.gz").stat().st_size > 0
            (restart,) = map(
                json.loads, (path / "restart.jsonl").read_text().splitlines()
            )
            assert (
                restart["stage"] == "business"
                and restart["log_min_duration_statement"] == -1
            )
            count += 1
            if layer == "counts":
                graphs.setdefault(app, {})[mode] = d
            elif layer == "prediction":
                pred.append(
                    dict(
                        app=app,
                        repeat=r,
                        **{
                            k: d[k]
                            for k in (
                                "count_mse",
                                "constant1_mse",
                                "mean_prediction",
                                "mean_actual",
                                "scored",
                                "unknown",
                                "mae",
                            )
                        },
                    )
                )
            else:
                meta = dict(app=app, mode=mode, repeat=r)
                util.extend(usage(d, meta, phases.count("evaluation"), wf))
                terminal.extend(dict(**meta, **t) for t in d.get("terminal_sets", []))
    if graphs:
        p = directory / "graph-counts"
        inputs = [paired(a, **pair) for a, pair in graphs.items()]
        groups = [replay(x) for x in inputs]
        if not verify:
            p.mkdir(exist_ok=True)
        table(p / "graph-counts.csv", [r for r, g in groups], verify)
        for name, rows in [
            ("input", inputs),
            ("assignments", [dict(app=r["app"], groups=g) for r, g in groups]),
        ]:
            target = p / (name + ".jsonl.gz")
            if verify:
                with gzip.open(target, "rt") as f:
                    assert list(map(json.loads, f)) == json.loads(json.dumps(rows))
            else:
                with gzip.open(target, "wt") as f:
                    for row in rows:
                        print(json.dumps(row), file=f)
    for name, rows, keys in [
        ("prediction", pred, ["app"]),
        ("usage", util, ["app", "mode", "unit"]),
    ]:
        table(directory / (name + "-process.csv"), rows, verify)
        table(directory / (name + ".csv"), average(rows, keys), verify)
    table(directory / "usage-eval-workflows.csv", wf, verify)
    table(directory / "terminal-reads.csv", terminal, verify)
    return count
