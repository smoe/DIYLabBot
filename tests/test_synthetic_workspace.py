"""Unbounded workspace ownership, exact scene preservation and ordered mock batch."""
from pathlib import Path
import copy
import json
import math
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import synthetic_workspace as workspace
import centrifuge_robot_pickup as pickup
from cf01_rack_batch import load,validate,Runner,BatchError,synthetic_feedback


class SyntheticWorkspaceTests(unittest.TestCase):
    def assertGeometryClose(self,actual,expected,path='scene'):
        # Tolerance covers numerical evaluation, not a change in construction intent.
        if type(expected) in (int,float):
            self.assertTrue(math.isclose(actual,expected,rel_tol=1e-12,abs_tol=1e-8),path)
        elif isinstance(expected,dict):
            self.assertEqual(set(actual),set(expected),path)
            for key in expected:self.assertGeometryClose(actual[key],expected[key],path+'.'+key)
        elif isinstance(expected,list):
            self.assertEqual(len(actual),len(expected),path)
            for i,(a,b) in enumerate(zip(actual,expected)):self.assertGeometryClose(a,b,path+'['+str(i)+']')
        else:self.assertEqual(actual,expected,path)

    def test_generic_workspace_does_not_require_cf01_devices(self):
        read=workspace.read
        def fixture(ref):
            value=read(ref)
            if value.get('format')=='solidcraftbot.equipment-layout/1':value['instances']=[]
            return value
        with patch.object(workspace,'read',side_effect=fixture):
            self.assertEqual(workspace.load()['devices'],{})
            with self.assertRaisesRegex(ValueError,'CF01 workspace requires'):pickup.load()

    def test_exportable_scene_has_no_internal_context_or_duplicate_leading_sources(self):
        scene=pickup.load()
        self.assertNotIn('_workspace',json.dumps(scene))
        self.assertEqual(set(json.loads(pickup.SOURCE.read_text())['sources']),{'protocol'})
        self.assertEqual(pickup.arm_source(scene)['format'],'solidcraftbot.robot/1')

    def test_equipment_overrides_use_common_parameter_validation(self):
        scene=pickup.load()
        for overrides in [{'missing_parameter':1},{'upper_len':-1},{'elbow_z':300}]:
            scene['robot_parameter_overrides_mm']=overrides
            with self.subTest(overrides=overrides),self.assertRaises(ValueError):pickup.arm_source(scene)

    def test_unbounded_space_has_no_finite_room_or_shell_and_one_reference_surface(self):
        w=workspace.load()
        self.assertEqual(w['environment']['extent'],'unbounded')
        self.assertEqual(w['environment']['geometry'],'none')
        self.assertNotIn('dimensions',w['environment'])
        self.assertEqual(len(w['bench']['bodies']),1)
        frame=w['frames']['SYN.Bench.Worktop']
        self.assertEqual([frame[i][3] for i in range(3)],[-50,-50,0])
        self.assertEqual(set(w['devices']),{'Arm','CF01','Rack','SYN.NanoDrop01','SYN.Qubit401'})

    def test_unbounded_unknown_and_large_finite_room_are_not_interchangeable(self):
        read=workspace.read
        for changes in [{'extent':None},{'extent':'finite'},{'dimensions':[100000,100000,100000]}]:
            def fixture(ref):
                d=read(ref)
                if d['format']=='solidcraftbot.synthetic-environment/1':d.update(changes)
                return d
            with self.subTest(changes=changes),patch.object(workspace,'read',side_effect=fixture),self.assertRaises(ValueError):workspace.load()

    def test_preclear_motion_and_station_timing_follow_the_revised_pusher_stroke(self):
        expected=json.loads((workspace.ROOT/'tests/fixtures/cf01-before-workspace.json').read_text())
        scene=pickup.load()
        self.assertEqual(scene['rack']['slot_order'],'row_major')
        for key in ['bench_surface','arm_fixture','rack','robot_parameter_overrides_mm']:
            actual=scene[key]
            if key=='rack':actual={k:v for k,v in actual.items() if k!='slot_order'}
            self.assertGeometryClose(actual,expected[key],key)
        # Only the approach gap changed. The tube travel remains in mm,
        # including during the simultaneous return of the tube and pusher.
        presented=max((s['station'] for s in expected['samples']),key=lambda pose:pose['Lift'])
        old_stroke=presented['Lift']
        old_gap=old_stroke-presented['TubeLift']
        current_gap=pickup.cf.parameters(pickup.cf.load())['park_gap']
        new_stroke=old_stroke-old_gap+current_gap
        self.assertEqual((old_gap,current_gap,old_stroke,new_stroke),(12,28,28,44))
        for sample in expected['samples']:
            pose=sample['station']
            pose['Lift']=pose['TubeLift']+(pose['Lift']-pose['TubeLift'])*current_gap/old_gap
        actual=pickup.trajectory(scene)['samples'];clear=scene['checks']['robot_clear_confirmed_s']
        self.assertGeometryClose([s for s in actual if s['time_s']<=clear],
                                 [s for s in expected['samples'] if s['time_s']<=clear],'preclear_samples')
        previous={s['time_s']:s['station'] for s in expected['samples']}
        self.assertEqual(max(s['station']['Lift'] for s in actual),new_stroke)
        for sample in actual:self.assertGeometryClose(sample['station'],previous[sample['time_s']],'station')

    def test_leading_scene_has_references_instead_of_duplicate_bank_and_device_coordinates(self):
        scene=json.loads(pickup.SOURCE.read_text());self.assertIn('environment',scene)
        self.assertNotIn('bench_surface',scene);self.assertNotIn('position_mm',scene['arm_fixture']);self.assertNotIn('position_mm',scene['rack'])
        self.assertNotIn('robot_parameter_overrides_mm',scene)
        scene['bench_surface']={}
        with self.assertRaisesRegex(ValueError,'must come from'):workspace.materialize_scene(scene)


