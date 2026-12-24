'use strict';
// Compile JS modules without evaluating import-time code or opening sockets.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const apps = fs.readdirSync(path.join(root, 'workloads'));
if (apps.length !== 21) throw Error('Expected 21 workloads');
let checked = 0, changes = 0;
function validate(dir) {
  for (const f of fs.readdirSync(dir, {withFileTypes:true})) {
    const file = path.join(dir, f.name);
    if (f.isDirectory()) validate(file);
    if (!f.name.endsWith('.js')) continue;
    const src = fs.readFileSync(file, 'utf8');
    new vm.Script(src, {filename:file});
    for (const m of src.matchAll(/require\(['"](\.[^'"]+)['"]\)/g)) {
      require.resolve(path.resolve(dir, m[1]));
    }
    checked++;
  }
}
for (const app of apps) {
  const dir = path.join(root,'baselines',app);
  const [a,b] = ['sequelize','reformulator'].map(name => {
    validate(path.join(dir,name));
    return fs.readFileSync(path.join(dir,name,'business.js'));
  });
  if (!a.equals(b)) changes++;
  console.log(app, a.equals(b) ? 'unchanged' : 'changed');
}
if (changes !== 13) throw Error('Check paired input selection');
console.log(checked, 'modules checked,', changes, 'changed business modules');
