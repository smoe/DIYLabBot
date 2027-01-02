"""Refresh only the inventory module and journal bundle in the published snapshot."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_department_order_browser import build_assets, page_config
from work_order_sources import load_definition

BASE = Path('/private/tmp/diylabbot-iegt-pages-release')
OUT = Path(__file__).parent
SITE = OUT / 'site'
DATA = re.compile(r'(<script id="walkthrough-data" type="application/json">)(.*?)(</script>)', re.S)
FLEET = re.compile(r'<script id="building-fleet-data" type="application/json">(.*?)</script>', re.S)


def sha(content):
    return hashlib.sha256(content).hexdigest()


def artifact(path):
    content = Path(path).read_bytes()
    return {'bytes': len(content), 'sha256': sha(content)}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def git(directory, *args):
    return subprocess.check_output(['git', *args], cwd=directory, text=True).strip()


head = git(ROOT, 'rev-parse', 'HEAD')
base_commit = git(BASE, 'rev-parse', 'HEAD')
assert not git(BASE, 'status', '--porcelain=v1')
assert not SITE.exists()
original = {name: (BASE / name).read_bytes() for name in ('site-manifest.json', 'bf01/site-manifest.json')}
manifests = {name: json.loads(content) for name, content in original.items()}
root_manifest, fleet_manifest = manifests.values()
for name, manifest in (('index.html', root_manifest), ('bf01/index.html', fleet_manifest)):
    assert artifact(BASE / name) == manifest['html']
for name, reference in fleet_manifest['files'].items():
    assert artifact(BASE / 'bf01' / name) == reference
assert root_manifest['related_pages']['bf01']['html'] == fleet_manifest['html']
assert root_manifest['related_pages']['bf01']['manifest_sha256'] == sha(original['bf01/site-manifest.json'])

texts = {name: (BASE / name).read_text() for name in ('index.html', 'bf01/index.html')}
payloads = {name: json.loads(DATA.search(text)[2]) for name, text in texts.items()}
old_adapter = payloads['index.html']['department_order_browser']
assert payloads['bf01/index.html']['department_order_browser'] == page_config(old_adapter)
assert artifact(BASE / old_adapter['archive_url'])['sha256'] == old_adapter['archive_sha256']
profile = ROOT / old_adapter['profile']
definition = load_definition(profile)
runtime = json.loads((BASE / 'bf01/runtime-manifest.json').read_bytes())
shutil.copytree(BASE, SITE, ignore=shutil.ignore_patterns('.git'))
adapter = build_assets(SITE, profile, core_dir='bf01/' + runtime['python_core']['directory'])
with ZipFile(SITE / adapter['archive_url']) as archive:
    for name in ('scripts/station_inventory.py', 'scripts/department_orders_view.py'):
        assert archive.read(name) == (ROOT / name).read_bytes()

module = 'scripts/department_monitor_wall.js'
current_module = (ROOT / module).read_bytes()
module_sha = sha(current_module)
active_sources = {**definition['source_files_sha256'], module: module_sha}
template_source = (ROOT / 'scripts/building_walkthrough_viewer.html').read_text()
style_rule = re.search(r'^\s*(\.department-wall-panel label\[hidden\]\{display:none\})$', template_source, re.M)
assert style_rule is not None
style = (style_rule[1] + '\n').encode()
page_proofs = {}
for name, old_text in texts.items():
    manifest = root_manifest if name == 'index.html' else fleet_manifest
    previous_module = subprocess.check_output(['git', 'show', manifest['source_commit'] + ':' + module], cwd=ROOT)
    declared = manifest.get('current_renderer_sources_sha256', manifest['source_files_sha256'])
    assert sha(previous_module) == declared[module]
    assert old_text.count(previous_module.decode()) == 1
    updated = old_text.replace(previous_module.decode(), current_module.decode(), 1)
    style_link = '<style data-station-inventory-style>\n' + style.decode() + '</style>\n'
    assert updated.count('</head>') == 1
    updated = updated.replace('</head>', style_link + '</head>', 1)
    old_payload = payloads[name]
    new_payload = deepcopy(old_payload)
    new_payload['department_order_browser'] = adapter if name == 'index.html' else page_config(adapter)
    new_payload['source_files_sha256'].update(active_sources)
    match = DATA.search(updated)
    encoded = json.dumps(new_payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    encoded = encoded.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    updated = updated[:match.start(2)] + encoded + updated[match.end(2):]
    restored = updated.replace(current_module.decode(), previous_module.decode(), 1)
    assert restored.count(style_link) == 1
    restored = restored.replace(style_link, '', 1)
    match = DATA.search(restored)
    restored = restored[:match.start(2)] + DATA.search(old_text)[2] + restored[match.end(2):]
    assert restored == old_text
    assert {key: value for key, value in new_payload.items()
            if key not in ('department_order_browser', 'source_files_sha256')} == {
                key: value for key, value in old_payload.items()
                if key not in ('department_order_browser', 'source_files_sha256')}
    if name.startswith('bf01/'):
        assert FLEET.search(updated)[1] == FLEET.search(old_text)[1]
    (SITE / name).write_text(updated)
    page_proofs[name] = {'before': artifact(BASE / name), 'after': artifact(SITE / name),
                         'previous_source_commit': manifest['source_commit'],
                         'previous_module_sha256': sha(previous_module),
                         'geometry_and_motion_payload_unchanged': True,
                         'all_other_html_code_unchanged': True}

changed = {'index.html', 'site-manifest.json', 'bf01/index.html', 'bf01/site-manifest.json'}
retained = {}
for path in BASE.rglob('*'):
    if path.is_file() and path.name != '.git':
        relative = path.relative_to(BASE).as_posix()
        if relative not in changed:
            before = artifact(path)
            assert artifact(SITE / relative) == before
            retained[relative] = before

evidence = SITE / 'evidence' / ('station-inventory-' + head[:12])
evidence.mkdir()
for name, content in original.items():
    (evidence / ('previous-' + ('bf01' if name.startswith('bf01/') else 'root') + '-manifest.json')).write_bytes(content)
proof = {'format': 'solidcraftbot.station-inventory-pages/1', 'source_commit': head,
         'source_tree': git(ROOT, 'rev-parse', 'HEAD^{tree}'), 'previous_pages_commit': base_commit,
         'scope': 'Only the inventory UI module, work-order runtime bundle, and current publication references are refreshed.',
         'pages': page_proofs, 'module': {'path': module, 'sha256': module_sha},
         'style': {'bytes': len(style), 'sha256': sha(style), 'css': style.decode(),
                   'source': 'scripts/building_walkthrough_viewer.html',
                   'source_sha256': sha((ROOT / 'scripts/building_walkthrough_viewer.html').read_bytes()),
                   'scope': 'Retain the hidden-field behavior required by the updated inventory dialog.'},
         'runtime_assets': adapter, 'profile_id_unchanged': old_adapter['profile'] == adapter['profile'],
         'old_runtime_assets_retained': True, 'session_migration': False,
         'browser_session_key': 'solidcraftbot.order-demo.' + adapter['archive_sha256'],
         'retained_files': retained,
         'previous_bf01_root_reference_matched': fleet_manifest['root_walkthrough']['html'] == root_manifest['html'],
         'qualification': {'new_native_build': False, 'new_motion_or_fleet_runtime': False,
                           'hardware_or_biological_qualification': False}}
write(evidence / 'release.json', proof)
reference = {'path': (evidence / 'release.json').relative_to(SITE).as_posix(), **artifact(evidence / 'release.json')}
for manifest, name in ((root_manifest, 'index.html'), (fleet_manifest, 'bf01/index.html')):
    manifest.update(source_commit=head, source_tree=proof['source_tree'], html=artifact(SITE / name))
    manifest['source_files_sha256'].update(active_sources)
    manifest['station_inventory'] = {**reference, 'path': ('../' if name.startswith('bf01/') else '') + reference['path']}
root_manifest['current_renderer_sources_sha256'][module] = module_sha
root_manifest.update(integrated_commit=head, previous_pages_commit=base_commit,
                     export_revision='station-inventory-' + head[:12])
fleet_manifest['root_walkthrough'].update(html=root_manifest['html'], source_commit=head, source_tree=proof['source_tree'])
fleet_manifest['files']['index.html'] = fleet_manifest['html']
write(SITE / 'bf01/site-manifest.json', fleet_manifest)
root_manifest['related_pages']['bf01'].update(html=fleet_manifest['html'], source_commit=head,
    source_tree=proof['source_tree'], manifest_sha256=artifact(SITE / 'bf01/site-manifest.json')['sha256'])
write(SITE / 'site-manifest.json', root_manifest)
write(OUT / 'stage-result.json', {'passed': True, 'site': str(SITE), 'source_commit': head,
    'previous_pages_commit': base_commit, 'archive_sha256': adapter['archive_sha256'],
    'retained_files': len(retained), 'pages': page_proofs})
print(json.dumps({'site': str(SITE), 'archive_sha256': adapter['archive_sha256'], 'retained_files': len(retained)}))
