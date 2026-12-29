'use strict';
// Differential tests of the original state machine versus phased replay.
// This fake model checks business-order equivalence, not PostgreSQL query plans.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const op=Symbol('in');
const load=(file,models)=>{
 const mod={exports:{}};
 new Function('require','module',fs.readFileSync(file,'utf8'))(name=>{
  if(name==='./models')return models;
  assert.equal(name,'sequelize');return {Op:{in:op}};
 },mod);
 return mod.exports.workflow;
};
const orig=path.join(__dirname,'../../baselines/assembly_bom/sequelize/business.js');
const revised=path.join(__dirname,'programs/assembly_bom/business.js');
function db(tables){
 const calls=[];
 return {calls, models:Object.fromEntries(Object.entries(tables).map(([table,rows])=>[table,{
  async findAll({where,order}) {
   assert.deepEqual(order,[['seq','ASC'],['edge_id','ASC']]);
   const ids=where.parent_id[op]||[where.parent_id];
   assert(ids.length>0);calls.push([table,ids]);
   return rows.filter(r=>Object.entries(where).every(([k,v])=>k==='parent_id'?ids.includes(r[k]):r[k]===v))
    .sort((a,b)=>a.seq-b.seq||a.edge_id-b.edge_id);
  }
 }]))};
}
function graph(mask){
 const root=[],sub=[],mat=[];let n=0;
 function put(table,parent,id,seq=0,extra={}){
  const node_type=table===mat?'Material':'Part';
  table.unshift({parent_id:parent,id,edge_id:++n,owner_id:'A',key:id,node_type,level:id.length,
   seq,released:true,available:true,mass:10*n,overhead:2*n,...extra});
 }
 if(mask&1)put(root,'A','r');
 if(mask&2)put(root,'A','s',1);
 if(mask&4)put(sub,'r','ra');
 if(mask&8)put(sub,'s','ra');
 if(mask&16)put(sub,'r','ra'); // same target, separate occurrence
 if(mask&32)put(mat,'r','m1');
 if(mask&64)put(sub,'ra','rab');
 if(mask&128)put(mat,'ra','mm2');
 if(mask&256)put(sub,'rab','rabc');
 if(mask&512)put(mat,'rabc','mmmm3');
 put(root,'A','inactive',0,{released:false});
 put(sub,'r','private',0,{owner_id:'B'});
 put(mat,'ra','absent',0,{available:false});
 put(sub,'ra','unreleased',0,{released:false});
 return {RootChildren:root,SubassemblyChildren:sub,ConsumesChildren:mat};
}
async function run(){
 for(let mask=0;mask<1024;mask++){
  const t=graph(mask),a=db(t),b=db(t);
  const input={threshold:[0,25,100][mask%3]};
  const expected=await load(orig,a.models)('A',input);
  const actual=await load(revised,b.models)('A',input,{});
  assert.deepEqual(actual,expected,'trace or output differs on mask '+mask);
  const keys=calls=>[...new Set(calls.flatMap(([t,ids])=>ids.map(id=>t+'|'+id)))].sort();
  assert.deepEqual(keys(a.calls),keys(b.calls),'binding set differs on mask '+mask);
 }
 console.log('PASS 1024 synthetic bounded DAGs: trace, all aggregates and distinct model/origin bindings');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
