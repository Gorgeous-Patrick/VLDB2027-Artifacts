"""Recompute the per-process metrics from the per-workflow and per-event exports."""
import csv
import hashlib
import subprocess
import sys
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean, geometric_mean, median

if not __debug__:
    raise SystemExit('Run without -O')
root = Path(__file__).resolve().parent
for line in (root / "SHA256SUMS").read_text().splitlines():
    expected, filename = line.split("  ", 1)
    assert hashlib.sha256((root / filename).read_bytes()).hexdigest() == expected, filename
subprocess.run([sys.executable, "-B", root / "graph-counts/replay.py"], check=True)

def rows(path):
    with (root / path).open(newline='') as stream:
        return list(csv.DictReader(stream))

def stream(name):
    with gzip.open(root / 'measurements' / (name + '.jsonl.gz')) as fp:
        yield from map(json.loads, fp)

def key(r):
    return r['app'], r['arm'], int(r.get('repeat', r.get('rep')))

def check(a, b):
    assert math.isclose(float(a), float(b), abs_tol=1e-7), (a, b)

def digest(row):
    assert bool(row['archive_sha256']) != bool(row['rows_sha256'])
    return row['archive_sha256'] or row['rows_sha256']


def union_ms(events):
    stop = elapsed = 0
    for start, end, _ in sorted(events):
        assert start <= end
        elapsed += max(0, end - max(start, stop))
        stop = max(stop, end)
    return elapsed / 1e6


def process_id(r):
    return tuple(r[k] for k in ('stage', 'app', 'point', 'mode', 'repeat'))


# The request observer also retains protocol timestamps for the retimed runs.
arms = dict(base='jac-base-wait', adaptive='jac-adaptive-wait', assume_one='jac-adaptive-one-wait')
runs = defaultdict(list)
with gzip.open(root / 'audit/workflows.jsonl.gz') as stream_file:
    for w in map(json.loads, stream_file):
        seq = runs[process_id(w)]
        assert w['index'] == len(seq)
        assert all(q['pending'] == 0 and q['ready'] == q['exchanges'] for q in w['requests'])
        seq.append(w)
captures = {}
http = {}
ledger = list(rows('audit/processes.csv'))
assert len(set(map(process_id, ledger))) == len(ledger) == 138
receipts = json.loads((root / 'audit/receipts.json').read_text())
assert set(receipts) == {r['stage'] for r in ledger}
for stage, receipt in receipts.items():
    fresh = [k for k in runs if k[0] == stage]
    assert receipt['passed'] and receipt['timed_fresh'] == len(fresh)
    assert receipt['timed'] == sum(r['stage'] == stage for r in ledger)
    assert receipt['timed_reused'] == receipt['timed'] - len(fresh)
    assert receipt['business_responses'] == sum(
        len(w['requests']) for k in fresh for w in runs[k]
    )
assert len(runs) == 132 and sum(r['business_responses'] for r in receipts.values()) == 4320
for r in ledger:
    stage, app, point, mode, rep = process_id(r)
    if stage == 'supp-main':
        assert ('protocol-4', app, point, mode, rep) in runs and int(r['responses']) == 0
        continue
    ws = runs[process_id(r)]
    n = 8 if r['study'] == 'main' else 3
    assert [w['phase'] for w in ws] == ['cold', 'warmup', 'warmup'] + ['evaluation'] * n
    assert int(r['responses']) == sum(len(w['requests']) for w in ws)
    assert len({w['source_hashes']['rows.jsonl'] for w in ws}) == 1
    if r['metric'] == 'http':
        for w in ws:
            assert not w['events'] and w['http_ns'] == sum(q['http_ns'] for q in w['requests'])
            for q in w['requests']:
                http[app, arms[mode], int(rep), w['index'], q['request_id']] = q
    else:
        captures[ws[0]['source_hashes']['rows.jsonl']] = ws
assert len(captures) == 90
verified = set()


