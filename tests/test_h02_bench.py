"""Synthetic dry transfer observations only, including failed and interrupted attempts."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import h02_bench as bench
from manual_tasks import Journal, digest


def image(holder, rack, control=90):
    # Each region is two columns wide, repeated on two rows.
    return b'P5\n6 2\n255\n' + bytes([holder, holder, rack, rack, control, control] * 2)


def serialize(data):
    return json.dumps(data, indent=2).encode() + b'\n'


def config(program, variant='V15', mode='gripper_fixture'):
    return dict(plan=bench.binding(program, variant),
                setup=dict(mode=mode, operator='tester', fixture_id='stand', camera_id='overhead',
                           evidence='synthetic', vessel_id='D01', measurement_reference='fixture',
                           empty_and_closed=True, holder_neighbors=8, rack_neighbors=11,
                           tube_diameter_mm=10.6, guide_diameter_mm=11.2, offset_x_mm=.06,
                           offset_y_mm=.08, at_holder='a.pgm', at_rack='b.pgm'),
                optics=dict(holder=[0, 0, 2, 2], rack=[2, 0, 2, 2], control=[4, 0, 2, 2],
                            max_rms_gray=5))


def result(trial='one', **updates):
    values = dict(trial_id=trial, observed_vessel_id='D01', observed_place_id='H02.OutputRack.Slot01',
                  seated=True, neighbors_undisturbed=True, undamaged=True,
                  elapsed_s=10, attention_s=4, interventions=1, grip_force_n=1, slipped=False,
                  dropped=False, jammed=False, min_neighbor_gap_mm=.6)
    return serialize({**values, **updates})


class H02BenchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = bench.transfer.Program()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / 'config.json'
        self.db = self.root / 'journal.sqlite3'
        self.cfg = config(self.program)
        self.a, self.b = image(200, 30), image(30, 200)
        (self.root / 'a.pgm').write_bytes(self.a)
        (self.root / 'b.pgm').write_bytes(self.b)

    def start(self, journal, trial='one', frame=image(199, 31)):
        self.path.write_bytes(serialize(self.cfg))
        return bench.begin(journal, trial, self.program, self.path, frame)

    def test_blank_sheets_use_checked_model_and_do_not_overwrite(self):
        with patch.object(bench, 'output_path', Path):
            for variant in ('V15', 'V20'):
                path = self.root / (variant + '.json')
                _, output, sheet = bench.template(self.program, variant, path)
                data = json.loads(path.read_bytes())
                self.assertEqual(data['plan'], bench.binding(self.program, variant))
                self.assertTrue(all(v is None for v in data['setup'].values()))
                self.assertEqual(json.loads(Path(output).read_bytes()), dict.fromkeys(bench.RESULT))
                drawing = ElementTree.parse(sheet).getroot()
                self.assertEqual(drawing.attrib['width'], '210mm')
                self.assertIn(data['plan']['target'], ''.join(drawing.itertext()))
                self.assertEqual(len(drawing.findall('{*}circle')), 21)
                with self.assertRaises(ValueError):
                    bench.template(self.program, variant, path)
        with self.assertRaises(ValueError):
            bench.template(self.program, 'V15', self.root / 'outside.json')

    def test_trial_survives_restart_and_replays_original_observations(self):
        with Journal(self.db) as j:
            intent = self.start(j)
            self.assertAlmostEqual(intent['clearance']['residual_mm'], .2)
            self.assertEqual(set(j.owners().values()), {'one'})
            with self.assertRaisesRegex(ValueError, 'open'):
                self.start(j, 'two')
        self.path.unlink()
        (self.root / 'a.pgm').unlink()
        with Journal(self.db) as j:
            self.assertEqual(bench.finish(j, 'one', result(), image(29, 201))['status'], 'completed')
            self.assertEqual(j.owners(), {})
            with self.assertRaises(ValueError):
                bench.finish(j, 'one', result(), image(30, 202))
            report = bench.report(j, ['one'])
            self.assertEqual(report['trials'][0]['result_sha256'], digest(result()))
            self.assertEqual(report['series'][0]['successful_medians']['attention_s'], 4)
            self.assertFalse(report['hardware_qualified'])
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                bench.report(j, ['one', 'one'])
            (self.root / 'a.pgm').write_bytes(self.a)
            with self.assertRaisesRegex(ValueError, 'already used'):
                self.start(j, 'two')
            j.connection.execute('UPDATE artifacts SET content=? WHERE sha256=?', (b'bad', digest(self.a)))
            j.connection.commit()
            with self.assertRaisesRegex(ValueError, 'artifact'):
                bench.report(j, ['one'])

    def test_recover_before_reservation_only_for_exact_intent(self):
        with Journal(self.db) as j:
            with patch.object(j, 'append', side_effect=OSError):
                with self.assertRaises(OSError):
                    self.start(j)
            self.assertEqual(j.owners(), {})
        with Journal(self.db) as j:
            with self.assertRaisesRegex(ValueError, 'intent'):
                self.start(j, frame=image(198, 29))
            self.assertEqual(self.start(j)['status'], 'pending')
            bench.reconcile(j, 'one', 'tester', 'D01', 'holder', 'interrupted')
            self.assertEqual(j.owners(), {})
            self.assertEqual(bench.report(j, ['one'])['series'][0]['aborted'], 1)

    def test_geometry_pins_and_before_image_gate_intent(self):
        with Journal(self.db) as j:
            for updates in [dict(tube_diameter_mm=10.7, guide_diameter_mm=11.1, offset_x_mm=.2, offset_y_mm=0),
                            dict(guide_diameter_mm=9), dict(offset_x_mm=True), dict(empty_and_closed=1),
                            dict(rack_neighbors=10), dict(holder_neighbors=7), dict(mode='robot')]:
                self.cfg = config(self.program)
                self.cfg['setup'].update(updates)
                with self.subTest(updates=updates), self.assertRaises(ValueError):
                    self.start(j)
            self.cfg = config(self.program)
            for frame in [self.a, self.b, image(201, 202), image(31, 32), image(200, 30, 60)]:
                with self.subTest(frame=frame), self.assertRaises(ValueError):
                    self.start(j, frame=frame)
            self.cfg['plan']['robot_revision_sha256'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'changed'):
                self.start(j)
            self.assertEqual(j.owners(), {})

    def test_invalid_images_or_malformed_result_cannot_close_trial(self):
        with Journal(self.db) as j:
            self.start(j)
            for frame in [self.a, self.b, b'P5\n3 1\n255\nabc', image(199, 31), self.a[:-1]]:
                with self.assertRaises(ValueError):
                    bench.finish(j, 'one', result(), frame)
            for raw in [result('wrong'), result(interventions=True), result(attention_s=11),
                        result(grip_force_n=float('inf')), result().replace(b'{', b'{"undamaged":false,')]:
                with self.assertRaises(ValueError):
                    bench.finish(j, 'one', raw, image(31, 201))
            with patch.object(bench, 'verify_pins', side_effect=ValueError('Source changed')):
                with self.assertRaisesRegex(ValueError, 'Source changed'):
                    bench.finish(j, 'one', result(), image(29, 201))
            self.assertEqual(j.state('one')[0]['status'], 'pending')
            self.assertEqual(j.owners()['bench:H02'], 'one')

    def test_ambiguous_failed_and_wrong_identity_attempts_hold_until_reconciled(self):
        for raw, frame, issue in [(result(), image(200, 201), 'optical_disagreement'),
                                  (result(), image(30, 200, 130), 'optical_disagreement'),
                                  (result(), image(120, 200), 'optical_disagreement'),
                                  (result(observed_vessel_id='D02'), image(31, 201), 'observed_vessel_id'),
                                  (result(seated=1), image(31, 201), 'seated'),
                                  (result(dropped=True), image(31, 201), 'dropped'),
                                  (result(jammed=True), image(31, 201), 'jammed'),
                                  (result(min_neighbor_gap_mm=0), image(31, 201), 'neighbor_clearance'),
                                  (result(slipped=True), image(31, 201), 'slipped'),
                                  (result(neighbors_undisturbed=False), image(31, 201), 'neighbors_undisturbed')]:
            with self.subTest(issue=issue), tempfile.TemporaryDirectory() as d, Journal(Path(d)/'db') as j:
                self.start(j)
                outcome = bench.finish(j, 'one', raw, frame)
                self.assertEqual(outcome['status'], 'reconciliation_required')
                self.assertIn(issue, outcome['issues'])
                self.assertEqual(j.owners()['vessel:D01'], 'one')
                with self.assertRaises(ValueError):
                    bench.finish(j, 'one', result(), image(29, 201))
                with self.assertRaises(ValueError):
                    bench.reconcile(j, 'one', 'tester', 'D02', 'holder', 'wrong vessel')
                with self.assertRaises(ValueError):
                    bench.reconcile(j, 'one', 'tester', 'D01', 'unknown', 'still missing')
                bench.reconcile(j, 'one', 'tester', 'D01', 'holder', 'checked')
                series = bench.report(j, ['one'])['series'][0]
                self.assertEqual((series['aborted'], series['completed']), (1, 0))
                self.assertIsNone(series['successful_medians']['elapsed_s'])
                self.assertEqual(j.owners(), {})

    def test_series_separates_comparators_and_rejects_replayed_pixels(self):
        with Journal(self.db) as j:
            self.start(j)
            bench.finish(j, 'one', result(), image(31, 201))
            self.cfg = config(self.program, 'V20', 'manual')
            self.start(j, 'two', image(198, 30))
            raw = result('two', grip_force_n=None, slipped=None, min_neighbor_gap_mm=None)
            with self.assertRaisesRegex(ValueError, 'already used'):
                bench.finish(j, 'two', raw, image(31, 201).replace(b'6 2', b'6   2'))
            bench.finish(j, 'two', raw, image(29, 200))
            groups = bench.report(j, ['one', 'two'])['series']
            self.assertEqual([x['mode'] for x in groups], ['gripper_fixture', 'manual'])
            self.assertEqual([x['variant'] for x in groups], ['V15', 'V20'])

    def test_cli_records_a_disagreement_and_exposes_a_separate_abort(self):
        exports = ROOT / 'exports'
        exports.mkdir(exist_ok=True)
        self.path.write_bytes(serialize(self.cfg))
        before, after, out = (self.root / name for name in ('before.pgm', 'after.pgm', 'result.json'))
        before.write_bytes(image(199, 31))
        after.write_bytes(image(200, 201))
        out.write_bytes(result())
        with (tempfile.TemporaryDirectory(dir=exports) as tmp, redirect_stdout(io.StringIO()),
              redirect_stderr(io.StringIO()), patch.object(bench.transfer, 'Program', return_value=self.program)):
            args = ['--store', str(Path(tmp) / 'test.sqlite3')]
            target = str(Path(tmp) / 'report.json')
            self.assertEqual(bench.main(args + ['begin', 'one', str(self.path), str(before)]), 0)
            self.assertEqual(bench.main(args + ['finish', 'one', str(out), str(after)]), 1)
            self.assertEqual(bench.main(args + ['reconcile', 'one', 'tester', 'D01', 'holder', 'checked']), 0)
            report = [*args, 'report', 'one', '--out', target]
            self.assertEqual(bench.main(report), 0)
            data = json.loads(Path(target).read_bytes())
            self.assertEqual(data['trials'][0]['issues'], ['optical_disagreement'])
            self.assertEqual(data['series'][0]['flagged'], 1)
            self.assertEqual(data['series'][0]['aborted'], 1)
            with self.assertRaises(SystemExit) as failure:
                bench.main(report)
            self.assertEqual(failure.exception.code, 2)

    def test_camera_calibration_and_negative_controls(self):
        settings = self.cfg['optics']
        for changes in [dict(rack=settings['holder']), dict(control=[5, 1, 2, 2]),
                        dict(holder=[0, True, 2, 1]), dict(max_rms_gray=85)]:
            with self.assertRaises(ValueError):
                bench.h02_optics.observe({**settings, **changes}, self.a, self.b, image(199, 31))
        with self.assertRaisesRegex(ValueError, 'Control'):
            bench.h02_optics.observe(settings, self.a, image(30, 200, 120), image(199, 31))
        with self.assertRaisesRegex(ValueError, 'dimensions'):
            bench.h02_optics.observe(settings, self.a, self.b, b'P5\n6 3\n255\n' + bytes(18))
        states = bench.h02_optics.observe(settings, self.a, self.b, image(200, 200))
        self.assertEqual(states['occupancy'], {'holder': 'occupied', 'rack': 'occupied'})
        moved = bench.h02_optics.observe(settings, self.a, self.b, image(200, 30, 125))
        self.assertFalse(moved['stable_control'])
        self.assertEqual(set(moved['occupancy'].values()), {'unknown'})


if __name__ == '__main__':
    unittest.main()
