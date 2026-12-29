"""Passive timing of the first Future.result inside the existing exact-demand join.

No waits are inserted. drain's subsequent completed-Future.result is excluded.
The outer join (including validation/publication) is separately recorded.
"""
from contextvars import ContextVar
from functools import wraps
from time import perf_counter_ns

SCOPE = ContextVar('db_wait_short_scope', default=None)
INSTALLED = False


def attach(run_class, future_class, emit):
    original_wait = run_class.wait_for_query
    original_result = future_class.result

    @wraps(original_result)
    def result(self, *args, **kwargs):
        scope = SCOPE.get()
        if scope is None or scope['seen']:
            return original_result(self, *args, **kwargs)
        scope['seen'] = True
        start = perf_counter_ns()
        try:
            return original_result(self, *args, **kwargs)
        finally:
            end = perf_counter_ns()
            emit('db_wait_prefetch', wait_start_ns=start, wait_end_ns=end)

    @wraps(original_wait)
    def wait(self, *args, **kwargs):
        scope = {'seen': False}
        token = SCOPE.set(scope)
        start = perf_counter_ns()
        try:
            return original_wait(self, *args, **kwargs)
        finally:
            end = perf_counter_ns()
            SCOPE.reset(token)
            if scope['seen']:
                emit('db_wait_join_scope', wait_start_ns=start, wait_end_ns=end)

    future_class.result = result
    run_class.wait_for_query = wait
    return original_wait, original_result


def install():
    global INSTALLED
    if INSTALLED:
        return
    from concurrent.futures import Future
    from jaclang.runtime.ttg_access_plan import BackgroundSQLRun
    import continuation_probe
    attach(BackgroundSQLRun, Future, continuation_probe.event)
    INSTALLED = True
