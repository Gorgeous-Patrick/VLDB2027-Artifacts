'use strict';
const baselineViews = require('./baseline_views');

// PostgreSQL transport for database.py. All replica generation happens on the server.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { Client } = require('../baselines/node_modules/pg');

const root = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(root, 'datasets', name), 'utf8');
const raw = JSON.parse(fs.readFileSync(0, 'utf8'));
// Use parsed rows for metadata only. Re-encoding them would erase float scale.
const spec = {...raw, seed: JSON.parse(raw.seed), component: JSON.parse(raw.component),
    samples: JSON.parse(raw.samples)};
const action = process.argv[2];
assert(['build', 'verify'].includes(action));
assert(/^vw_[a-z0-9_]+$/.test(spec.database) && spec.database.length < 64);
assert(/^[a-z0-9_]+$/.test(spec.app));

async function connect(database, work) {
    const db = new Client({database});
    await db.connect();
    try {
        await work(db);
    } finally {
        await db.end();
    }
}

async function prepareSession(db) {
    await db.query(read('expand.sql'));
    await db.query("SELECT set_config('vw.namespace', $1, false)", [spec.namespace]);
    await db.query(`
        INSERT INTO pg_temp.seed
        SELECT (r->>'seq')::int, r FROM jsonb_array_elements($1::jsonb) r`, [raw.component]);
    await db.query('ANALYZE pg_temp.seed');
}

async function populate(db) {
    await db.query(read('schema.sql'));
    await db.query(`
        INSERT INTO anchors
        SELECT * FROM jsonb_populate_recordset(NULL::anchors, $1::jsonb)
        ORDER BY seq`, [raw.seed]);
    await db.query("SELECT setval('anchors_seq_seq', $1)", [spec.seed.length]);
    // These workloads declare direct node/edge types without custom inheritance.
    await db.query('INSERT INTO graph_types SELECT DISTINCT arch_type, arch_type FROM anchors');

    const insert = read('copies.sql');
    let start = 1;
    for (const end of spec.batches) {
        const {rowCount} = await db.query(insert, [start, end]);
        assert.equal(rowCount, (end - start + 1) * spec.component.length);
        console.error('Copied', end, 'of', spec.batches.at(-1), 'components');
        start = end + 1;
    }
    await db.query(baselineViews(spec.app));
    await db.query('ANALYZE anchors, graph_types');
}

async function verifySchema(db) {
    const schema = JSON.parse(read('schema.json'));
    const columns = await db.query(`
        SELECT table_name, column_name, data_type, is_nullable, column_default
        FROM information_schema.columns JOIN information_schema.tables
        USING (table_catalog, table_schema, table_name)
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        ORDER BY table_name COLLATE "C", ordinal_position`);
    assert.deepEqual(columns.rows, schema.columns);
    const indexes = await db.query(`
        SELECT tablename, indexname, indexdef FROM pg_indexes
        WHERE schemaname = 'public' ORDER BY tablename COLLATE "C", indexname COLLATE "C"`);
    assert.deepEqual(indexes.rows, schema.indexes);
    const types = await db.query('SELECT type_name, ancestor FROM graph_types');
    const expected = new Set(spec.seed.map(row => row.arch_type));
    assert.deepEqual(new Set(types.rows.map(row => row.type_name)), expected);
    assert(types.rows.every(row => row.type_name === row.ancestor));
    const views = await db.query("SELECT viewname FROM pg_views WHERE schemaname = 'public'");
    const names = [...baselineViews(spec.app).matchAll(/CREATE VIEW (\w+)/gi)].map(m => m[1]);
    assert.deepEqual(new Set(views.rows.map(row => row.viewname)), new Set(names));
}

async function verify(db) {
    await db.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');
    await verifySchema(db);
    const {rows: [counts]} = await db.query(`
        SELECT count(*)::int AS anchors_rows,
               (count(*) FILTER (WHERE seq BETWEEN 1 AND $1))::int AS seed_rows,
               (count(*) FILTER (WHERE kind='NodeAnchor' AND root_id IS NOT NULL))::int AS database_nodes,
               (count(*) FILTER (WHERE kind='EdgeAnchor'))::int AS database_edges,
               (count(*) FILTER (WHERE arch_type='Root' AND root_id IS NULL))::int AS runtime_roots
        FROM anchors`, [spec.seed.length]);
    assert.deepEqual(counts, {...spec.expected, seed_rows: spec.seed.length});

    // Check every column, including seq and timestamps, against Python-generated rows.
    const reference = spec.seed.concat(spec.samples);
    const differences = await db.query(`
        SELECT expected.seq FROM jsonb_populate_recordset(NULL::anchors, $1::jsonb || $2::jsonb) expected
        LEFT JOIN anchors actual ON actual.id = expected.id
        WHERE actual IS DISTINCT FROM expected
           OR actual.props::text IS DISTINCT FROM expected.props::text
        LIMIT 5`, [raw.seed, raw.samples]);
    assert.deepEqual(differences.rows, []);
    const copies = await db.query(read('verify_copies.sql'), [
        spec.seed.length, spec.component.length, counts.anchors_rows,
    ]);
    assert.deepEqual(copies.rows, []);
    const size = await db.query('SELECT pg_database_size(current_database()) AS bytes');
    await db.query('COMMIT');
    console.log(JSON.stringify({
        verified: spec.database, actors: spec.actors, ...counts,
        pythonReferenceRows: reference.length, databaseBytes: Number(size.rows[0].bytes),
        recordedBytes: spec.recorded_bytes,
    }, null, 2));
}

async function main() {
    if (action === 'build') {
        // PostgreSQL refuses an existing name. Never drop or reuse a database.
        await connect('postgres', db => db.query(
            'CREATE DATABASE "' + spec.database + '" TEMPLATE template0 ENCODING \'UTF8\''));
    }
    await connect(spec.database, async db => {
        await prepareSession(db);
        if (action === 'build') await populate(db);
        await verify(db);
    });
}

main().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
