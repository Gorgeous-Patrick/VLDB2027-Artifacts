"""Passive, bounded diagnostic capture. No Jac import, SQL, timer or model calls.

Call install with the *already loaded* runtime modules; surround the complete
business workflow AND its drain with scope(). Unsupported joins are explicit.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import json
from pathlib import Path
import threading
from uuid import UUID


class Observer:
    def __init__(self, *, max_events=250000, max_objects=100000):
        if min(max_events, max_objects) < 1:
            raise ValueError('Positive capture bounds required')
        self.events = []
        self.max_events, self.max_objects = max_events, max_objects
        self.dropped = 0
        self.errors = []
        self._lock = threading.RLock()
        self._scope = ContextVar('utilization_scope', default=None)
        self._worker = ContextVar('utilization_worker', default=None)
        self._access = ContextVar('utilization_access', default=None)
        self._outer = ContextVar('utilization_outer', default=None)
        self._objects, self._hooks, self._jobs = {}, [], {}
        self._sources, self._published, self._raw, self._promoted = {}, {}, {}, {}
        self._seq = self._copy = 0
        self._active = 0
        self._batch_decoder = None
        self._bind_template = self._query_key = self._dependency_value = None

    def token(self, obj):
        """Opaque process-local identity; strong references prevent ID reuse."""
        with self._lock:
            key = id(obj)
            if key not in self._objects:
                if len(self._objects) >= self.max_objects:
                    raise ValueError('Object identity capture limit')
                self._objects[key] = (obj, getattr(self, '_object_offset', 0) + len(self._objects) + 1)
            return self._objects[key][1]

    def freeze(self, value):
        if value is None or type(value) in (str, int, bool, float):
            return value
        if type(value) is UUID:
            return ('uuid', str(value))
        if isinstance(value, type):
            return ('type', value.__module__, value.__qualname__, self.token(value))
        if type(value) in (tuple, list):
            return tuple(self.freeze(v) for v in value)
        raise ValueError('Unsupported identity component: ' + type(value).__name__)

    def emit(self, scope, kind, **fields):
        with self._lock:
            self._seq += 1
            if len(self.events) >= self.max_events:
                self.dropped += 1
                return
            self.events.append(dict(sequence=self._seq, workflow_id=scope['workflow_id'],
                                    process_id=scope['process_id'], phase=scope['phase'],
                                    stage=scope.get('stage'), kind=kind, **fields))

    def unknown(self, scope, unit, reason):
        self.emit(scope, 'unknown', unit=unit, reason=reason)

    def _safe(self, scope, operation, unit='all'):
        try:
            return operation()
        except Exception as error:
            if len(self.errors) < 100:
                self.errors.append(dict(unit=unit, reason=type(error).__name__ + ': ' + str(error)))
            self.unknown(scope, unit, 'observer_error')

    def validity(self, scope, mem):
        return (scope['request_id'], scope['transaction_id'], self.token(mem),
                self.token(mem._query_cache), scope['actor'])

    @contextmanager
    def scope(self, *, workflow_id, process_id, request_id, transaction_id,
              actor, session, phase, stage=None):
        if self._scope.get() is not None:
            raise ValueError('Nested workflow scopes are not supported')
        scope = dict(workflow_id=workflow_id, process_id=process_id,
                     request_id=request_id, transaction_id=transaction_id,
                     actor=actor, mem=session, phase=phase, stage=stage)
        self._active += 1
        self.emit(scope, 'begin')
        token = self._scope.set(scope)
        complete = False
        try:
            yield self
            complete = True
        finally:
            # Never wait. The harness must have completed its ordinary drain.
            pending = [j for j in self._jobs.values() if j['scope'] is scope
                       and not j['done'] and not (j.get('future') and j['future'].cancelled())]
            if pending:
                self.unknown(scope, 'all', 'scope_closed_before_background_finished')
            self.emit(scope, 'end', complete=complete and not pending)
            self._scope.reset(token)
            self._active -= 1

    def stage(self, value):
        self._scope.get()['stage'] = value

    def fetched(self, scope, unit, identity, *, job_id, batch, member):
        with self._lock:
            self._copy += 1
            copy = str(self._copy)
        self.emit(scope, 'fetched', unit=unit, identity=identity, copy_id=copy,
                  job_id=job_id, batch=batch, member=member)
        return copy

    def demand(self, scope, unit, identity, *, served_copy=None):
        self.emit(scope, 'demand', unit=unit, identity=identity, copy_id=served_copy)

    def _patch(self, owner, name, factory):
        original = getattr(owner, name)
        wrapped = factory(original)
        self._hooks.append((owner, name, original, wrapped))
        setattr(owner, name, wrapped)

    def install(self, *, runtime, planner, session_class, session_module, store_class,
                bind_template=None, dependency_value=None, batch_decoder=None):
        """All wrappers forward each actual invocation exactly once."""
        probe = self
        self._bind_template = bind_template
        self._query_key = getattr(planner, '_query_cache_key', None)
        self._dependency_value = dependency_value
        self._batch_decoder = batch_decoder

        def submit(original):
            @wraps(original)
            def wrapped(pool, job):
                scope = probe._scope.get()
                if scope is None:
                    return original(pool, job)
                state = probe._safe(scope, lambda: dict(scope=scope, object_token=probe.token(job), validity=probe.validity(scope, scope['mem']),
                             done=False, batch_seen=False, job_id=job['job_id'], job=job, fetched={}))
                if state is None:
                    return original(pool, job)
                probe._jobs[job['job_id']] = state
                if job['actor'] != scope['actor']:
                    probe.unknown(scope, 'all', 'actor_binding_mismatch')
                probe.emit(scope, 'submitted', job_id=job['job_id'],
                           runtime_request_id=job['request_id'], snapshot=job['snapshot'])
                try:
                    state['future'] = original(pool, job)
                    return state['future']
                except BaseException:
                    state['done'] = True
                    raise
            return wrapped

        def worker(original):
            @wraps(original)
            def wrapped(job):
                state = probe._jobs.get(job['job_id'])
                if state is None:
                    return original(job)
                token = probe._worker.set(state)
                try:
                    try:
                        result = original(job)
                    except BaseException:
                        probe.unknown(state['scope'], 'all', 'worker_failed_fetch_extent_unknown')
                        raise
                    probe._safe(state['scope'], lambda: probe._worker_result(state, result), unit='relationship')
                    return result
                finally:
                    state['done'] = True
                    probe._worker.reset(token)
            return wrapped

        def rows_batch(original):
            @wraps(original)
            def wrapped(store, *args, **kwargs):
                state = probe._worker.get()
                try:
                    result = original(store, *args, **kwargs)
                except BaseException:
                    if state:
                        probe.unknown(state['scope'], 'relationship', 'batch_failed_partial_rows_unknown')
                    raise
                if state:
                    state['batch_seen'] = True
                    probe._safe(state['scope'], lambda: probe.emit(state['scope'], 'raw_batch', job_id=state['job_id'],
                               statement_row_counts=[len(rows) for rows in result]))
                    probe._safe(state['scope'], lambda: probe._record_batch(state, args, kwargs, result), unit='relationship')
                return result
            return wrapped

        def load_full(original):
            @wraps(original)
            def wrapped(store, *args, **kwargs):
                state = probe._worker.get()
                try:
                    result = original(store, *args, **kwargs)
                except BaseException:
                    if state:
                        probe.unknown(state['scope'], 'payload', 'payload_fetch_failed')
                    raise
                if state:
                    def record():
                        for uid, row in result.items():
                            identity = ('payload', state['validity'], str(uid))
                            copy = probe.fetched(state['scope'], 'payload', identity,
                                job_id=state['job_id'], batch='load_full', member=str(uid))
                            probe._sources[('raw', probe.token(row))] = (identity, copy)
                    probe._safe(state['scope'], record)
                return result
            return wrapped

        def cache_put(original):
            @wraps(original)
            def wrapped(mem, key, value):
                result = original(mem, key, value)
                scope = probe._scope.get()
                if scope:
                    def record():
                        slot = (probe.validity(scope, mem), probe.freeze(key))
                        probe._published.pop(slot, None)
                        source = probe._sources.get(('query', probe.token(value)))
                        if source and mem._query_cache.get(key) is value:
                            probe._published[slot] = (value, source)
                            probe.emit(scope, 'published', unit='relationship', copies=source['copies'])
                    probe._safe(scope, record)
                return result
            return wrapped

        def cache_get(original):
            @wraps(original)
            def wrapped(mem, key):
                result = original(mem, key)
                access = probe._access.get()
                if access is not None:
                    access['last_key'], access['last_value'] = key, result
                    scope = probe._scope.get()
                    if scope:
                        # Bind source at the actual get, before another publication.
                        probe._safe(scope, lambda: access.update(publication=probe._published.get(
                            (probe.validity(scope, mem), probe.freeze(key)))))
                return result
            return wrapped

        def sql_pairs(original):
            @wraps(original)
            def wrapped(mem, *args, **kwargs):
                scope = probe._scope.get()
                if scope is None or probe._worker.get() is not None:
                    return original(mem, *args, **kwargs)
                parent = probe._outer.get()
                if parent is not None:
                    parent['sql_pairs'] += 1
                access = {}
                token = probe._access.set(access)
                try:
                    result = original(mem, *args, **kwargs)
                    probe._safe(scope, lambda: probe._relationship_demand(scope, mem, access, result))
                    return result
                finally:
                    probe._access.reset(token)
            return wrapped

        def outer(original):
            @wraps(original)
            def wrapped(*args, **kwargs):
                scope = probe._scope.get()
                if scope is None or probe._outer.get() is not None:
                    return original(*args, **kwargs)
                count = {'sql_pairs': 0}
                token = probe._outer.set(count)
                try:
                    return original(*args, **kwargs)
                finally:
                    if not count['sql_pairs']:
                        probe.unknown(scope, 'relationship', 'topology_memory_count_exists_or_prefix_unbound')
                    probe._outer.reset(token)
            return wrapped

        def topology(original):
            @wraps(original)
            def wrapped(mem, origins, query, upto):
                result = original(mem, origins, query, upto)
                scope = probe._scope.get()
                if scope and result is not None:
                    def record():
                        probe.emit(scope, 'topology_result', unit='relationship',
                            validity=probe.validity(scope, mem), origins=[str(x) for x in origins],
                            query_object=probe.token(query), upto=upto, targets=[str(x) for x in result])
                        probe.unknown(scope, 'relationship', 'topology_has_no_exact_edge_and_service_provenance')
                    probe._safe(scope, record)
                return result
            return wrapped

        def unsupported_typed(original):
            @wraps(original)
            def wrapped(*args, **kwargs):
                result = original(*args, **kwargs)
                scope = probe._scope.get()
                if scope and result is not None:
                    probe.unknown(scope, 'relationship', 'typed_path_demand_not_bound')
                return result
            return wrapped

        def store_raw(original):
            @wraps(original)
            def wrapped(mem, uid, row):
                result = original(mem, uid, row)
                scope = probe._scope.get()
                if scope:
                    def record():
                        slot = (probe.validity(scope, mem), str(uid))
                        probe._raw.pop(slot, None)
                        probe._promoted.pop(slot, None)
                        source = probe._sources.get(('raw', probe.token(row)))
                        if source and mem.__raw_mem__.get(uid) is row:
                            probe._raw[slot] = (row, source)
                            probe.emit(scope, 'published', unit='payload', copies=[source[1]])
                    probe._safe(scope, record)
                return result
            return wrapped

        def promote_raw(original):
            @wraps(original)
            def wrapped(mem, uid):
                scope = probe._scope.get()
                row = mem.__raw_mem__.get(uid) if scope else None
                result = original(mem, uid)
                if scope and result is not None:
                    def record():
                        slot = (probe.validity(scope, mem), str(uid))
                        source = probe._raw.pop(slot, None)
                        if source and source[0] is row:
                            probe._promoted[slot] = (result, source[1])
                    probe._safe(scope, record)
                return result
            return wrapped

        def payload_demand(original):
            @wraps(original)
            def wrapped(mem, uid, tier):
                result = original(mem, uid, tier)
                scope = probe._scope.get()
                if scope and probe._worker.get() is None:
                    def record():
                        valid = probe.validity(scope, mem)
                        source = probe._promoted.get((valid, str(uid)))
                        used = source[1][1] if source and mem.__mem__.get(uid) is source[0] else None
                        probe.demand(scope, 'payload', ('payload', valid, str(uid)), served_copy=used)
                    probe._safe(scope, record)
                return result
            return wrapped

        self._patch(runtime, '_background_submit', submit)
        self._patch(runtime, '_background_work_impl', worker)
        self._patch(store_class, 'rows_batch', rows_batch)
        self._patch(store_class, 'load_full', load_full)
        self._patch(session_class, 'query_cache_put', cache_put)
        self._patch(session_class, 'query_cache_get', cache_get)
        self._patch(session_class, 'store_raw', store_raw)
        self._patch(session_class, 'promote_raw', promote_raw)
        self._patch(session_module, '_capre_record_demand_access', payload_demand)
        self._patch(planner, '_sql_pairs', sql_pairs)
        if hasattr(planner, '_topology_node_ids'):
            self._patch(planner, '_topology_node_ids', topology)
        if hasattr(planner, 'resolve_ttg_path'):
            self._patch(planner, 'resolve_ttg_path', unsupported_typed)
        for name in ('resolve_query', 'resolve_query_edges', 'resolve_query_count',
                     'resolve_query_exists', 'resolve_query_prefix'):
            self._patch(planner, name, outer)
        return self

    def _record_batch(self, state, args, kwargs, result):
        """Count transport-returned members, even if later validation declines.

        A custom decoder must yield (exact native key, target, edge, member).
        It is a trusted source-contract adapter, not a best-effort UUID matcher.
        """
        queries = args[0] if args else kwargs['queries']
        if self._batch_decoder is not None:
            records = self._batch_decoder(state['job'], queries, result)
        else:
            records = self._tree_batch(state, queries, result)
        for key, target, edge, member in records:
            if len(self.events) >= self.max_events:
                self.dropped += 1
                raise ValueError('Physical member capture bound')
            identity = ('relationship', state['validity'], self.freeze(key),
                        str(target), str(edge) if edge else None)
            copy = self.fetched(state['scope'], 'relationship', identity,
                job_id=state['job_id'], batch='rows_batch', member=member)
            state['fetched'].setdefault(identity, []).append(copy)
        state['decoded'] = True

    def _tree_batch(self, state, queries, result):
        job = state['job']
        cert = job.get('tree')
        if not cert:
            raise ValueError('Finite/fused/linear/sqlregion transport adapter not installed')
        setup = 5 if job['isolation'] == 'serializable' else 4
        if (len(result) != setup + 1 or len(queries) != setup + 1
                or queries[setup - 1][0] != 'SELECT pg_backend_pid()'):
            raise ValueError('Tree batch setup/statement contract mismatch')
        traversal = cert.get('traversal', 'output_tree')
        widths = {'output_tree': (11,), 'recursive_calls': (12,),
                  'effect_graph': (12,), 'visit_dependencies': (12, 15),
                  'access_dependencies': (10,)}
        if traversal not in widths:
            raise ValueError('Unknown tree traversal')
        candidates = []
        for i, row in enumerate(result[setup]):
            if len(candidates) >= self.max_events:
                self.dropped += 1
                raise ValueError('Tree candidate capture bound')
            expected_widths = ((15,) if cert.get('edge_handlers') else (12,)) if traversal == 'visit_dependencies' else widths[traversal]
            if len(row) not in expected_widths:
                raise ValueError('Tree transport row width mismatch')
            if traversal == 'access_dependencies':
                rid, source, target, edge = row[:4]
            else:
                source, target, edge = row[:3]
                rid = row[11] if len(row) >= 12 else None
            source = UUID(str(source))
            if target is None:
                self.emit(state['scope'], 'physical_empty_or_marker', job_id=state['job_id'],
                          traversal=traversal, source=str(source), rule=rid, member=i)
                continue
            target, edge = UUID(str(target)), UUID(str(edge))
            # Keep physical evidence even when binding/validation fails later.
            self.emit(state['scope'], 'physical_relationship', unit='relationship',
                job_id=state['job_id'], traversal=traversal, source=str(source),
                target=str(target), edge=str(edge), rule=rid, member=i)
            candidates.append((rid, source, row, target, edge, i))
        for rid, source, row, target, edge, i in candidates:
            key = self._tree_native_key(job, traversal, rid, source, row)
            yield key, target, edge, i

    def _tree_native_key(self, job, traversal, rid, source, row):
        if self._bind_template is None or self._query_key is None:
            raise ValueError('Already-loaded bind_template and planner._query_cache_key required')
        cert = job['tree']
        mode = 'gated' if job['actor'] else 'open'
        values = {'origin': (str(source),)}
        if traversal == 'output_tree':
            descriptor = cert['native'][mode]['pairs']
        else:
            descriptor = cert['native_rules'][mode][str(rid)]
            if traversal in ('effect_graph', 'access_dependencies'):
                descriptor = descriptor['pairs']
            if traversal in ('recursive_calls', 'visit_dependencies', 'access_dependencies'):
                rules = {r['rule_id']: r for r in cert['rules']}
                rule = rules[rid]
                for j, (_, _, value, _) in enumerate(rule['predicates']):
                    if traversal == 'access_dependencies':
                        if self._dependency_value is None:
                            raise ValueError('Already-loaded dependency_value required')
                        context = json.loads(row[8]) if type(row[8]) is str else row[8]
                        actual = self._dependency_value(value, context, job['walker'])
                    else:
                        actual = job['walker'][value[1]] if value[0] == 'input' else value[1]
                    values[f'h1np{j}v'] = actual
        for name, _, _ in descriptor['slots']:
            if name not in values:
                values[name] = job['actor']
        bound = self._bind_template(descriptor, values)
        return self._query_key('pairs', bound.sql, bound.params, 1)

    def _worker_result(self, state, result):
        scope, valid = state['scope'], state['validity']
        if 'puts' not in result:
            if state['batch_seen'] and not state.get('decoded'):
                self.unknown(scope, 'relationship', 'fetched_ID_rows_without_exact_mapping')
            return
        puts = result['puts']
        native = {}
        for key, value in puts:
            if key[0] == 'pairs':
                native.setdefault(id(value[0]), []).append((key, value))
        for key, value in puts:
            if key[0] != 'pairs':
                continue
            canonical = self.freeze(key)
            copies, identities = [], []
            offsets = {}
            for member, (target, edge) in enumerate(value[0]):
                identity = ('relationship', valid, canonical, str(target), str(edge) if edge else None)
                available = state['fetched'].get(identity, [])
                offset = offsets.get(identity, 0)
                if offset >= len(available):
                    self.unknown(scope, 'relationship', 'validated_member_without_physical_copy')
                    break
                identities.append(identity)
                copies.append(available[offset])
                offsets[identity] = offset + 1
            else:
                self._sources[('query', self.token(value))] = dict(
                    canonical=canonical, validity=valid, identities=identities, copies=copies)
        for key, value in puts:
            if key[0] != 'ttg_compiled_pairs_v1':
                continue
            candidates = native.get(id(value[0]), [])
            # Empty tuple is shared globally: require exact origin in addition.
            candidates = [(k,v) for k,v in candidates if
                tuple(dict(k[3]).get('origin', ())) == tuple(str(x) for x in key[1])]
            if len(candidates) == 1:
                source = self._sources.get(('query', self.token(candidates[0][1])))
                if source:
                    self._sources[('query', self.token(value))] = source
            else:
                self.unknown(scope, 'relationship', 'ambiguous_compiled_alias')

    def _relationship_demand(self, scope, mem, access, result):
        key = access.get('last_key')
        if key is None or key[0] not in ('pairs', 'ttg_compiled_pairs_v1') or result[1]:
            self.unknown(scope, 'relationship', 'no_exact_nonresidual_native_query_key')
            return
        valid = self.validity(scope, mem)
        hit = access.get('last_value')
        publication = access.get('publication')
        source = publication[1] if publication and publication[0] is hit and hit is not None else None
        if source and source['validity'] != valid:
            self.unknown(scope, 'relationship', 'publication_epoch_binding_mismatch')
            return
        if source and tuple(result[0]) == tuple(hit[0]):
            if not result[0]:
                self.emit(scope, 'empty_service', unit='relationship')
            for identity, copy in zip(source['identities'], source['copies']):
                self.demand(scope, 'relationship', identity, served_copy=copy)
            return
        if key[0] != 'pairs':
            self.unknown(scope, 'relationship', 'unbound_compiled_alias_demand')
            return
        for target, edge in result[0]:
            self.demand(scope, 'relationship', ('relationship', valid, self.freeze(key),
                str(target), str(edge) if edge else None))

    def flush(self, path):
        """Write one closed capture chunk and release observer-only state.

        Does not touch Session, model, runtime counters or installed wrappers.
        Workflows must have unique workflow IDs across chunks. Analyze chunks
        together with analyze.merge_ledgers; a workflow may not span chunks.
        """
        with self._lock:
            if self._active or any(not j['done'] and not
                (j.get('future') and j['future'].cancelled()) for j in self._jobs.values()):
                raise ValueError('Flush requires closed scopes and drained jobs')
            data = self._write(path, [])
            self.events = []
            self.dropped = 0
            self.errors = []
            self._jobs.clear()
            self._sources.clear()
            self._published.clear()
            self._raw.clear()
            self._promoted.clear()
            # Keep identity tokens unique across chunks; no live observer
            # references survive a drain/flush boundary.
            self._object_offset = getattr(self, '_object_offset', 0) + len(self._objects)
            self._objects.clear()
            return data

    def _write(self, path, conflicts):
        data = dict(schema='visitweave-utilization-v1', events=self.events,
                    dropped=self.dropped, errors=self.errors, hook_conflicts=conflicts,
                    diagnostic_only=True)
        with Path(path).open('x', encoding='utf8') as stream:
            json.dump(data, stream, ensure_ascii=False, separators=(',', ':'))
            stream.write('\n')
        return data

    def close(self, path):
        conflicts = []
        for owner, name, original, wrapped in reversed(self._hooks):
            if getattr(owner, name) is wrapped:
                setattr(owner, name, original)
            else:
                conflicts.append(name)
        return self._write(path, conflicts)


def install(**kwargs):
    bounds = {k: kwargs.pop(k) for k in ('max_events', 'max_objects') if k in kwargs}
    return Observer(**bounds).install(**kwargs)
