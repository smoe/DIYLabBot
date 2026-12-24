"""Exercise file isolation, deterministic sharding and exact skip accounting."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import run_test_suite as runner


class SuiteRunnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for directory in ('scripts', 'requirements', 'tests'):
            (self.root / directory).mkdir()
        for script in ('run_test_suite.py', 'check_walkthrough_regressions.py'):
            shutil.copyfile(ROOT / 'scripts' / script, self.root / 'scripts' / script)

    def invoke(self, tests, allowed=None, *options):
        for name, body in tests.items():
            (self.root / 'tests' / name).write_text(body, encoding='utf-8')
        (self.root / 'requirements/test-skips.json').write_text(json.dumps(allowed or {}))
        (self.root / 'exports').mkdir(exist_ok=True)
        output = Path(tempfile.mkdtemp(dir=self.root / 'exports'))
        process = subprocess.run(
            [sys.executable, 'scripts/run_test_suite.py', '--output', str(output), *options],
            cwd=self.root, capture_output=True, text=True)
        summary = output / 'summary.json'
        return process, json.loads(summary.read_text()) if summary.exists() else None

    def test_discovers_new_files_in_independent_processes_with_script_imports(self):
        source = """import os, unittest
class Example(unittest.TestCase):
    def test_isolated(self):
        self.assertEqual(os.environ['PYTHONPATH'], 'scripts')
        with open('pids', 'a') as log:
            print(os.getpid(), file=log)
"""
        process, summary = self.invoke({'test_one.py': source, 'test_new.py': source}, {}, '--jobs', '2')
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(summary['tests_run'], 2)
        self.assertEqual(len(set((self.root / 'pids').read_text().splitlines())), 2)

    def test_exact_reason_required_and_old_exceptions_fail(self):
        allowed = {'test_x.Example.test_optional': 'missing native report'}
        body = """import unittest
class Example(unittest.TestCase):
    def test_optional(self):
        self.skipTest('missing native report')
"""
        result, summary = self.invoke({'test_x.py': body}, allowed)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(summary['skipped'], 1)
        for source, policy, message in (
                (body, {}, 'Unexpected skip'), (body.replace('native', 'other'), allowed, 'Unexpected skip'),
                (body.replace('self.skipTest', 'self.assertTrue'), allowed, 'Stale skip')):
            with self.subTest(message=message):
                result, summary = self.invoke({'test_x.py': source}, policy)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, summary['files'][0]['policy_errors'][0])

    def test_optional_tool_does_not_excuse_stale_entries_for_sibling_tests(self):
        name = 'test_building_fleet_browser_bytecode.py'
        policy = runner.inventory(path.name for path in (ROOT / 'tests').glob('test_*.py'))[name]
        optional, = policy
        sibling = optional.rpartition('.')[0] + '.test_unrelated'
        source = f"""import shutil, unittest
shutil.which = lambda tool: '/bin/python3.14'
class CheckedImportCacheTests(unittest.TestCase):
    def {optional.rpartition('.')[2]}(self): pass
    def test_unrelated(self): pass
"""
        process, summary = self.invoke({name: source}, {**policy, sibling: 'obsolete'})
        self.assertEqual(process.returncode, 1)
        self.assertEqual(summary['files'][0]['policy_errors'], [f'Stale skip: {sibling}'])

    def test_removed_module_blank_reason_and_empty_selection_are_invalid(self):
        for allowed in ({'test_removed.Example.test_optional': 'native'}, {'test_x.Example.test_optional': ' '}):
            result, _ = self.invoke({'test_x.py': ''}, allowed)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('skip entry', result.stderr)
        result, _ = self.invoke({}, {}, '--group', 'sila')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('at least one', result.stderr)

    def test_empty_file_import_error_and_failure_cannot_pass(self):
        result, summary = self.invoke({
            'test_empty.py': '',
            'test_broken.py': 'raise RuntimeError("failed import")',
            'test_failure.py': 'import unittest\nclass Example(unittest.TestCase):\n    def test_failure(self): self.fail()\n',
        })
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(summary['files']), 3)
        self.assertFalse(any(row['passed'] for row in summary['files']))
        self.assertEqual(sum(row['failures'] for row in summary['files']), 1)
        self.assertEqual(sum(row['errors'] for row in summary['files']), 1)

    def test_every_file_belongs_to_one_job_and_shards_are_stable(self):
        names = [path.name for path in (ROOT / 'tests').glob('test_*.py')]
        self.assertEqual(runner.group('test_joint_bearings_holding.py'), 'macos')
        self.assertEqual(runner.group('test_new_sila2_network.py'), 'sila')
        self.assertEqual(runner.group('test_new.py'), 'linux')
        scheduled = []
        for group, count in (('linux', 12), ('macos', 1), ('sila', 1)):
            selected = [n for n in names if runner.group(n) == group]
            shards = runner.partition(selected, count)
            self.assertEqual(shards, runner.partition(selected[::-1], count))
            for shard in shards:
                self.assertTrue(shard)
                scheduled.extend(shard)
        self.assertCountEqual(scheduled, names)
        self.assertEqual(len(runner.inventory(names)), len(names))


if __name__ == '__main__':
    unittest.main()
