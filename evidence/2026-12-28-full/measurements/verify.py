"""Recompute the per-process metrics from the per-workflow and per-event exports."""
import csv
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean

if not __debug__:
    raise SystemExit('Run without -O')
root = Path(__file__).resolve().parent.parent

def rows(path):
    with (root / path).open(newline='') as stream:
        yield from csv.DictReader(stream)

def stream(name):
    with gzip.open(root / 'measurements' / (name + '.jsonl.gz')) as fp:
        yield from map(json.loads, fp)

def key(r):
    return r['app'], r['arm'], int(r.get('repeat', r.get('rep')))

def check(a, b):
    assert math.isclose(float(a), float(b), abs_tol=1e-7), (a, b)

audit = {r['key']:r['archive_sha'] for r in rows('audit.csv')}
sources = list(rows('measurements/sources.csv'))
assert len(sources)==len({(r['key'],r['member']) for r in sources})==411
assert all(audit[r['key']]==r['archive_sha256'] for r in sources)
archives = set(audit.values()) | {r['sha256'] for r in rows('deep/archives.csv')} | {r['sha256'] for r in rows('dbridge/receipts.csv')}
groups = defaultdict(dict)
for r in rows('measurements/protocol-workflows.csv'):
    j=int(r['workflow_index'])
    assert j not in groups[key(r)] and r['archive_sha256'] in archives
    groups[key(r)][j]=r
assert len(groups)==len({g[0]['archive_sha256'] for g in groups.values()})==441
for r in rows('protocol/protocol-process.csv'):
    g=groups[key(r)]
    assert sorted(g)==list(range(11))
    assert [g[i]['phase'] for i in range(11)]==['cold']+['warmup']*2+['evaluation']*8
    assert len({w['archive_sha256'] for w in g.values()})==1
    for f,s in [('cpt_ms','cpt'),('pg_ms','pg'),('sql','sql'),('exchanges','exchanges')]:
        check(fmean(float(g[i][f]) for i in range(3,11)),r[s])
print('Verified 4,851 workflows across all 441 processes.')
reqs=defaultdict(list)
for r in stream('external-requests'):
    reqs[key(r),r['phase'],r['workflow_index']].append(r)
counts=Counter()
for r in stream('external-workflows'):
    i=r['workflow_index']
    rr=reqs.pop((key(r),r['phase'],i))
    assert len(rr)==r['requests']
    assert [x['request_id'] for x in rr]==r['request_ids']
    for k in ['exchanges','sql_sent','foreground_exchanges','background_exchanges']:
        check(sum(x[k] for x in rr),r[k])
    counts[r['phase']]+=1
    if r['phase']=='reset':
        continue
    w=groups[key(r)][i]
    for k,f in [('all_protocol_union_ms','cpt_ms'),('server_processing_sum_ms','pg_ms'),('sql_sent','sql'),('exchanges','exchanges')]:
        check(r[k],w[f])
assert not reqs and counts==dict(cold=198,warmup=396,evaluation=1584,reset=264)
print('Verified request membership and exchanges for 198 external processes, resets separate.')
scores=defaultdict(list)
unknown=Counter()
total=0
for r in stream('prediction-events'):
    total+=1
    if r['phase']!='evaluation':
        continue
    ident=r['app'],int(r['repeat'])
    if r['unknown_reason'] is not None:
        unknown[ident]+=1
    else:
        scores[ident].append((r['prediction'],r['actual']))
assert len(scores)==15
for r in rows('results/prediction-process.csv'):
    ident=r['app'],int(r['repeat'])
    pairs=scores.pop(ident)
    check(len(pairs),r['scored'])
    check(unknown[ident],r['unknown'])
    check(fmean((p-a)**2 for p,a in pairs),r['count_mse'])
    check(fmean((1-a)**2 for p,a in pairs),r['constant1_mse'])
    check(fmean(abs(p-a) for p,a in pairs),r['mae'])
    check(fmean(p for p,a in pairs),r['mean_prediction'])
    check(fmean(a for p,a in pairs),r['mean_actual'])
assert not scores
print('Verified',total,'prediction observations, including',sum(unknown.values()),'unscored evaluation events.')

def usage_id(r,i):
    return key(r),r['unit'],int(i)

usage = {usage_id(r,r['eval_index']): r for r in rows('results/usage-eval-workflows.csv')}
assert len(usage)==4032
phases=Counter()
for r in rows('measurements/usage-workflows.csv'):
    phases[r['phase']]+=1
    if r['phase']=='evaluation':
        ref=usage.pop(usage_id(r,int(r['workflow_index'])-3))
        assert all(v==r[k] for k,v in ref.items() if k!='eval_index')
assert phases==dict(cold=504,warmup=1008,evaluation=4032) and not usage
print('Verified 5,544 relationship/payload workflow records.')
