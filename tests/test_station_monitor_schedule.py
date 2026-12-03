"""Check the read-only projection of rotor and checked ArmC reservations."""
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from build_station_monitor_preview import bind_planned_pipetting
from lab3003_cf01_cycle import compile_cycle
from station_monitor_geometry import registry
from station_monitor_schedule import compile_cf01_schedule, load_demo_order, validate_schedule


def checked_fixture():
    sample = {'id': 'DemoTube01', 'slot': 1}
    nodes = [{'time_s': 0}, {'time_s': 3}]
    track = {**sample, 'points': nodes, 'jaw_points': copy.deepcopy(nodes)}
    cycle = {
        'synthetic': True, 'hardware_qualified': False, 'arm_motion_checked': True,
        'duration_s': 12, 'transport_ready_s': 12,
        'samples': [{**sample, 'arm_start_s': 1, 'arm_clear_s': 4}],
        'return_samples': [{**sample, 'arm_start_s': 8, 'arm_clear_s': 11}],
        'steps': [{'time_s': 0, 'phase': 'docked'},
                  {'time_s': 1, 'phase': 'pusher_raised', 'tube_id': sample['id']},
                  {'time_s': 4, 'phase': 'arm_clear', 'tube_id': sample['id']},
                  {'time_s': 8, 'phase': 'pickup_raised', 'tube_id': sample['id']},
                  {'time_s': 11, 'phase': 'return_arm_clear', 'tube_id': sample['id']},
                  {'time_s': 12, 'phase': 'transport_ready', 'seated': [], 'pusher_mm': 0,
                   'arm_clear': True, 'brake_held': True, 'lid_locked': True}],
        'arm_motion': {'samples': [track], 'return_samples': [copy.deepcopy(track)],
                       'program_sha256': 'a' * 64, 'collision_report_sha256': 'b' * 64, 'native_report_sha256': 'c' * 64},
    }
    return cycle


