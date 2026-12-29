'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {Client}=require('pg');
const {app,entry,actor,rows,requests,schema,dbdir,checkCursors}=JSON.parse(fs.readFileSync(0,'utf8'));
const base=path.resolve(__dirname,'../../baselines',app);
const db=new Client({host:dbdir,port:5432,user:'review',database:'postgres'});
const read=file=>fs.readFileSync(path.join(base,file),'utf8');
const name='t_'+app;
const hash=x=>require('node:crypto').createHash('sha256').update(JSON.stringify(x)).digest('hex');
const state=async()=> (await db.query("SELECT id,kind,arch_type,arch_module,root_id,src,dst,version,props,seq FROM anchors ORDER BY id")).rows;
async function main(){
  await db.connect();
  try {
    assert.equal((await db.query('SHOW cluster_name')).rows[0].cluster_name,path.basename(dbdir));
    assert(/^t_[a-z0-9_]+$/.test(name));
    await db.query('CREATE SCHEMA '+name+'; SET search_path TO '+name);
    await db.query(schema);
    await db.query(`INSERT INTO anchors(id,kind,arch_type,arch_module,root_id,src,dst,props,seq)
      SELECT (r->>0)::uuid,r->>1,r->>2,'server',$1,(r->>3)::uuid,(r->>4)::uuid,
        jsonb_build_object('archetype',r->5,'version',0),ord
      FROM jsonb_array_elements($2::jsonb) WITH ORDINALITY t(r,ord)`,[actor,JSON.stringify(rows)]);
    const views=fs.existsSync(path.join(base,'views.sql'))?read('views.sql'):
      Object.entries(JSON.parse(read('views.json')).views).map(([k,v])=>'CREATE VIEW '+k+' AS '+v.definition).join(';\n');
    await db.query(views);
    await db.query('ANALYZE anchors');
    const initial=await state(), logs=[], errors=[];
    const inspector=checkCursors ? require('./check_cursors').inspect(app) : null;
    const invalid={
      daytrader:['QuotedBy','Holding must reference one quote'],
      openmrs_concept_set:['MemberConcept','Membership must name one Concept'],
      erpnext_cost_rollup:['SubAssembly','BOM Item must reference one subassembly']
    }[app];
    for(const dir of [path.join(base,'sequelize'),path.join(dbdir,app)]){
      process.env.DATABASE_URL='postgres://review@localhost:5432/postgres';
      const sql=require(path.join(dir,'sequelize'));
      sql.addHook('beforeConnect',cfg=>{cfg.host=dbdir;cfg.port=5432;});
      sql.addHook('afterConnect',client=>client.query('SET search_path TO '+name));
      let active;
      sql.addHook('beforeFind',o=>{o.transaction=active;});
      const fn=require(path.join(dir,'business'))[entry];
      const operations=[];
      const capture=inspector?.observe(sql,logs.length);
      try {
        for(const req of requests){
          const tx=await sql.transaction();
          active=tx;
          const statements=[];
          sql.options.logging=s=>statements.push(s);
          try {
            capture?.(req.id);
            const out=JSON.parse(JSON.stringify(await fn(actor,req.input,tx)));
            capture?.(null);
            if(app==='daytrader')for(const result of [out,req.expected])result.rows.sort((a,b)=>a.holding_id-b.holding_id);
            assert.deepEqual(out,req.expected);
            sql.options.logging=false;
            if(app.endsWith('_rw')){
              const after=(await sql.query('SELECT id,kind,arch_type,arch_module,root_id,src,dst,version,props,seq FROM anchors ORDER BY id',{transaction:tx}))[0];
              const want=JSON.parse(JSON.stringify(initial));
              const target=want.find(n=>n.id.replaceAll('-','')===req.expected.target_id);
              target.props.archetype[app==='jdrive_rw'?'trashed':'expires']=req.expected.new_value;
              target.version='1';
              assert.deepEqual(after,want);
            } else assert.equal(statements.filter(x=>/\b(INSERT|UPDATE|DELETE)\b/i.test(x)).length,0);
            assert(statements.length && statements.every(s=>s.startsWith('Executing ('+tx.id+'):')));
            operations.push({id:req.id,output:hash(out),statements:statements.length,
                batches:statements.filter(s=>s.includes(' IN (')).length,joins:statements.filter(s=>s.includes('JOIN LATERAL')).length});
          } finally {await tx.rollback();active=null;}
        }
        // Invalid target multiplicity must remain observable after a left join.
        if(invalid) for(const mode of ['missing','multiple']){
          const tx=await sql.transaction();
          active=tx;
          try {
            const command=mode==='missing'
              ? "DELETE FROM anchors WHERE kind='EdgeAnchor' AND arch_type=:type"
              : "INSERT INTO anchors(id,kind,arch_type,arch_module,root_id,src,dst,props) SELECT gen_random_uuid(),kind,arch_type,arch_module,root_id,src,dst,props FROM anchors WHERE kind='EdgeAnchor' AND arch_type=:type";
            await sql.query(command,{transaction:tx,replacements:{type:invalid[0]}});
            await assert.rejects(()=>fn(actor,requests[0].input,tx),{message:invalid[1]});
            errors.push(mode);
          } finally {await tx.rollback();active=null;}
        }
        assert.deepEqual(await state(),initial);
        logs.push(operations);
      } finally {await sql.close();}
    }
    assert.deepEqual(logs[0].map(o=>o.output),logs[1].map(o=>o.output));
    console.log(JSON.stringify({app,passed:true,postgres:(await db.query('SHOW server_version')).rows[0].server_version,
        sequelize:require('sequelize').version,pg:require('pg/package.json').version,negativeChecks:errors,original:logs[0],manual:logs[1],cursors:inspector?.compare()}));
  }finally{await db.end();}
}
main().catch(e=>{console.error(app,String(e.stack).slice(0,650),e.original?.message);process.exitCode=1;});
