"""Non-timing campaigns. All observations must originate in this cell."""

from pathlib import Path
import gzip, hashlib, json, sys
from statistics import mean
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
OBS = ROOT / "scripts/observers"
sys.path.insert(0, str(OBS))
P = Path.cwd()
MENUS = {"contao_navigation", "typo3_menu"}
PRED = MENUS | {
    "openmrs_concept_set",
    "keycloak_attribute_inheritance",
    "openfga_check",
}
KINDS = ("counts", "prediction", "utilization")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def configure(job, observers):
    k = job["metric"]
    a = job["app"]
    if k == "counts":
        if a not in MENUS:
            return OBS / "counts/serve_count_bind_entries_v4.py", observers
        observers = observers + ["menu_projection_probe"]
    if k == "prediction":
        assert a in PRED and job["mode"] == "adaptive-wait"
        observers = observers + ["current_prediction_installer"]
    if k == "utilization":
        (P / "dispatch").mkdir()
        observers = (
            observers + (["terminal_observer"] if a in MENUS else []) + ["util_joined"]
        )
        installer = (
            "inline_demands"
            if a == "jdrive_rw"
            else "menu_alias_observer"
            if a in MENUS and job["mode"].startswith("adaptive")
            else "http_install"
        )
        observers.append(installer)
    return ROOT / "scripts/native/serve.py", observers


def dispatch(job, client, op, pid, ordinal, phase):
    rid = f"{client.generation}:{len(client.requests)}"
    stage = op["id"]
    app = job["app"]
    key = f"{app}-{ordinal // len(job['requests'])}"
    if job["metric"] == "counts" and app not in MENUS:
        ident = dict(
            case_id=app,
            app=app,
            scale=job["scale"],
            operation_id=stage,
            fixture_sha256=digest(P / "dataset/fixture.json"),
            input_fingerprint=hashlib.sha256(
                json.dumps(job["requests"], sort_keys=True).encode()
            ).hexdigest(),
            repeat_id="0",
            process_id=str(pid),
            workflow_id=key,
            policy_mode=job["mode"].split("-")[0],
            business_source_roots=[str(P)],
        )
        (P / "count-current-identity-g2.json").write_text(
            json.dumps(dict(identity=ident, http_request_id=rid, server_generation="2"))
        )
    if job["metric"] == "utilization":
        from http_install import dispatch_path

        item = dict(
            request=rid,
            actor=str(UUID(job["actor"])),
            phase=phase,
            stage=stage,
            workflow_id=key + ":" + rid,
            business_workflow_id=key,
        )
        dispatch_path(P / "dispatch", rid).write_text(json.dumps(item))


def catalog(seq, source=P):
    from jaclang.compiler.driver.program import JacProgram
    from jaclang.compiler.frontend import unitree as u
    from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan
    from compile_sites import compile_sites
    from recursive_member_map import map_recursive_members

    project = JacProgram()
    mod = project.compile(str(source / "server.jac"), no_cgen=True)
    assert not project.errors_had, project.errors_had
    walkers = []
    for arch in mod.get_all_sub_nodes(u.Archetype):
        if str(arch.arch_type.value) != "walker" or arch.name.value in (
            "SuiteImport",
            "VolumeReset",
        ):
            continue
        plan = compile_checkpoint_plan(arch)["access_plan"]
        blocks = []
        helpers = plan["background_sql"].get("recursive_calls", {})
        for key, b in plan.get("sql_blocks", {}).items():
            maps = []
            if key.startswith("call-block:"):
                maps = map_recursive_members(arch, b, helpers[b["ability"]])
                assert maps, key
            blocks.append(dict(block_id=key, descriptor=b, member_source_map=maps))
        if blocks:
            walkers.append(
                dict(
                    walker=arch.name.value,
                    blocks=blocks,
                    regions=plan.get("sql_regions", {}),
                    recursive_calls=helpers,
                )
            )
    cat = dict(
        passed=True,
        walkers=walkers,
        source_refs=[
            dict(path=str(p), sha256=digest(p))
            for p in sorted(source.glob("*.jac"))
            if p.is_file()
        ],
    )
    return compile_sites(cat, seq)


