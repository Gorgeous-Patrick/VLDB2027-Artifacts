"""Offline, stdlib only. Verify all protocol metrics and rederive group means."""
import csv, hashlib, math, statistics, sys
from pathlib import Path
here=Path(__file__).resolve().parent
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
assert __debug__
apps=rows(here.parent/'workloads.csv')
assert len(set(r['database_id'] for r in apps))==19
assert all(5e9<=int(r['database_bytes'])<=10e9 for r in apps)
apps=[r['app'] for r in apps]
arms=['sequelize_original','reformulator','dbridge','jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']
labels=['Seq','Reform','DBridge','Off','Base','Adaptive','One']
raw=rows(here/'protocol-process.csv')
p={(r['app'],r['arm'],int(r['rep'])):r for r in raw}
assert len(raw)==len(p)==441 and len(set(apps))==len(apps)==21
assert set(p)=={(a,k,r) for a in apps for k in arms for r in range(3)}
for row in raw:
    assert all(math.isfinite(float(row[k])) and float(row[k])>=0 for k in ('cpt','pg','exchanges','sql','fg','bg'))
    assert float(row['exchanges'])==float(row['fg'])+float(row['bg'])>0 and float(row['cpt'])>0
for k,name in [('cpt','protocol-ms'),('pg','pg-ms'),('exchanges','ready'),('sql','sql'),('fg',None),('bg',None)]:
    expected=rows(here/('protocol-'+k+'.csv'))
    derived=[]
    for a,row in zip(apps,expected,strict=True):
        assert row['app']==a
        result={'app':a}
        for arm,label in zip(arms,labels):
            value=statistics.mean(float(p[a,arm,r][k]) for r in range(3))
            assert math.isclose(value,float(row[arm]),abs_tol=1e-8)
            result[label]=row[arm]
        derived.append(result)
    if name:
        path=here.parent/'summary'/(name+'.csv')
        if '--export' in sys.argv:
            with path.open('x',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(derived[0]));w.writeheader();w.writerows(derived)
        assert rows(path)==derived
print('Verified 441 processes, 147 groups and six protocol metrics.')