def verify_events(r, i, time, pg, sql):
    if not r['rows_sha256']:
        return
    w = captures[r['rows_sha256']][i]
    assert (w['app'], arms[w['mode']], int(w['repeat'])) == key(r)
    assert w['phase'] == r['phase'] and not w['missing_durations']
    assert len(w['events']) == sum(q['exchanges'] for q in w['requests'])
    check(len(w['events']), r['exchanges'])
    check(union_ms(w['events']), r[time])
    check(w['server_ms'], r[pg])
    check(sum(q['statement_slots'] for q in w['requests']), r[sql])
    verified.add((r['rows_sha256'], i))


assert all(r['wrapper_exit'] == '0' and r['pg_status'] == '3' and r['pidfile_exists'] == 'False'
           for r in rows('audit/archives.csv'))
assert all(r['passed'] == 'True' for r in rows('deep/archives.csv'))
audit = {r['key']:r['archive_sha'] for r in rows('audit/archives.csv')}
sources = list(rows('measurements/sources.csv'))
assert len(sources)==len({(r['key'],r['member']) for r in sources})==327
assert all(audit[r['key']]==r['archive_sha256'] for r in sources)
archives = set(audit.values()) | {r['sha256'] for r in rows('deep/archives.csv')} | {r['sha256'] for r in rows('dbridge/receipts.csv')}
groups = defaultdict(dict)
for r in rows('measurements/protocol-workflows.csv'):
    j=int(r['workflow_index'])
    assert j not in groups[key(r)] and (r['archive_sha256'] in archives or r['rows_sha256'] in captures)
    verify_events(r, j, "cpt_ms", "pg_ms", "sql")
    groups[key(r)][j]=r
assert len(groups)==len({digest(g[0]) for g in groups.values()})==441
for r in rows('protocol/protocol-process.csv'):
    g=groups[key(r)]
    assert (r['source'] == '2027-01-01') == bool(g[0]['rows_sha256'])
    check(float(r['fg']) + float(r['bg']), r['exchanges'])
    if g[0]['rows_sha256']:
        ws = captures[digest(g[0])]
        check(fmean(sum(e[2] for e in w['events']) for w in ws[3:]), r['bg'])
    assert sorted(g)==list(range(11))
    assert [g[i]['phase'] for i in range(11)]==['cold']+['warmup']*2+['evaluation']*8
    assert len({digest(w) for w in g.values()})==1
    for f,s in [('cpt_ms','cpt'),('pg_ms','pg'),('sql','sql'),('exchanges','exchanges')]:
        check(fmean(float(g[i][f]) for i in range(3,11)),r[s])
processes = rows('protocol/protocol-process.csv')
assert len(processes) == len(set(map(key, processes))) == 441
assert sum(r['source'] == '2027-01-01' for r in processes) == 42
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
assert not reqs and counts==dict(cold=156,warmup=312,evaluation=1248,reset=198)
print('Verified request membership and exchanges for 156 processes with per-request exports, resets separate.')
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

# Table 4 uses HTTP alone. Drain is checked separately.
expected_http = {k[:3] for k in http}
assert len(expected_http) == 42
requests = defaultdict(list)
for r in rows('results/operations.csv'):
    k = (*key(r), int(r['wf']))
    assert r['phase'] == (['cold', 'warmup', 'warmup'] + ['evaluation'] * 8)[k[-1]]
    q = http.pop((*k, r['rid']), None)
    assert bool(q) == (key(r) in expected_http)
    if q:
        for field in ('http', 'drain'):
            check(q[field + '_ns'] / 1e6, r[field + '_ms'])
    requests[k].append(float(r['http_ms']))
assert not http and len(requests) == 252 * 11
assert sum(map(len, requests.values())) == 8184
for r in rows('results/e2e-process.csv'):
    assert (r['source'] == '2027-01-01') == (key(r) in expected_http)
    check(r['e2e_ms'], fmean(sum(requests[*key(r), i]) for i in range(3, 11)))
