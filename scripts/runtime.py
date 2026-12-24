"""One overlay per isolated business process. Load before serving requests."""
from pathlib import Path
import sys
import os

ROOT = Path(__file__).resolve().parents[1]
FLAGS = dict(SHAPE='1m', SIMPLE='1', POST='1', TREAT='unnamed',
             VW_DIAG='both', EXCLUSION='local', JAC_QUERY_CACHE='1',
             JAC_QUERY_CACHE_BY_ORIGIN='0', JAC_DB_POOL='1')


def install(emit=lambda event: None):
    if not __debug__ or sys._is_gil_enabled():
        raise RuntimeError('Assertions and free threading required')
    os.environ.update(FLAGS)
    import jaclang
    assert Path(jaclang.__file__).resolve().parent == ROOT/'jac/jaclang'
    sys.path.insert(0, str(ROOT/'overlay'))
    from jaclang.runtime import ttg_access_plan as ap, ttg_recursive_call_runtime as rc
    import probe123, bg_prepared, shape, owner_inline
    for mod in (probe123, bg_prepared, shape, owner_inline):
        assert Path(mod.__file__).resolve() == ROOT/'overlay'/(mod.__name__+'.py')
    for mod in (rc, ap):
        assert Path(mod.__file__).resolve().parent == ROOT/'jac/jaclang/runtime'
    if hasattr(ap, '_owner'):
        raise RuntimeError('Duplicate runtime installation')
    probe123.install(emit)
    assert ap.BackgroundSQLRun.enqueue is ap.enqueue and ap._owner is owner_inline
    assert not sys._is_gil_enabled()
    print("Jac", jaclang.__file__, "post4 + Atlas enabled")


if __name__ == '__main__':
    install()
