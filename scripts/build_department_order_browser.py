"""Package the source-pinned work-order runtime beside the existing Pages core."""
import ast
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from async_transport_domain import CARGO_PROTOCOL
from lab3003_orders import load_fleet_protocol, load_protocol
from manual_tasks import digest
from station_inventory import MONITORS
from work_order_sources import ROOT, SOURCE, load_definition


CORE_PROFILE = ROOT / 'model/building-fleet-browser-python.shared.json'
RUNTIME = ROOT / 'scripts/department_order_browser.py'
WORKER = ROOT / 'scripts/department_order_browser_worker.mjs'


def _dependencies(path, sources):
    if path in sources:
        return
    sources.add(path)
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            imports = [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imports = [node.module]
        else:
            continue
        for module in imports:
            child = RUNTIME.parent / (module.split('.')[0] + '.py')
            if child.is_file():
                _dependencies(child, sources)


def _runtime_archive(definition):
    dependencies = {CARGO_PROTOCOL, MONITORS}
    _dependencies(RUNTIME, dependencies)
    files = {path.relative_to(ROOT).as_posix() for path in dependencies}
    pins = {**definition['source_files_sha256'], **load_protocol()['source_files_sha256'],
            **load_fleet_protocol()['source_files_sha256']}
    output = io.BytesIO()
    sources = {}
    with ZipFile(output, 'w') as archive:
        for name in sorted(files | pins.keys()):
            content = (ROOT / name).read_bytes()
            sha256 = digest(content)
            if name in pins and pins[name] != sha256:
                raise ValueError('Work-order source changed during packaging: ' + name)
            sources[name] = sha256
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED, compresslevel=6)
    return output.getvalue(), sources


def build_assets(site_dir, profile=SOURCE, *, core_dir):
    site_dir = Path(site_dir).resolve()
    core = (site_dir / core_dir).resolve()
    if not core.is_relative_to(site_dir):
        raise ValueError('Pinned Python core must live under the Pages site directory')
    for name, row in json.loads(CORE_PROFILE.read_bytes())['files'].items():
        data = (core / name).read_bytes()
        if len(data) != row['bytes'] or digest(data) != row['sha256']:
            raise ValueError('Published Python core differs from its source: ' + name)

    definition = load_definition(profile)
    bundle, sources = _runtime_archive(definition)
    archive_sha = digest(bundle)
    worker = WORKER.read_bytes()
    worker_sha = digest(worker)
    asset_path = f'department-orders/assets-{archive_sha[:16]}-{worker_sha[:16]}'
    destination = site_dir / asset_path
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'runtime.zip').write_bytes(bundle)
    (destination / WORKER.name).write_bytes(worker)
    return {'worker_url': asset_path + '/' + WORKER.name,
            'python_url': core.relative_to(site_dir).as_posix() + '/pyodide.mjs',
            'archive_url': asset_path + '/runtime.zip', 'archive_sha256': archive_sha,
            'profile': definition['source'], 'profile_sha256': sources[definition['source']], 'sources': sources}


def page_config(config, prefix='../'):
    return {**config, **{key: prefix + config[key] for key in ('worker_url', 'python_url', 'archive_url')}}