for name, fields, keys, n in (
    ('e2e', ['e2e_ms'], ['app','mode'], 84),
    ('prediction', ['count_mse','constant1_mse'], ['app'], 5),
    ('usage', ['P','D','U','intersection','P_minus_U'], ['app','arm','unit'], 168),
):
    grouped = defaultdict(list)
    for r in rows(f'results/{name}-process.csv'):
        assert r.get('complete','1')=='1'
        grouped[tuple(r[k] for k in keys)].append(r)
    summary = rows(f'results/{name}.csv')
    assert len(summary)==len(grouped)==n
    for r in summary:
        reps = grouped.pop(tuple(r[k] for k in keys))
        assert sorted(t['repeat'] for t in reps)==['0','1','2']
        for field in fields:
            check(r[field], fmean(float(t[field]) for t in reps))
assert len(rows('results/usage-eval-workflows.csv'))==4032

cells = defaultdict(list)
for r in rows('results/e2e-process.csv'):
    cells[r['app'], r['mode']].append(float(r['e2e_ms']))
for r in rows('results/e2e.csv'):
    values = cells[r['app'], r['mode']]
    check(min(values), r['min_ms'])
    check(max(values), r['max_ms'])
    check(fmean(cells[r['app'], 'off']) / fmean(values), r['speedup'])
print('Verified 8,184 HTTP requests and 84 E2E cells.')
raw = {key(r): r for r in rows('protocol/protocol-process.csv')}
detail = rows('summary/openmrs-foreground.csv')
assert len(detail)==18
for arm in ('jac-off','sequelize_original'):
    for rep in range(3):
        group=[r for r in detail if r['arm']==arm and int(r['repeat'])==rep]
        assert {r['category'] for r in group}=={'control','combined','payload'}
        original=raw['openmrs_concept_set',arm,rep]
        for field,aggregate in [('protocol_ms','cpt'),('server_ms','pg'),('exchanges','exchanges'),('sql','sql')]:
            assert math.isclose(sum(float(x[field]) for x in group),float(original[aggregate]),abs_tol=1e-7)
        for x in group:
            assert math.isclose(float(x['protocol_ms'])-float(x['server_ms']),float(x['remainder_ms']),abs_tol=1e-7)
print('OpenMRS breakdown verified against all six foreground protocol records.')


# Each supplemental reference uses the same underlying observations exactly once.
def point(r):
    return r['app'], r['dimension'], int(r['point']), r['arm'], int(r['repeat'])


db = 'dbridge_manual_reproduction'
points = {point(r): r for r in rows('supplemental/process.csv')}
assert {r['sha256'] for r in rows('supplemental/audit.csv')} == {
    r['archive_sha256'] for r in points.values()
    if r['arm'] != db and r['archive_sha256']
}
assert len(rows('supplemental/process.csv')) == 486
assert sum(bool(r['rows_sha256']) for r in points.values()) == 54
assert len(points) == 486 and len({digest(r) for r in points.values()}) == 432
assert sum(r['source'] == 'alias_unchanged_sequelize' for r in points.values()) == 54
fresh = defaultdict(list)
for r in rows('supplemental/workflows.csv'):
    verify_events(r, int(r['ordinal']), 'protocol_union_ms', 'server_ms', 'sql_sent')
    fresh[digest(r)].append(r)
assert len(fresh) == 384
per_image = rows('audit/images.csv')
assert len(per_image) == 14
images = {(r['stage'], r['name']): int(r['new_bytes']) for r in per_image}
assert all(r['graph_metadata_equal'] == 'True' for r in per_image)
assert verified == {(h, i) for h, ws in captures.items() for i in range(len(ws))}
for ws in fresh.values():
    assert [r['phase'] for r in ws] == ['cold'] + ['warmup'] * 2 + ['evaluation'] * 3
    assert [int(r['ordinal']) for r in ws] == list(range(6))
