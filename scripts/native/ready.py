"""Original message checks, stopping before the classification of SQL purposes."""
from collections import defaultdict
import json
from pathlib import Path

def lines(directory,pattern):return [json.loads(l)for p in sorted(Path(directory).glob(pattern))for l in p.read_text().splitlines()if l.strip()]
def summarize(directory,variant,database):
    req=json.loads((Path(directory)/'requests.json').read_text());requests={(str(r['server_generation']),r['request']):r for r in req if r.get('server_generation')is not None}
    calls=lines(directory,'live-wire-*.api.jsonl');ev=lines(directory,'live-wire-*.batch.jsonl');assert not lines(directory,'live-wire-*.errors.jsonl')
    for g in [*calls,*ev]:assert g['GIL']==dict(gil_enabled=False,Py_GIL_DISABLED=1)
    batches=defaultdict(list)
    for row in ev:batches[(row['identity']['client_process_pid'],row['event']['connection_id'],row['event']['batch_id'])].append(row)
    units=[];statements=[]
    for c in calls:
        assert c['backend_pid']is not None and c['database']==database
        assert c['ready_messages']==1 and c['actual_ready_ns']is not None,'Single API call lacks actual Z'
        assert c['command_complete']+c['error_messages']+c['empty_messages']==1,'Unexpected single-statement protocol outcome'
        u=dict(identity=c,backend_pid=c['backend_pid'],start=c['api_start_ns'],end=c['actual_ready_ns'],kind='single',api_wall_ns=c['api_wall_ns']);units.append(u)
        statements.append(dict(identity=c,sql=c['sql'],status='error'if c['error_messages']else'empty'if c['empty_messages']else'completed'))
    for rows in batches.values():
        send=[r for r in rows if r['event']['phase']=='send'];ready=[r for r in rows if r['event']['phase']=='ready'];assert len(send)==len(ready)==1
        a,z=send[0],ready[0];e=z['event'];assert a['identity']==z['identity']and a['backend_pid']==z['backend_pid']and z['database']==database
        if e.get('simple_query'):
            assert a['event']['simple_query'] and a['event']['sync_count']==e['sync_count']==0
            assert e['sendall_count']==e['ready_count']==1 and e['send_ns']<=e['ready_ns']
            stmt,=e['statements']
            assert stmt['sql']==stmt['pos_sql'] and not stmt['parameter_count']
            assert stmt['sql'].startswith('SELECT a.*,b.* FROM (') and e['transaction_status']=='T'
            assert a['identity']['role']=='background_prefetch' and stmt['status']=='completed'
        else:
            assert e['sendall_count']==e['sync_count']==e['ready_count']==1 and e['send_ns']<=e['ready_ns']
        units.append(dict(identity=a['identity'],backend_pid=a['backend_pid'],start=e['send_ns'],end=e['ready_ns'],kind='batch',batch_wall_ns=e['ready_ns']-e['send_ns']))
        for s in e['statements']:
            assert s['elapsed_ns']is None and s['status']in ('completed','empty','error','skipped')
            statements.append(dict(identity=a['identity'],sql=s['pos_sql'],status=s['status']))
    return units, statements
