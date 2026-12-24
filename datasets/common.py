"""Seeded physical graphs and suite adapter shared by four unclassified ports."""
from collections import defaultdict
from pathlib import Path
from random import Random
import json
import shutil

ROOT = Path(__file__).resolve().parent
SIZES = ("small", "moderate", "larger")


def op(name, target, walker, **body):
    return dict(op_id=name, target_key=target, walker=walker, body=body)


class Graph:
    def __init__(self):
        self.nodes = {}
        self.edges = []

    def node(self, key, kind, **fields):
        if not key or key in self.nodes or key == "@actor":
            raise ValueError(key)
        self.nodes[key] = dict(id=key, type=kind, fields=dict(key=key, **fields))
        return key

    def edge(self, source, kind, target, **fields):
        self.edges.append(dict(source=source, type=kind, target=target, fields=fields))

    def finish(self, app, scale, seed, **metadata):
        if scale not in SIZES or seed != 42:
            raise ValueError("Use a declared scale and seed 42")
        nodes, edges = list(self.nodes.values()), list(self.edges)
        rng = Random(seed)
        rng.shuffle(nodes)
        rng.shuffle(edges)
        return dict(nodes=nodes, edges=edges, metadata=dict(
            app=app, scale=scale, seed=seed, nodes=len(nodes), edges=len(edges),
            constructed=True, production_frequency_claim=False,
            classification="candidate_unverified", **metadata))


def project(fixture, types):
    """Validate graph shape and project to keyed tables independent of storage order."""
    data = {n["id"]: n["fields"] for n in fixture["nodes"]}
    kinds = {n["id"]: n["type"] for n in fixture["nodes"]}
    assert len(data) == len(fixture["nodes"]) and "@actor" not in data
    assert all(k == row["key"] for k, row in data.items())
    kinds["@actor"] = "Root"
    out = defaultdict(list)
    unique = set()
    for e in fixture["edges"]:
        src, role, dst = e["source"], e["type"], e["target"]
        assert (kinds[src], kinds[dst]) == types[role]
        assert (src, role, dst) not in unique
        unique.add((src, role, dst))
        out[src, role].append(dst)
    reached, todo = set(), ["@actor"]
    by_src = defaultdict(list)
    for src, _, dst in unique:
        by_src[src].append(dst)
    while todo:
        key = todo.pop()
        if key not in reached:
            reached.add(key)
            todo.extend(by_src[key])
    assert reached == set(kinds)
    return data, out


def tree_tables(fixture, kind, edge):
    data, out = project(fixture, {"SuiteEntry": ("Root", kind), edge: (kind, kind)})
    assert out["@actor", "SuiteEntry"] == ["root"]
    kids = defaultdict(list)
    for key, page in data.items():
        if key != "root":
            assert page["parent_id"] in data
            kids[page["parent_id"]].append(page)
    for key in data:
        kids[key].sort(key=lambda p: p["position"])
        assert len({p["position"] for p in kids[key]}) == len(kids[key])
        assert sorted(p["key"] for p in kids[key]) == sorted(out[key, edge])
    return data, kids

class Candidate:
    def __init__(self, module, app, scale, seed):
        if app != module.APP:
            raise ValueError(app)
        self.module = module
        self.app, self.scale, self.seed = app, scale, seed
        self.fixture = module.make_fixture(scale, seed)
        self.operations = module.operations(scale)
        self.shape = module.validate_fixture(self.fixture)
        ids = {n["id"] for n in self.fixture["nodes"]}
        assert all(o["target_key"] in ids for o in self.operations)
        assert len({o["op_id"] for o in self.operations}) == len(self.operations)

