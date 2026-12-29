"""Reviewed DBridge reproduction. Reuse v1 verbatim outside three local cursors."""
import argparse
import csv
import difflib
import io
import json
from pathlib import Path
import prepare as v1

D = Path(__file__).resolve().parent
B = v1.B
REV = D / 'current'
# Original line numbers refer to the pinned Sequelize inputs. No plan, outcome,
# or fixture is read to decide which transformations to perform.
SITES = {
    'contao_navigation': (36, 'T2 + T1.2', 'row-local visibility test then insert parent_id'),
    'typo3_menu': (27, 'T1.2', 'unordered set of enabled parent_id, only observed via has'),
    'keycloak_attribute_inheritance': (33, 'projection', 'ordered key and value lists, keep duplicates'),
}


def transform(app, source):
    """Use the original producer in place. Do not hoist through guards or calls."""
    if app == 'keycloak_attribute_inheritance':
        # Project the union of fields read by the two list consumers.
        pos = "  const attributes = await Attribute.findAll({\n    where: {parent_id: user.id,"
        return v1.once(source, pos, pos.replace('    where:', "    attributes: ['key', 'value'],\n    where:"))
    if app == 'contao_navigation':
        begin = '      // One projected batch,'
        end = '    }\n    for (const page of pages)'
        origins = 'pages.map(p => p.id)'
        # With a nullable boolean !hidden is true if hidden is null or false.
        visibility = 'published: true, hidden: {[Op.not]: true}'
        imports = 'col, fn, Op'
    elif app == 'typo3_menu':
        begin = '      const grandchildren = await'
        end = '    }\n    for (const child of children)'
        origins = 'children.map(c => c.id)'
        visibility = 'enabled: true'
        imports = 'col, fn'
    else:
        raise ValueError(app)
    source = v1.once(source, "'use strict';", "'use strict';\nconst {"+imports+"} = require('sequelize');")
    # raw prevents Sequelize from appending an identity column to DISTINCT.
    # No subsequent operation observes the insertion order of branches.
    sql = """      const keys = await Child.findAll({
        attributes: [[fn('DISTINCT', col('parent_id')), 'parent_id']],
        where: {owner_id: actor, origin: %s, %s},
        raw: true,
      });
      for (const row of keys) branches.add(row.parent_id);
""" % (origins, visibility)
    return v1.slice_replace(source, begin, end, sql)


def generate(write=False):
    records = v1.generate()
    def emit(path, raw):
        if write and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        if not path.is_file() or path.read_bytes() != raw:
            raise ValueError(f'Unexpected or missing file: {path}')

    with (D/'sites.csv').open(newline='') as stream:
        sites = list(csv.DictReader(stream))
    for app, record in records.items():
        program = D/'programs'/app/'business.js'
        if app in SITES:
            line, rule, reason = SITES[app]
            original = (B/app/'sequelize/business.js').read_text()
            assert program.read_text() == original and record['decision'] == 'unchanged'
            current = transform(app, original)
            program = REV/'programs'/app/'business.js'
            emit(program, current.encode())
            delta = ''.join(difflib.unified_diff(original.splitlines(True), current.splitlines(True),
                            fromfile=f'{app}/sequelize/business.js', tofile=f'{app}/dbridge/business.js'))
            emit(REV/'diffs'/f'{app}.diff', delta.encode())
            site, = [s for s in sites if s['app']==app and int(s['line'])==line and s['source']=='business.js']
            assert site['operation']=='findAll' and site['decision']=='keep'
            site.update(decision=rule, reason=reason)
            record['sites']['keep'] -= 1
            record['sites'][rule] = 1
            record.update(decision='local-projection' if rule=='projection' else 'local-set',
                          program=v1.digest(current.encode()), diff=v1.digest(delta.encode()))
        record['path'] = program.relative_to(D).as_posix()
        assert v1.digest(program.read_bytes())==record['program']
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(sites[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(sites)
    emit(REV/'sites.csv', out.getvalue().encode())
    emit(REV/'manifest.json', (json.dumps(records, indent=2)+'\n').encode())
    return records


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    p = argparse.ArgumentParser()
    p.add_argument('--generate', action='store_true')
    p.add_argument('--stage', nargs=2, metavar=('APP','NEW_DIR'))
    args = p.parse_args()
    records = generate(args.generate)
    if args.stage:
        v1.stage(args.stage[0], Path(args.stage[1]), records)
    print('Reviewed programs verified:', len(records))
