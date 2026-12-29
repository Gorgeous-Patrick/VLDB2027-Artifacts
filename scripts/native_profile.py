"""Bind the paper's process-2 overlay after installing the native observers."""

import os
from pathlib import Path

import continuation_probe
import runtime


def emit(event):
    if event["kind"] in ("inline", "inline_declined"):
        public = (
            "published",
            "changed_count",
            "changed_in_targets",
            "traversal",
            "returned",
            "unique",
            "loaded",
            "paths",
            "puts",
            "estimator",
        )
        continuation_probe.event(
            "vw_owner_" + event["kind"], **{k: event[k] for k in public if k in event}
        )


def install():
    import jaclang
    import protocol_observer

    assert (
        Path(protocol_observer.__file__).resolve()
        == runtime.ROOT / "scripts/native/protocol_observer.py"
    )
    from jaclang.data.pgwire import PgWireConnection

    original = PgWireConnection._connect_socket

    def connect(connection, *args, **kwargs):
        result = original(connection, *args, **kwargs)
        assert connection._sock.getpeername() == (
            os.environ["PGHOST"],
            int(os.environ["PGPORT"]),
        )
        return result

    PgWireConnection._connect_socket = connect
    from jaclang.project.config import get_config
    from jaclang.scale.identity.user_manager import BIND_LOGIN_ROOT

    assert Path(jaclang.__file__).resolve().parent == runtime.ROOT / "jac/jaclang"
    assert BIND_LOGIN_ROOT and jaclang.ACCESS_POLICY == "owner_only"
    mode = os.environ["VW_PROFILE"]
    runtime.verify_mode(mode, get_config().run)
    if os.environ["TTG_PERF_SERVER_GENERATION"] == "2":
        runtime.install(
            emit, mode=mode, rw=os.environ["VW_WRITE"] == "1", receipts=Path.cwd()
        )
    else:
        # The unmeasured generations install only the native scalar renderer.
        import sys

        sys.path.insert(0, str(runtime.ROOT / "overlay"))
        import wire_record

        wire_record.install()
