"""Reconstruct the numerical columns of Table 2, rewrite split and headline ratios."""
import csv
from statistics import geometric_mean, median
from verify import DATA, LARGE, MAIN, read, check
from plot_read_grouping import ABBREVIATIONS

def build(out):
    out.mkdir(exist_ok=True, parents=True)
    sizes = {r['app']:r for r in read(LARGE/'workload-sizes/workloads.csv')}
    paired = read(DATA/'2026-12-23-deep-dbtime/all21/results.csv')
    rewritten = []
    with (out/'workloads.csv').open('w',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['app','abbreviation','nodes','edges','changed_business_js'])
        for app,abbr in ABBREVIATIONS.items():
            js = DATA.parent/'baselines'/app
            changed = (js/'reformulator/business.js').read_bytes() != (js/'sequelize/business.js').read_bytes()
            if changed:
                rewritten.append(app)
            writer.writerow([app,abbr,sizes[app]['database_nodes'],sizes[app]['database_edges'],int(changed)])
    check(len(rewritten)==13 and len(sizes)==21,'rewrite split')
    for metric,arm,target in [('all_protocol_union_ms','reformulator',3.24),
                              ('ready_messages','reformulator',16.23),
                              ('all_protocol_union_ms','jac-off',6.06)]:
        data = {(r['app'],r['family']):float(r[metric]) for r in paired}
        ratios = {a:data[a,arm]/data[a,'jac-adaptive-wait'] for a in sizes}
        print(metric, arm, median(ratios.values()), 'ratio <= 1:', [a for a in ratios if ratios[a]<=1])
        check(round(median(ratios.values()),2)==target,metric)
    e2e = {(r['app'],r['arm']):float(r['e2e_ms']) for r in read(MAIN/'e2e.csv')}
    speedup = geometric_mean(e2e[a,'jac-off']/e2e[a,'jac-adaptive-wait'] for a in sizes)
    print('HTTP geometric mean speedup',speedup)
    check(round(speedup,2)==1.71,'E2E')
