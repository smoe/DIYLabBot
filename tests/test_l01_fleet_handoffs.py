import copy,json,math,sys,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import l01_fleet_handoffs as fleet

REPORT = fleet.ROOT/'cad/tr01-workcell/shared-build-report.json'

def sequential_sum(values, start=0):
    """Reproduce the accumulation order of Python 3.11 for the matrix tests."""
    for value in values:
        start += value
    return start


class HandoffExportTests(unittest.TestCase):
    def test_owner_matrices_include_event_snapshots_and_normalize_signed_zero(self):
        # Translation entries observed under FreeCAD Python 3.11 and host Python 3.13.
        def snapshots(x, y):
            attachment = fleet.placement([x, y, -0.0])
            bench = fleet.placement([2805.0 + x, y, 934.0])
            return [
                {'kind': 'arm', 'state': {'owners': [{'type': 'arm', 'attachment': attachment}]}},
                {'kind': 'event', 'state': {'owners': [{'type': 'bench', 'matrix': bench}]}},
            ]

        cad = snapshots(0.0, 2.2737367544323206e-13)
        host = snapshots(3.024259008606632e-13, 2.2873230502317765e-13)
        raw = fleet.canonical_sha(host)
        self.assertNotEqual(raw, fleet.canonical_sha(cad))
        exported = fleet._export_phases(host)
        self.assertEqual(fleet.canonical_sha(exported), fleet.canonical_sha(fleet._export_phases(cad)))
        self.assertEqual(exported[1]['state']['owners'][0]['matrix'][1][3], 0.0)
        self.assertNotIn('-0.0', json.dumps(exported))
        self.assertEqual(raw, fleet.canonical_sha(host))

    def test_real_arm_attachment_is_stable_across_summation_orders(self):
        definition = fleet.workcell.load()
        _, _, kin = fleet.workcell.actor_source(definition, 'ArmDNA')
        bench = fleet.placement(fleet.workcell.grip(definition, 'DNA')[0])
        # Joint pose at the first synthetic handoff, in radians.
        q = [0.13157728917632033, 0.6380425267343609, 2.280186827005281,
             0.0, 0.22336329985015077, -0.21748856122254562]

        def exported_checksum(accumulate):
            with patch.object(fleet.workcell.floor.robot, 'sum', accumulate, create=True):
                tool = kin.tool([math.degrees(v) for v in q])
                attachment = fleet.mm(fleet.inverse(tool), bench)
            owner = {'type': 'arm', 'actor': 'ArmDNA', 'attachment': attachment}
            phases = [{'kind': 'event', 'state': {'owners': [owner]}}]
            return fleet.canonical_sha(fleet._export_phases(phases))

        self.assertEqual(exported_checksum(sequential_sum), exported_checksum(math.fsum))

    def test_only_owner_transform_noise_is_removed(self):
        owner = {'type': 'car', 'attachment': fleet.placement([1., 2., 3.])}
        state = {'owners': [owner], 'cars': [[1., 2., 3.]], 'joints': {'ArmDNA': [1.]}}
        phase = {'kind': 'dock', 'start_s': 1., 'station': 'DNA', 'state': state}

        def checksum():
            return fleet.canonical_sha(fleet._export_phases([phase]))

        original = checksum()
        adjacent = math.nextafter(1., math.inf)
        for field, container, key, value in (
            ('translation', owner['attachment'][0], 3, 1. + 1e-6),
            ('joint', state['joints']['ArmDNA'], 0, adjacent),
            ('car', state['cars'][0], 0, adjacent),
            ('time', phase, 'start_s', adjacent),
            ('owner', owner, 'type', 'arm'),
            ('station', phase, 'station', 'CF01'),
        ):
            with self.subTest(field=field):
                previous = container[key]
                container[key] = value
                self.assertNotEqual(original, checksum())
                container[key] = previous

    def test_invalid_certificates_are_rejected_without_cad(self):
        with TemporaryDirectory() as tmp, patch.object(fleet, 'ROOT', Path(tmp)):
            checker = fleet.ROOT / 'scripts/check_l01_fleet_handoffs_freecad.py'
            checker.parent.mkdir()
            checker.write_text('fixture')
            path = fleet.ROOT / 'exports/tr01-workcell/fleet-handoffs-clearance.json'
            path.parent.mkdir(parents=True)
            proof = {'passed': True, 'program_sha256': 'current',
                     'checker_sha256': fleet.traffic.local.digest(checker)}
            for change in ({'program_sha256': 'old'}, {'checker_sha256': 'old'}, {'passed': False}):
                with self.subTest(change=change), patch.object(fleet, 'derive', return_value={'program_sha256': 'current'}):
                    path.write_text(json.dumps({**proof, **change}))
                    with self.assertRaisesRegex(ValueError, 'Current fleet handoff proof required'):
                        fleet.validated()


