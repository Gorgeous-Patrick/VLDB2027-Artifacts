"""Transport adapters and actual Jac function-global binding. No native imports."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import inspect
from types import FunctionType
from uuid import UUID
from utilization_observer_base import Observer as BaseObserver


class Globals:
    """Attribute-compatible view over the globals an actual function uses."""
    def __init__(self, values):
        object.__setattr__(self, 'values', values)
    def __getattr__(self, name):
        try: return self.values[name]
        except KeyError: raise AttributeError(name) from None
    def __setattr__(self, name, value):
        self.values[name] = value


def globals_for(function, symbol):
    current = function
    while current is not None:
        values = getattr(current, '__globals__', {})
        if symbol in values:
            return Globals(values)
        current = getattr(current, '__wrapped__', None)
    raise ValueError('Actual function globals lack required symbol: ' + symbol)


class Observer(BaseObserver):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._aliases = []
        self._deferred = {}
        self._payload_transport = ContextVar('utilization_payload_transport',default=False)

    def _patch(self, owner, name, factory):
        old = getattr(owner, name)
        super()._patch(owner, name, factory)
        new = getattr(owner, name)
        values = owner.values if isinstance(owner, Globals) else vars(owner)
        for value in list(values.values()):
            functions = list(vars(value).values()) if isinstance(value, type) else [value]
            for function in functions:
                if isinstance(function, (staticmethod, classmethod)):
                    function = function.__func__
                while isinstance(function, FunctionType):
                    namespace = function.__globals__
                    if namespace.get(name) is old:
                        namespace[name] = new
                        self._aliases.append((namespace, name, old, new))
                    function = getattr(function, '__wrapped__', None)

    def close(self, path):
        for namespace, name, old, new in reversed(self._aliases):
            if namespace.get(name) is new:
                namespace[name] = old
        return super().close(path)

    @contextmanager
    def request_scope(self, **fields):
        """Same task enters/exits; completion is sealed after ordinary HTTP drain."""
        session = fields.pop('session')
        scope = dict(fields, mem=session)
        if self._scope.get() is not None:
            raise ValueError('Concurrent/nested business scope')
        request = scope['request_id']
        if request in self._deferred:
            raise ValueError('Duplicate HTTP request identity')
        self._deferred[request] = scope
        self.emit(scope, 'begin', request_id=request, transaction_id=scope['transaction_id'], actor=scope['actor'])
        self._active += 1
        token = self._scope.set(scope)
        try:
            yield
            scope['business_complete'] = True
        finally:
            self._active -= 1
            self._scope.reset(token)

    def seal_request(self, request, drained):
        scope = self._deferred.pop(request)
        jobs = [j for j in self._jobs.values() if j['scope'] is scope]
        pending = [j for j in jobs if not j.get('future') or not j['future'].done()]
        if pending or not drained:
            self.unknown(scope, 'all', 'post_response_drain_not_complete')
        self.emit(scope, 'end', complete=bool(scope.get('business_complete') and drained and not pending))

    def install(self, **kwargs):
        planner, runtime = kwargs['planner'], kwargs['runtime']
        super().install(**kwargs)
        probe = self
        def prepare(original):
            @wraps(original)
            def wrapped(*args, **kw):
                result = original(*args, **kw)
                state = probe._worker.get()
                if state is not None:
                    state['prepared'] = result
                return result
            return wrapped
        self._patch(runtime, '_background_batch_demands', prepare)
        def payload_transport(original):
            @wraps(original)
            def wrapped(store,*args,**kw):
                token=probe._payload_transport.set(True)
                try:return original(store,*args,**kw)
                finally:probe._payload_transport.reset(token)
            return wrapped
        self._patch(kwargs['store_class'],'load_full',payload_transport)

        # Replace base's conservative typed wrapper with exact typed demand join.
        self._patch(planner, 'resolve_ttg_path', self._typed_wrapper)
        def put(original):
            @wraps(original)
            def wrapped(mem,key,value):
                result=original(mem,key,value)
                access=probe._access.get()
                if access is not None and access.get('typed') and key[0]=='pairs':
                    access['native_put']=key
                return result
            return wrapped
        self._patch(kwargs['session_class'],'query_cache_put',put)

        return self

    def _tree_native_key(self, job, traversal, rid, source, row):
        key = super()._tree_native_key(job, traversal, rid, source, row)
        cert = job['tree']; mode = 'gated' if job['actor'] else 'open'
        descriptors = (cert['native'][mode] if traversal == 'output_tree' else
                       cert['native_rules'][mode][str(rid)])
        if 'typed' in descriptors:
            # Use the exact already-bound pair params, replacing only SQL/template.
            params = dict(key[3])
            values = {name: params[name] for name, _, _ in descriptors['typed']['slots']}
            typed = self._bind_template(descriptors['typed'], values)
            typed_key = self._query_key('ttg_path', typed.sql, typed.params, 1)
            state = self._worker.get()
            if state is not None:
                state.setdefault('typed_keys', {})[self.freeze(typed_key)] = self.freeze(key)
        state=self._worker.get()
        if state is not None and traversal in ('output_tree','effect_graph'):
            shape=job['tree_shape'] if traversal=='output_tree' else job['graph_shapes'][rid]
            self._bind_alias(state,source,shape,key)
        return key

    def _bind_alias(self,state,source,shape,key):
        alias=('ttg_compiled_pairs_v1',(UUID(str(source)),),shape,state['job']['actor'])
        state.setdefault('compiled_keys',{}).setdefault(self.freeze(alias),set()).add(self.freeze(key))

    def _finite_key(self,state,item,source):
        values=dict(item['values'],origin=(str(source),))
        native=self._bind_template(item['descriptors']['native'],values)
        key=self._query_key('pairs',native.sql,native.params,len(item['spec']['hops']))
        shape=state['job'].get('shapes',{}).get(item['demand']['id'])
        if shape is not None:self._bind_alias(state,source,shape,key)
        return key

    def _tree_batch(self,state,queries,result):
        job=state['job'];setup=5 if job['isolation']=='serializable' else 4
        if len(result)==setup+1:
            traversal=job['tree'].get('traversal','output_tree')
            for row in result[setup]:
                if traversal=='access_dependencies' and len(row)==10:
                    rid,source,target=row[:3]
                elif len(row) in (11,12,15):
                    source,target=row[:2];rid=row[11] if len(row)>11 else None
                else:continue
                if target is None and rid != -1:
                    self._tree_native_key(job,traversal,rid,UUID(str(source)),row)
        yield from super()._tree_batch(state,queries,result)

    def _record_batch(self, state, args, kwargs, result):
        if self._payload_transport.get():
            self.emit(state['scope'],'payload_transport_batch',unit='payload',job_id=state['job_id'],
                statement_row_counts=[len(rows) for rows in result])
            return
        if state['job'].get('tree'):
            return super()._record_batch(state, args, kwargs, result)
        queries = args[0] if args else kwargs['queries']
        for key,target,edge,member in self._finite(state,queries,result):
            if len(self.events)>=self.max_events:
                self.dropped+=1
                raise ValueError('Finite member capture bound')
            identity=('relationship',state['validity'],self.freeze(key),str(target),str(edge) if edge else None)
            copy=self.fetched(state['scope'],'relationship',identity,job_id=state['job_id'],batch='rows_batch',member=member)
            state['fetched'].setdefault(identity,[]).append(copy)
        state['decoded']=True

    def _finite(self, state, queries, results):
        job = state['job']; prepared = state['prepared']
        setup = 5 if job['isolation'] == 'serializable' else 4
        if len(queries) != len(results) or queries[setup-1][0] != 'SELECT pg_backend_pid()':
            raise ValueError('Finite transport setup mismatch')
        items = [p for p in prepared if 'lookup' not in p]
        groups = [[p] for p in items]
        fused_position = None
        pair = job['program'].get('finite_block') or job.get('profile_pair')
        if pair:
            selected = [p for p in prepared if 'demand' in p and p['demand']['id'] in pair['ids']]
            if len(selected) == len(pair['ids']) and [p['demand']['id'] for p in selected] == pair['ids']:
                positions = [items.index(p) for p in selected]
                if positions == list(range(positions[0], positions[0]+len(selected))):
                    groups[positions[0]:positions[-1]+1] = [selected]
                    fused_position = positions[0]
        if len(results)-setup != len(groups):
            raise ValueError('Finite statement/source cardinality mismatch')
        for statement, (group, rows) in enumerate(zip(groups, results[setup:])):
            fused = statement == fused_position
            if not fused:
                compiled = group[0]['compiled']
                if queries[setup+statement] != (compiled.sql, compiled.params):
                    raise ValueError('Actual finite query differs from prepared query')
            else:
                prefix = 'block' if job['program'].get('finite_block') else 'pair'
                values = {f'{prefix}_origin_{i}':UUID(str(p['origin'])) for i,p in enumerate(group)}
                if job['actor']: values.update(actor_uuid=UUID(job['actor']),actor_text=job['actor'])
                compiled = self._bind_template(pair['templates']['gated' if job['actor'] else 'open'],values)
                if queries[setup+statement] != (compiled.sql, compiled.params):
                    raise ValueError('Actual fused query differs from bound certificate')
            if not fused and not group[0]['demand'].get('linear') and job.get('sql_region') is None:
                self._finite_key(state,group[0],group[0]['origin'])
            for member,row in enumerate(rows):
                if fused:
                    if len(row)!=8 or type(row[0]) is not int or row[0] not in range(len(group)):
                        raise ValueError('Fused transport row shape/slot')
                    item=group[row[0]];source=UUID(str(row[1]));target,edge=row[2:4]
                    if source != item['origin']: raise ValueError('Fused origin mismatch')
                else:
                    item=group[0]
                    if item['demand'].get('linear') or job.get('sql_region') is not None:
                        if len(row)!=9: raise ValueError('Linear/sqlregion transport width')
                        source=UUID(str(row[2]));target,edge=row[3:5]
                    else:
                        if len(row)!=2: raise ValueError('Finite pair transport width')
                        source=item['origin'];target,edge=row
                key=self._finite_key(state,item,source)
                if target is None and (fused or item['demand'].get('linear') or job.get('sql_region') is not None):
                    tail=row[3:] if fused else row[4:]
                    if any(value is not None for value in tail):
                        raise ValueError('Malformed empty transport marker')
                    self.emit(state['scope'],'physical_empty_or_marker',job_id=state['job_id'],member=[statement,member])
                    continue
                if target is None and edge is None:
                    raise ValueError('Null finite pair has no data identity')
                yield key, UUID(str(target)) if target is not None else None, UUID(str(edge)) if edge else None, (statement,member)

    def _worker_result(self, state, result):
        puts=result.get('puts',())
        # Alias identity comes from certificate/query shape, including empty groups.
        native_result=dict(result,puts=[(k,v) for k,v in puts if k[0]!='ttg_compiled_pairs_v1']) if 'puts' in result else result
        super()._worker_result(state,native_result)
        by_key={self.freeze(k):v for k,v in puts if k[0]=='pairs'}
        for key,value in puts:
            if key[0]!='ttg_compiled_pairs_v1':continue
            candidates=state.get('compiled_keys',{}).get(self.freeze(key),set())
            native=by_key.get(next(iter(candidates))) if len(candidates)==1 else None
            source=self._sources.get(('query',self.token(native))) if native is not None else None
            members=[(str(p[0]),str(p[1]) if p[1] else None) for p in value[0]]
            if source and not value[1] and members==[(i[-2],i[-1]) for i in source['identities']]:
                self._sources[('query',self.token(value))]=source
            else:
                self.unknown(state['scope'],'relationship','compiled_alias_certificate_binding_missing_or_ambiguous')
        for key,value in puts:
            if key[0]!='ttg_path': continue
            canonical=state.get('typed_keys',{}).get(self.freeze(key))
            native=by_key.get(canonical)
            source=self._sources.get(('query',self.token(native))) if native is not None else None
            if source and [(str(p[0]),str(p[1]) if p[1] else None) for p in value] == [(i[-2],i[-1]) for i in source['identities']]:
                self._sources[('query',self.token(value))]=source
            else:
                self.unknown(state['scope'],'relationship','typed_publication_not_exactly_bound')

    def _typed_wrapper(self, original):
        # Skip only the base observer's explicit unknown wrapper, never native code.
        native = original.__wrapped__
        @wraps(native)
        def wrapped(mem,*args,**kwargs):
            scope=self._scope.get()
            if scope is None:return native(mem,*args,**kwargs)
            access={'typed':True};token=self._access.set(access)
            try:
                result=native(mem,*args,**kwargs)
                if result is None:return result
                def record():
                    valid=self.validity(scope,mem);hit=access.get('last_value');publication=access.get('publication')
                    source=publication[1] if publication and publication[0] is hit and hit is not None else None
                    if source and source['validity']==valid and tuple(result)==tuple(hit):
                        if not result:self.emit(scope,'empty_service',unit='relationship')
                        for identity,copy in zip(source['identities'],source['copies']):
                            self.demand(scope,'relationship',identity,served_copy=copy)
                    elif 'native_put' in access:
                        canonical=self.freeze(access['native_put'])
                        for row in result:
                            self.demand(scope,'relationship',('relationship',valid,canonical,
                                str(row[0]),str(row[1]) if row[1] else None))
                    else:
                        self.unknown(scope,'relationship','typed_native_hit_without_exact_prefetch_source')
                self._safe(scope,record,unit='relationship')
                return result
            finally:self._access.reset(token)
        return wrapped
