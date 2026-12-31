"""Reconstruct the small, measured portion of each database before replication."""

import hashlib
import json
from uuid import UUID

from fixtures import CATALOG, ROOT, build
from datasets.request_scale import GENERATORS

RUNTIME = "jaclang.runtime.archetype"
LAYOUTS = ROOT / "datasets/layouts"


def digest(value, *, app=None):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    if app == "erpnext_cost_rollup":
        # The archived export normalized integral floats. Reproduce that
        # encoding for the checksum only, never for the database payload.
        def exported_number(token):
            number = float(token)
            return int(number) if number.is_integer() else number

        return digest(json.loads(encoded, parse_float=exported_number))
    return hashlib.sha256(encoded).hexdigest()


def recipe_for(app, study):
    recipe = json.loads((LAYOUTS / f"{app}.json").read_text())
    if study != "main":
        extra = LAYOUTS / "supplement" / f"{app}_{study}.json"
        recipe.update(json.loads(extra.read_text()))
    return recipe


def anchor(seq, uid, timestamp, fingerprints, record, owner=None, src=None, dst=None):
    """Mirror the persisted representation of a directed edge or node."""
    kind = "EdgeAnchor" if src else "NodeAnchor"
    name = record["type"]
    module = RUNTIME if name in ("Root", "GenericEdge") else "server"
    fields = record.get("fields", {})
    props = dict(
        id=uid,
        root=owner,
        access=None,
        persistent=True,
        __type__=kind,
        __module__=RUNTIME,
        archetype=dict(__type__=name, __module__=module, **fields),
    )
    if src:
        props.update(source=src, target=dst, is_undirected=False)
    else:
        props.update(version=0)
    return dict(
        seq=seq,
        id=uid,
        root_id=owner,
        kind=kind,
        arch_type=name,
        arch_module=module,
        fingerprint=fingerprints[name],
        src=src,
        dst=dst,
        undirected=False,
        props=props,
        version=0,
        format_version=1,
        updated_at=timestamp,
    )


def seed_rows(app, recipe):
    """Recover the import order, keys and timestamps of the native seed."""
    ids = recipe["ids"]
    stamps = iter(recipe["updated_at"])
    rows = []
    bindings = {}

    def append(record, timestamp, **links):
        i = len(rows)
        rows.append(
            anchor(i + 1, ids[i], timestamp, recipe["fingerprints"], record, **links)
        )

    for _ in range(4):
        append({"type": "Root"}, next(stamps))

    # A request-size image contains three distinct actors. Only the first is cloned.
    for size in recipe.get("sizes", [None]):
        fixture = GENERATORS[app](size, 42) if size else build(app)[0]
        actor = ids[len(rows)]
        append({"type": "Root"}, next(stamps))
        timestamp = next(stamps)
        keys = {"@actor": actor}
        for node in fixture["nodes"]:
            keys[node["id"]] = ids[len(rows)]
            append(node, timestamp, owner=actor)
        edges = list(fixture["edges"])
        if app in CATALOG:
            edges.insert(
                0, dict(source="@actor", target=fixture["entry"], type="GenericEdge")
            )
        for edge in edges:
            append(
                edge,
                timestamp,
                owner=actor,
                src=keys[edge["source"]],
                dst=keys[edge["target"]],
            )
        bindings[str(size or "main")] = {
            "actor": UUID(actor).hex,
            "mapping": {k: UUID(v).hex for k, v in keys.items() if k != "@actor"},
        }

    assert len(ids) == len(set(ids)) == len(rows)
    if digest(rows, app=app) != recipe["seed_sha256"]:
        raise ValueError(f"{app}: seed differs from the recorded PostgreSQL snapshot")
    return rows, bindings
