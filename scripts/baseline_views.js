'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

// Both native imports and reconstructed images use the archived ordinary views.
module.exports = function baselineViews(app) {
    assert(/^[a-z0-9_]+$/.test(app));
    const dir = path.join(__dirname, '..', 'baselines', app);
    const sql = path.join(dir, 'views.sql');
    if (fs.existsSync(sql)) return fs.readFileSync(sql, 'utf8');
    const {views} = JSON.parse(fs.readFileSync(path.join(dir, 'views.json'), 'utf8'));
    return Object.entries(views).map(([name, view]) => {
        assert(/^vw_\w+$/.test(name));
        return 'CREATE VIEW ' + name + ' AS ' + view.definition;
    }).join(';\n');
};
