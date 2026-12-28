const assert = require('node:assert/strict');
const test = require('node:test');
const {readFileSync} = require('node:fs');
const {Curve} = require('../scripts/templates/quintic_motion.js');
const {create} = require('../scripts/walkthrough_tr01_lap.js');

const point = (t, pose) => ({time_s:t,pose_mm_rad:pose,velocity_mm_rad_s:[0,0,0],acceleration_mm_rad_s2:[0,0,0]});
const room = [[-1,0,0,13000],[0,-1,0,8000],[0,0,1,12750],[0,0,0,1]];
const config = {
  room_to_world:room,
  points:[point(0,[930,5615,0]),point(4,[2000,4000,Math.PI]),point(8,[930,5615,2*Math.PI])],
  duration_s:8, default_playback_rate:4, playback_rates:[1,4,8],
};
const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const transform = (matrix, xyz) => xyz.map((_,i)=>matrix[i]*xyz[0]+matrix[i+4]*xyz[1]+matrix[i+8]*xyz[2]+matrix[i+12]);
const halfTurnConfig = {
  ...config,
  points: [point(0,[930,5615,0]), point(4,[2000,4000,Math.PI]),
           point(6,[2000,4000,2*Math.PI]), point(8,[930,5615,3*Math.PI])],
  half_turn: {start_s:4,end_s:6,delta_rad:Math.PI},
  direction_sections: [{direction:'forward',start_s:0,end_s:4},{direction:'pivot',start_s:4,end_s:6},
                       {direction:'forward',start_s:6,end_s:8}],
};

test('a moving cabinet blocks playback before its first conflicting segment', () => {
  const door={state:'opening',transition:{}};
  const player=create({...halfTurnConfig,fixture_states:{cabinet:'closed'}},Curve,
    {cabinet:[[2,3],[6,7]]},new Map([['cabinet',door]]));
  assert.equal(player.doorClear('other'),false);
  assert.equal(player.doorClear('cabinet'),true);
  player.play(0);
  player.setRate(8,2000);
  assert.equal(player.snapshot.state,'paused');
  assert.equal(player.blockedBy,'cabinet');
  assert(player.snapshot.time_s<2);
  assert.equal(player.arrived,false);
  assert.equal(player.seek(8),false);
  door.state='closing';
  player.play(3000);
  assert.equal(player.snapshot.state,'paused');
  door.state='closed';door.transition=null;
  player.play(4000);
  player.advance(4100);
  assert.equal(player.doorClear('cabinet'),false);
  player.advance(4250);
  assert.equal(player.doorClear('cabinet'),true);
  door.state='open';
  player.pause(6000);
  assert(player.snapshot.time_s<6);
  assert.equal(player.arrived,false);
  door.state='closed';
  player.play(6500);
  player.advance(7000);
  assert.equal(player.arrived,true);
});

test('a closing leaf remains occupied until a full frame sees it closed', () => {
  const door={state:'closing',transition:{}};
  const player=create({...halfTurnConfig,fixture_states:{cabinet:'closed'}},Curve,
    {cabinet:[[2,3]]},new Map([['cabinet',door]]));
  player.play(0);
  player.advance(400);
  door.state='closed';
  door.transition=null;
  player.advance(1100);
  assert.equal(player.snapshot.state,'paused');
  assert(player.snapshot.time_s<2);
  player.play(1200);
  player.advance(1700);
  assert.equal(player.snapshot.state,'playing');
  assert(player.snapshot.time_s>3);
});

test('uses the certified mixed-unit quintic curve and moves around the original world dock', () => {
  const player=create(config,Curve);
  const origin=player.roomPoint([930,5615,0]).map(v=>v/1000);
  player.seek(4);
  const centre=transform(player.matrix,origin);
  player.roomPoint([2000,4000,0]).map(v=>v/1000).forEach((v,i)=>assert(Math.abs(v-centre[i])<2e-6));
  assert.deepEqual(player.snapshot.pose_mm_rad,config.points[1].pose_mm_rad);
  player.seek(8);
  assert.equal(player.snapshot.state,'docked');
  assert.equal(player.arrived,false,'A slider jump does not confirm a delivery.');
  assert.deepEqual(Array.from(player.matrix),identity);
  assert.equal(player.locked,false);
});

