/* One journaled replay in the building's existing WebGL scene. */
const WalkthroughL01Protocol = (() => {
  'use strict';
  // The workcell uses row-major matrices in mm, the renderer column-major m.
  function model(rows) {
    return Float32Array.from({length:16}, (_, k) => rows[k%4][k>>2] / (k>=12 && k<15 ? 1000 : 1));
  }

  function create(data, {sources,objectStates,bodyOwners,multiply,objectMatrix,requestRender,
                         stageNode,canvas,projectPoint,fov,showLab,camera,leave}) {
    const {protocol,binding,fleet,door_intervals_s:doors}=data;
    const player=WalkthroughL01Fleet.create(data);
    const duration=player.duration_s;
    const marks=protocol.steps.map(row=>protocol.checkpoints_s[row.id]);
    if(marks.at(-1)!==duration || marks.some((t,i)=>!Number.isFinite(t)||t<=(marks[i-1]??0)) ||
       Object.entries(protocol.source_files_sha256).some(([path,pin])=>sources[path]!==pin))
      throw Error('Inconsistent L01 protocol, program clock or journal sources.');
    const room=model(binding.room_to_world);
    const world=([x,y,z])=>binding.room_to_world.slice(0,3).map(r=>x*r[0]+y*r[1]+z*r[2]+r[3]);
    const additions=[...Object.keys(binding.bodies),...binding.static_body_ids];
    const coverKinds=new Map([[8,0],[228,1],[248,2]]);
    const originals=new Map(),placed=new Map();
    const matrices=new Map(), vehicleKinds=new Set(Object.values(binding.bodies));
    let run=null, state=null, focus=null;
    for(const [id,kind] of Object.entries(binding.bodies)){
      const key='building:'+id;
      if(bodyOwners.has(key))throw Error('Multiple L01 body owners: '+id);
      bodyOwners.set(key,{config:{id,mechanism:'l01_fleet'},matrix:()=>matrices.get(kind)});
    }
    for(const [id,offset] of Object.entries(binding.device_transforms)){
      const key='building:'+id, original=bodyOwners.get(key), delta=model(offset);
      originals.set(key,original);
      placed.set(key,{config:original?.config||{id,mechanism:'l01_fixture'},
        matrix:closed=>original?multiply(delta,objectMatrix(original,closed)):delta});
    }
    function sample(time) {
      state=player.sample(time);
      for(const kind of vehicleKinds){
        const pose=state.matrices[kind];
        if(!pose)throw Error('Missing L01 pose for group '+kind);
        matrices.set(kind,multiply(room,model(pose)));
      }
    }

    const controls=createControls(stageNode,data,chooseView,()=>run?.complete?leave():toggle(),objectStates);
    const occupied=id=>{const door=objectStates.get(id);return door.transition||door.state!=='closed';};
    const free=(id,t)=>doors[id]?.every(([a,b])=>t<a||t>b);
    let occupiedLastFrame=new Set();
    const playing=()=>Boolean(run&&!document.hidden&&!run.paused&&!run.pending&&!run.error&&!run.complete);
    function start(orderId,save){
      if(!showLab())throw Error('Bitte zuerst den Aufzug verlassen.');
      for(const [key,owner] of placed)bodyOwners.set(key,owner);
      run={orderId,save,index:0,anchor:null,paused:false,pending:false,complete:false,error:'',blocked:null};
      occupiedLastFrame.clear();
      focus=-1;
      sample(0);
      requestRender();
    }
    function reset(){
      if(!run)return;
      for(const [key,owner] of originals){
        if(owner)bodyOwners.set(key,owner);
        else bodyOwners.delete(key);
      }
      run=state=focus=null;
      controls.hide();
      requestRender();
    }
    function chooseView(index){
      if(run&&showLab()){focus=index;requestRender();}
    }
    function toggle(){
      if(!run||run.pending||run.error||run.complete||run.blocked&&occupied(run.blocked))return;
      run.blocked=null;
      run.paused=!run.paused;
      run.anchor=null;
      requestRender();
    }
    async function confirm(current) {
      current.pending=true;
      const step=protocol.steps[current.index].id;
      try{
        // Read back the handoffs before acknowledging this aggregate milestone.
        const evidence={};
        for(const [i,mission] of fleet.missions.entries()){
          const id=mission.id;
          const direction=step==='load'?'load':'unload';
          const job=fleet.jobs.find(j=>j.vehicle===id&&j.direction===direction);
          if(step==='arrive'){
            if(fleet.tracks[i].arrival_s>state.time_s)throw Error(id+' hat das Ziel noch nicht erreicht.');
            evidence[id]=job.station;
          }else{
            const owner=state.owners[i];
            if(job.end_s>state.time_s || (step==='load'?owner.type!=='car'||!state.covers[i]:
                owner.type!=='bench'||owner.station!==job.station||state.vehicles[i].mode!=='arrived'))
              throw Error('Übergabe von '+id+' nicht bestätigt.');
            evidence[id]={cargo_id:fleet.cargo_ids[id],station:job.station};
          }
        }
        await current.save({order_id:current.orderId,request_id:'Protocol.'+crypto.randomUUID(),step,evidence});
        current.complete=++current.index===marks.length;
      }catch(error){current.error=error.message||'Bestätigung fehlt';}
      finally{
        current.pending=false;
        current.anchor=null;
        if(current===run)requestRender();
      }
    }
    function advance(now){
      if(!playing())return false;
      const elapsed=Math.max(0,now-(run.anchor??now))/1000;
      run.anchor=now;
      let next=Math.min(marks[run.index],state.time_s+elapsed);
      // A late frame must never jump an occupied door interval.
      const current=new Set();
      for(const [id,spans] of Object.entries(doors)){
        if(!spans.length)continue;
        if(occupied(id))current.add(id);
        else if(!occupiedLastFrame.has(id))continue;
        for(const [a,b] of spans){
          if(state.time_s>b||next<a)continue;
          next=Math.max(state.time_s,a-1e-6);
          run.paused=true;run.blocked=id;
          break;
        }
      }
      occupiedLastFrame=current;
      sample(next);
      if(next===marks[run.index])confirm(run);
      return true;
    }

    function follow(){
      // Frame the fleet's actual path and stations, including space for the controls.
      const aspect=canvas.width/canvas.height;
      let target,position;
      if(focus===-1){
        const {centre,span}=controls.extent;
        const height=Math.max(span[0]/aspect,span[1])*.63/Math.tan(fov/2);
        target=[centre[0],centre[1]-300,600];
        position=[target[0],target[1]-height*.46,target[2]+height];
      }else{
        const [x,y]=state.poses[focus];
        // Ease the camera into a side view across the dock. The arm base
        // otherwise hides the gripper when looking from the entrance.
        const job=state.activeJobs.find(row=>row.vehicle===fleet.missions[focus].id);
        const base=job?data.actors[job.actor].base:null;
        const ramp=job?Math.min(1,(state.time_s-job.start_s)/5,(job.end_s-state.time_s)/5):0;
        const weight=ramp*ramp*(3-2*ramp),side=base&&base[0][3]>x?-1:1;
        const extent=Math.max(1,1/aspect);
        const angle=weight*2.35;
        target=[x+(base?base[0][3]-x:0)*.55*weight,y,700+weight*210];
        position=[x+side*Math.sin(angle)*extent*760,
          Math.max(100-protocol.display_offset_mm[1],y-Math.cos(angle)*extent*760),
          target[2]+extent*(1130-480*weight)];
      }
      const a=world(position),b=world(target),d=b.map((value,i)=>value-a[i]);
      camera(a.map(v=>v/1000),Math.atan2(d[1],d[0]),Math.atan2(d[2],Math.hypot(d[0],d[1])));
    }
    function render(visible,onLevel){
      if(!run||!visible){controls.hide();return;}
      if(focus!==null)follow();
      controls.update(run,state,focus,onLevel&&focus===-1?
        state.poses.map(([x,y])=>projectPoint(world([x,y,1350]))):[]);
    }
    return {
      start,reset,advance,render,
      get active(){return Boolean(run);},
      get complete(){return run?.complete;},
      get playing(){return playing();},
      get orderId(){return run?.orderId;},
      get omitted(){return run?binding.replaced_body_ids:additions;},
      freeCamera(){focus=null;},
      visibilityChanged(){if(run)run.anchor=null;},
      freeAtStart:id=>free(id,0),
      allows:(id,target)=>target==='closed'||free(id,state.time_s),
      hidden(id){
        const kind=binding.bodies[id],index=coverKinds.get(kind);
        if(kind===300)return state.person[0]+data.traffic.settings.person.radius_mm>binding.person_limit_x_mm;
        return index!==undefined&&!state.covers[index];
      },
      get snapshot(){
        if(!run)return null;
        return structuredClone({order_id:run.orderId,time_s:state.time_s,duration_s:duration,playback_rate:1,
          playing:playing(),pending:run.pending,complete:run.complete,error:run.error,blocked_by:run.blocked,
          focus,poses:state.poses,owners:state.owners,covers:state.covers,vehicles:state.vehicles,
          active_jobs:state.activeJobs,joints:state.joints,step:protocol.steps[run.index]?.id});
      }
    };
  }

  function createControls(stage,data,chooseView,toggle,objects){
    const panel=stage.querySelector('.l01-controls'),views=panel.querySelector('.l01-views');
    const status=panel.querySelector('[role=status]'),clock=panel.querySelector('output');
    const progress=panel.querySelector('progress'),pause=panel.querySelector('header button');
    const overview=views.querySelector('button');
    const {fleet,binding}=data;
    progress.max=fleet.duration_s;
    pause.addEventListener('click',toggle);
    overview.addEventListener('click',()=>chooseView(-1));
    const cars=fleet.missions.map(({id,from,to},i)=>{
      const button=document.createElement('button'),detail=document.createElement('small');
      const tag=document.createElement('button');
      for(const node of [tag,button]){
        node.type='button';
        node.style.setProperty('--vehicle',binding.vehicle_colors[id]);
        node.textContent=id;
        node.title=id+' · '+from+' → '+to;
        node.addEventListener('click',()=>chooseView(i));
      }
      button.className='l01-vehicle';button.append(detail);views.append(button);
      tag.className='l01-tag';tag.hidden=true;stage.append(tag);
      return {button,detail,tag};
    });
    const points=[...data.traffic.trajectories.flatMap(t=>t.points.map(p=>p[1])),
                  ...fleet.jobs.flatMap(job=>[job.box.min,job.box.max])];
    const axes=[0,1].map(i=>points.map(point=>point[i]));
    const extent={centre:axes.map(axis=>(Math.min(...axis)+Math.max(...axis))/2),
                  span:axes.map(axis=>Math.max(...axis)-Math.min(...axis))};
    const labels={docking:'Andocken',departing:'Abfahrt',loading:'Beladen',unloading:'Entladen',
      braking:'Bremsen',waiting:'Warten',retreating:'Rückzug',rerouted:'Umfahrung',arrived:'Abgelegt',
      confirmation:'Übergabe'};
    const seconds=n=>n.toFixed(2).replace('.',',');
    function text(node,value){if(node.textContent!==value)node.textContent=value;}
    function update(run,state,focus,projected){
      panel.hidden=false;
      const obstruction=run.blocked&&objects.get(run.blocked);
      const blocked=obstruction&&(obstruction.transition||obstruction.state!=='closed');
      const count=fleet.jobs.filter(job=>job.end_s<=state.time_s).length;
      text(status,run.error|| (blocked?'Bitte schließen · '+obstruction.config.label:
        run.complete?'Auftrag abgeschlossen':run.pending?'Bestätigung ausstehend':
        (run.paused?'Pause · ':'')+count+' / '+fleet.jobs.length+' Übergaben'));
      status.title=run.orderId+(obstruction?' · '+run.blocked:'');
      text(clock,'1× · '+seconds(state.time_s)+' / '+seconds(fleet.duration_s)+' s');
      progress.value=state.time_s;
      text(pause,run.complete?'Zum Labor':run.paused?'Fortsetzen':'Pause');
      pause.disabled=Boolean(run.error||run.pending||blocked);
      overview.setAttribute('aria-pressed',String(focus===-1));
      cars.forEach(({button,detail,tag},i)=>{
        button.setAttribute('aria-pressed',String(focus===i));
        const phase=state.vehiclePhases[i],mode=state.vehicles[i].mode;
        text(detail,(labels[mode]||'Fahrt')+' · '+phase.station);
        const point=projected[i];
        tag.hidden=!point?.visible;
        if(!tag.hidden){
          tag.style.left=100*point.x/stage.querySelector('canvas').width+'%';
          tag.style.top=100*point.y/stage.querySelector('canvas').height+'%';
        }
      });
    }
    function hide(){panel.hidden=true;for(const car of cars)car.tag.hidden=true;}
    return {extent,update,hide};
  }
  return {create};
})();
