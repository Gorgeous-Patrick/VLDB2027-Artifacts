'use strict';
// Only loaded by the isolated database checker, never by a staged workload.
const assert = require('node:assert/strict');

function inspect(app) {
  const contao = app === 'contao_navigation';
  const menu = contao || app === 'typo3_menu';
  assert(menu || app === 'keycloak_attribute_inheritance');
  const traces = [[], []];

  function observe(sql, arm) {
    const execute = sql.query.bind(sql);
    let trace;
    sql.query = async (text, options) => {
      const result = await execute(text, options);
      if (trace && typeof text === 'string' && text.startsWith('SELECT ')) {
        const probe = menu
          ? text.includes('FROM "vw_menu_child"') && text.includes('"origin" IN (')
          : text.includes('FROM "vw_rf_kc_attribute"') && text.includes('ORDER BY');
        if (!probe) trace.push({text});
        else {
          assert(Array.isArray(result));
          const records = result.map(r => r.dataValues || r);
          const keys = menu
            ? records.filter(r => !contao || arm || (r.published && !r.hidden)).map(r => r.parent_id)
            : records.map(r => [r.key, r.value]);
          trace.push({text, n:records.length, keys, cols:records.length ? Object.keys(records[0]) : null});
        }
      }
      return result;
    };
    return id => {
      trace = id ? [] : null;
      if (id) traces[arm].push({id,trace});
    };
  }

  function compare() {
    const [left,right] = traces;
    assert.equal(left.length,right.length);
    let example;
    const cases = left.map(({id,trace},i) => {
      const other=right[i];
      assert.equal(other.id,id);
      assert.equal(other.trace.length,trace.length);
      let probes=0, before=0, after=0;
      for (const [j,a] of trace.entries()) {
        const b=other.trace[j];
        if (!a.keys) {assert.deepEqual(b,a); continue;}
        probes++;
        before+=a.n;
        after+=b.n;
        assert(b.keys);
        const from=t=>t.slice(t.indexOf(' FROM '));
        const project=t=>t.slice(0,t.indexOf(' FROM '));
        if (menu) {
          assert.equal(project(b.text),'SELECT DISTINCT("parent_id") AS "parent_id"');
          if (contao) {
            assert.equal(from(b.text),from(a.text).slice(0,-1)+
              ' AND "Child"."published" = true AND "Child"."hidden" IS NOT true;');
          } else {
            assert.match(a.text,/ ORDER BY "Child"\."position" ASC;$/);
            assert.equal(from(b.text),from(a.text).split(' ORDER BY ')[0]+';');
          }
          assert.deepEqual(new Set(b.keys),new Set(a.keys));
          assert.equal(b.keys.length,new Set(a.keys).size);
          if (b.cols) assert.deepEqual(b.cols,['parent_id']);
        } else {
          assert.equal(project(b.text),'SELECT "key", "value"');
          assert.equal(from(a.text),from(b.text));
          assert.deepEqual(b.keys,a.keys);
          if (b.cols) assert.deepEqual(b.cols,['key','value']);
        }
        if (!example && a.cols && b.cols)
          example={original:a.text,rewritten:b.text,before:a.cols,after:b.cols};
      }
      if(!menu)assert.equal(probes,1);
      if(contao && id==='one_level' || !contao && ['active','home'].includes(id))assert.equal(probes,0);
      return {id,probes,before,after,unchangedSql:trace.length-probes};
    });
    assert(example);
    return {cases,example};
  }
  return {observe,compare};
}

module.exports={inspect};
