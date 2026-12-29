'use strict';
// Outside business HTTP. Persistent connection, same delayed endpoint as app.
const {Client}=require('../baselines/node_modules/pg');
(async()=>{
 const c=new Client({connectionString:process.env.DATABASE_URL,application_name:'visitweave-rtt-probe',connectionTimeoutMillis:15000,query_timeout:15000});
 await c.connect();
 try {
  const identity=(await c.query('SELECT pg_backend_pid() AS pid, inet_client_addr()::text AS client_addr, inet_client_port() AS client_port')).rows[0];
  for(let i=0;i<5;i++)await c.query('SELECT 1 AS value');
  const ms=[];
  for(let i=0;i<25;i++){const t=process.hrtime.bigint();const r=await c.query('SELECT 1 AS value');ms.push(Number(process.hrtime.bigint()-t)/1e6);if(r.rows[0].value!==1)throw Error('Bad probe reply');}
  console.log(JSON.stringify({passed:true,identity,ms,local:[c.connection.stream.localAddress,c.connection.stream.localPort],peer:[c.connection.stream.remoteAddress,c.connection.stream.remotePort],unit:'ms, persistent SELECT 1 request-to-result; includes proxy,driver,DB; not pure packet RTT',warmup_queries:5,measured_queries:25}));
 } finally {await c.end();}
})().catch(e=>{console.error(e.message);process.exitCode=1;});
