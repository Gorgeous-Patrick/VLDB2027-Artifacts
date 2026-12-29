"""Resolve measured operations, actor IDs and independent expected results."""

import json
from fixtures import ROOT, CATALOG, build
from graph_seed import GENERATORS, recipe_for, seed_rows
from database import catalog


def workload(app, study, point):
    family = catalog()[app]["database_id"]
    recipe = recipe_for(family, study)
    _, bindings = seed_rows(family, recipe)
    actor = bindings[point]["actor"]
    mapping = bindings[point]["mapping"]
    source = ROOT / "workloads" / app
    ops = json.loads((source / "operations.json").read_bytes())
    fixture, oracle = build(family)
    if study == "request":
        fixture = GENERATORS[app](int(point), 42)
        if app != "jdrive":
            for op in ops:
                kind, index = op["target_key"].split(":")
                op["target_key"] = f"{kind}:{int(index):05d}"
    else:
        assert fixture == json.loads((source / "dataset/fixture.json").read_text())
    assert set(mapping) == {n["id"] for n in fixture["nodes"]}
    mutation = None
    if app.endswith("_rw"):
        if app == "jdrive_rw":
            key, field, value = "folder:1", "trashed", True

            def read():
                return oracle(fixture, mapping)["reports"][0]["entries"]
        else:
            (key,) = [
                n["id"]
                for n in fixture["nodes"]
                if n["type"] == "DirectGrant"
                and n["fields"]["subject"] == "bob"
                and n["fields"]["not_before"] <= 100 < n["fields"]["expires"]
            ]
            field, value = "expires", 50

            def read():
                return oracle(fixture, ops[0])

        fields = next(n["fields"] for n in fixture["nodes"] if n["id"] == key)
        before, old = read(), fields[field]
        fields[field] = value
        after = read()
        fields[field] = old
        assert before != after
        mutation = dict(id=mapping[key], field=field, value=value, old=old)
        expected = [
            dict(
                before=before,
                after=after,
                target_id=mapping[key],
                old_value=old,
                new_value=value,
            )
        ]
    elif app == "jdrive":
        expected = oracle(fixture, mapping)["reports"]
    elif study == "request":
        if app == "openfga_check":
            # The main graph validator hardcodes the unpadded actor entry key.
            # Validate that edge here. The authorization closure starts at target_key.
            entries = [e for e in fixture["edges"] if e["type"] == "SuiteEntry"]
            assert entries == [
                dict(source="@actor", type="SuiteEntry", target="obj:00000")
            ]
            fixture = dict(
                fixture, edges=[e for e in fixture["edges"] if e not in entries]
            )
        expected = [oracle(fixture, op) for op in ops]
    else:
        saved = json.loads((source / "expected.json").read_bytes())
        if app == "daytrader":
            expected = [saved]
        elif app in CATALOG:
            expected = [row["report"] for row in saved]
        else:
            expected = [saved[op["op_id"]] for op in ops]

    requests = []
    for op, output in zip(ops, expected, strict=True):
        body = dict(op.get("body", op.get("payload", {})))
        if mutation:
            body["target_id"] = mutation["id"]
        js = body.copy()
        if mutation:
            js["mutation_target_id"] = js.pop("target_id")
        target = mapping[op["target_key"]] if "target_key" in op else None
        if target:
            js["folder_id" if app.startswith("jdrive") else "target_id"] = target
        requests.append(
            dict(
                id=op["op_id"],
                walker=op["walker"],
                target=target,
                body=body,
                js=js,
                expected=output,
            )
        )
    return dict(app=app, actor=actor, requests=requests, mutation=mutation)
