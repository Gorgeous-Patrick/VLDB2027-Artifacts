"""Separate HTTP diagnostic installer; never install in a latency experiment."""
from contextvars import ContextVar
from functools import wraps
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
from uuid import UUID
from utilization_observer import Observer, globals_for

_installed = None


def canonical_actor(value):
    return str(UUID(str(value)))


def dispatch_path(directory, request):
    return Path(directory)/(hashlib.sha256(request.encode()).hexdigest()+'.json')


def install():
    global _installed
    if os.environ.get('VW_UTILIZATION_DIAGNOSTIC') != '1' or _installed is not None:
        raise RuntimeError('Explicit, single separate utilization installation required')
    probe=importlib.import_module('continuation_probe')
    if not probe.ENABLED:raise RuntimeError('Existing request/drain observer required')
    runtime=importlib.import_module('jaclang.runtime.ttg_access_plan')
    planner=importlib.import_module('jaclang.data.query_planner')
    session=importlib.import_module('jaclang.server.session').Session
    store=importlib.import_module('jaclang.data.store').PgStore
    templates=importlib.import_module('jaclang.runtime.ttg_templates')
    dependency=importlib.import_module('jaclang.runtime.ttg_access_dependencies')
    server=importlib.import_module('jaclang.server.server')
    namespace=globals_for(server.ExecutionManager.spawn_walker_sync,'_run_function_with_occ')
    session_namespace=globals_for(session.get,'_capre_record_demand_access')
    observer=Observer().install(runtime=runtime,planner=planner,session_class=session,
        session_module=session_namespace,store_class=store,
        bind_template=templates.bind_template,dependency_value=dependency.dependency_value)
    directory=Path(os.environ['VW_UTIL_DISPATCH_DIR'])
    output=Path(os.environ['TTG_PERF_DIR'])/'utilization'
    output.mkdir(exist_ok=True)
    active=ContextVar('utilization_http_attempt',default=None)
    contexts={}

    def begin(original):
        @wraps(original)
        async def wrapped(root_id):
            ctx,token=await original(root_id)
            state=active.get()
            if state is not None:
                actual_root=object.__getattribute__(ctx,'__dict__').get('_user_root')
                actual_id=object.__getattribute__(actual_root,'__dict__').get('id') if actual_root is not None else None
                if canonical_actor(root_id)!=canonical_actor(state['actor']) or canonical_actor(actual_id)!=canonical_actor(state['actor']):
                    raise RuntimeError('Selected actor/context binding mismatch')
                if state.get('manager') is not None:raise RuntimeError('Multiple business request contexts')
                scope=observer.request_scope(workflow_id=state['workflow_id'],process_id=str(os.getpid()),
                    request_id=state['request'],transaction_id=state['request']+':unit',
                    actor=canonical_actor(root_id),session=ctx.mem,phase=state['phase'],stage=state['stage'])
                scope.__enter__();state['manager']=scope
                contexts[state['request']]=state
            return ctx,token
        return wrapped

    def run(original):
        @wraps(original)
        async def wrapped(*args,**kwargs):
            request,role,_=probe.binding()
            path=dispatch_path(directory,request) if request else None
            if role!='foreground' or path is None or not path.exists():
                return await original(*args,**kwargs)
            state=json.loads(path.read_text())
            if state['request']!=request:raise RuntimeError('Dispatch identity mismatch')
            marker=active.set(state)
            try:return await original(*args,**kwargs)
            finally:
                if state.get('manager') is not None:
                    state['manager'].__exit__(*sys.exc_info())
                active.reset(marker)
        return wrapped

    observer._patch(namespace,'_begin_request_context',begin)
    observer._patch(namespace,'_run_function_with_occ',run)

    def drain(original):
        @wraps(original)
        def wrapped(request,*args,**kwargs):
            result=original(request,*args,**kwargs)
            if request in contexts:
                observer.seal_request(request,drained=result.get('pending',0)==0)
                state=contexts.pop(request)
                path=output/(str(os.getpid())+'-'+hashlib.sha256(request.encode()).hexdigest()+'.json')
                observer.flush(path)
                result['utilization']=dict(path=str(path),diagnostic_only=True,
                    reference=dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()),
                    request_id=request,segment_id=state['workflow_id'],
                    business_workflow_id=state['business_workflow_id'],stage=state['stage'])
            return result
        return wrapped
    observer._patch(probe,'drain_after_response',drain)
    _installed=observer
    probe.event('utilization_installed',diagnostic_only=True,
        session_hook_namespace=session_namespace.values.get('__name__'),
        server_hook_namespace=namespace.values.get('__name__'))
    return observer