class StationMonitorScheduleTests(unittest.TestCase):
    def test_one_order_has_one_checked_cycle_and_three_separated_forecasts(self):
        cycle = checked_fixture()
        before = copy.deepcopy(cycle)
        schedule = compile_cf01_schedule(cycle)
        order_id = schedule['current_order_id']
        self.assertEqual(cycle, before)
        self.assertEqual(schedule['mode'], 'synthetic_demo')
        self.assertEqual(schedule['format'], 'solidcraftbot.station-monitor-schedule/2')
        self.assertEqual(schedule['window_s'], [0, 66])
        self.assertTrue(schedule['cycle_release_observed'])
        self.assertEqual(order_id, 'DNA-Demo-01')
        self.assertEqual(schedule['order_label'], 'DNA-Extraktion (Planungsdemo)')
        self.assertEqual({row['order_id'] for row in schedule['reservations']}, {order_id})
        self.assertEqual([{key: value for key, value in row.items() if key not in ('start_s', 'end_s')}
                          for row in schedule['workflow_steps']],
                         load_demo_order()['workflow_steps'])
        self.assertEqual([(row['start_s'], row['end_s']) for row in schedule['workflow_steps']
                          if row['kind'] == 'pipetting'], [(None, None)] * 3)
        intervals = [(row['step_id'], row['resource_id'], row['start_s'], row['end_s'], row['state'])
                     for row in schedule['reservations']]
        self.assertEqual(intervals, [('CF01-01', 'rotor', 0, 12, 'cycle'),
                                     ('CF01-01', 'gripper', 1, 4, 'cycle'),
                                     ('CF01-01', 'gripper', 8, 11, 'cycle'),
                                     ('CF01-02', 'rotor', 18, 30, 'forecast'),
                                     ('CF01-03', 'rotor', 36, 48, 'forecast'),
                                     ('CF01-04', 'rotor', 54, 66, 'forecast')])
        self.assertEqual(schedule['undated'], [])

    def test_pipetting_plans_bind_only_the_selected_station_without_booking_a_window(self):
        demo = load_demo_order()
        demo['workflow_steps'][1]['station_id'] = 'PS01'
        demo['workflow_steps'][3]['station_id'] = 'PipettingManual01'
        with TemporaryDirectory() as tmp:
            order = Path(tmp) / 'order.json'
            order.write_text(json.dumps(demo), encoding='utf-8')
            with patch('station_monitor_schedule.DEMO_SOURCE', order):
                schedule = compile_cf01_schedule(checked_fixture())
        pending = registry()['pending']
        bind_planned_pipetting(pending, schedule)
        planned = {station['id']: station['planned_steps'] for station in pending if 'planned_steps' in station}
        self.assertEqual(planned, {
            'PS01': [{'order_id': 'DNA-Demo-01', 'step_id': 'Pipettieren-01', 'label': 'Pipettierarbeiten 1'}],
            'PipettingManual01': [{'order_id': 'DNA-Demo-01', 'step_id': 'Pipettieren-02', 'label': 'Pipettierarbeiten 2'}],
        })
        self.assertTrue(all(step['start_s'] is None and step['end_s'] is None
                            for step in schedule['workflow_steps'] if step['kind'] == 'pipetting'))
        self.assertTrue(all(row['resource_id'] in {'rotor', 'gripper'} for row in schedule['reservations']))
        schedule['workflow_steps'][1]['station_id'] = 'TapeStation'
        with self.assertRaisesRegex(ValueError, 'known pipetting station'):
            bind_planned_pipetting(registry()['pending'], schedule)

    def test_non_returning_cycle_never_forecasts_a_free_rotor_or_arm_times(self):
        cycle = compile_cycle()
        schedule = compile_cf01_schedule(cycle)
        order_id = schedule['current_order_id']
        self.assertFalse(schedule['cycle_release_observed'])
        self.assertEqual(schedule['window_s'], [0, cycle['duration_s']])
        self.assertEqual(schedule['reservations'], [{'order_id': order_id, 'step_id': 'CF01-01', 'resource_id': 'rotor',
                                                     'start_s': 0, 'end_s': cycle['duration_s'], 'state': 'cycle'}])
        self.assertEqual([(row['step_id'], row['resource_ids']) for row in schedule['undated']],
                         [('CF01-01', ['gripper']), ('CF01-02', ['rotor']),
                          ('CF01-03', ['rotor']), ('CF01-04', ['rotor'])])
        self.assertEqual([(row['start_s'], row['end_s']) for row in schedule['workflow_steps'][1:]], [(None, None)] * 6)

    def test_missing_arm_offsets_remain_pending_and_corrupt_timing_fails(self):
        cycle = checked_fixture()
        del cycle['return_samples'][0]['arm_start_s']
        schedule = compile_cf01_schedule(cycle)
        self.assertFalse(any(row['resource_id'] == 'gripper' for row in schedule['reservations']))
        self.assertEqual([(row['step_id'], row['resource_ids']) for row in schedule['undated']], [('CF01-01', ['gripper'])])

        cycle = checked_fixture()
        cycle['steps'][2]['time_s'] += 0.1
        with self.assertRaisesRegex(ValueError, 'does not agree with the cycle event'):
            compile_cf01_schedule(cycle)

    def test_validation_rejects_mixed_axes_conflicts_and_unresolved_dated_duplicates(self):
        schedule = compile_cf01_schedule(checked_fixture())
        with self.assertRaisesRegex(ValueError, 'explicit cycle clock'):
            validate_schedule({**schedule, 'clock': 'wall_seconds'})
        overlap = copy.deepcopy(schedule)
        overlap['reservations'][2]['start_s'] = 3.9
        with self.assertRaisesRegex(ValueError, 'overlap'):
            validate_schedule(overlap)
        with self.assertRaisesRegex(ValueError, 'Duplicate or unknown undated station resource'):
            validate_schedule({**schedule, 'undated': [{'order_id': schedule['current_order_id'], 'step_id': 'CF01-01',
                                                      'resource_ids': ['rotor']}]})

    def test_validation_rejects_reordered_bookings_removed_gaps_and_shifted_origin(self):
        schedule = compile_cf01_schedule(checked_fixture())
        with self.assertRaisesRegex(ValueError, 'seven-step station demo sequence'):
            validate_schedule({**schedule, 'workflow_steps': schedule['workflow_steps'][:-1]})
        for step_index, start, end, message in ((2, 12, 24, 'have no gap'), (2, 36, 48, 'illustrative calendar spacing'),
                                                 (0, 1, 12, 'begin at model time zero')):
            with self.subTest(step_index=step_index, start=start):
                changed = copy.deepcopy(schedule)
                step = changed['workflow_steps'][step_index]
                step.update(start_s=start, end_s=end)
                booking = next(row for row in changed['reservations']
                               if row['step_id'] == step['id'] and row['resource_id'] == 'rotor')
                booking.update(start_s=start, end_s=end)
                with self.assertRaisesRegex(ValueError, message):
                    validate_schedule(changed)

    def test_validation_rejects_pipetting_duration_and_forecast_arm_motion(self):
        schedule = compile_cf01_schedule(checked_fixture())
        fabricated_timing = copy.deepcopy(schedule)
        fabricated_timing['workflow_steps'][1].update(start_s=12, end_s=18)
        with self.assertRaisesRegex(ValueError, 'dates do not agree'):
            validate_schedule(fabricated_timing)

        forecast_arm = copy.deepcopy(schedule)
        forecast_arm['reservations'].append({'order_id': schedule['current_order_id'], 'step_id': 'CF01-02',
                                             'resource_id': 'gripper', 'state': 'forecast', 'start_s': 19, 'end_s': 20})
        with self.assertRaisesRegex(ValueError, 'only to the checked first cycle'):
            validate_schedule(forecast_arm)


if __name__ == '__main__':
    unittest.main()
