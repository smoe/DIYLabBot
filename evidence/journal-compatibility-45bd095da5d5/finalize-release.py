"""Bind the actual upgrade test and source checks to the scoped Pages release."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from zipfile import ZipFile

SOURCE, BASE, OUT = (Path(value).resolve() for value in sys.argv[1:])
SITE = OUT / 'site'


def record(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


browser = json.loads((OUT / 'browser-update.json').read_text())
assert browser['passed'] and browser['root_fleet_continuation']
assert browser['clean_restore_keeps_exact_storage_bytes'] and browser['legacy_key_reused']
assert browser['explicit_selection'] and browser['corruption_blocks_without_replacement']
prior = json.loads((OUT / 'prior-validation.json').read_text())
root_manifest = json.loads((SITE / 'site-manifest.json').read_text())
fleet_manifest = json.loads((SITE / 'bf01/site-manifest.json').read_text())
proof_path = SITE / root_manifest['journal_compatibility']['path']
proof = json.loads(proof_path.read_text())
assert prior['implementation_commit'] == proof['source_commit']
assert prior['python_total'] == 81 and prior['javascript_storage_checks'] == 11
assert all(row['skipped'] == 0 for row in prior['python_suites'].values())
assert re.search(r'Ran 12 tests in [\d.]+s\n\nOK\s*$', (OUT / 'adapter.log').read_text())
assert root_manifest['html'] == record(SITE / 'index.html')
assert fleet_manifest['html'] == record(SITE / 'bf01/index.html')
assert fleet_manifest['root_walkthrough']['html'] == root_manifest['html']
for name, expected in proof['retained_files'].items():
    assert record(SITE / name) == expected == record(BASE / name)
adapter = proof['runtime_assets']
assert browser['old_archive'] == proof['previous_archive_sha256']
assert browser['new_archive'] == adapter['archive_sha256']
assert record(SITE / adapter['archive_url'])['sha256'] == adapter['archive_sha256']
with ZipFile(SITE / adapter['archive_url']) as archive:
    assert set(archive.namelist()) == set(adapter['sources'])
    for name, expected in adapter['sources'].items():
        assert hashlib.sha256(archive.read(name)).hexdigest() == expected == record(SOURCE / name)['sha256']

evidence = proof_path.parent
write(evidence / 'source-checks.json', {
    'source_commit': proof['source_commit'], 'passed': True,
    'existing_exact_commit_checks': {'python_total': prior['python_total'], 'suites': prior['python_suites'],
                                    'javascript_storage_checks': prior['javascript_storage_checks']},
    'repeated_on_master': {'python_tests': 12, 'skipped': 0, 'passed': True}})
write(evidence / 'browser-update.json', {
    **browser, 'test_source': 'tests/check_department_journal_update_browser.cjs',
    'test_source_sha256': record(SOURCE / 'tests/check_department_journal_update_browser.cjs')['sha256'],
    'browser': 'Installed Chromium / Pyodide, headless WebGL 2 with ANGLE Metal',
    'scope': 'Old published static snapshot and exact new release, sharing same-origin sessionStorage.'})
shutil.copyfile(Path(__file__), evidence / 'finalize-release.py')
proof['validation'] = {name: {'path': file, **record(evidence / file)} for name, file in (
    ('source_checks', 'source-checks.json'), ('browser_update', 'browser-update.json'))}
proof['validation']['scope_preservation'] = {'retained_files': len(proof['retained_files']),
    'all_byte_identical': True, 'geometry_and_motion_payloads_identical': True}
proof['finalizer_recipe'] = {'path': 'finalize-release.py', **record(evidence / 'finalize-release.py')}
write(proof_path, proof)
reference = {'path': proof_path.relative_to(SITE).as_posix(), **record(proof_path)}
root_manifest['journal_compatibility'] = reference
fleet_manifest['journal_compatibility'] = {**reference, 'path': '../' + reference['path']}
write(SITE / 'bf01/site-manifest.json', fleet_manifest)
root_manifest['related_pages']['bf01']['manifest_sha256'] = record(SITE / 'bf01/site-manifest.json')['sha256']
write(SITE / 'site-manifest.json', root_manifest)
write(OUT / 'publication-check.json', {'passed': True, 'source_commit': proof['source_commit'],
    'archive_sha256': adapter['archive_sha256'], 'retained_files': len(proof['retained_files']),
    'browser_update': True, 'python_tests_at_exact_commit': prior['python_total'],
    'html': {name: record(SITE / name) for name in ('index.html', 'bf01/index.html')},
    'evidence': reference})
print(json.dumps({'passed': True, 'archive_sha256': adapter['archive_sha256'],
                  'retained_files': len(proof['retained_files'])}))
