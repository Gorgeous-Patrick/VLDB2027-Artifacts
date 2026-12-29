'use strict';
// Called only against the fresh private cluster owned by validate.py.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve(__dirname, '..', 'baselines');
const {Client}=require(path.join(root,'node_modules/pg'));
const {app,actor,requests,expected,mutation}=JSON.parse(fs.readFileSync(0,'utf8'));
assert(/^postgresql:\/\/vwtest:[a-f0-9]+@127\.0\.0\.1:\d+\/postgres$/.test(process.env.JAC_DB_URL));
process.env.DATABASE_URL=process.env.JAC_DB_URL;
const dir=path.join(root,app);
const db=new Client({connectionString:process.env.DATABASE_URL});
async function run(){
    await db.connect();
    if (fs.existsSync(path.join(dir,'views.sql'))) {
        await db.query(fs.readFileSync(path.join(dir,'views.sql'),'utf8'));
    } else {
        const {views}=JSON.parse(fs.readFileSync(path.join(dir,'views.json')));
        for(const [name,{definition}] of Object.entries(views)){
            assert(/^vw_\w+$/.test(name));
            await db.query('CREATE VIEW '+name+' AS '+definition);
        }
    }
    const state=async()=> (await db.query('SELECT * FROM anchors ORDER BY id')).rows;
    const before=await state();
    for(const arm of ['sequelize','reformulator','dbridge']){
        const client=require(path.join(dir,arm,'sequelize'));
        const api=require(path.join(dir,arm,'business'));
        const entry=api.readWrite||api.portfolio||api.tree||api.workflow;
        let active;
        client.addHook('beforeFind',options=>{if(active)options.transaction=active;});
        try{
            for (const [i,input] of requests.entries()){
                const output=await client.transaction(async t=>{
                    active=t;
                    try {return await entry(actor,input,t);}
                    finally {active=null;}
                });
                assert.deepStrictEqual(JSON.parse(JSON.stringify(output)), expected[i],arm+' operation '+i);
            }
        } finally {await client.close();}
        const after=await state();
        if(mutation){
            const index=before.findIndex(r=>r.id.replaceAll('-','')===mutation.id);
            assert(index>=0);
            const original=before[index], changed=after[index];
            const props=structuredClone(original.props);
            props.archetype[mutation.field]=mutation.value;
            props.version=Number(original.version);
            assert.equal(Number(changed.version), Number(original.version)+1);
            assert.deepStrictEqual(changed.props,props);
            after[index]={...changed,props:original.props,version:original.version,updated_at:original.updated_at};
            await db.query('UPDATE anchors SET props=$1,version=$2,updated_at=$3 WHERE id=$4',
                [original.props,original.version,original.updated_at,original.id]);
        }
        assert.deepStrictEqual(after,before);
        assert.deepStrictEqual(await state(),before);
        console.log('PASS JS',app,arm,requests.length);
    }
}
run().catch(e=>{console.error(e.stack.slice(0,2000));process.exitCode=1;}).finally(()=>db.end());
