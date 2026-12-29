// Outside timed intervals. Compare the working graph with the deterministic seed.
// Jac RW can advance version counters and timestamps during a successful reset.
'use strict';
const assert = require('node:assert/strict');
const {Client} = require('../baselines/node_modules/pg');
const {database, seed} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
assert(/^vw_trial_[0-9a-f]{24}$/.test(database));
const client = new Client({database});
async function verify() {
    await client.connect();
    const {rows} = await client.query(`
        WITH expected AS (SELECT * FROM jsonb_populate_recordset(NULL::anchors, $1::jsonb)),
        actual AS (SELECT * FROM anchors WHERE id IN (SELECT id FROM expected)
            OR root_id IN (SELECT id FROM expected WHERE arch_type='Root' AND root_id IS NULL))
        SELECT e.id, a.id AS actual_id FROM expected e FULL JOIN actual a USING(id)
        WHERE (to_jsonb(e) - 'version' - 'updated_at' #- '{props,version}')
        IS DISTINCT FROM (to_jsonb(a) - 'version' - 'updated_at' #- '{props,version}')
        LIMIT 5`, [JSON.stringify(seed)]);
    assert.deepStrictEqual(rows, [], 'Working graph changed: '+JSON.stringify(rows));
}
verify().catch(err=>{console.error(err.message);process.exitCode=1;}).finally(()=>client.end());
