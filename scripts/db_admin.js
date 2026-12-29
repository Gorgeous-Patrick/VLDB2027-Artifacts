'use strict';
// Only disposable trial copies can be retired. Never overwrite a prepared database.
const {Client} = require('../baselines/node_modules/pg');
const assert = require('node:assert/strict');
const [action, master, trial, oid] = process.argv.slice(2);
const db = new Client({database:'postgres', connectionTimeoutMillis:10000});
async function run() {
    assert(/^vw_[a-z0-9_]+_(quick|paper)$/.test(master));
    await db.connect();
    const info = (await db.query(`SELECT inet_client_addr()::text AS client,
        inet_server_addr()::text AS server, current_setting('server_version') AS version,
        EXISTS(SELECT FROM pg_database WHERE datname=$1) AS present`, [master])).rows[0];
    assert(info.client && info.server && info.client !== info.server, 'Two distinct TCP hosts required');
    if (action === 'inspect') return info;
    if (action === 'idle') {
        const {rows} = await db.query(`SELECT
            (SELECT pid::text FROM pg_stat_activity WHERE backend_type='checkpointer') AS child,
            count(*)::int AS active FROM pg_stat_activity
            WHERE backend_type='client backend' AND pid<>pg_backend_pid()`);
        return {...info,...rows[0]};
    }
    assert(/^vw_trial_[0-9a-f]{24}$/.test(trial));
    if (action === 'create') await db.query(`CREATE DATABASE "${trial}" TEMPLATE "${master}"`);
    const row = (await db.query(`SELECT oid::text FROM pg_database WHERE datname=$1
        AND datdba=current_user::regrole`, [trial])).rows[0];
    if (action === 'create') return row;
    assert.equal(action, 'retire');
    assert.equal(row.oid, oid);
    await db.query(`DROP DATABASE "${trial}"`);
    return {retired:trial};
}
run().then(x => console.log(JSON.stringify(x))).catch(err => {
    console.error(err.message); process.exitCode = 1;
}).finally(() => db.end());