class OrderedBatchTests(unittest.TestCase):
    def assertFailure(self,error,operation,sample_id,error_type='ValueError',error_code=None,station_fault=None):
        report=error.report
        self.assertFalse(report['passed']);self.assertFalse(report['order_restored'])
        expected={'operation':operation,'sample_id':sample_id,'error_type':error_type,
                  'error_code':error_code,'station_fault':station_fault}
        self.assertEqual(report['failure'],expected)
        self.assertEqual(type(error.__cause__).__name__,error_type)
        self.assertEqual(report['trace'][-1]['stage'],'failed')
        for key,value in expected.items():self.assertEqual(report['trace'][-1][key],value)
        self.assertTrue(report['stop_attempted']);self.assertTrue(report['stop_via_contract'])
        self.assertEqual(next(e for e in report['trace'] if e['stage']=='stop')['command_state'],'submitted')

    def assertConserved(self,report):
        expected=sorted(report['initial_order'])
        for event in report['trace']:
            state=event['inventory'];ids=[x for x in state['rack']+state['rotor']+[state['gripper']] if x is not None]
            self.assertEqual(sorted(ids),expected,event['sequence'])

    def test_both_local_contracts_complete_spin_and_restore_original_order(self):
        for transport in ['ros2','sila2']:
            with self.subTest(transport=transport):
                report=Runner(transport=transport).run()
                self.assertTrue(report['passed']);self.assertTrue(report['order_restored']);self.assertTrue(report['spin_completed'])
                self.assertEqual(report['initial_order'],report['final_order']);self.assertConserved(report)
                self.assertEqual(report['inventory'],report['world_inventory'])
                self.assertTrue(report['inventory_consistent']);self.assertEqual(report['ownership'],'confirmed')
                self.assertIsNone(report['pending_handoff']);self.assertIsNone(report['failure'])
                self.assertNotIn('unresolved',[event['ownership'] for event in report['trace']])
                self.assertIn('pending',[event['ownership'] for event in report['trace']])
                self.assertFalse(report['stop_attempted']);self.assertFalse(report['stop_via_contract'])
                self.assertTrue(report['station_inventory_check'].startswith('mock_internal'))
                stages=[r['stage'] for r in report['trace']]
                self.assertEqual(stages.count('gripper_to_rotor'),12);self.assertEqual(stages.count('gripper_to_original_rack_slot'),12)
                self.assertLess(stages.index('start'),stages.index('centrifuging'));self.assertLess(stages.index('centrifuging'),stages.index('braking'))
                self.assertLess(stages.index('braking'),stages.index('spin_complete'));self.assertLess(stages.index('spin_complete'),stages.index('rotor_to_gripper'))
                self.assertFalse(report['network_executed']);self.assertFalse(report['hardware_executed']);self.assertFalse(report['transporter_executed'])

    def test_permuted_rotor_mapping_does_not_change_rack_sample_order(self):
        data=load()
        for i,sample in enumerate(data['samples']):sample['rotor_slot']=(i+5)%12+1
        data['samples'].reverse()
        report=Runner(data).run();self.assertTrue(report['order_restored']);self.assertConserved(report)
        returned=[r for r in report['trace'] if r['stage']=='gripper_to_original_rack_slot']
        self.assertEqual([r['rack_slot'] for r in returned],list(range(1,13)))
        self.assertEqual([r['rack_place_id'] for r in returned],[p['id'] for p in report['rack_places']])
        self.assertEqual([s['rack_place_id'] for s in report['sample_mapping']],[p['id'] for p in report['rack_places']])
        self.assertEqual(report['rack_instance'],'Rack')
        self.assertEqual([(s['rack_instance'],s['place_id']) for s in report['sample_mapping']],[('Rack','Slot%02d'%i) for i in range(1,13)])
        self.assertEqual([(r['rack_instance'],r['place_id']) for r in returned],[('Rack','Slot%02d'%i) for i in range(1,13)])
        self.assertEqual(report['rack_places'][-1],{'id':'CF01.OutputRack.Slot12','place_id':'Slot12','slot':12,'row':2,'column':3})

    def test_missing_confirmation_or_wrong_identity_halts_without_false_success(self):
        for event,changes in [('rack_ready',{'rack_present':False}),('pick_rack',{'grasp_confirmed':False}),('seat_rotor',{'released_confirmed':False}),('place_rack',{'sample_id':'WrongSample'})]:
            def feedback(name,sample):
                result=synthetic_feedback(name,sample)
                if name==event:result.update(changes)
                return result
            runner=Runner(feedback=feedback)
            message='Observed sample identity mismatch' if 'sample_id' in changes else 'Missing positive confirmation'
            with self.subTest(event=event),self.assertRaisesRegex(BatchError,message+' during '+event) as failure:runner.run()
            self.assertFailure(failure.exception,event,None if event=='rack_ready' else 'Sample01')
            report=failure.exception.report;self.assertFalse(report['passed']);self.assertFalse(report['order_restored']);self.assertConserved(report)
            if event=='place_rack':self.assertEqual(report['inventory']['gripper'],'Sample01');self.assertIsNone(report['inventory']['rack'][0])

    def test_unbalanced_fictitious_load_is_refused_by_existing_station_protocol(self):
        data=load();data['samples'][0]['mass_g']=2.5
        with self.assertRaisesRegex(BatchError,'Pair mass mismatch or excessive mass') as failure:Runner(data).run()
        self.assertFailure(failure.exception,'start',None,'ControlError','UnbalancedLoad')
        report=failure.exception.report;self.assertFalse(report['spin_completed']);self.assertFalse(report['order_restored']);self.assertConserved(report)
        self.assertEqual(report['inventory']['rotor'][0],'Sample01')

    def test_owner_timeout_does_not_continue_loading_or_claim_completion(self):
        runner=Runner()
        def feedback(event,sample):
            if event=='seat_rotor':runner.now+=runner.sim.spec['handling']['owner_timeout_s']+1
            return synthetic_feedback(event,sample)
        runner.feedback=feedback
        with self.assertRaisesRegex(BatchError,'Latched fault requires explicit recovery') as failure:runner.run()
        self.assertFailure(failure.exception,'confirm_seated','Sample01','ControlError','RecoveryRequired','OwnerTimeout')
        report=failure.exception.report;self.assertFalse(report['spin_completed']);self.assertConserved(report)
        self.assertEqual(report['ownership'],'unresolved');self.assertFalse(report['inventory_consistent'])
        self.assertEqual(report['world_inventory']['rotor'][0],'Sample01');self.assertIsNone(report['world_inventory']['gripper'])
        self.assertTrue(report['pending_handoff']['robot_confirmation']);self.assertFalse(report['pending_handoff']['station_confirmation'])
        self.assertEqual(report['inventory']['gripper'],'Sample01')

    def test_robot_timeout_during_return_preserves_held_sample(self):
        def feedback(event,sample):
            if event=='place_rack':raise TimeoutError('Rack seating confirmation timed out')
            return synthetic_feedback(event,sample)
        with self.assertRaisesRegex(BatchError,'Rack seating confirmation timed out') as failure:Runner(feedback=feedback).run()
        self.assertFailure(failure.exception,'place_rack','Sample01','TimeoutError')
        self.assertEqual(failure.exception.report['inventory']['gripper'],'Sample01');self.assertFalse(failure.exception.report['order_restored']);self.assertConserved(failure.exception.report)

    def test_feedback_failures_always_produce_failed_report_and_contract_stop(self):
        for response in [None,ConnectionError('Disconnected'),KeyError('Missing field'),TypeError('Bad response')]:
            def feedback(event,sample):
                if event=='pick_rack':
                    if isinstance(response,Exception):raise response
                    return response
                return synthetic_feedback(event,sample)
            runner=Runner(feedback=feedback)
            message='Feedback must be an object during pick_rack' if response is None else str(response).strip("'")
            with self.subTest(response=response),self.assertRaisesRegex(BatchError,message) as failure:runner.run()
            self.assertFailure(failure.exception,'pick_rack','Sample01','ValueError' if response is None else type(response).__name__)
            report=failure.exception.report
            self.assertFalse(report['passed']);self.assertFalse(report['order_restored'])
            self.assertEqual(report['trace'][-1]['stage'],'failed')
            self.assertIn('stop',[e['stage'] for e in report['trace']]);self.assertConserved(report)

    def test_return_confirmation_and_identity_failures(self):
        for event,changes in [('pick_rack',{'sample_id':'Wrong'}),('take_rotor',{'sample_id':'Wrong'}),('take_rotor',{'grasp_confirmed':False}),('withdraw',{'workspace_clear':False})]:
            def feedback(name,sample):
                result=synthetic_feedback(name,sample)
                if name==event:result.update(changes)
                return result
            message='Observed sample identity mismatch' if 'sample_id' in changes else 'Missing positive confirmation'
            with self.subTest(event=event,changes=changes),self.assertRaisesRegex(BatchError,message+' during '+event) as failure:Runner(feedback=feedback).run()
            self.assertFailure(failure.exception,event,'Sample01')
            self.assertFalse(failure.exception.report['order_restored']);self.assertConserved(failure.exception.report)

    def test_station_index_and_world_inventory_disagreement_are_detected(self):
        for defect in ['index','identity','mass']:
            runner=Runner();original=runner.command
            def command(name,**args):
                result=original(name,**args)
                if name=='index' and defect=='index':runner.sim.indexed_slot=2
                if name=='present_tube' and defect=='identity':runner.world['rotor'][0]='Wrong'
                if name=='confirm_seated' and defect=='mass':runner.sim.slots[1]['mass_g']=3
                return result
            runner.command=command
            message={'index':'Station index confirmation disagrees','identity':'Synthetic world identity mismatch during take_rotor','mass':'Station seating or fixture mass mismatch'}[defect]
            with self.subTest(defect=defect),self.assertRaisesRegex(BatchError,message) as failure:runner.run()
            self.assertFailure(failure.exception,'take_rotor' if defect=='identity' else 'check_station','Sample01')

    def test_spin_stop_encoder_and_brake_fault_prevent_return(self):
        for defect in ['stop','encoder','brake']:
            runner=Runner();advance=runner.advance
            def fail_advance(seconds):
                if runner.now==0:
                    if defect=='stop':runner.sim.execute('stop')
                    elif defect=='encoder':runner.sim.encoder_healthy=False
                    else:runner.sim.brake_engage_confirmed=False
                advance(seconds)
            runner.advance=fail_advance
            message='Command did not complete: start'
            with self.subTest(defect=defect),self.assertRaisesRegex(BatchError,message) as failure:runner.run()
            self.assertFailure(failure.exception,'poll',None,station_fault={'stop':None,'encoder':'RotationSensorFault','brake':'ParkingBrakeFault'}[defect])
            report=failure.exception.report;self.assertFalse(report['spin_completed']);self.assertFalse(report['order_restored'])
            self.assertNotIn('rotor_to_gripper',[e['stage'] for e in report['trace']]);self.assertConserved(report)

    def test_unacknowledged_station_handoffs_keep_location_and_responsibility_separate(self):
        for transport in ['ros2','sila2']:
            for name in ['confirm_seated','confirm_removed']:
                for response_lost in [False,True]:
                    runner=Runner(transport=transport);dispatch=runner.bridge.dispatch
                    wire_name=name if transport=='ros2' else runner.bridge.commands[name]['name']
                    def fail_dispatch(encoding,command,fields):
                        if command==wire_name:
                            if response_lost:dispatch(encoding,command,fields)
                            raise ConnectionError('Missing station acknowledgement: '+name)
                        return dispatch(encoding,command,fields)
                    runner.bridge.dispatch=fail_dispatch
                    with self.subTest(transport=transport,name=name,response_lost=response_lost),self.assertRaisesRegex(BatchError,'Missing station acknowledgement: '+name) as failure:runner.run()
                    self.assertFailure(failure.exception,name,'Sample01','ConnectionError')
                    report=failure.exception.report;pending=report['pending_handoff']
                    self.assertEqual(pending['sample_id'],'Sample01');self.assertTrue(pending['robot_confirmation']);self.assertFalse(pending['station_confirmation'])
                    self.assertEqual(report['ownership'],'unresolved');self.assertFalse(report['inventory_consistent'])
                    self.assertEqual(report['trace'][-1]['pending_handoff'],pending)
                    if name=='confirm_seated':
                        self.assertEqual(pending['source'],{'kind':'gripper','instance_id':'Arm'})
                        self.assertEqual(pending['destination'],{'kind':'rotor','instance_id':'CF01','slot':1})
                        self.assertEqual(report['inventory']['gripper'],'Sample01');self.assertIsNone(report['world_inventory']['gripper'])
                        self.assertEqual(report['world_inventory']['rotor'][0],'Sample01')
                        self.assertNotIn('gripper_to_rotor',[t['stage'] for t in report['trace']])
                    else:
                        self.assertEqual(pending['source'],{'kind':'rotor','instance_id':'CF01','slot':1})
                        self.assertEqual(pending['destination'],{'kind':'gripper','instance_id':'Arm'})
                        self.assertEqual(report['inventory']['rotor'][0],'Sample01');self.assertIsNone(report['world_inventory']['rotor'][0])
                        self.assertEqual(report['world_inventory']['gripper'],'Sample01')
                        self.assertNotIn('gripper_to_original_rack_slot',[t['stage'] for t in report['trace']])
                    self.assertConserved(report)

    def test_station_handoff_requires_a_positive_acknowledgement(self):
        for transport in ['ros2','sila2']:
            for name in ['confirm_seated','confirm_removed']:
                for applied in [False,True]:
                    for response in [None,{}, {'success':False}, {'success':1}]:
                        runner=Runner(transport=transport);dispatch=runner.bridge.dispatch
                        wire_name=name if transport=='ros2' else runner.bridge.commands[name]['name']
                        def reject_dispatch(encoding,command,fields):
                            if command==wire_name:
                                if applied:dispatch(encoding,command,fields)
                                return response
                            return dispatch(encoding,command,fields)
                        runner.bridge.dispatch=reject_dispatch
                        with self.subTest(transport=transport,name=name,applied=applied,response=response),self.assertRaisesRegex(BatchError,'Station acknowledgement missing or rejected during '+name) as failure:runner.run()
                        self.assertFailure(failure.exception,name,'Sample01')
                        report=failure.exception.report
                        self.assertEqual(report['ownership'],'unresolved')
                        self.assertTrue(report['pending_handoff']['robot_confirmation'])
                        self.assertFalse(report['pending_handoff']['station_confirmation'])
                        self.assertFalse(report['inventory_consistent'])
                        incomplete='gripper_to_rotor' if name=='confirm_seated' else 'rotor_to_gripper'
                        self.assertNotIn(incomplete,[event['stage'] for event in report['trace']])
                        self.assertConserved(report)

    def test_failed_stop_is_not_reported_as_successful_contract_stop(self):
        for response in [ConnectionError('Stop channel disconnected'),None,{'success':False}]:
            runner=Runner(feedback=lambda event,sample:None);dispatch=runner.bridge.dispatch
            def disconnect_stop(transport,name,fields):
                if name=='stop':
                    if isinstance(response,Exception):raise response
                    return response
                return dispatch(transport,name,fields)
            runner.bridge.dispatch=disconnect_stop
            with self.subTest(response=response),self.assertRaisesRegex(BatchError,'Feedback must be an object during rack_ready') as failure:runner.run()
            report=failure.exception.report
            self.assertEqual(report['failure']['operation'],'rack_ready');self.assertEqual(report['failure']['error_type'],'ValueError')
            self.assertTrue(report['stop_attempted']);self.assertFalse(report['stop_via_contract'])
            self.assertEqual(report['stop_error'],'Stop channel disconnected' if isinstance(response,Exception) else 'Stop acknowledgement missing')
            self.assertEqual(report['trace'][-1]['stage'],'failed')

    def test_every_observable_handling_command_requires_a_confirmed_job(self):
        for transport in ['ros2','sila2']:
            for name in ['index','open_lid','close_lid','present_tube','retract_lift']:
                for response in [None,{}, {'phase':None}, {'phase':'running'}]:
                    runner=Runner(transport=transport);dispatch=runner.bridge.dispatch;observations=[]
                    wire_name=name if transport=='ros2' else runner.bridge.commands[name]['name']
                    def feedback(event,sample):
                        observations.append(event);return synthetic_feedback(event,sample)
                    runner.feedback=feedback
                    def invalid(encoding,command,fields):
                        if command==wire_name:return response
                        return dispatch(encoding,command,fields)
                    runner.bridge.dispatch=invalid
                    with self.subTest(transport=transport,name=name,response=response),self.assertRaisesRegex(BatchError,'Invalid observable response during '+name) as failure:runner.run()
                    self.assertFailure(failure.exception,name,'Sample01')
                    if name in ('index','open_lid'):self.assertNotIn('seat_rotor',observations)
                    self.assertConserved(failure.exception.report)

    def test_nonobservable_reservation_heartbeat_and_release_require_positive_success(self):
        for name in ['acquire','heartbeat','release']:
            for response in [None,{}, {'success':False}, {'success':1}, {'phase':'running'}]:
                runner=Runner();dispatch=runner.bridge.dispatch
                def invalid(transport,command,fields):
                    if command==name:return response
                    return dispatch(transport,command,fields)
                runner.bridge.dispatch=invalid
                with self.subTest(name=name,response=response),self.assertRaisesRegex(BatchError,'Command acknowledgement missing or rejected during '+name) as failure:runner.run()
                self.assertFailure(failure.exception,name,None)
                self.assertConserved(failure.exception.report)

    def test_async_handling_waits_with_heartbeats_then_completes(self):
        runner=Runner();dispatch=runner.bridge.dispatch;poll=runner.bridge.poll;pending_job=None;polls=0
        def delayed(transport,name,fields):
            nonlocal pending_job
            result=dispatch(transport,name,fields)
            if name=='open_lid' and pending_job is None:pending_job=result['id'];return {**result,'phase':'running'}
            return result
        def delayed_poll(job):
            nonlocal polls
            if job==pending_job:
                polls+=1
                if polls==1:return {'id':job,'phase':'running'}
            return poll(job)
        runner.bridge.dispatch=delayed;runner.bridge.poll=delayed_poll
        report=runner.run();self.assertTrue(report['passed']);self.assertGreaterEqual(polls,2)
        first_pick=next(e for e in report['trace'] if e['stage']=='rack_to_gripper')
        self.assertGreater(first_pick['time_s'],0)
        self.assertTrue(any(e['stage']=='heartbeat' and e['sequence']<first_pick['sequence'] for e in report['trace']))
        self.assertNotIn('unresolved',[e['ownership'] for e in report['trace']])

    def test_never_completing_job_has_a_deadline_and_does_not_enter_the_station(self):
        runner=Runner();dispatch=runner.bridge.dispatch;poll=runner.bridge.poll;pending_job=None
        def delayed(transport,name,fields):
            nonlocal pending_job
            result=dispatch(transport,name,fields)
            if name=='open_lid':pending_job=result['id'];return {**result,'phase':'running'}
            return result
        def forever(job):return {'id':job,'phase':'running'} if job==pending_job else poll(job)
        runner.bridge.dispatch=delayed;runner.bridge.poll=forever
        with self.assertRaisesRegex(BatchError,'Command completion deadline exceeded during open_lid') as failure:runner.run()
        self.assertFailure(failure.exception,'open_lid','Sample01','TimeoutError')
        report=failure.exception.report
        self.assertNotIn('rack_to_gripper',[e['stage'] for e in report['trace']])
        self.assertAlmostEqual(runner.now,runner.data['command_execution']['completion_timeout_s'])
        self.assertGreater(sum(e['stage']=='heartbeat' for e in report['trace']),1)

    def test_poll_cannot_complete_a_different_job(self):
        runner=Runner();dispatch=runner.bridge.dispatch;poll=runner.bridge.poll;pending_job=None
        def delayed(transport,name,fields):
            nonlocal pending_job
            result=dispatch(transport,name,fields)
            if name=='open_lid':pending_job=result['id'];return {**result,'phase':'running'}
            return result
        runner.bridge.dispatch=delayed
        runner.bridge.poll=lambda job:{'id':'another-job','phase':'succeeded'} if job==pending_job else poll(job)
        with self.assertRaisesRegex(BatchError,'Invalid observable response during open_lid') as failure:runner.run()
        self.assertFailure(failure.exception,'poll','Sample01')
        self.assertNotIn('rack_to_gripper',[e['stage'] for e in failure.exception.report['trace']])

    def test_rack_locations_use_local_ids_without_parsing_them(self):
        import rack_slots
        places=rack_slots.places
        def renamed(rack):return [{**p,'place_id':'Cell-'+str(p['slot'])} for p in places(rack)]
        with patch.object(rack_slots,'places',side_effect=renamed):
            report=Runner().run()
        self.assertTrue(report['passed']);self.assertEqual(report['sample_mapping'][0]['place_id'],'Cell-1')
        self.assertEqual(report['sample_mapping'][0]['rack_place_id'],'CF01.OutputRack.Slot01')

    def test_command_timing_is_explicit_and_validated(self):
        for field,value in [('poll_interval_s',0),('completion_timeout_s',float('nan')),('poll_interval_s',20)]:
            data=load();data['command_execution'][field]=value
            with self.subTest(field=field,value=value),self.assertRaisesRegex(ValueError,'command timing|Polling interval'):validate(data)

    def test_handoff_policy_rejects_fabricated_completion(self):
        data=load();data['handoff_policy']['on_partial_confirmation']='assume_complete'
        with self.assertRaisesRegex(ValueError,'Explicit unresolved-handoff policy required'):validate(data)

    def test_duplicate_ids_slots_and_wrong_return_policy_are_rejected(self):
        for defect in ['id','rack_slot','rotor_slot','policy','nan']:
            data=load()
            if defect in ['id','rack_slot','rotor_slot']:data['samples'][1][defect]=data['samples'][0][defect]
            elif defect=='policy':data['return_policy']='first_empty_slot'
            else:data['samples'][0]['mass_g']=float('nan')
            with self.subTest(defect=defect),self.assertRaises(ValueError):validate(data)


if __name__=='__main__':unittest.main()
