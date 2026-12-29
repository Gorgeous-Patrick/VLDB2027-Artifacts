"""Use the original serial HTTP client and JWT-checking Node servers."""

import json
import os
from pathlib import Path
from js_client import JSProcess

NATIVE = Path(__file__).parent / "native"
BASE = NATIVE.parents[1] / "baselines"


def run_external(job, token, secret, login_pid, before, check):
    name, mode = job["app"], job["mode"]
    source = "visitweave-large-db-external-20261216/server_rw.js"
    if mode == "dbridge":
        source = "visitweave-dbridge-round2-20261228/server.js"
    else:
        from fixtures import CATALOG

        if name in CATALOG:
            source = "visitweave-scale-db-20261215/server.js"
    js = JSProcess(
        Path.cwd(),
        app_directory=BASE / name / mode,
        workload=name,
        actor=job["actor"],
        jwt_secret=secret,
        expected_token=token,
        database_url=os.environ["DATABASE_URL"],
        children=[],
        environment={"NODE_PATH": str(BASE / "node_modules")},
        server_source=NATIVE / source,
    )
    try:
        js.start()
        pid = js.process.pid
        with open("rows.jsonl", "x") as f:
            for phase in job["phases"]:
                if job["mutation"]:
                    before()
                events = []
                requests = []
                for op in job["requests"]:
                    envelope, row = js.request(
                        op["js"], token, phase=phase, operation_id=op["id"]
                    )
                    assert list(envelope) == ["reports"]
                    assert json.dumps(
                        envelope["reports"], sort_keys=True, allow_nan=False
                    ) == json.dumps(
                        [op["expected"]], sort_keys=True, allow_nan=False
                    ), op["id"]
                    row["business_oracle_passed"] = True
                    r = row["server_record"]
                    spans = r["protocol_exchanges"]
                    assert spans and r["ready_for_query"] >= len(spans)
                    if job["mutation"]:
                        assert int(r["transaction_resolved_ns"]) <= int(
                            r["handler_response_ns"]
                        )
                        assert all(
                            int(e["ready_ns"]) <= int(r["transaction_resolved_ns"])
                            for e in spans
                        )
                    events.extend(
                        [int(e["send_ns"]), int(e["ready_ns"]), False] for e in spans
                    )
                    requests.append(
                        dict(
                            request_id=row["request_id"],
                            path="/workflow",
                            exchanges=len(spans),
                            statement_slots=sum(e["statement_count"] for e in spans),
                            pending=0,
                            request_bytes=sum(e["sent_bytes"] for e in spans),
                            response_bytes=r["database_received_bytes"],
                            body=Path(row["raw_response"]["path"]).name,
                            sha256=row["raw_response"]["sha256"],
                        )
                    )
                if job["mutation"]:
                    check(job["mutation"]["value"])
                print(
                    json.dumps(
                        dict(phase=phase, http_ns=0, events=events, requests=requests)
                    ),
                    file=f,
                    flush=True,
                )
    finally:
        js.stop()
    from server_time import js_wire

    js_wire(js.requests)
    Path("js-proof.json").write_text(
        json.dumps(
            dict(
                server=source,
                login_pid=login_pid,
                login="POST /user/login",
                business_pid=pid,
                requests=len(js.requests),
                verified=True,
            )
        )
    )
