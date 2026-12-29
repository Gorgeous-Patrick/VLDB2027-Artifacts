"""One overlay per isolated business process. Load before serving requests."""

from pathlib import Path
import sys
import os
import tempfile
import atexit
from importlib import import_module

ROOT = Path(__file__).resolve().parents[1]
FLAGS = dict(
    SHAPE="1m",
    SIMPLE="1",
    POST="1",
    TREAT="unnamed",
    VW_DIAG="both",
    EXCLUSION="local",
    JAC_QUERY_CACHE="1",
    JAC_QUERY_CACHE_BY_ORIGIN="0",
    JAC_DB_POOL="1",
)


MODES = ("off", "base-wait", "adaptive-wait", "adaptive-one-wait")


def install(emit=lambda event: None, *, mode="off", rw=False, receipts=None):
    if mode not in MODES:
        raise ValueError(mode)
    if any(
        k in os.environ
        for k in ("JAC_ACCESS_POLICY", "JAC_BIND_LOGIN_ROOT", "VW_DIAG_BOUND_LOGIN")
    ):
        raise RuntimeError("Unset access policy and login overrides before running")
    if receipts is None:
        tmp = tempfile.TemporaryDirectory(prefix="vw-proof-")
        atexit.register(tmp.cleanup)
        receipts = tmp.name
    path = Path(receipts).resolve()
    path.mkdir(exist_ok=True, parents=True)
    os.environ["TTG_ACCURACY_SERVICE_CONFIG"] = str(path / "service-config-2.json")
    if mode == "base-wait":
        os.environ.update(
            VW_PAIR_ARM="both",
            VW_SIMPLE_PAIR="1",
            VW_REQUEST_LANE="1",
            VW_RECV_BUFFER="0",
            VW_EDGE_CONTRACT="generic",
        )
    if not __debug__ or sys._is_gil_enabled():
        raise RuntimeError("Assertions and free threading required")
    os.environ.update(FLAGS)
    import jaclang

    assert Path(jaclang.__file__).resolve().parent == ROOT / "jac/jaclang"
    sys.path.insert(0, str(ROOT / "overlay"))
    from jaclang.runtime import ttg_access_plan as ap, ttg_recursive_call_runtime as rc
    import probe123, bg_prepared, shape, owner_inline

    for mod in (probe123, bg_prepared, shape, owner_inline):
        assert Path(mod.__file__).resolve() == ROOT / "overlay" / (mod.__name__ + ".py")
    for mod in (rc, ap):
        assert Path(mod.__file__).resolve().parent == ROOT / "jac/jaclang/runtime"
    if hasattr(ap, "_owner"):
        raise RuntimeError("Duplicate runtime installation")
    assert jaclang.ACCESS_POLICY == "owner_only"
    probe123.install(emit)
    assert ap.BackgroundSQLRun.enqueue is ap.enqueue and ap._owner is owner_inline
    assert not sys._is_gil_enabled()
    chain = ["declared_install"]
    if mode == "base-wait":
        chain.append("native_checkpoint")
    chain.append("inline_rows")
    if mode == "base-wait":
        chain.append("pair_overlay")
    chain.append("wire_record")
    if not rw:
        chain.append("root_txn")
    for name in chain:
        module = import_module(name)
        assert Path(module.__file__).resolve() == ROOT / "overlay" / (name + ".py")
        module.install()
    assert not sys._is_gil_enabled()
    print("Jac", jaclang.__file__, mode, "post4 + Atlas", *chain, flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=MODES, default="off")
    parser.add_argument("--rw", action="store_true")
    args = parser.parse_args()
    install(mode=args.mode, rw=args.rw)