@unittest.skipUnless(REPORT.exists(),
                     'Missing cad/tr01-workcell/shared-build-report.json; build the native TR01 workcell first')
class FleetHandoffs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        report=json.loads(REPORT.read_text())
        pins=dict(report['source_files_sha256'])
        # The independent player can be regenerated against a checked native
        # revision. Bind its current renderer to that same revision's receipt.
        renderer='scripts/render_tr01_workcell.py'
        if fleet.traffic.local.digest(fleet.ROOT/renderer)!=pins[renderer]:
            receipt=json.loads((fleet.ROOT/'exports/tr01-workcell/preview-receipt.json').read_text())
            if (receipt['workcell_revision']!=report['revision']
                    or receipt['source_sha256']!=report['source_sha256']):
                raise ValueError('Stale workcell preview receipt')
            pins[renderer]=receipt['renderer_sha256']
        fleet.workcell.floor.verify(pins)
        cls.result=fleet.derive();cls.program=json.loads((fleet.ROOT/cls.result['workcell_report']['files']['program']).read_text());cls.kin={name:fleet.workcell.actor_source(cls.program['definition'],name)[2] for name in cls.program['actors']}
    def cargo_matrix(self,state,i):
        owner=state['owners'][i]
        if owner['type']=='bench':return owner['matrix']
        if owner['type']=='car':return fleet.mm(fleet.placement([*state['cars'][i][:2],0],state['cars'][i][2]),owner['attachment'])
        return fleet.mm(self.kin[owner['actor']].tool([math.degrees(v) for v in state['joints'][owner['actor']]]),owner['attachment'])
    def test_each_mission_loads_then_delivers_to_its_distinct_station(self):
        r=self.result;self.assertEqual(len(r['events']),36);self.assertEqual(len(set(r['cargo_ids'].values())),3)
        for i,m in enumerate(r['missions']):
            phases=[p for p in r['phases'] if p['kind']=='arm' and p['part']=='loaded' and p['vehicle']==m['id']]
            self.assertEqual([(p['direction'],p['station']) for p in phases],[('load',m['from']),('unload',m['to'])])
            self.assertEqual(r['phases'][0]['state']['owners'][i]['station'],m['from']);self.assertEqual(r['phases'][-1]['state']['owners'][i]['station'],m['to'])
    def test_exclusive_lease_and_waiting_vehicles_through_all_handoffs(self):
        r=self.result;areas=self.program['definition']['stations']
        for phase in r['phases']:
            state=phase['state']
            self.assertLessEqual(sum(o['type']=='arm' for o in state['owners']),1)
            if phase['kind'] in ('dock','arm'):
                lease=state['benches'][areas[phase['station']]['work_area']];self.assertTrue(lease['person_clear']);self.assertEqual(lease['vehicle'],phase['vehicle']);self.assertEqual(lease['status'],'reserved')
            if phase['kind']=='traffic':
                self.assertTrue(all(o['type']=='car' for o in state['owners']));self.assertEqual(state['covers'],[True]*3);self.assertTrue(all(v['status']=='closed' for v in state['benches'].values()))
                for actor,q in state['joints'].items():self.assertLess(max(abs(a-math.radians(b)) for a,b in zip(q,self.program['actors'][actor]['park'])),1e-6)
    def test_owner_changes_and_phase_boundaries_preserve_pose(self):
        r=self.result;traffic=fleet.traffic.validated_result();ids=[m['id'] for m in r['missions']]
        for phase,next_phase in zip(r['phases'],r['phases'][1:]):
            state=copy.deepcopy(phase['state'])
            if phase['kind']=='dock':
                i=ids.index(phase['vehicle']);p=self.program['approaches'][phase['station']]['points'][0 if phase['reverse'] else -1]['pose_mm_rad'];state['cars'][i]=[p[0],p[1],p[2]+phase['yaw_offset']]
            elif phase['kind']=='arm':state['joints'][phase['actor']]=self.program['stations'][phase['station']]['transfers'][phase['direction']][phase['part']]['points'][-1][fleet.F[0]]
            elif phase['kind']=='traffic':state['cars']=[v['pose_mm_rad'] for v in traffic['frames'][-1]['vehicles']]
            for i in range(3):
                a=self.cargo_matrix(state,i);b=self.cargo_matrix(next_phase['state'],i);self.assertLess(max(abs(a[k][j]-b[k][j]) for k in range(4) for j in range(4)),.001)
                self.assertLess(math.dist(state['cars'][i][:2],next_phase['state']['cars'][i][:2]),1e-6)
    def test_effects_follow_named_observations_not_the_wait_interval(self):
        phases=self.result['phases'];events=self.result['events'];ids=[m['id'] for m in self.result['missions']]
        for phase,next_phase in zip(phases,phases[1:]):
            if phase['kind']!='event':continue
            event=next(e for e in events if e['event']==phase['event'] and e['vehicle']==phase['vehicle'] and abs(e['time_s']-phase['start_s']-phase['duration_s'])<1e-7)
            self.assertEqual(event['evidence'],'synthetic_demo_fixture');i=ids.index(phase['vehicle']);before=phase['state'];after=next_phase['state']
            if phase['event']=='person_clear_and_exclusive_work_area_reserved':
                area=self.program['definition']['stations'][phase['station']]['work_area'];self.assertFalse(before['benches'][area]['person_clear']);self.assertTrue(after['benches'][area]['person_clear'])
            elif phase['event']=='grip_and_cargo_identity_confirmed':self.assertNotEqual(before['owners'][i]['type'],'arm');self.assertEqual(after['owners'][i]['type'],'arm')
            elif phase['event']=='placement_and_cargo_identity_confirmed':self.assertEqual(before['owners'][i]['type'],'arm');self.assertNotEqual(after['owners'][i]['type'],'arm')
            elif phase['event']=='cover_removed_and_person_outside_arm_envelope':self.assertTrue(before['covers'][i]);self.assertFalse(after['covers'][i])
    def test_reused_motion_and_additional_obstacle_proof_are_pinned(self):
        saved = json.loads((fleet.ROOT / 'exports/tr01-workcell/fleet-handoffs.json').read_text())
        digest = saved.pop('program_sha256')
        self.assertEqual(digest, fleet.canonical_sha(saved))
        self.assertEqual(digest, self.result['program_sha256'])
        for phase in self.result['phases']:
            for owner in phase['state']['owners']:
                matrix = owner['matrix' if owner['type'] == 'bench' else 'attachment']
                for row in matrix:
                    for value in row:
                        self.assertEqual(value, round(value, 9))
                        if value == 0:
                            self.assertEqual(math.copysign(1, value), 1)
        with patch.object(fleet.workcell.floor.robot, 'sum', sequential_sum, create=True):
            self.assertEqual(fleet.derive()['program_sha256'], digest)
        r=fleet.validated();self.assertGreaterEqual(r['clearance_summary']['minimum_added_obstacle_clearance_mm'],15);self.assertEqual(r['clearance_summary']['added_obstacle_checks'],30)
        self.assertIn('discrete',r['clearance_summary']['original_static_arm_proof'])
        self.assertAlmostEqual(sum(p['duration_s'] for p in r['phases']),r['duration_s'],places=9)
        self.assertAlmostEqual(r['traffic_end_s']-r['traffic_start_s'],fleet.traffic.validated_result()['duration_s'],places=9)
if __name__=='__main__':unittest.main()
