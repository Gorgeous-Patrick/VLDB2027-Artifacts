"""Verify one workflow in the private local validation cluster."""

from pathlib import Path
import os, sys, json, shutil, re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import runtime

app, mode = sys.argv[1:3]
rebuilt = "--rebuilt" in sys.argv
database = "postgres"
if rebuilt:
    from database import catalog, database_name
    from graph_seed import seed_rows, recipe_for

    family = catalog()[app]["database_id"]
    database = database_name(family)

if not __debug__ or not re.fullmatch(
    r"postgresql://vwtest:[a-f0-9]{48}@127[.]0[.]0[.]1:[0-9]+/" + re.escape(database),
    os.environ["JAC_DB_URL"],
):
    raise RuntimeError("Run through matrix.py with assertions enabled")
if not (Path.cwd() / "data/postmaster.pid").exists():
    raise RuntimeError("Missing disposable cluster")
assert mode in runtime.MODES and Path.cwd().parent == ROOT / "out"
assert app in {q.name for q in (ROOT / "workloads").iterdir() if q.is_dir()}
source = ROOT / "workloads" / app
path = Path.cwd()
shutil.copytree(source, path, dirs_exist_ok=True)
shutil.copyfile(ROOT / "experiments/modes" / (mode + ".toml"), path / "jac.toml")
sys.path.insert(0, str(path))
os.environ["TTG_DATASET"] = str(path / "dataset")
runtime.install(mode=mode, rw=app.endswith("_rw"), receipts=path)
from jaclang import JacRuntimeInterface as Jac, JacRuntime
from jaclang.runtime.archetype import Root
from jaclang.project.config import get_config
import server

runtime.verify_mode(mode, get_config().run)
print("config", str(get_config().run.prefetching))


def enter(actor=None):
    context = Jac.create_j_context(None, str(path), str(path / "server.jac"))
    JacRuntime.set_context(context)
    if actor:
        context.set_user_root(actor)
    return context


def spawn(cls, target, **kw):
    context = Jac.get_context()
    context.reports.clear()
    w = cls(**kw)
    import contextlib

    with open(os.devnull, "w") as null, contextlib.redirect_stdout(null):
        Jac.spawn(w, target)
    assert not context.diagnostics, str(context.diagnostics)[:160]
    return list(w.reports)


if rebuilt:
    _, bindings = seed_rows(family, recipe_for(family, "main"))
    actor = bindings["main"]["actor"]
    mapping = bindings["main"]["mapping"]
else:
    ctx = enter()
    Jac.root()
    user = Root()
    Jac.save(user)
    actor = Jac.object_ref(user)
    ctx.mem.commit()
    ctx.close()
    ctx = enter(actor)
    (mapping,) = spawn(server.SuiteImport, Jac.root(), roots={"user:0": actor})
    ctx.mem.commit()
    ctx.close()
print("seed", len(mapping), flush=True)
# Bulk import has just completed. Do not depend on asynchronous autovacuum.
from jaclang.data.pgwire import PgWireConnection
from urllib.parse import urlsplit

u = urlsplit(os.environ["JAC_DB_URL"])
db = PgWireConnection(
    user=u.username,
    password=u.password,
    host=u.hostname,
    port=u.port,
    database=database,
)
try:
    db.run("ANALYZE anchors")
finally:
    db.close()
ops = json.loads((path / "operations.json").read_bytes())
import subprocess, dataclasses, asyncio
from fixtures import build, CATALOG
from uuid import UUID


def normalize(x):
    if dataclasses.is_dataclass(x):
        return {
            f.name: normalize(getattr(x, f.name))
            for f in dataclasses.fields(x)
            if not f.name.startswith("_")
        }
    if isinstance(x, dict):
        return {k: normalize(v) for k, v in x.items()}
    if isinstance(x, (tuple, list)):
        return [normalize(v) for v in x]
    return x


fixture, oracle = build(
    app.removesuffix("_rw") if app != "openfga_rw" else "openfga_check"
)
assert fixture == json.loads((path / "dataset/fixture.json").read_text())
assert set(mapping) == {n["id"] for n in fixture["nodes"]} and len(
    set(mapping.values())
) == len(mapping)
rw = app.endswith("_rw")
mutation = None
if rw:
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

    mutation = dict(id=mapping[key], field=field, value=value)
    record = next(n["fields"] for n in fixture["nodes"] if n["id"] == key)
    before, old = read(), record[field]
    record[field] = value
    after = read()
    assert before != after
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
else:
    saved = json.loads((path / "expected.json").read_bytes())
    if app == "daytrader":
        expected = [saved]
    elif app in CATALOG:
        expected = [r["report"] for r in saved]
    else:
        expected = [saved[op["op_id"]] for op in ops]
assert len(ops) == len(expected)


def params(op):
    b = dict(op.get("body", op.get("payload", {})))
    if rw:
        b["target_id"] = mutation["id"]
    return b


def js(op):
    b = params(op)
    if rw:
        b["mutation_target_id"] = b.pop("target_id")
    if "target_key" in op:
        b["folder_id" if app.startswith("jdrive") else "target_id"] = mapping[
            op["target_key"]
        ]
    return b


if mode == "off":
    subprocess.run(
        ["node", ROOT / "scripts/js_workflow.js"],
        check=True,
        timeout=150,
        text=True,
        input=json.dumps(
            dict(
                app=app,
                database=database,
                actor=actor,
                requests=list(map(js, ops)),
                expected=expected,
                mutation=mutation,
            )
        ),
    )


def state():
    ctx = enter()
    data = ctx.mem.store.rows(
        "SELECT id::text,kind,arch_type,root_id::text,props->'archetype',src::text,dst::text FROM anchors ORDER BY id",
        {},
    )
    ctx.close()
    return {
        UUID(str(i)).hex: [
            k,
            t,
            r,
            json.loads(props) if isinstance(props, str) else props,
            s,
            d,
        ]
        for i, k, t, r, props, s, d in data
    }


initial = state()
for i, op in enumerate(ops):
    ctx = enter()
    ctx.mem.read_scope_enter()
    asyncio.run(ctx.aset_user_root(actor))
    target = (
        Jac.get_object(mapping[op["target_key"]])
        if op.get("target_key")
        else Jac.root()
    )
    reports = spawn(getattr(server, op["walker"]), target, **params(op))
    if not rw:
        assert len(reports) == 1, (op["op_id"], len(reports))
    else:
        assert sum(isinstance(x, dict) and "vw_rw_result" in x for x in reports) == 1
    result = normalize(reports[-1])
    if rw:
        result = result["vw_rw_result"]
    assert json.dumps(result, sort_keys=True, allow_nan=False) == json.dumps(
        expected[i], sort_keys=True, allow_nan=False
    ), (op["op_id"], str(result)[:290], str(expected[i])[:290])
    ctx.mem.read_scope_exit()
    ctx.mem.commit()
    ctx.close()
if rw:
    initial[mutation["id"]][3][field] = value
current = state()
assert current == initial, [i for i in initial if initial[i] != current.get(i)][:5]
if rw:
    ctx = enter(actor)
    [reset] = spawn(server.VolumeReset, Jac.root(), target_id=mutation["id"])
    assert reset == dict(target_id=mutation["id"], value=old)
    ctx.mem.commit()
    ctx.close()
    initial[mutation["id"]][3][field] = old
    assert state() == initial, "reset did not restore the original business state"
print("PASS Jac", app, mode, len(ops))
