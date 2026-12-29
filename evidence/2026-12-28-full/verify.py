"""Verify the round, including archive identity, aliases and process-level estimates."""
import csv
import hashlib
import math
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

if not __debug__:
    sys.exit("Run without -O")
root = Path(__file__).resolve().parent


def rows(name):
    with (root / name).open(newline='') as f:
        return list(csv.DictReader(f))


def check_mean(value, samples):
    assert math.isclose(float(value), mean(samples), abs_tol=1e-8), (value, samples)


for line in (root / 'SHA256SUMS').read_text().splitlines():
    digest, name = line.split('  ', 1)
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name

main = rows('audit.csv')
supp = rows('supplemental/audit.csv')
deep = rows('deep/archives.csv')
db = rows('dbridge/receipts.csv')
assert Counter(r['stage'] for r in main) == dict(main=789, pilot=236)
assert all(r['wrapper_exit']=='0' and r['pg_status']=='3' and r['pidfile_exists']=='False' for r in main)
assert len(deep)==180 and all(r['passed']=='True' for r in deep)
assert Counter(r['stage'] for r in db)==dict(main=87, pilot=14)
assert Counter(r['stage'] for r in supp)==dict(main=360, pilot=45, reused=45)
primary = {r['archive_sha'] for r in main}
assert all(r['sha256'] in primary for r in supp if r['stage']=='reused')
archives = primary | {r['sha256'] for r in deep + db + supp}
assert len(archives)==1711 and all(re.fullmatch('[0-9a-f]{64}', x) for x in archives)
apps = {r['app'] for r in rows('workloads.csv')}
assert len(apps)==21 and len({r['database_id'] for r in rows('workloads.csv')})==19
assert {r['app'] for r in rows('dbridge/main-7.csv')} == apps
assert {r['app'] for r in rows('graph-counts/graph-counts.csv')} == apps

for path in ('dbridge/combine.py', 'graph-counts/replay.py'):
    subprocess.run([sys.executable, '-B', root / path], check=True)

base = rows('supplemental/process.csv')
extra = rows('dbridge/supplemental-process.csv')
assert len(base)==405 and sum(int(r['reused']) for r in base)==45
assert Counter(r['source'] for r in extra)==dict(alias_unchanged_sequelize=54,
                                                  main_first_three_evaluations=3, fresh_dbridge=24)
assert all(r['archive_sha256'] in archives for r in base + extra)
def point(r):
    return tuple(r[c] for c in ('app', 'dimension', 'point', 'repeat'))
seq = {point(r): r for r in base if r['arm']=='sequelize_original'}
for r in extra:
    if r['source']=='alias_unchanged_sequelize':
        parent = seq[point(r)]
        assert parent['archive_sha256']==r['archive_sha256']
        assert all(float(r[k])==float(parent[k]) for k in ('protocol_union_ms','exchanges','server_ms'))

# Sum individual HTTP requests within each workflow before averaging workflows.
times = defaultdict(float)
for r in rows('results/operations.csv'):
    if r['phase']=='evaluation':
        times[r['app'],r['arm'],r['repeat'],r['wf']] += float(r['http_ms'])
assert len(times)==252*8
for r in rows('results/e2e-process.csv'):
    key = r['app'], r['arm'], r['repeat']
    wf = [v for k,v in times.items() if k[:3]==key]
    assert len(wf)==8
    check_mean(r['e2e_ms'], wf)

for name, fields, keys, n in (
    ('e2e', ['e2e_ms'], ['app','arm'], 84),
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
            check_mean(r[field], [float(t[field]) for t in reps])
assert len(rows('results/usage-eval-workflows.csv'))==4032
print('Verified 1711 unique receipts, 21 workloads, 84 E2E, 5 prediction and 168 utilization groups')

subprocess.run([sys.executable,'-B',root/'protocol/verify_protocol.py'],check=True)
raw={(r['app'],r['arm'],int(r['rep'])):r for r in rows('protocol/protocol-process.csv')}
aliases=dict(sequelize_helper='sequelize_original',reformulator_helper='reformulator',dbridge_manual_reproduction='dbridge')
for data,metrics in [
 ('dbtime',dict(cpt='protocol_union_ms',pg='server_ms',fg='foreground_exchanges',bg='background_exchanges')),
 ('exchanges',dict(sql='sql_statements_sent',exchanges='ready_messages'))]:
    records=rows('results/'+data+'-process.csv')+rows('dbridge/'+data+'-process.csv')
    pending=set(raw)
    for row in records:
        k=row['app'],aliases.get(row['arm'],row['arm']),int(row['repeat'])
        pending.remove(k)
        for metric,field in metrics.items():
            assert math.isclose(float(row[field]),float(raw[k][metric]),abs_tol=1e-8),(k,field)
    assert not pending
print('All process records match the initial protocol release.')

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

subprocess.run([sys.executable, '-B', root / 'measurements/verify.py'], check=True)

subprocess.run([sys.executable, '-B', root / 'supplemental/verify.py'], check=True)