def graph(job, metadata, pid):
    ops = list(metadata)
    seq = []
    frames = {}
    scopes = 0
    if job["app"] in MENUS:
        raw = P / "demands.jsonl"
        for row in map(json.loads, raw.read_text().splitlines()):
            assert row["pid"] == pid
            i = ops.index(row["request"])
            seq.append([i, i, None, *row["site"][1:], row["seam"], row["origin_ids"]])
    else:
        raw = P / "count-observer-raw-g2.json"
        data = json.loads(raw.read_bytes())
        assert not data["dropped"] and data["bind_attempt_capture_passed"], data.get(
            "bind_attempt_validation_error"
        )
        names = [q["id"] for q in job["requests"]]
        for e in data["events"]:
            if e["kind"] == "sql_block_snapshot":
                assert e["snapshot_status"] == "captured"
                scopes += 1
                continue
            assert (
                e["kind"] == "native_access"
                and e["status"] == "returned"
                and e["frame_status"] == "tracked"
            )
            f = e["invocation_id"]
            assert f
            seq.append(
                [
                    names.index(e["operation_id"]),
                    scopes,
                    frames.setdefault(f, len(frames) + 1),
                    e["function"].split(".")[-1],
                    e["source_line"],
                ]
            )
    assert seq and {s[0] for s in seq} == set(range(len(ops)))
    return dict(plan=catalog(seq), seq=seq, trace=digest(raw)), [raw]


def capture(job, workflows, pid):
    kind = job["metric"]
    a = job["app"]
    meta = {
        q["request_id"]: dict(operation=q["operation_id"], phase=w["phase"])
        for w in workflows
        for q in w["business_requests"]
    }
    assert len(meta) == len(job["requests"]) * len(job["phases"])
    if kind == "counts":
        result, files = graph(job, meta, pid)
    elif kind == "prediction":
        from normalize import normalize

        path = P / "region-predictions.json"
        ledger = json.loads(path.read_bytes())
        assert ledger["integrity"]["passed"] and ledger["pid"] == pid
        obs = normalize(ledger, meta, digest(path), a, a)
        ev = [r for r in obs if r["phase"] == "evaluation"]
        valid = [
            r for r in ev if r["prediction"] is not None and r["actual"] is not None
        ]
        assert valid and all(
            r["forecast_event"] < r["native_entry_sequence"] for r in valid
        )
        result = dict(
            events=obs,
            scored=len(valid),
            unknown=len(ev) - len(valid),
            count_mse=mean((r["prediction"] - r["actual"]) ** 2 for r in valid),
            constant1_mse=mean((1 - r["actual"]) ** 2 for r in valid),
            mean_prediction=mean(r["prediction"] for r in valid),
            mean_actual=mean(r["actual"] for r in valid),
            mae=mean(abs(r["actual"] - r["prediction"]) for r in valid),
        )
        files = [path]
    else:
        from utilization_analyze import analyze, summary_from_rows, business_workflows

        segments = {}
        rows = []
        files = []
        for w in workflows:
            for q in w["business_requests"]:
                capture = q["post_response_drain"]["utilization"]
                ref = capture["reference"]
                p = Path(ref["path"])
                assert p.parent == P / "utilization" and digest(p) == ref["sha256"]
                assert capture["request_id"] == q["request_id"]
                segments[capture["segment_id"]] = capture["business_workflow_id"]
                chunk = json.loads(p.read_bytes())
                files.append(p)
                units = analyze(chunk)["workflows"]
                assert len(units) == 2 and all(
                    r["workflow_id"] == capture["segment_id"]
                    and str(r["process_id"]) == str(pid)
                    for r in units
                )
                rows.extend(units)
        assert len(segments) == len(meta)
        groups = business_workflows(summary_from_rows(rows), segments)
        assert len(groups) == len(workflows) * 2 and not any(
            "observer_error" in r["unknown_reasons"] for r in groups
        )
        result = dict(workflows=groups)
        if a in MENUS:
            path = P / "terminal-reads.jsonl"
            if path.exists():
                files.append(path)
                result["terminal_sets"] = [
                    dict(phase=meta[r["request"]]["phase"], **r)
                    for r in map(json.loads, path.read_text().splitlines())
                ]
    with gzip.open("diagnostic.json.gz", "xt", compresslevel=2) as f:
        json.dump(dict(app=a, mode=job["mode"], metric=kind, pid=pid, **result), f)
    with gzip.open("ledger.jsonl.gz", "xt", compresslevel=2) as f:
        for file in files:
            for line in file.read_text().splitlines():
                print(line, file=f)
