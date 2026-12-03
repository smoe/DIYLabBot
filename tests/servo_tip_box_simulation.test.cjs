/* Controller tests share the exact runtime compiled for the interactive view. */
const test=require('node:test'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),path=require('node:path');
const root=path.resolve(__dirname,'..');
const data=JSON.parse(execFileSync(process.env.TB01_PYTHON||'python3',['-c',"import sys,json;sys.path.insert(0,'scripts');import servo_tip_box_simulation as s;print(json.dumps(s.compile()))"],{cwd:root,encoding:'utf8'}));
const {Simulation}=require('../scripts/servo_tip_box_simulation.js');
function ready(){return new Simulation(data).advance(.15);}
function finish(s,action){s.send(action);s.advance(1.1);return s;}

test('open/close finish only after the actual simulated end sensors',()=>{
  const s=ready();s.send('open');s.advance(.1);assert.equal(s.device.status().lid_state,null);
  s.advance(1);assert.equal(s.device.known,'open');assert.equal(s.device.status().last_command.phase,'completed');
  finish(s,'close');assert.equal(s.angle,0);assert.equal(s.device.known,'closed');
});
test('a blocked plant cannot complete from commanded servo angle',()=>{
  const s=ready();s.blocked=true;s.send('open');s.advance(2);
  assert.equal(s.angle,0);assert.equal(s.device.fault,'endstop_timeout');assert.equal(s.device.status().last_command.phase,'failed');
});
test('missing end feedback during a movement fails',()=>{
  const s=ready();s.send('open');s.advance(.2);s.sensorFault='missing';s.advance(2);
  assert.ok(Math.abs(s.angle-data.parameters.lidOpen)<1e-8);assert.equal(s.device.fault,'endstop_timeout');
});
test('contradictory end signals latch a fault until explicit acknowledgment',()=>{
  const s=ready();s.sensorFault='contradictory';s.advance(.1);assert.equal(s.device.fault,'contradictory_sensors');
  s.sensorFault='none';s.advance(.1);assert.ok(s.device.fault);finish(s,'acknowledge');assert.equal(s.device.fault,null);
});
test('accepted movement continues locally while Ethernet is disconnected',()=>{
  const s=ready();s.send('open');s.advance(.1);s.setLink(false);s.advance(1);
  assert.equal(s.device.known,'open');assert.equal(s.client.status,null);assert.equal(s.device.sequence,1);
  s.setLink(true);s.advance(.2);assert.equal(s.client.status.lid_state,'open');assert.equal(s.device.sequence,1);
});
test('an undelivered network command is never replayed after reconnection',()=>{
  const s=ready();s.send('open');s.setLink(false);s.advance(1);s.setLink(true);s.advance(.3);
  assert.equal(s.device.sequence,0);assert.equal(s.angle,0);
});
test('PoE loss invalidates a partial move and restoration does not resume',()=>{
  const s=ready();s.send('open');s.advance(.2);const angle=s.angle,boot=s.device.bootId;
  assert.ok(angle>0&&angle<data.parameters.lidOpen);s.setPower(false);s.advance(1);assert.equal(s.angle,angle);
  s.setPower(true);s.advance(.2);assert.notEqual(s.device.bootId,boot);assert.equal(s.device.motor,false);
  finish(s,'acknowledge');assert.equal(s.client.response.reason,'reference_required');assert.equal(s.angle,angle);
});
test('power recovery at a confirmed endpoint still needs explicit acknowledgment',()=>{
  const s=ready();s.setPower(false);s.setPower(true);s.advance(.2);finish(s,'open');assert.equal(s.angle,0);
  assert.equal(s.client.response.reason,'fault_requires_acknowledgment');finish(s,'acknowledge');finish(s,'open');assert.equal(s.device.known,'open');
});
test('workspace interlock rejects closing and can interrupt a close',()=>{
  const s=finish(ready(),'open');s.clear=false;s.advance(.02);finish(s,'close');assert.equal(s.client.response.reason,'workspace_occupied');
  s.clear=true;s.advance(.04);s.send('close');s.advance(.2);s.clear=false;s.advance(.02);
  assert.equal(s.device.fault,'workspace_occupied');assert.equal(s.device.motor,false);assert.ok(s.angle>0);
});
test('accepted IDs are idempotent and changed payloads cannot reuse them',()=>{
  const s=ready(),r=s.send('open');s.advance(.05);const start=s.device.active.start;
  assert.equal(s.device.receive(r).phase,'accepted');assert.equal(s.device.active.start,start);
  s.advance(1);assert.equal(s.device.receive(r).phase,'completed');
  assert.equal(s.device.receive({...r,action:'close'}).reason,'id_conflict');assert.equal(s.device.sequence,1);
});
test('old boot and evicted sequence numbers cannot restart actions',()=>{
  const s=ready(),first={id:'a',seq:1,boot_id:s.device.bootId,action:'acknowledge',deadline_s:10};
  s.device.receive(first);
  for(let seq=2;seq<=34;seq++)s.device.receive({...first,id:'a'+seq,seq});
  assert.equal(s.device.receive(first).reason,'stale_sequence');
  s.setPower(false);s.setPower(true);assert.equal(s.device.receive(first).reason,'stale_boot');
});
test('manual cartridge removal follows source poses and blocks motor commands',()=>{
  const s=ready();s.operatorCassette();s.advance(.7);assert.deepEqual(s.joints(),data.poses.detached);
  assert.equal(s.device.sensors.open,false);assert.equal(s.device.sensors.closed,false);assert.equal(s.device.status().lid_state,null);
  finish(s,'open');assert.equal(s.client.response.reason,'cassette_not_retained');
  s.operatorCassette();s.advance(.7);assert.deepEqual(s.joints(),data.poses.closed);finish(s,'open');assert.equal(s.device.known,'open');
  assert.throws(()=>s.operatorCassette(),/schließen/);
});
test('opening is inhibited immediately when the operator isolates the cassette',()=>{
  const s=ready();s.operatorCassette();
  const response=s.device.receive({boot_id:s.device.bootId,seq:1,id:'during-release',action:'open',deadline_s:10});
  assert.equal(response.reason,'cassette_not_retained');assert.equal(s.device.motor,false);
});
test('invalid elapsed time cannot jump a device state',()=>{assert.throws(()=>ready().advance(NaN));assert.throws(()=>ready().advance(-1));});
test('a late command expires before enabling the drive',()=>{
  const s=ready();const r={boot_id:s.device.bootId,seq:1,id:'expired',action:'open',deadline_s:0};
  assert.equal(s.device.receive(r).reason,'expired');assert.equal(s.device.motor,false);s.advance(1);assert.equal(s.angle,0);
});
