import hashlib, json, re
def classify_statement(sql,views):
    s=' '.join(sql.strip().split());u=s.upper()
    if re.fullmatch(r'(?:START TRANSACTION|BEGIN(?: ISOLATION LEVEL (?:REPEATABLE READ|SERIALIZABLE)(?: READ ONLY)?)?|COMMIT|ROLLBACK|DISCARD ALL);?',u):return 'control','transaction/session'
    if re.fullmatch(r"SET (?:LOCAL lock_timeout = '\?'|TRANSACTION READ ONLY|TRANSACTION SNAPSHOT '\?');?",s,re.I):return 'control','session/snapshot'
    if re.fullmatch(r'SELECT pg_(?:export_snapshot|backend_pid)\(\);?',s,re.I):return 'control','snapshot/worker identity'
    if re.fullmatch(r'SELECT doc FROM identity_users WHERE user_id = :u;?',s,re.I):return 'control','authentication'
    if re.match(r'SELECT a\.id, a\.kind, a\.arch_type,',s) and 'a.props' in s and re.search(r'FROM anchors a WHERE a.id = ANY\(',s):return 'payload','anchor materialization by known IDs (including root objects)'
    if re.match(r'SELECT n\d+\.id, e\d+\.id FROM unnest\(',s):return 'id','native path returns node/edge IDs'
    if u.startswith('WITH RECURSIVE') and 'paths ORDER BY origin_id,rule_id,ord LIMIT' in s and 'AS source_props' in s and 'target_props' in s:return 'combined','recursive path also projects source/target properties for validation'
    if u.startswith('WITH RECURSIVE') and re.search(r'AS "_set" \("origin_id", "target_id", "edge_id", "arch_type", "arch_module", "ord", "arity", "source_props", "target_props", "source_type", "source_module", "rule_id"\) ORDER BY',s):return 'combined','compiled recursive result projects source/target properties for validation'
    if u.startswith('SELECT * FROM') and s.endswith('ORDER BY "slot" ASC, "ord" ASC') and 'AS "_set" ("slot", "origin_id", "target_id", "edge_id", "arch_type", "arch_module", "ord", "arity")' in s:return 'id','compiled finite path output IDs, types and ordinality only'
    if u.startswith('SELECT'):
        v=re.search(r'FROM "(\w+)"',s)
        if v and v[1] in views:
            projection=s[7:v.start()].strip()
            if not re.fullmatch(r'"\w+"(?:, "\w+")*',projection):raise ValueError('Unreviewed view projection: '+projection)
            fields=set(re.findall(r'"(\w+)"',projection))
            metadata={'id','edge_id','owner_id','parent_id','member_id','user_id','child_id','seq','node_type'}
            has_attributes=bool(fields-metadata)
            return (views[v[1]]['category'] if has_attributes else 'id'),'reviewed view '+v[1]+'; projected fields: '+','.join(sorted(fields))
    raise ValueError('Unrecognized SQL: '+s[:250])

def classify_exchange(statements,views):
    if not statements:raise ValueError('Empty exchange')
    classified=[classify_statement(s,views)for s in statements]
    data={c for c,_ in classified}-{ 'control' }
    if not data:cat='control'
    elif len(data)==1:cat=next(iter(data))
    else:cat='combined'
    return cat,[reason for _,reason in classified]

def legacy(sql, views):
    try:
        return classify_exchange(sql, views)
    except ValueError:
        # Reviewed JDrive recursive result projects source/target properties,
        # with the same output schema as the prior rule except no rule_id.
        reviewed_batch = 'ae1e4e13f17984a1d01a1963216d4591d63e569eefcca5ad4fe0186aa133b410'
        assert hashlib.sha256(json.dumps(sql).encode()).hexdigest() == reviewed_batch
        for statement in sql[:-1]:
            assert classify_statement(statement, views)[0] == 'control'
        assert sql[-1].startswith('WITH RECURSIVE')
        assert 'AS "source_props"' in sql[-1] and 'AS "target_props"' in sql[-1]
        return 'combined', ['Reviewed exact JDrive recursive batch: relationship output includes source_props/target_props; control statements share its single Ready boundary.']
