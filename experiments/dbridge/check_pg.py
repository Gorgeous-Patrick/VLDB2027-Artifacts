"""Local correctness only. Never connect to an existing server."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
from uuid import UUID
from prepare import B, D, generate, stage, digest
V=B.parent
sys.path.insert(0,str(V))
from datasets.jdrive import jdrive_expected
from datasets.openfga_check.oracle import reference as permission

def read(path):
    return json.loads(path.read_bytes())

def data(app,boundary=False):
    w=V/'workloads'/app
    fixture=read(w/'dataset/fixture.json')
    ops=read(w/'operations.json')
    if boundary:
        from cursor_cases import boundary_cases
        ops,expected=boundary_cases(app,fixture,ops)
    ids={n['id']:UUID(int=i).hex for i,n in enumerate(fixture['nodes'],1)}
    actor=UUID(int=len(ids)+1).hex
    if 'entry' in fixture:
        fixture['edges'].append(dict(source='@actor',target=fixture['entry'],type='Root'))
    rows=[]
    for n in fixture['nodes']:
        rows.append([ids[n['id']],'NodeAnchor',n['type'],None,None,n['fields']])
    for e in fixture['edges']:
        origin=actor if e['source']=='@actor' else ids[e['source']]
        rows.append([UUID(int=len(rows)+2).hex,'EdgeAnchor',e['type'],origin,ids[e['target']],e.get('fields',{})])
    if app.startswith('jdrive'):
        def evaluate():
            return jdrive_expected(fixture,ids)['reports'][0]
        expected={ops[0]['op_id']:evaluate()}
    elif app=='openfga_rw':
        def evaluate():
            return permission(fixture,ops[0])
    elif not boundary:
        expected=read(w/'expected.json')
        if app=='daytrader':expected={'portfolio':expected}
        if isinstance(expected,list):expected={r['operation']['op_id']:r['report'] for r in expected}
    if app.endswith('_rw'):
        if app=='jdrive_rw':
            key,field,new='folder:1','trashed',True
        else:
            key,=[n['id'] for n in fixture['nodes'] if n['type']=='DirectGrant'
                  and n['fields']['subject']=='bob' and n['fields']['not_before']<=100<n['fields']['expires']]
            field,new='expires',50
        node=next(n for n in fixture['nodes'] if n['id']==key)
        old=node['fields'][field]
        before=evaluate()
        node['fields'][field]=new
        after=evaluate()
        node['fields'][field]=old
        if app=='jdrive_rw':before,after=before['entries'],after['entries']
        assert before!=after
        expected={ops[0]['op_id']:dict(before=before,after=after,target_id=ids[key],old_value=old,new_value=new)}
    requests=[]
    for o in ops:
        body=o.get('body',o.get('payload',{})).copy()
        if 'target_key' in o:body['folder_id' if app.startswith('jdrive') else 'target_id']=ids[o['target_key']]
        if app.endswith('_rw'):body['mutation_target_id']=ids[key]
        requests.append(dict(id=o['op_id'],input=body,expected=expected[o['op_id']]))
    return dict(actor=actor,rows=rows,requests=requests)

def run(apps, reviewed=False, boundary=False):
    from current import generate as current, SITES
    records=current() if reviewed else generate()
    if boundary:
        assert reviewed and set(apps)<=set(SITES)
        apps=apps or list(SITES)
    pg=Path(os.environ['PGBIN']).resolve()
    store=(V/'jac/jaclang/data/impl/store.impl.jac').read_text()
    schema=';\n'.join(re.findall(r'CREATE (?:TABLE IF NOT EXISTS anchors |INDEX IF NOT EXISTS idx_anchors_).*?(?=\n    """)',store,re.S))
    assert 1<=schema.count('CREATE TABLE')==1 and schema.count('CREATE INDEX')>=4
    with tempfile.TemporaryDirectory(prefix='db-local-',dir='/tmp') as td:
        tmp=Path(td)
        env=dict(os.environ, NODE_PATH=os.environ.get('NODE_PATH',str(B/'node_modules')))
        subprocess.run([pg/'initdb','-D',tmp/'pg','-U','review','--auth-local=trust','--auth-host=reject','--no-locale','-E','UTF8','--no-sync'],check=True,stdout=subprocess.DEVNULL)
        ctl=[pg/'pg_ctl','-D',tmp/'pg','-w','-t','25']
        try:subprocess.run(ctl+['-o',f"-k {tmp} -h '' -c statement_timeout=12000 -c cluster_name={tmp.name}",'-l',tmp/'log','start'],check=True,stdout=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            print((tmp/'log').read_text()[-900:],file=sys.stderr)
            raise
        failures=[]
        try:
            for app in apps or records:
                target=stage(app,tmp/app,records)
                cfg=dict(app=app,checkCursors=reviewed and app in SITES,entry=records[app]['entry'],dbdir=str(tmp),schema=schema,**data(app,boundary))
                res=subprocess.run(['node',D/'check_pg.js'],env=env,input=json.dumps(cfg),text=True,timeout=90)
                if res.returncode:failures.append(app)
        finally:
            subprocess.run(ctl+['stop','-m','fast'],check=True,stdout=subprocess.DEVNULL)
        if failures:raise RuntimeError(failures)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--current',action='store_true')
    parser.add_argument('--boundary',action='store_true')
    parser.add_argument('apps',nargs='*')
    args=parser.parse_args()
    run(args.apps,args.current,args.boundary)
