// Usage: node tests/check_walkthrough_cold_storage_browser.cjs <index.html> <playwright> <chrome> [served-url]
// Camera arrangement uses the QA view; device actions use real pointer/Space input.
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {jointMatrix}=require('../scripts/walkthrough_interaction.js');
const {chromium}=require(process.argv[3]||'playwright');

(async()=>{
  const file=path.resolve(process.argv[2]),output=path.dirname(file),bytes=fs.readFileSync(file);
  const data=JSON.parse(bytes.toString().match(/<script id="walkthrough-data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
  const objects=new Map(data.objects.map(object=>[object.id,object]));
  const native=new Map(data.scenes.building.groups.map(group=>[group.id,group]));
  const fridge='Lab3003.Fridge01.OuterDoor',freezer='Lab3003.Freezer01.OuterDoor';
  const drawers=Array.from({length:6},(_,i)=>'Lab3003.Freezer01.Drawer'+String(i+1).padStart(2,'0'));
  const kitchens=['Kitchen1008.Fridge.Door','Kitchen3008.Fridge.Door'];
  const coldIds=[fridge,freezer,...drawers,...kitchens];
  for(const id of coldIds){
    const object=objects.get(id);assert(object,id+': source-defined joint is required');
    assert.equal(object.initial_state||object.reference_state,'closed',id+': closed initial state is source-defined');
    for(const body of object.moving_body_ids)assert(native.has(body),id+': native moving body '+body);
  }
  assert.deepEqual(new Set(data.objects.filter(object=>['fridge_4c','freezer_minus20'].includes(object.asset)
    ||/\.Fridge\.Door$/.test(object.id)).map(object=>object.id)),new Set(coldIds),'Every existing cooling appliance is covered');
  const report={passed:false,html_sha256:crypto.createHash('sha256').update(bytes).digest('hex'),
    initial_closed:[],public_interactions:[],guard_probes:[],geometry_cycles:[],errors:[]};
  const browser=await chromium.launch({headless:true,executablePath:process.argv[4],
    args:['--enable-gpu','--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=metal']});
  let page;
  try{
    page=await browser.newPage({viewport:{width:1280,height:950},reducedMotion:'reduce'});
    page.on('pageerror',error=>report.errors.push(error.message));
    const url=process.argv[5]||pathToFileURL(file).href;
    if(process.argv[5]){
      const response=await page.request.get(url);
      assert(response.ok());assert.equal(crypto.createHash('sha256').update(await response.body()).digest('hex'),report.html_sha256);
    }
    await page.goto(url,{waitUntil:'load',timeout:120000});
    await page.waitForFunction(()=>window.__buildingWalkthrough?.ready||document.querySelector('#building-walkthrough').dataset.error,
      null,{timeout:120000});
    assert.equal(await page.locator('#building-walkthrough').getAttribute('data-error'),null,
      await page.locator('#walkthrough-error').textContent());
    const state=id=>page.evaluate(id=>window.__buildingWalkthrough.objects.find(object=>object.id===id),id);
    const settled=(id,expected)=>page.waitForFunction(([id,expected])=>
      window.__buildingWalkthrough.objects.find(object=>object.id===id).state===expected,[id,expected]);
    const point=(p,m)=>[0,1,2].map(i=>m[i]*p[0]+m[i+4]*p[1]+m[i+8]*p[2]+m[i+12]);
    const centre=group=>group.bounds_mm.min.map((value,i)=>(value+group.bounds_mm.max[i])/2000);
    function verifyPose(id,snapshot,expected){
      const object=objects.get(id),value=object.states[expected];
      assert.equal(snapshot.state,expected);assert.equal(snapshot.joint_value,value);
      const expectedMatrix=jointMatrix(object.joint,value,object.states[object.reference_state]);
      assert(snapshot.model_matrix.every((v,i)=>Math.abs(v-expectedMatrix[i])<1e-7),id+': source reference transform');
      const bodyValues=snapshot.body_angles_deg||snapshot.body_displacements_mm;
      assert.deepEqual(new Set(Object.keys(bodyValues)),new Set(object.moving_body_ids));
      assert(Object.values(bodyValues).every(v=>v===value),id+': all leaf/handle/support bodies share the joint');
    }
    for(const id of coldIds){const snapshot=await state(id);verifyPose(id,snapshot,'closed');report.initial_closed.push(id);}

    // Managed lab runs require an explicit request in the browser journal.
    const orders=page.locator('#walkthrough-orders');
    const panel=page.locator('.department-wall-panel');
    const hasLap=await page.evaluate(()=>Boolean(window.__buildingWalkthrough.tr01Lap));
    if(data.lab_protocol){
      assert(hasLap&&process.argv[5],'Serve the managed walkthrough over HTTP with its order worker.');
      await orders.click();
      await panel.getByRole('button',{name:'Neuer Auftrag'}).click();
      await panel.getByLabel('Routine oder Workflow').selectOption({value:data.lab_protocol.id});
      await panel.getByLabel('Auftragskennung').fill('IEGT.ColdStorage');
      await panel.getByRole('button',{name:'Auftrag anlegen'}).click();
      await panel.getByText('Auftrag IEGT.ColdStorage wurde angelegt.').waitFor();
      await panel.getByRole('button',{name:'Aufträge anzeigen'}).click();
      await panel.getByRole('button',{name:'Protokoll starten'}).click();
    }else if(hasLap&&!data.lab3003_cf01_cycle?.docked_start&&!data.tr01_lap.autoplay){
      await page.locator('button[data-stop="'+data.tr01_lap.stop_id+'"]').click();
      await page.locator('#walkthrough-lap-play').click();
    }
    // Geometry-checked room doors and fridge must remain directly usable.
    if(hasLap){
      const stationFirst=Boolean(data.lab3003_cf01_cycle?.docked_start);
      const phase=()=>page.evaluate(stationFirst=>{
        const view=window.__buildingWalkthrough;
        const station=view.lab3003CF01,lap=view.tr01Lap;
        const stationPlaying=stationFirst&&station?.state!=='completed';
        const track=stationPlaying?station:lap;
        return {state:track?.state,phase:stationPlaying?'CF01':'TR01',time_s:track?.time_s,
          elapsed_s:lap.time_s+(stationFirst?station.time_s:0),isolated:view.isolated};
      },stationFirst);
      await page.waitForFunction(stationFirst=>{
        const view=window.__buildingWalkthrough;
        return (stationFirst?view.lab3003CF01:view.tr01Lap)?.state==='playing';
      },stationFirst,{timeout:120000});
      const before=await phase();
      const doors=Object.keys(data.tr01_lap.fixture_states).filter(id=>objects.get(id)?.mechanism==='room_door');
      assert.deepEqual(doors.sort(),['OG3.D3_003A.Door','OG3.D3_003B.Door']);
      const checked=[];
      for(const id of [fridge,...doors]){
        const proof=data.interactive_lab_door_checks[id];
        assert(Object.values(proof.lower_bounds_mm).every(mm=>mm>=data.tr01_lap.minimum_clearance_mm));
        const first=id===fridge?'open':'closed',second=first==='closed'?'open':'closed';
        await operate(id,first);
        const reached=await phase();assert.equal(reached.state,'playing',id+': lab keeps moving');
        const fleet=await page.evaluate(id=>{const f=window.__buildingFleet;return f?{
          route:f.snapshot.room_route_object_ids.includes(id),frozen:f.frozen}:null;},id);
        if(first==='closed'&&fleet?.route)assert.equal(fleet.frozen,true,id+': the fleet observes its closed route door');
        await operate(id,second,{key:true});
        const restored=await phase();assert.equal(restored.state,'playing',id+': articulation while in motion');
        assert.equal(restored.isolated,false,'Operate from the normal building view');
        checked.push({id,first,second,reached,restored,fleet});
      }
      const after=await phase();assert(after.elapsed_s>before.elapsed_s,'The laboratory advances across the actual inputs');
      report.active_lab_doors={before,after,checked};
    }
    if(hasLap){
      if(data.lab_protocol){
        await orders.click();
        await panel.getByRole('button',{name:'Protokoll abbrechen'}).click();
        await panel.getByText(data.lab_protocol.label+' · Abgebrochen',{exact:true}).waitFor();
        await panel.getByRole('button',{name:'Schließen'}).click();
      }else if(data.lab3003_cf01_cycle?.docked_start){
        await page.waitForFunction(()=>window.__buildingWalkthrough.tr01Lap?.state==='docked',null,{timeout:480000});
      }else{
        await page.locator('button[data-stop="'+data.tr01_lap.stop_id+'"]').click();
        const reset=page.locator('#walkthrough-lap-reset');
        if(await reset.isEnabled())await reset.click();
      }
    }
    // Exercise the actual command dispatcher in the rendered page for every
    // manually operated door, including furniture leaves outside Lab 3.003.
    const doorEvidence=await page.evaluate(()=>{
      const view=window.__buildingWalkthrough;
      const source=JSON.parse(document.querySelector('#walkthrough-data').textContent);
      const doors=source.objects.filter(o=>o.mechanism==='room_door'||o.joint.type==='revolute'&&
        (/Door|Flap/.test(o.joint.id)||o.asset==='fridge_4c'||o.asset==='freezer_minus20'));
      const allDoorBodies=new Set(doors.flatMap(o=>o.moving_body_ids));
      const physicalLeaves=source.scenes.building.groups.filter(g=>
        ['hinged_cabinet_door','outer_door'].includes(g.role)||/^concept_open_.*_room_door$/.test(g.role));
      for(const g of physicalLeaves)if(!allDoorBodies.has(g.id))throw Error('Unbound native door: '+g.id);
      const before=new Map(view.objects.map(o=>[o.id,o]));
      for(const [action,target] of [['open','open'],['close','closed']]){
        for(const door of doors){
          const result=view.command(door.id,action);
          if(!['accepted','already_in_state'].includes(result.status))throw Error(door.id+' '+action+' '+result.status);
        }
        const states=new Map(view.objects.map(o=>[o.id,o]));
        for(const door of doors){
          const s=states.get(door.id);
          if(s.state!==target||s.joint_value!==door.states[target]||
            !door.moving_body_ids.every(id=>s.body_angles_deg[id]===door.states[target]))
            throw Error('Incomplete native door motion: '+door.id+' '+target);
        }
      }
      for(const door of doors)if(before.get(door.id).state==='open')view.command(door.id,'open');
      return {doors:doors.map(o=>o.id),native_leaf_count:physicalLeaves.length,
        room_count:doors.filter(o=>o.mechanism==='room_door').length,
        lift_leaf_count:source.objects.filter(o=>o.mechanism==='lift_door').length};
    });
    report.manual_door_cycles=doorEvidence;

    async function lookAt(target){
      const camera=await page.evaluate(()=>window.__buildingWalkthrough.camera),d=target.map((v,i)=>v-camera.eye_mm[i]);
      const turn=Math.atan2(Math.sin(Math.atan2(d[1],d[0])-camera.yaw_rad),Math.cos(Math.atan2(d[1],d[0])-camera.yaw_rad));
      const dx=-turn/data.settings.look_sensitivity,
        dy=-(Math.atan2(d[2],Math.hypot(d[0],d[1]))-camera.pitch_rad)/data.settings.look_sensitivity;
      if(Math.hypot(dx,dy)<.05)return;
      const box=await page.locator('#walkthrough-canvas').boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2;
      const steps=Math.max(1,Math.ceil(Math.abs(dx)/(box.width*.25)),Math.ceil(Math.abs(dy)/(box.height*.25)));
      for(let i=0;i<steps;i++){
        await page.mouse.move(x,y);await page.mouse.down();
        if(Math.hypot(dx/steps,dy/steps)<8)await page.mouse.move(x+12,y,{steps:2});
        await page.mouse.move(x+dx/steps,y+dy/steps,{steps:4});await page.mouse.up();
      }
    }
    async function operate(id,expected,{status='accepted',key=false}={}){
      const object=objects.get(id);
      if(id.startsWith('Kitchen3008.'))await page.evaluate(()=>window.__buildingWalkthrough.viewStop('kitchen3008'));
      else await page.evaluate(id=>window.__buildingWalkthrough.viewObject(id),id);
      const groups=object.moving_body_ids.map(id=>native.get(id));
      const handles=groups.filter(group=>/handle|grip/i.test(group.role+' '+group.id));
      let interaction;
      for(const group of [...handles,...groups.filter(group=>!handles.includes(group))]){
        const snapshot=await state(id),world=point(centre(group),snapshot.model_matrix).map(v=>v*1000);
        const project=()=>page.evaluate(world=>{
          const p=window.__buildingWalkthrough.projectPoint(world),canvas=document.querySelector('#walkthrough-canvas'),r=canvas.getBoundingClientRect();
          return {x:r.left+p.x*r.width/canvas.width,y:r.top+p.y*r.height/canvas.height,visible:p.visible};
        },world);
        let pixel=await project();
        if(key||!pixel.visible){await lookAt(world);pixel=await project();}
        if(!pixel.visible)continue;
        if(key){await page.locator('#walkthrough-canvas').focus();await page.keyboard.press('Space');}
        else await page.mouse.click(pixel.x,pixel.y);
        interaction=await page.evaluate(()=>window.__buildingWalkthrough.lastInteraction);
        if(interaction?.id===id&&interaction.status===status)break;
        assert(interaction?.status!=='accepted',id+': a candidate must not operate another object');
      }
      if(interaction?.id!==id||interaction.status!==status){
        // The public Space action also selects an open door at its closed
        // aperture. It still uses the native picker, reach and occlusion rules.
        const reference=jointMatrix(object.joint,object.states.closed,object.states[object.reference_state]);
        await lookAt(point(centre(groups[0]),reference).map(v=>v*1000));
        await page.locator('#walkthrough-canvas').focus();await page.keyboard.press('Space');
        interaction=await page.evaluate(()=>window.__buildingWalkthrough.lastInteraction);
      }
      assert.equal(interaction?.id,id,id+': public input selects its native surface');
      assert.equal(interaction.status,status,id+': public command result');
      await settled(id,expected);verifyPose(id,await state(id),expected);
      report.public_interactions.push({id,expected,input:key?'Space':'pointer or aperture Space',...interaction});return interaction;
    }
    async function cycle(id){
      const before=await state(id);verifyPose(id,before,'closed');
      await operate(id,'open');const open=await state(id);
      const movement=Object.fromEntries(objects.get(id).moving_body_ids.map(body=>{
        const p=centre(native.get(body)),a=point(p,before.model_matrix),b=point(p,open.model_matrix);
        const distance=Math.hypot(...a.map((v,i)=>v-b[i]))*1000;
        assert(distance>1,body+': native component moves with the opened joint');return [body,distance];
      }));
      await page.screenshot({path:path.join(output,'cold-storage-'+id.replaceAll('.','-')+'-open.png')});
      await operate(id,'closed');const after=await state(id);
      assert.deepEqual(after.model_matrix,before.model_matrix,id+': closed geometry is restored exactly');
      report.geometry_cycles.push({id,moving_body_centres_displacement_mm:movement});
    }
    await cycle(fridge);
    const drawer=drawers[3];
    // A closed outer door correctly hides its drawer from public picking.
    // Probe only rejected commands through the diagnostic API; every accepted
    // opening/closure below still comes from actual public input.
    const blockedDrawer=await page.evaluate(id=>window.__buildingWalkthrough.command(id,'open'),drawer);
    assert.equal(blockedDrawer.status,'rejected_interlock');
    assert.deepEqual(blockedDrawer.blockers,[freezer],'Closed outer door blocks drawer extension');
    verifyPose(drawer,await state(drawer),'closed');report.guard_probes.push(blockedDrawer);
    await operate(freezer,'open');await operate(drawer,'open');
    const blockedDoor=await page.evaluate(id=>window.__buildingWalkthrough.command(id,'close'),freezer);
    assert.equal(blockedDoor.status,'rejected_interlock');
    assert.deepEqual(blockedDoor.blockers,[drawer],'Extended drawer blocks freezer closure');
    verifyPose(freezer,await state(freezer),'open');report.guard_probes.push(blockedDoor);
    await operate(drawer,'closed');await operate(freezer,'closed');
    await cycle(freezer);
    for(const id of kitchens)await cycle(id);
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.evaluate(id=>{
      const capture={active:true,samples:[]};window.__coldStorageMotion=capture;
      function sample(){
        const object=window.__buildingWalkthrough.objects.find(object=>object.id===id);
        capture.samples.push({frame:window.__buildingWalkthrough.frames,state:object.state,value:object.joint_value});
        if(capture.active)requestAnimationFrame(sample);
      }
      requestAnimationFrame(sample);
    },fridge);
    await cycle(fridge);
    const samples=await page.evaluate(()=>{window.__coldStorageMotion.active=false;return window.__coldStorageMotion.samples;});
    const maximum=objects.get(fridge).states.open;
    for(const phase of ['opening','closing']){
      const values=samples.filter(sample=>sample.state===phase).map(sample=>sample.value);
      assert(values.some(value=>value>0&&value<maximum),fridge+': actual rendered intermediate '+phase+' pose');
      assert(values.every((value,i)=>value>=0&&value<=maximum&&(!i||(phase==='opening'?value>=values[i-1]:value<=values[i-1]))),
        fridge+': bounded monotone '+phase+' motion');
    }
    report.timed_fridge_motion=samples;
    for(const id of coldIds)verifyPose(id,await state(id),'closed');
    assert.deepEqual(report.errors,[]);report.passed=true;
  }catch(error){
    report.failure={message:error.message,stack:error.stack};
    if(page){
      report.failure.viewer=await page.evaluate(()=>({camera:window.__buildingWalkthrough?.camera,
        lastInteraction:window.__buildingWalkthrough?.lastInteraction,objects:window.__buildingWalkthrough?.objects})).catch(()=>null);
      await page.screenshot({path:path.join(output,'cold-storage-failure.png'),fullPage:true}).catch(()=>{});
    }
    throw error;
  }finally{
    await browser.close();fs.writeFileSync(path.join(output,'cold-storage-browser-report.json'),JSON.stringify(report,null,2)+'\n');
  }
  console.log(JSON.stringify(report,null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
