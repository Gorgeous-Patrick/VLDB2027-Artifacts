"""Apply a closed set of manually reviewed local rewrites to pinned Sequelize inputs."""
from pathlib import Path
import difflib,json,re,hashlib
D=Path(__file__).resolve().parent
B=D.parents[1]/'baselines'
def once(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new)
def slice_replace(s,a,b,replacement):
    assert s.count(a)==s.count(b)==1
    return s[:s.index(a)]+replacement+s[s.index(b,s.index(a)):]
def join(s,definition,old_start,old_end,old_target,target_end,bind,lists,groups):
    s=once(s,"'use strict';","'use strict';\nconst {QueryTypes}=require('sequelize');")
    s=once(s,'async function '+('portfolio(actor)' if lists=='holdings' else 'workflow(actor, input)'),definition+'\nasync function '+('portfolio(actor, input, transaction)' if lists=='holdings' else 'workflow(actor, input, transaction)'))
    s=slice_replace(s,old_start,old_end,'const ['+lists+', perRow] = await joinedRead('+bind+', transaction);\n'+('  ' if lists=='holdings' else '    '))
    return slice_replace(s,old_target,target_end,'const '+groups+' = perRow[i];\n'+('    ' if lists=='holdings' else '      '))
def sql_read(left,right,ptab,ctab,link,where,order,occ,fields,more):
    # Project Sequelize attributes, with a separate occurrence key for duplicate node references.
    names=fields.split()
    extras=more.split()
    leftcols=', '.join('p.'+c+' AS p_'+c for c in names)
    rightcols=', '.join('m.'+c+' AS m_'+c for c in extras)
    return f"""
// Correlated read followed by reconstruction at the original consumer.
async function joinedRead(actor, origin, transaction) {{
  const rows = await {left}.sequelize.query(`
    SELECT p.{occ} AS occurrence, {leftcols},
           {rightcols}
    FROM {ptab} p
    LEFT JOIN LATERAL (
      SELECT t.* FROM {ctab} t WHERE t.{link}=p.id AND t.owner_id=:actor
    ) m ON TRUE
    WHERE {where}{order}`.trim().split(/\\s+/).join(" "), {{
      replacements: {{actor, origin}}, transaction, type: QueryTypes.SELECT
    }});
  const positions = new Map(), outer = [], inner = [];
  for (const r of rows) {{
    if (!positions.has(r.occurrence)) {{
      positions.set(r.occurrence,outer.length);
      outer.push({{{', '.join(c+': r.p_'+c for c in names)}}});
      inner.push([]);
    }}
    if (r.m_edge_id !== null)
      inner[positions.get(r.occurrence)].push({{{', '.join(c+': r.m_'+c for c in extras)}}});
  }}
  return [outer, inner];
}}
"""
def rewrite(a,s):
    if a=='daytrader':
        f=sql_read('Holding','QuoteForHolding','vw_holding','vw_quote_for_holding','holding_id','p.account_id=:actor','','edge_id','id account_id holding_id quantity purchase_price_cents purchase_date quote_symbol','edge_id holding_id owner_id quote_id symbol company_name price_cents open_cents low_cents high_cents change_cents volume')
        return join(s,f,'const holdings = await','const rows = [];','const quotes = await','if (quotes.length','actor, actor','holdings','quotes')
    if a=='openmrs_concept_set':
        f=sql_read('Membership','MemberConcept','vw_rf_om_membership','vw_rf_om_member_concept','member_id','p.owner_id=:actor AND p.parent_id=:origin',' ORDER BY p.sort_weight','edge_id','edge_id parent_id owner_id id key sort_weight','edge_id member_id id owner_id key is_set retired')
        return join(s,f,'const members = await','for (let i = 0; i < members.length','const children = await','if (children.length','actor, current.id','members','children')
    if a=='erpnext_cost_rollup':
        f=sql_read('ItemForBOM','BOMForItem','vw_erp_item','vw_erp_child','parent_id','p.owner_id=:actor AND p.parent_id=:origin AND p.docstatus=1',' ORDER BY p.seq, p.edge_id, m.seq, m.edge_id','edge_id','id owner_id edge_id parent_id seq key stock_qty docstatus position','id owner_id edge_id parent_id seq key operating_cost quantity')
        return join(s,f,'const children = await','for (let i = 0; i < children.length','const targets = await','if (targets.length','actor, here.id','children','targets')
    if a in DEEP:
        return local_batches(s)
    assert a in KEEP
    return s

DEEP = set("""assembly_bom clinical_rounds curriculum_modules energy_distribution
escalation_org incident_causality legal_evidence network_faults supply_provenance watershed_reaches""".split())
JOIN = {'daytrader': (6,11), 'openmrs_concept_set': (15,20), 'erpnext_cost_rollup': (14,20)}
KEEP = {
    'atlas_lineage':'recursive calls can fill processOutputCache before the next sibling',
    'keycloak_attribute_inheritance':'early return, break and negative cache guard a recursive parent lookup',
    'jdrive':'queue grows with query results',
    'openfga_check':'grant early exit, cache guards and DFS insertion change later demand',
    'contao_navigation':'ancestor include and existing guarded projected batch, permission dependent DFS',
    'typo3_menu':'dependent rootline and existing guarded batch, active path dependent DFS',
}
for rw,base in [('jdrive_rw','jdrive'),('openfga_rw','openfga_check')]:
    KEEP[rw]=KEEP[base]+'; mutation is a hard barrier'

