"""Verify the January retest, merge with the December archive and optionally render in isolation."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, geometric_mean, median

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "2026-12-28-full"
AUDIT = HERE / "audit"
ARMS = dict(base="jac-base-wait", adaptive="jac-adaptive-wait", assume_one="jac-adaptive-one-wait")


def read(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def check_export(path, rows):
    expected = [{key: str(value) for key, value in row.items()} for row in rows]
    assert read(path) == expected, path


def key(row):
    return tuple(row[k] for k in ("stage", "app", "point", "mode", "repeat"))


def union_ms(events):
    stop = elapsed = 0
    for start, end, _ in sorted(events):
        assert start <= end
        elapsed += max(0, end - max(start, stop))
        stop = max(stop, end)
    return elapsed / 1e6


def verify_processes():
    logs = defaultdict(list)
    with gzip.open(AUDIT / "workflows.jsonl.gz", "rt") as f:
        for line in f:
            w = json.loads(line)
            assert w["index"] == len(logs[key(w)])
            assert all(q["pending"] == 0 and q["ready"] == q["exchanges"] for q in w["requests"])
            logs[key(w)].append(w)
    assert len(logs) == 132
    assert sum(len(w["requests"]) for ws in logs.values() for w in ws) == 4320
    procs = read(AUDIT / "paired-processes.csv")
    assert len(procs) == len(set(map(key, procs))) == 138
    receipts = json.loads((AUDIT / "receipts.json").read_text())
    totals = json.loads((AUDIT / "audit.json").read_text())
    assert set(receipts) == {r["stage"] for r in procs}
    for stage, receipt in receipts.items():
        fresh = [k for k in logs if k[0] == stage]
        assert receipt["passed"] and receipt["timed_fresh"] == len(fresh)
        assert receipt["timed"] == sum(r["stage"] == stage for r in procs)
        assert receipt["timed_reused"] == receipt["timed"] - len(fresh)
        assert receipt["business_responses"] == sum(
            len(w["requests"]) for k in fresh for w in logs[k]
        )
    for field, total in totals.items():
        assert total == sum(receipt[field] for receipt in receipts.values()), field
    print("Verified 132 January processes, six references and 4,320 business responses")
    groups = defaultdict(list)
    for r in procs:
        stage, app, point, mode, rep = key(r)
        ref = stage == "supp-main"
        ws = logs[("protocol-4", app, point, mode, rep)][:6] if ref else logs[key(r)]
        n = 8 if stage.startswith(("http-", "protocol-")) else 3
        assert [w["phase"] for w in ws] == ["cold", "warmup", "warmup"] + ["evaluation"] * n
        if not ref:
            assert int(r["responses"]) == sum(len(w["requests"]) for w in ws)
        samples = ws[3:]
        if r["metric"] == "protocol":
            assert all(len(w["events"]) == sum(q["exchanges"] for q in w["requests"]) for w in ws)
            assert not any(w["missing_durations"] for w in ws)
            assert ref or r["same_normalized_sql"] == "True"
            assert mean(len(w["events"]) for w in samples) == float(r["exchanges"])
            assert mean(sum(e[2] for e in w["events"]) for w in samples) == float(r["background"])
            assert mean(sum(q["statement_slots"] for q in w["requests"]) for w in samples) == float(r["statements"])
            assert math.isclose(mean(w["server_ms"] for w in samples),float(r["server_ms"]),rel_tol=1e-12)
            ms = mean(union_ms(w["events"]) for w in samples)
        else:
            assert all(not w["events"] and w["http_ns"] == sum(q["http_ns"] for q in w["requests"]) for w in ws)
            ms = mean(w["http_ns"] for w in samples) / 1e6
        assert math.isclose(ms,float(r["new_ms"]),rel_tol=1e-12)
        groups[key(r)[:-1]].append(r)
    assert len(groups) == 46
    comparison = read(AUDIT / "comparison.csv")
    assert len(comparison) == len(groups)
    assert set(groups) == {
        tuple(r[f] for f in ("stage", "app", "point", "mode")) for r in comparison
    }
    for row in comparison:
        k = tuple(row[f] for f in ("stage","app","point","mode"))
        series = groups[k]
        assert {x["repeat"] for x in series} == {"0","1","2"} and len(series)==3
        assert mean(float(x["new_ms"]) for x in series)==float(row["new_ms"])
    return groups


def merge(dest):
    pro = read(OLD / "protocol/protocol-process.csv")
    e2e = [{k:r[k] for k in ("app","case_id","mode","arm","repeat","e2e_ms")}
           for r in read(OLD / "results/e2e-process.csv")]
    sup = read(OLD / "dbridge/supplemental-6.csv")
    for r in pro + e2e:
        r["source"] = "2026-12-28"
    pk = {(r["app"], r["arm"], r["rep"]): r for r in pro}
    ek = {(r["app"], r["arm"], r["repeat"]): r for r in e2e}
    sk = {(r["app"],r["arm"],r["dimension"],r["point"]):r for r in sup}
    assert len(pk)==len(pro)==441 and len(ek)==len(e2e)==252 and len(sk)==len(sup)==162
    images = {(r["stage"],r["name"]):r["new_bytes"] for r in read(AUDIT / "images.csv")}
    for (stage,app,point,mode), series in verify_processes().items():
        arm = ARMS[mode]
        if stage.startswith(("http-", "protocol-")):
            for row in series:
                k = (app, arm, row["repeat"])
                if stage.startswith("http-"):
                    ek[k].update(e2e_ms=row["new_ms"],source="2027-01-01")
                else:
                    pk[k].update(cpt=row["new_ms"],pg=row["server_ms"],exchanges=row["exchanges"],
                                 sql=row["statements"],fg=float(row["exchanges"])-float(row["background"]),
                                 bg=row["background"],source="2027-01-01")
            continue
        dim = {"request":"request_scale","supp-rtt":"rtt"}.get(stage,"database_total")
        point = {"supp-main":"6500000000","supp-db525":"5250000000","supp-db950":"9500000000"}.get(stage,point)
        r = sk[app,arm,dim,point]
        image_stage = "protocol-4" if stage=="supp-main" else stage
        tag = {"request":"_request","supp-db525":"_db525","supp-db950":"_db950"}.get(stage,"")
        size = images[image_stage, f"vw_openfga_check{tag}_paper"]
        v = [float(x["new_ms"]) for x in series]
        r.update(actual_bytes=size,protocol_union_ms=mean(v),min_ms=min(v),max_ms=max(v),
                 exchanges=mean(float(x["exchanges"]) for x in series),
                 server_ms=mean(float(x["server_ms"]) for x in series),
                 source="2027-01-01-primary-reuse" if stage=="supp-main" else "2027-01-01")
    assert [sum(r["source"].startswith("2027") for r in table) for table in (pro,e2e,sup)]==[42,42,18]
    check_export(dest/"protocol/protocol-process.csv", pro)
    check_export(dest/"results/e2e-process.csv", e2e)
    check_export(dest/"dbridge/supplemental-6.csv", sup)
    check_export(dest/"graph-counts/graph-counts.csv",read(OLD/"graph-counts/graph-counts.csv"))
    summary=[]
    by_arm=defaultdict(list)
    for r in e2e:
        by_arm[r["app"],r["mode"]].append(float(r["e2e_ms"]))
    for (a,m),v in by_arm.items():
        assert len(v)==3
        summary.append(dict(app=a,mode=m,e2e_ms=mean(v),min_ms=min(v),max_ms=max(v),
                            speedup=mean(by_arm[a,"off"])/mean(v)))
    check_export(dest/"results/e2e.csv",summary)
    apps = sorted({r["app"] for r in pro})
    def avg(a,arm,k):
        return mean(float(pk[a,arm,str(i)][k]) for i in range(3))
    def wins(a):
        return all(avg(a,ARMS["adaptive"],k)<avg(a,b,k) for b in ("reformulator","dbridge") for k in ("cpt","exchanges"))
    print("Main CPT and exchanges:",sum(map(wins,apps)),"/ 21")
    for b in ("reformulator","dbridge","jac-off"):
        print(b,"median speedup",median(avg(a,b,"cpt")/avg(a,ARMS["adaptive"],"cpt") for a in apps))
    print("Adaptive E2E vs Off:",sum(max(by_arm[a,"adaptive"])<min(by_arm[a,"off"]) for a in apps),"/ 21 separated",
          "geomean",geometric_mean(mean(by_arm[a,"off"])/mean(by_arm[a,"adaptive"]) for a in apps))
    print("Sensitivity CPT:",sum(all(float(r["protocol_union_ms"])<float(sk[a,b,d,p]["protocol_union_ms"])
          for b in ("reformulator","dbridge_manual_reproduction")) for (a,m,d,p),r in sk.items()
          if m==ARMS["adaptive"]),"/ 27")
    return summary,sup


def render(dest,summary,sup):
    sys.path.insert(0,str(HERE.parents[1]/"scripts"))
    import plot_protocol_comparison as protocol
    import plot_large_db_sensitivity as sensitivity
    import generate_e2e_table as table
    import plot_read_grouping as grouping
    import plot_rq3
    dest.mkdir(parents=True,exist_ok=False)
    grouping.plot(HERE,dest,graph_rows=read(HERE/"graph-counts/graph-counts.csv"))
    protocol.draw_combined(dest,directory=HERE/"protocol")
    with sensitivity.plt.rc_context({"font.size":7,"pdf.fonttype":42,"svg.fonttype":"none",
                                     "axes.linewidth":.55,"xtick.major.size":2.5,"ytick.major.size":2.5}):
        sensitivity.draw(sup,dest/"sensitivity-combined")
    plot_rq3.draw(OLD/"results",dest)
    (dest/"e2e-workflows-table.tex").write_text(table.render_cells({(r["app"],r["mode"]):r["e2e_ms"] for r in summary}, graph_dir=HERE))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    p=argparse.ArgumentParser()
    p.add_argument("--render",type=Path,help="New scratch directory for Figures 4-7 and Table 4")
    opt=p.parse_args()
    for line in (HERE/"SHA256SUMS").read_text().splitlines():
        digest,name=line.split("  ",1)
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest,name
    tables=merge(HERE)
    if opt.render:
        render(opt.render, *tables)