per_cell = defaultdict(list)
for k, r in points.items():
    a, d, p, m, i = k
    alias = r['source'] == 'alias_unchanged_sequelize'
    if alias:
        assert a in ('jdrive', 'openfga_check') and m == db
        assert digest(r) == digest(points[a, d, p, 'sequelize_original', i])
    if r['rows_sha256']:
        stage = captures[digest(r)][0]['stage']
        suffix = {'request': '_request', 'supp-db525': '_db525', 'supp-db950': '_db950'}.get(stage, '')
        assert a == 'openfga_check'
        assert int(r['actual_bytes']) == images[stage, f'vw_openfga_check{suffix}_paper']
    if d == 'database_total' and p == 6500000000:
        arm = 'sequelize_original' if alias else 'dbridge' if m == db else m
        ws = [groups[a, arm, i][j] for j in range(3, 6)]
        assert all(digest(w) == digest(r) for w in ws)
        fields = ['cpt_ms', 'pg_ms', 'exchanges']
    else:
        ws = fresh[digest(r)][3:]
        assert all(point(w) == (a, d, p, 'sequelize_original' if alias else m, i) for w in ws)
        fields = ['protocol_union_ms', 'server_ms', 'exchanges']
    for field, src in zip(('protocol_union_ms', 'server_ms', 'exchanges'), fields):
        check(r[field], fmean(float(w[src]) for w in ws))
    per_cell[k[:-1]].append(r)
for r in rows('supplemental/aggregate.csv'):
    k = r['app'], r['dimension'], int(r['point']), r['arm']
    reps = per_cell.pop(k)
    assert {v['repeat'] for v in reps} == {'0', '1', '2'}
    assert all(v['actual_bytes'] == r['actual_bytes'] and v['source'] == r['source'] for v in reps)
    for field in ('protocol_union_ms', 'server_ms', 'exchanges'):
        check(r[field], fmean(float(v[field]) for v in reps))
    values = [float(v['protocol_union_ms']) for v in reps]
    check(min(values), r['min_ms'])
    check(max(values), r['max_ms'])
assert not per_cell
probes = list(rows('supplemental/probes.csv'))
assert len(probes) == 144
assert {point(dict(r, dimension='rtt')) for r in probes} == {
    k for k, r in points.items() if k[1] == 'rtt' and r['source'] != 'alias_unchanged_sequelize'
}
assert all(float(r['before_ms']) > 0 and float(r['after_ms']) > 0 for r in probes)
print('Verified 162 sensitivity cells, 384 fresh processes and 102 references.')

# Compare matched workload means, without pooling the evaluation requests.

apps = sorted({k[0] for k in raw})
adaptive = 'jac-adaptive-wait'
def avg(app, arm, metric):
    return fmean(float(raw[app, arm, i][metric]) for i in range(3))

wins = sum(all(avg(a, adaptive, field) < avg(a, baseline, field)
               for baseline in ('reformulator', 'dbridge')
               for field in ('cpt', 'exchanges')) for a in apps)
print('Main CPT and exchanges:', wins, '/ 21')
for arm in ('reformulator', 'dbridge', 'jac-off'):
    print(arm, 'median speedup', median(avg(a, arm, 'cpt') / avg(a, adaptive, 'cpt') for a in apps))
print('Adaptive E2E vs Off:', sum(max(cells[a, 'adaptive']) < min(cells[a, 'off']) for a in apps),
      '/ 21 separated, geomean', geometric_mean(fmean(cells[a, 'off']) / fmean(cells[a, 'adaptive']) for a in apps))
study = {(r['app'], r['dimension'], r['point'], r['arm']): float(r['protocol_union_ms'])
         for r in rows('supplemental/aggregate.csv')}
print('Sensitivity CPT:', sum(all(v < study[a, d, p, b] for b in ('reformulator', db))
                              for (a, d, p, m), v in study.items() if m == adaptive), '/ 27')