def local_batches(s):
    """Match complete loop bodies. Reject unreviewed state, predicates, or consumers."""
    header = ('    yield siblings;\n    const next = [];\n    if (!siblings.length) return next;\n')
    begin = '    for (let i = 0; i < siblings.length; i++) {\n      const member = siblings[i];\n'
    end = '    }\n    return next;'
    def transform(m):
        body=m.group(1)
        reads=body.splitlines()
        assert reads and len(reads)%2==0
        before = ("    const {Op} = require('sequelize');\n"
                  "    const ids = [...new Set(siblings.map(member => member.id))];\n")
        for i,(stmt,consumer) in enumerate(zip(reads[::2],reads[1::2])):
            assert consumer == f'      for (const row of rows{i}) next.push(row);'
            assert re.fullmatch(r'      const rows'+str(i)+r' = await \w+Children\.findAll\(\{where: \{parent_id: member\.id, owner_id: actor, \w+: true\}, order: '+re.escape("[['seq','ASC'],['edge_id','ASC']]});"),stmt),stmt
            batch=stmt.strip().replace(f'rows{i} =',f'batch{i} =').replace('member.id','{[Op.in]: ids}')
            before+='    '+batch+'\n'
            body=once(body,stmt,f'      const rows{i} = batch{i}.filter(row => row.parent_id === member.id);')
        return header+before+begin+body+end
    t,n=re.subn(re.escape(header+begin)+'(.*?)'+re.escape(end),transform,s,flags=re.S)
    assert n==s.count(begin)>0 and t.count('Op.in')==s.count('parent_id: member.id')
    return t

def digest(b):
    return hashlib.sha256(b).hexdigest()

def generate(write=False):
    import csv,io
    records={}
    sites=io.StringIO()
    out=csv.writer(sites,lineterminator='\n')
    out.writerow(['app','source','line','scope','model','operation','decision','reason'])
    assert {p.name for p in B.iterdir() if p.is_dir() and (p/'sequelize').is_dir()}==DEEP|JOIN.keys()|KEEP.keys()
    def emit(path,data):
        if write and not path.exists():
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(data)
        if not path.exists() or path.read_bytes()!=data:
            raise ValueError(f'Unreviewed change: {path}')
    for a in sorted(DEEP|JOIN.keys()|KEEP.keys()):
        base=B/a/'sequelize'
        s=(base/'business.js').read_text()
        t=rewrite(a,s)
        assert (s==t)==(a in KEEP)
        emit(D/'programs'/a/'business.js',t.encode())
        diff=''.join(difflib.unified_diff(s.splitlines(True), t.splitlines(True),
                                         fromfile=f'{a}/sequelize/business.js',tofile=f'{a}/dbridge/business.js'))
        if diff:emit(D/'diffs'/(a+'.diff'),diff.encode())
        counts={}
        for file in [base/'business.js',*base.glob('mutation.js')]:
            scope=None
            for ln,line in enumerate(file.read_text().splitlines(),1):
                fn=re.search(r'function\*? (\w+)\(',line)
                if fn:scope=fn[1]
                site=re.search(r'await (\w+)\.(findOne|findAll|update)\(',line)
                if not site:continue
                rule='keep'
                if a in KEEP:why=KEEP[a]
                elif a in DEEP:
                    if 'parent_id: member.id' in line:
                        rule='batch';why='PVLDB08 section 2/4; fixed siblings after yield, replay per occurrence'
                    else:why='root or pre-yield producer, no cross-task rewrite'
                elif ln in JOIN[a]:
                    rule='producer' if ln==JOIN[a][0] else 'consumer'
                    why='SIGMOD12 5.2/5.3; full list and mandatory local consumer'
                else:why='origin guard outside the loop'
                counts[rule]=counts.get(rule,0)+1
                out.writerow([a,file.name,ln,scope,*site.groups(),rule,why])
        if a in JOIN:assert counts['producer']==counts['consumer']==1
        if a in DEEP:assert counts['batch']==t.count('Op.in')
        files=sorted([*base.rglob('*.js'),*base.parent.glob('views.*')])
        records[a]=dict(files={str(p.relative_to(B/a)):digest(p.read_bytes()) for p in files},
            program=digest(t.encode()),diff=digest(diff.encode()),sites=counts,
            entry='readWrite' if a.endswith('_rw') else {'daytrader':'portfolio','jdrive':'tree'}.get(a,'workflow'),
            decision='local-combine' if a in JOIN else 'local-batch' if a in DEEP else 'unchanged')
    emit(D/'sites.csv',sites.getvalue().encode())
    emit(D/'manifest.json',(json.dumps(records,indent=2)+'\n').encode())
    return records

def stage(app,dest,records):
    import shutil
    base=B/app/'sequelize'
    dest.mkdir(parents=True,exist_ok=False)
    for f,h in records[app]['files'].items():
        if not f.startswith('sequelize/'):continue
        rel=Path(f).relative_to('sequelize')
        target=dest/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        source=base/rel
        if f=='sequelize/business.js':
            source=D/records[app].get('path',f'programs/{app}/business.js')
            h=records[app]['program']
        shutil.copyfile(source,target)
        assert digest(target.read_bytes())==h
    return dest

if __name__=='__main__':
    import argparse
    if not __debug__:raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser()
    p.add_argument('--generate',action='store_true')
    p.add_argument('--stage',nargs=2,metavar=('APP','NEW_DIR'))
    args=p.parse_args()
    records=generate(args.generate)
    if args.stage:stage(args.stage[0],Path(args.stage[1]),records)
    print('Verified',len(records),'programs')
