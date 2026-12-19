"""Pin the current H02 arm, both transfer inputs and the PS01 consumer."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_h02_arm_pickup as build
import h02_arm_pickup as arm
import h02_direct_pickup as direct
import h02_rack_transfer as transfer
import ps01_logistics_motion as logistics
import robot_revision


class H02RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = transfer.Program()

    def test_revision_and_source_closure_for_native_builds(self):
        p = self.program
        selected = robot_revision.resolve_robot_revision('arm_nobrake@R0')
        self.assertEqual(p.definition['robot_revision_sha256'], selected.revision_sha256)
        self.assertEqual(p.arm, robot_revision.load_robot_revision(selected.alias))
        self.assertEqual(p.arm, arm.robot.load())
        pins = build.sources(p)
        self.assertEqual(pins['model/robot.json'], selected.source_sha256)
        self.assertEqual(pins[selected.source_path.relative_to(ROOT).as_posix()], selected.source_sha256)
        catalog = ROOT / robot_revision.CATALOG
        entry = json.loads(catalog.read_bytes())['revisions'][selected.alias]
        self.assertEqual(pins[robot_revision.CATALOG], arm.robot.digest(catalog))
        self.assertEqual(pins[entry['type']], entry['type_sha256'])
        for key in ('dependencies_sha256', 'producers_sha256'):
            for path, digest in entry[key].items():
                self.assertEqual(pins[path], digest)
        for scene in (p.transfer, p.definition, p.local_scene):
            for ref in scene['sources'].values():
                self.assertEqual(pins[ref['source']], ref['source_sha256'])

    def test_ps01_sample_limits_still_resolve_to_this_transfer(self):
        ref = logistics.load()['sample_limits']
        self.assertEqual(arm.assembly.validate_reference(ref), transfer.SOURCE)
        caps = logistics.s.bound(ref)['sample_caps']
        self.assertEqual(caps, self.program.transfer['sample_caps'])
        for key in ('velocity_mm_s', 'acceleration_mm_s2', 'jerk_mm_s3'):
            self.assertEqual(caps[key], self.program.loaded_caps[key])

    def test_every_scene_edge_requires_a_matching_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = Path(folder) / 'scene.json'

            def load_direct(data):
                scene.write_text(json.dumps(data), encoding='utf-8')
                return direct.load(scene)

            for module, load in [(direct, load_direct), (arm, arm.validate), (transfer, transfer.Program)]:
                source = json.loads(module.SOURCE.read_bytes())
                for key in source['sources']:
                    with self.subTest(source=module.SOURCE.name, edge=key):
                        changed = copy.deepcopy(source)
                        ref = changed['sources'][key]
                        del ref['source_sha256']
                        with self.assertRaisesRegex(ValueError, 'source_sha256'):
                            load(changed)
                        ref['source_sha256'] = '0' * 64
                        with self.assertRaisesRegex(ValueError, 'Pinned assembly'):
                            load(changed)

    def test_schemas_require_every_source_checksum(self):
        try:
            from jsonschema import Draft202012Validator
            from referencing import Registry, Resource
        except ImportError:
            self.skipTest('Install requirements/walkthrough-test.lock for JSON Schema checks')
        ref = json.loads((ROOT / 'model/assembly-reference.schema.json').read_bytes())
        registry = Registry().with_resource(ref['$id'], Resource.from_contents(ref))
        for module in (direct, arm, transfer):
            source = json.loads(module.SOURCE.read_bytes())
            schema = json.loads(module.SCHEMA.read_bytes())
            Draft202012Validator.check_schema(schema)
            validator = Draft202012Validator(schema, registry=registry)
            validator.validate(source)
            for key in source['sources']:
                with self.subTest(scene=module.SOURCE.name, edge=key):
                    changed = copy.deepcopy(source)
                    del changed['sources'][key]['source_sha256']
                    self.assertFalse(validator.is_valid(changed))

    def test_repinning_current_source_alone_cannot_bypass_revision(self):
        definition = copy.deepcopy(self.program.definition)
        changed = 'a' * 64
        definition['sources']['robot']['source_sha256'] = changed
        digest = arm.robot.digest
        with patch.object(arm.robot, 'digest', lambda p: changed if p == arm.robot.SPEC else digest(p)):
            with self.assertRaisesRegex(ValueError, 'Conflicting source_sha256'):
                arm.Program(definition)

    def test_foreign_arm_path_even_with_matching_bytes_is_rejected(self):
        definition = copy.deepcopy(self.program.definition)
        snapshot = robot_revision.resolve_robot_revision(definition['robot_revision_sha256'])
        definition['sources']['robot']['source'] = snapshot.source_path.relative_to(ROOT).as_posix()
        with self.assertRaisesRegex(ValueError, 'canonical arm'):
            arm.Program(definition)

    def test_missing_unknown_or_alias_revision_is_rejected(self):
        for value in (None, '0' * 64, 'arm_nobrake@R0'):
            definition = copy.deepcopy(self.program.definition)
            if value is None:
                del definition['robot_revision_sha256']
            else:
                definition['robot_revision_sha256'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                arm.Program(definition)
