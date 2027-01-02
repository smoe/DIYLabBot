"""Refresh journal compatibility in the existing checked Pages snapshot."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile

SOURCE, BASE, OUT = (Path(value).resolve() for value in sys.argv[1:])
SITE = OUT / 'site'
sys.path.insert(0, str(SOURCE / 'scripts'))
from build_department_order_browser import build_assets, page_config
from lab3003_orders import load_protocol
from work_order_sources import load_definition

DATA = re.compile(r'(<script id="walkthrough-data" type="application/json">)(.*?)(</script>)', re.S)
FLEET = re.compile(r'<script id="building-fleet-data" type="application/json">(.*?)</script>', re.S)
MODULE = 'scripts/department_monitor_wall.js'


def sha(content):
    return hashlib.sha256(content).hexdigest()


def record(path):
    content = Path(path).read_bytes()
    return {'bytes': len(content), 'sha256': sha(content)}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def git(directory, *arguments):
    return subprocess.check_output(['git', *arguments], cwd=directory, text=True).strip()


head = git(SOURCE, 'rev-parse', 'HEAD')
base = git(BASE, 'rev-parse', 'HEAD')
assert not git(SOURCE, 'status', '--porcelain=v1')
assert not git(BASE, 'status', '--porcelain=v1')
assert not SITE.exists()
original = {name: (BASE / name).read_bytes() for name in ('site-manifest.json', 'bf01/site-manifest.json')}
root_manifest, fleet_manifest = (json.loads(value) for value in original.values())
for name, manifest in (('index.html', root_manifest), ('bf01/index.html', fleet_manifest)):
    assert record(BASE / name) == manifest['html']
for name, expected in fleet_manifest['files'].items():
    assert record(BASE / 'bf01' / name) == expected
assert root_manifest['related_pages']['bf01']['html'] == fleet_manifest['html']
assert root_manifest['related_pages']['bf01']['manifest_sha256'] == sha(original['bf01/site-manifest.json'])

texts = {name: (BASE / name).read_text() for name in ('index.html', 'bf01/index.html')}
payloads = {name: json.loads(DATA.search(text)[2]) for name, text in texts.items()}
previous = payloads['index.html']['department_order_browser']
assert payloads['bf01/index.html']['department_order_browser'] == page_config(previous)
assert record(BASE / previous['archive_url'])['sha256'] == previous['archive_sha256']
definition = load_definition(SOURCE / previous['profile'])
pins = {**definition['source_files_sha256'], **load_protocol()['source_files_sha256']}
with ZipFile(BASE / previous['archive_url']) as archive:
    for name, expected in pins.items():
        assert sha(archive.read(name)) == expected, name

shutil.copytree(BASE, SITE, ignore=shutil.ignore_patterns('.git'))
runtime = json.loads((BASE / 'bf01/runtime-manifest.json').read_bytes())
adapter = build_assets(SITE, SOURCE / previous['profile'], core_dir='bf01/' + runtime['python_core']['directory'])
assert adapter['archive_sha256'] != previous['archive_sha256']
with ZipFile(SITE / adapter['archive_url']) as archive:
    assert set(archive.namelist()) == set(adapter['sources'])
    for name, expected in adapter['sources'].items():
        assert sha(archive.read(name)) == expected == record(SOURCE / name)['sha256']

module = (SOURCE / MODULE).read_text()
module_sha = sha(module.encode())
page_proofs = {}
for name, old_text in texts.items():
    manifest = fleet_manifest if name.startswith('bf01/') else root_manifest
    previous_module = subprocess.check_output(['git', 'show', manifest['source_commit'] + ':' + MODULE], cwd=SOURCE).decode()
    declared = manifest.get('current_renderer_sources_sha256', manifest['source_files_sha256'])
    assert sha(previous_module.encode()) == declared[MODULE]
    assert old_text.count(previous_module) == 1
    updated = old_text.replace(previous_module, module, 1)
    new_payload = deepcopy(payloads[name])
    new_payload['department_order_browser'] = page_config(adapter) if name.startswith('bf01/') else adapter
    new_payload['source_files_sha256'][MODULE] = module_sha
    match = DATA.search(updated)
    encoded = json.dumps(new_payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    encoded = encoded.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    updated = updated[:match.start(2)] + encoded + updated[match.end(2):]
    restored = updated.replace(module, previous_module, 1)
    match = DATA.search(restored)
    restored = restored[:match.start(2)] + DATA.search(old_text)[2] + restored[match.end(2):]
    assert restored == old_text
    assert {key: value for key, value in new_payload.items() if key not in ('department_order_browser', 'source_files_sha256')} == {
        key: value for key, value in payloads[name].items() if key not in ('department_order_browser', 'source_files_sha256')}
    if name.startswith('bf01/'):
        assert FLEET.search(updated)[1] == FLEET.search(old_text)[1]
    (SITE / name).write_text(updated)
    page_proofs[name] = {'previous': record(BASE / name), 'current': record(SITE / name),
                        'geometry_and_motion_payloads_unchanged': True, 'all_other_html_code_unchanged': True}

changed = {'index.html', 'site-manifest.json', 'bf01/index.html', 'bf01/site-manifest.json'}
retained = {}
for path in BASE.rglob('*'):
    if path.is_file() and path.name != '.git':
        name = path.relative_to(BASE).as_posix()
        if name not in changed:
            assert record(SITE / name) == record(path)
            retained[name] = record(path)

evidence = SITE / 'evidence' / ('journal-compatibility-' + head[:12])
evidence.mkdir()
for name, content in original.items():
    (evidence / ('previous-' + ('bf01' if name.startswith('bf01/') else 'root') + '-manifest.json')).write_bytes(content)
recipe = evidence / 'build-release.py'
shutil.copyfile(Path(__file__), recipe)
proof = {'format': 'solidcraftbot.journal-compatibility-pages/1', 'source_commit': head,
         'source_tree': git(SOURCE, 'rev-parse', 'HEAD^{tree}'), 'previous_pages_commit': base,
         'scope': 'Only the department journal UI, browser runtime assets and current publication references are refreshed.',
         'runtime_assets': adapter, 'previous_archive_sha256': previous['archive_sha256'],
         'bound_sources_equal_to_previous_archive': pins, 'session_migration': False,
         'legacy_storage_referenced_without_copying': True, 'old_runtime_assets_retained': True,
         'storage_scope': 'Existing sessionStorage lifetime in the same browser tab',
         'pages': page_proofs, 'retained_files': retained,
         'builder_recipe': {'path': recipe.name, **record(recipe),
                            'arguments': '<clean source checkout> <clean previous Pages checkout> <empty output directory>'}}
write(evidence / 'release.json', proof)
reference = {'path': (evidence / 'release.json').relative_to(SITE).as_posix(), **record(evidence / 'release.json')}
sources = {name: record(SOURCE / name)['sha256'] for name in (
    MODULE, 'scripts/department_order_browser.py', 'scripts/department_order_browser_worker.mjs')}
for manifest, name in ((root_manifest, 'index.html'), (fleet_manifest, 'bf01/index.html')):
    manifest.update(source_commit=head, source_tree=proof['source_tree'], html=record(SITE / name))
    manifest['source_files_sha256'].update(sources)
    manifest['journal_compatibility'] = {**reference, 'path': ('../' if name.startswith('bf01/') else '') + reference['path']}
    if 'current_renderer_sources_sha256' in manifest:
        manifest['current_renderer_sources_sha256'].update(sources)
root_manifest.update(integrated_commit=head, previous_pages_commit=base, export_revision='journal-compatibility-' + head[:12])
fleet_manifest['root_walkthrough'].update(html=root_manifest['html'], source_commit=head, source_tree=proof['source_tree'])
fleet_manifest['files']['index.html'] = fleet_manifest['html']
write(SITE / 'bf01/site-manifest.json', fleet_manifest)
root_manifest['related_pages']['bf01'].update(html=fleet_manifest['html'], source_commit=head,
    source_tree=proof['source_tree'], manifest_sha256=record(SITE / 'bf01/site-manifest.json')['sha256'])
write(SITE / 'site-manifest.json', root_manifest)
write(OUT / 'stage-result.json', {'passed': True, 'source_commit': head, 'previous_pages_commit': base,
    'archive_sha256': adapter['archive_sha256'], 'retained_files': len(retained), 'pages': page_proofs})
print(json.dumps({'passed': True, 'archive_sha256': adapter['archive_sha256'], 'retained_files': len(retained)}))
