"""Exercise all 21 exports and reject drift in a throwaway tree."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def test_freeze():
    lock = json.loads((HERE / "lock.json").read_bytes())
    records = json.loads((ROOT / lock["program_manifest"]).read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        verifier = HERE / 'verify.py'
        paths = [*lock['sha256'], verifier.relative_to(ROOT), (HERE / 'lock.json').relative_to(ROOT)]
        for path in paths:
            dest = tree / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, dest)

        def run(app, out):
            return subprocess.run([sys.executable, '-B', str(verifier.relative_to(ROOT)),
                                   '--stage', app, str(out)], cwd=tree, capture_output=True, text=True)

        for app, record in records.items():
            out = tree / 'export' / app
            proc = run(app, out)
            assert proc.returncode == 0, proc.stderr
            expected = {k.removeprefix('sequelize/'): h for k,h in record['files'].items()
                        if k.startswith('sequelize/')}
            expected['business.js'] = record['program']
            assert {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in out.rglob('*') if p.is_file()} == expected, app
        assert len(records) == 21
        assert run('assembly_bom', tree / 'export/assembly_bom').returncode != 0
        for name in [lock['rules'], lock['site_ledger'], lock['program_manifest'],
                     'baselines/assembly_bom/sequelize/business.js',
                     'experiments/dbridge/current.py',
                     'experiments/dbridge/current/programs/typo3_menu/business.js',
                     'experiments/dbridge/frozen-v1/lock.json']:
            path = tree / name
            original = path.read_bytes()
            path.write_bytes(original + b'\n')
            out = tree / 'rejected'
            proc = run('assembly_bom', out)
            assert proc.returncode != 0 and path.name in proc.stderr and not out.exists(), name
            path.write_bytes(original)
    print('PASS: 21 exact exports, existing destination refused, 7 drift checks')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit("Assertions required")
    test_freeze()
