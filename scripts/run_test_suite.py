"""Run one Python process per test file and enforce the clean-checkout skip inventory."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest

from check_walkthrough_regressions import ROOT, run_pattern

# Initial seconds measured under load on a Mac. These only affect scheduling.
WEIGHTS = {
    'test_cutrun_manual_recipe_workflow.py': 1087, 'test_cutrun_o08.py': 932,
    'test_cf01_unload_motion.py': 788, 'test_arm_syringe.py': 660,
    'test_cutrun_workflow.py': 613, 'test_lab_workflow.py': 517,
}
# Keep the J2 report and its existing dry-bench group on macOS, as well as AppKit.
MACOS = {'test_joint_load_math.py', 'test_joint_bearings_holding.py', 'test_joint_bench.py',
         'test_iints_pipette.py', 'test_sp03_bench.py', 'test_h02_bench.py', 'test_dna_evidence.py'}


def group(name):
    if 'sila2' in name:
        return 'sila'
    return 'macos' if name in MACOS else 'linux'


def partition(names, count):
    """Use longest-first placement and keep every shard deterministic."""
    if not 1 <= count <= len(names):
        raise ValueError('Each shard must select at least one test file')
    shards = [[] for _ in range(count)]
    totals = [0] * count
    for name in sorted(names, key=lambda n: (-WEIGHTS.get(n, 27), n)):
        index = min(range(count), key=totals.__getitem__)
        shards[index].append(name)
        totals[index] += WEIGHTS.get(name, 27)
    return shards


def inventory(names):
    entries = json.loads((ROOT / 'requirements/test-skips.json').read_text(encoding='utf-8'),
                         object_pairs_hook=list)
    policy = {name: {} for name in names}
    for key, reason in entries:
        name = key.removeprefix('setUpClass (').partition('.')[0] + '.py'
        if name not in policy or key in policy[name] or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f'Invalid, duplicate or stale skip entry: {key}')
        policy[name][key] = reason
    return policy


def optional_tool_present(test_id):
    # These three capabilities vary between clean hosts. A present tool requires a pass.
    if test_id == ('test_building_fleet_browser_bytecode.CheckedImportCacheTests.'
                   'test_checked_source_hash_and_original_readable_file_are_both_preserved'):
        return shutil.which('python3.14')
    if test_id == ('test_dna_evidence.DnaEvidenceTests.'
                   'test_render_check_and_byte_semantic_or_missing_output_mutations'):
        return all(shutil.which(tool) for tool in ('swiftc', 'ffmpeg', 'ffprobe'))
    if test_id == ('test_lab_transport_courier_ui.CourierBrowserTests.'
                   'test_explicit_role_actions_and_persistent_exact_retry_in_chromium'):
        module = Path('/Applications/ChatGPT.app/Contents/Resources/cua_node/lib/node_modules/playwright')
        chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        return (shutil.which('node') and (os.getenv('SOLIDCRAFTBOT_PLAYWRIGHT') or module.is_dir())
                and (os.getenv('SOLIDCRAFTBOT_CHROME') or chrome.is_file()))
    return False


class FileResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.success_ids = set()

    def addSuccess(self, test):
        self.success_ids.add(test.id())
        super().addSuccess(test)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


def worker(name, allowed, output):
    result, report = run_pattern(ROOT / 'tests', name, resultclass=FileResult)
    errors = []
    remaining = allowed.copy()
    for key in result.success_ids.intersection(allowed):
        if optional_tool_present(key):
            remaining.pop(key)
    if not result.testsRun:
        errors.append('No tests ran')
    for test, reason in result.skipped:
        if remaining.pop(test.id(), None) != reason or optional_tool_present(test.id()):
            errors.append(f'Unexpected skip: {test.id()} ({reason})')
    errors.extend(f'Stale skip: {key}' for key in remaining)
    for error in errors:
        print(error, file=sys.stderr)
    report['policy_errors'] = errors
    report['passed'] = result.wasSuccessful() and not errors
    write_json(output / f'{name}.json', report)
    return int(not report['passed'])


def launch(name, output):
    started = time.monotonic()
    report = output / f'{name}.json'
    log = output / f'{name}.log'
    with log.open('w', encoding='utf-8') as stream:
        process = subprocess.run(
            [sys.executable, __file__, '--worker', name, '--output', str(output)],
            cwd=ROOT, env={**os.environ, 'PYTHONPATH': 'scripts'}, stdout=stream, stderr=subprocess.STDOUT)
    row = json.loads(report.read_text()) if report.exists() else {'pattern': name, 'passed': False}
    row['duration_s'] = round(time.monotonic() - started, 3)
    row['returncode'] = process.returncode
    row['passed'] = process.returncode == 0 and row['passed']
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', choices=('all', 'linux', 'macos', 'sila'), default='all')
    parser.add_argument('--shards', type=int, default=1)
    parser.add_argument('--shard', type=int, default=1, help='One-based shard number')
    parser.add_argument('--jobs', type=int, default=1)
    parser.add_argument('--output', type=Path, default=ROOT / 'exports/ci/full')
    parser.add_argument('--worker', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    output = args.output.resolve()
    if (ROOT / 'exports').resolve() not in output.parents:
        parser.error('Choose an output directory beneath exports/')
    names = sorted(p.name for p in (ROOT / 'tests').glob('test_*.py') if p.is_file())
    try:
        policy = inventory(names)
        if args.worker:
            if args.worker not in policy:
                parser.error('Unknown test file')
            return worker(args.worker, policy[args.worker], output)
        if not 1 <= args.shard <= args.shards or args.jobs < 1:
            parser.error('Invalid shard number or worker count')
        selected = [n for n in names if args.group == 'all' or group(n) == args.group]
        files = partition(selected, args.shards)[args.shard - 1]
    except ValueError as error:
        parser.error(str(error))

    if output.exists() and any(output.iterdir()):
        parser.error('Choose a fresh output directory to avoid mixing reports')
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = [pool.submit(launch, name, output) for name in files]
        for task in as_completed(pending):
            row = task.result()
            rows.append(row)
            status = 'OK' if row['passed'] else 'FAIL'
            print(f"{len(rows)}/{len(files)} {status} {row['pattern']} ({row['duration_s']} s)", flush=True)
    summary = {
        'group': args.group, 'shard': args.shard, 'shards': args.shards,
        'files': sorted(rows, key=lambda row: row['pattern']),
        'tests_run': sum(row.get('tests_run', 0) for row in rows),
        'skipped': sum(row.get('skipped', 0) for row in rows),
        'passed': all(row['passed'] for row in rows),
    }
    write_json(output / 'summary.json', summary)
    print(f"{summary['tests_run']} tests, {summary['skipped']} skipped. Report: {output / 'summary.json'}")
    return int(not summary['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
