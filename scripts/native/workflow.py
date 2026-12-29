import time

def login(client, auth, register=False):
    if register:
        client.post('/user/register', dict(
            identities=[dict(type='username', value=auth['username'])],
            credential=dict(type='password', password=auth['password'])))
    value = client.post('/user/login', dict(
        identity=dict(type='username', value=auth['username']),
        credential=dict(type='password', password=auth['password'])))
    client.token = value.get('data', value)['token']


def run_workflows(server, prepared, context, *, cold=1, warmup=2, evaluation=3,
                  check=None, progress=None):
    """HTTP read-all-body timer + excluded JSON parse/oracle/postresponse drain.

    Counts are explicit caller inputs. Returned rows retain every request and
    postresponse drain. No output is silently dropped or retried here.
    """
    assert cold >= 0 and warmup >= 0 and evaluation > 0
    workflows = []
    for wi in range(cold + warmup + evaluation):
        phase = 'cold' if wi < cold else 'warmup' if wi < cold + warmup else 'evaluation'
        requests = []
        for op in prepared.operations:
            if check is not None:
                check()
            envelope = prepared.invoke(server.client, op, context, phase=phase)
            prepared.compare(server.client, op, envelope, context)
            row = server.client.requests[-1]
            requests.append(dict(request_id=row['request'], operation_id=op['op_id'],
                http_ms=row['http_e2e_ms'], business_oracle_passed=True,
                post_response_drain=row['post_response_drain'],
                post_response_drain_wall_ms=(row['drain_end_ns']-row['drain_start_ns'])/1e6))
        workflows.append(dict(index=wi, phase=phase, business_requests=requests,
                              total_http_ms=sum(row['http_ms'] for row in requests)))
        if progress is not None:
            progress(workflows)
    return workflows


def workflows(server, prepared, context, *, state, reset, spec, cold, warmup,
              evaluation, check=None, progress=None):
    """Reset/verify outside timer; one original read-write-read HTTP inside it."""
    assert cold >= 0 and warmup >= 0 and evaluation > 0
    rows = []
    for number in range(cold + warmup + evaluation):
        phase = 'cold' if number < cold else 'warmup' if number < cold + warmup else 'evaluation'
        if check is not None:
            check()
        reset_receipt = reset(server.client, context)
        requests = []
        for operation in prepared.operations:
            if check is not None:
                check()
            envelope = prepared.invoke(server.client, operation, context, phase=phase)
            prepared.compare(server.client, operation, envelope, context)
            actual = server.client.requests[-1]
            assert actual['phase'] != 'reset'
            requests.append(dict(request_id=actual['request'], operation_id=operation['op_id'],
                http_ms=actual['http_e2e_ms'], business_oracle_passed=True,
                post_response_drain=actual['post_response_drain'],
                post_response_drain_wall_ms=(actual['drain_end_ns']-actual['drain_start_ns'])/1e6,
                response_body_end_ns=actual['end_ns']))
        # Separate fresh SQL connection proves committed visibility and complete
        # allowed state, but alone DOES NOT prove commit preceded HTTP body end.
        state_receipt = state.verify_value(spec['after'], 'after_business_committed_visibility')
        rows.append(dict(index=number, phase=phase, business_requests=requests,
            total_http_ms=sum(r['http_ms'] for r in requests), reset=reset_receipt,
            committed_state=state_receipt,
            commit_before_response_evidence='requires protocol/server trace join; not inferred from later state'))
        if progress is not None:
            progress(rows)
    return rows
