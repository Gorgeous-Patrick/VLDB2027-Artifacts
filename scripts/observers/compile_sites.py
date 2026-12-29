"""Original graph projection from graph_current.py (Dec 28)."""
import hashlib
from pathlib import Path
def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def checked(ref):
    p=Path(ref['path'])
    assert digest(p)==ref['sha256'],p
    return p

def compile_sites(cat,seq):
    assert cat['passed']
    files=[checked(f) for f in cat['source_refs']] if 'source_refs' in cat else [Path(cat['source'])]
    lines={p.name:p.read_text().splitlines() for p in files}
    assert len(lines)==len(files)
    methods={(x[3],x[4]) for x in seq}
    plans=[]
    for w in cat['walkers']:
        blocks=[]
        for b in w['blocks']:
            d=b['descriptor']
            sites=[]
            for m in d['members']:
                maps=[z for z in b.get('member_source_map',[]) if z['member_id']==m['member_id']]
                if maps:
                    z,=maps
                    assert z['block_id']==b['block_id'] and digest(z['source_file'])==z['source_sha256']
                    method=z['ability']
                    line=z['line']
                    if m.get('line'):assert m['line']==line
                else:
                    method=m.get('ability',d.get('ability'))
                    line=m.get('line')
                sites.append([method,line])
            blocks.append(dict(id=b['block_id'],kind=d['kind'],sites=sites))
        if any(tuple(x) in methods for b in blocks for x in b['sites']):
            plans.append((w,blocks))
    (w,blocks),=plans
    assert len(w.get('regions',{}))<=1
    region=next(iter(w['regions'].values()),None)
    declared={tuple(x) for b in blocks for x in b['sites']}
    assert len(declared)==sum(len(b['sites']) for b in blocks)
    assert declared<=methods,(w['walker'],declared,methods)
    text='\n'.join('\n'.join(x) for x in lines.values())
    # Scope of this replay: recognize only the audited bodies. Never silently
    # turn an unknown or ambiguous source site into a singleton.
    extra=sorted(methods-declared)
    fallbacks=[]
    for method,line in extra:
        source=lines['server.jac'][line-1].strip()
        if method=='read' and 'HasAttribute' in source and 'attribute_name' in source:
            reason='user_attribute'
        elif method=='read' and source=='parents = [page <-:NavChild:<-[?:NavPage]];':
            reason='inherited_protection_ancestor'
        elif method=='read' and '<-:MenuChild:' in source:
            reason='rootline'
        elif method=='display' and ('[children ->:MenuChild:' in source or '[pages ->:NavChild:' in source):
            reason='native_frontier_batch'
        else:
            raise AssertionError((method,line,source))
        fallbacks.append([method,line,reason])
    detail={}
    if region and region['kind']=='recursive_calls':
        helper=region['helper']
        cert=w['recursive_calls'][helper]
        rules=cert['rules']
        assert len(rules)==2 and [r['rule_id'] for r in rules]==[0,1]
        if region['forecast_target']=='activation':
            assert text.count('self.'+helper+'(')==2 and 'self.expand(here);' in text
            assert 'for member in members' in text and 'if child.is_set { self.expand(child); }' in text
            assert rules[1]['origin_rule']==0 and not rules[1]['conditional_transition']
        else:
            assert region['forecast_target']=='continuation' and rules[1]['conditional_transition']
            assert text.count('self.'+helper+'(')==2 and 'self.group_values(group)' in text
            assert 'values.update(self.group_values(parents[0]));' in text
            assert 'if len(parents) != 1' in text
        detail=dict(helper=helper,forecast=region['forecast_target'],rules=rules)
    if region and region['kind']=='conditional_visit_graph':
        assert region['transitions'] and all(t['possible'] for t in region['transitions'])
        detail=dict(transitions=region['transitions'])
        if fallbacks:
            assert text.count('menu spawn ')==1
    return dict(walker=w['walker'],blocks=blocks,region=None if not region else
          dict(kind=region['kind'],id=region['region_id'],entry=region['entry_block'],ids=region['block_ids'],**detail),
          fallbacks=fallbacks,files={p.name:digest(p) for p in files})