test('separates wall-clock playback speed from model time and resume', () => {
  const player=create(config,Curve);
  player.play(0);
  player.advance(500);
  assert.equal(player.snapshot.time_s,2);
  player.pause(750);
  assert.equal(player.snapshot.time_s,3);
  player.advance(5000);
  assert.equal(player.snapshot.time_s,3);
  assert.equal(player.locked,true);
  player.setRate(1,5000);
  player.play(5000);
  player.advance(10000);
  assert.equal(player.snapshot.state,'docked');
  assert.equal(player.arrived,true,'Playback must finish at the dock to confirm a delivery.');
  assert.equal(player.snapshot.time_s,8);
  player.play(10000);
  assert.equal(player.snapshot.time_s,0);
  assert.equal(player.arrived,false);
  player.seek(0);
  assert.equal(player.snapshot.state,'ready');
});

test('rejects a curve whose arrival differs from the certified dock', () => {
  assert.throws(()=>create({...config,points:[...config.points.slice(0,2),point(8,[931,5615,2*Math.PI])]},Curve),/same dock/);
});

test('reports the reverse phase only at and after the stationary gear-change knot', () => {
  const mixed={...config,reversal:{time_s:4},direction_sections:[
    {direction:'forward',start_s:0,end_s:4},{direction:'reverse',start_s:4,end_s:8}
  ]};
  const player=create(mixed,Curve);
  player.seek(3.999);
  assert.equal(player.snapshot.direction,'forward');
  player.seek(4);
  assert.equal(player.snapshot.direction,'reverse');
  assert.throws(()=>create({...mixed,reversal:{time_s:4.1}},Curve),/stationary knot/);
});

test('executes the half-turn in the cleared aisle and retains the opposite dock at arrival', () => {
  const player = create(halfTurnConfig, Curve);
  player.play(0);
  player.advance(1250);
  assert.equal(player.snapshot.direction, 'pivot');
  assert.deepEqual(player.snapshot.pose_mm_rad.slice(0,2), [2000,4000]);
  assert(Math.abs(player.snapshot.pose_mm_rad[2]-1.5*Math.PI)<1e-9);
  player.advance(2000);
  assert.equal(player.arrived,true);
  assert.equal(player.snapshot.direction,'forward');
  const centre = player.roomPoint([930,5615,0]).map(v=>v/1000);
  for (const [i,value] of transform(player.matrix, [centre[0]+.05,centre[1]-.15,centre[2]]).entries()) {
    assert(Math.abs(value-[centre[0]-.05,centre[1]+.15,centre[2]][i])<2e-6);
  }
  player.seek(0);
  assert.deepEqual(Array.from(player.matrix),identity);
});

test('requires a genuine stationary centre and half-turn for an opposite dock', () => {
  assert.throws(()=>create({...halfTurnConfig,points:halfTurnConfig.points.with(2,point(6,[2001,4000,Math.PI*2]))},Curve),/stationary knots/);
  assert.throws(()=>create({...halfTurnConfig,half_turn:{...halfTurnConfig.half_turn,delta_rad:Math.PI/2}},Curve),/stationary knots/);
  assert.throws(()=>create({...halfTurnConfig,points:halfTurnConfig.points.with(3,point(8,[930,5615,2*Math.PI]))},Curve),/same dock/);
});

if(process.env.TR01_PROGRAM) test('replays the actual model knots and exact dock endpoints',()=>{
  const {routes:[route]}=JSON.parse(readFileSync(process.env.TR01_PROGRAM,'utf8'));
  const player=create({...config,points:route.points,duration_s:route.duration_s,
    reversal:route.reversal,half_turn:route.half_turn,direction_sections:route.direction_sections},Curve);
  for(const knot of route.points.filter((_,i)=>i%31===0)){
    player.seek(knot.time_s);
    player.snapshot.pose_mm_rad.forEach((v,i)=>assert(Math.abs(v-knot.pose_mm_rad[i])<1e-7));
  }
  player.seek(route.duration_s);
  if (route.half_turn) {
    assert(Math.abs(player.matrix[0]+1)<1e-9);
    assert(Math.abs(player.matrix[5]+1)<1e-9);
  } else {
    assert.deepEqual(Array.from(player.matrix),identity);
  }
});
