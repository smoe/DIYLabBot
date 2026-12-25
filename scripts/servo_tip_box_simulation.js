/* Synthetic TB01 controller, separate plant and modeled Ethernet transport. */
(function(global){
  'use strict';
  const Motion=typeof module!=='undefined'&&module.exports?require('./templates/quintic_motion.js'):global.CF01Motion;
  const clone=x=>JSON.parse(JSON.stringify(x));
  class Device{
    constructor(data){this.data=data;this.clock=0;this.bootCount=0;this.power=true;this.boot(false);}
    boot(recovery){this.bootId='TB01-sim-'+(++this.bootCount);this.sequence=0;this.history=new Map();this.active=null;
      this.motor=false;this.commandAngle=null;this.fault=recovery?'power_recovery':null;this.phase='initializing';
      this.known=null;this.endpoint=null;this.sensorKey='';this.stableSince=this.clock;this.sensors={};this.lastFeedbackAt=-Infinity;}
    powerChange(on){this.power=on;if(on)this.boot(true);else{this.motor=false;this.active=null;this.known=null;this.phase='power_off';this.commandAngle=null;}}
    fail(reason){if(this.active){Object.assign(this.history.get(this.active.id),{phase:'failed',reason});this.active=null;}
      this.fault=reason;this.motor=false;this.phase='fault';this.known=null;}
    receive(r){
      if(!this.power)return null;
      if(!r||!['open','close','acknowledge'].includes(r.action)||typeof r.id!=='string'||!r.id||r.id.length>64||
        !Number.isSafeInteger(r.seq)||r.seq<1||!Number.isFinite(r.deadline_s))return {phase:'rejected',reason:'invalid_request'};
      if(r.boot_id!==this.bootId)return {id:r.id,phase:'rejected',reason:'stale_boot'};
      const old=this.history.get(r.id);
      if(old)return old.action===r.action&&old.seq===r.seq?clone(old):{id:r.id,phase:'rejected',reason:'id_conflict'};
      if(r.seq!==this.sequence+1)return {id:r.id,phase:'rejected',reason:r.seq<=this.sequence?'stale_sequence':'sequence_gap'};
      this.sequence=r.seq;
      const result={id:r.id,seq:r.seq,action:r.action,phase:'rejected',reason:null};
      const reject=reason=>{result.reason=reason;return clone(result);};
      this.history.set(r.id,result);
      while(this.history.size>this.data.profile.controller.history_limit)this.history.delete(this.history.keys().next().value);
      if(r.deadline_s<this.clock)return reject('expired');
      if(this.active)return reject('busy');
      const s=this.sensors;
      if(!s.present||!s.retained)return reject('cassette_not_retained');
      if(!s.feedback_valid)return reject(s.feedback_error||'feedback_missing');
      if(r.action==='acknowledge'){
        if(!this.endpoint||this.lastFeedbackAt-this.stableSince<this.data.profile.controller.sensor_debounce_s)return reject('reference_required');
        this.fault=null;this.known=this.endpoint;this.phase='ready';result.phase='completed';return clone(result);
      }
      if(this.fault)return reject('fault_requires_acknowledgment');
      if(this.phase!=='ready'||!this.known)return reject('reference_required');
      if(r.action==='close'&&!s.clear)return reject('workspace_occupied');
      const target=r.action==='open'?'open':'closed';
      if(this.known===target){result.phase='completed';return clone(result);}
      this.motor=true;this.phase=r.action==='open'?'opening':'closing';
      this.active={id:r.id,start:this.clock,target,curve:new Motion.Curve(this.data.motion_points)};
      this.commandAngle=target==='open'?0:this.data.parameters.lidOpen;
      result.phase='accepted';return clone(result);
    }
    tick(time,sensors){
      this.clock=time;if(!this.power)return;
      const f=sensors.feedback,p=this.data.profile.feedback,angle=f?.angle_deg,at=f?.sampled_at_s;
      let error=null;
      if(!f)error='feedback_missing';
      else if(!Number.isFinite(angle)||!Number.isFinite(at)||at>time+1e-8||at<this.lastFeedbackAt-1e-8||
        angle < -p.range_margin_deg || angle > this.data.parameters.lidOpen+p.range_margin_deg)error='feedback_invalid';
      else if(time-at>p.stale_after_s+1e-8)error='feedback_stale';
      if(!error)this.lastFeedbackAt=at;
      const tolerance=this.data.profile.controller.sensor_tolerance_deg;
      const coupled=sensors.present&&sensors.retained;
      this.sensors={...clone(sensors),feedback_valid:!error,feedback_error:error,
        closed:!error&&coupled&&Math.abs(angle)<=tolerance,
        open:!error&&coupled&&Math.abs(angle-this.data.parameters.lidOpen)<=tolerance};
      sensors=this.sensors;
      // Only advancing measurement timestamps count toward endpoint confirmation.
      const key=JSON.stringify([sensors.closed,sensors.open,sensors.present,sensors.retained,error]);
      if(key!==this.sensorKey){this.sensorKey=key;this.stableSince=error?time:at;this.known=null;}
      this.endpoint=sensors.closed&&!sensors.open?'closed':sensors.open&&!sensors.closed?'open':null;
      const stable=!error&&at-this.stableSince>=this.data.profile.controller.sensor_debounce_s;
      if(!sensors.present||!sensors.retained){if(this.active)this.fail('cassette_lost');else{this.motor=false;this.known=null;this.phase='detached';}return;}
      if(error){this.fail(error);return;}
      if(this.active){
        const a=this.active,elapsed=time-a.start;
        if(a.target==='closed'&&!sensors.clear){this.fail('workspace_occupied');return;}
        const q=a.curve.at(Math.min(elapsed,this.data.motion_duration_s)).p[0]*180/Math.PI;
        this.commandAngle=a.target==='open'?q:this.data.parameters.lidOpen-q;
        if(at>=a.start+this.data.motion_duration_s&&stable&&this.endpoint===a.target){
          this.known=a.target;this.phase='ready';Object.assign(this.history.get(a.id),{phase:'completed',reason:null});this.active=null;
        }else if(elapsed>this.data.profile.controller.motion_timeout_s)this.fail('position_timeout');
      }else if(stable){
        if(!this.endpoint){this.known=null;this.phase='reference_required';}
        else if(!this.fault){this.known=this.endpoint;this.phase='ready';}
        else this.phase='fault';
      }
    }
    status(){return {boot_id:this.bootId,seq:this.sequence,time_s:this.clock,phase:this.phase,lid_state:this.active?null:this.known,
      fault:this.fault,motor_enabled:this.motor,sensors:clone(this.sensors),
      lid_observation:'inferred_from_retained_intact_coupling',
      last_command:clone([...this.history.values()].at(-1)||null)};}
  }
  class Simulation{
    constructor(data){
      this.data=data;this.time=0;this.device=new Device(data);this.angle=0;this.servoAngle=0;this.slide=0;this.release=0;
      this.power=true;this.link=true;this.clear=true;this.blocked=false;this.sensorFault='none';this.manual=null;this.cassettePermit=true;
      this.feedback=null;this.feedbackAt=0;this.couplingBroken=false;
      this.queue=[];this.serial=0;this.client={status:this.device.status(),seq:0,sync:false,response:null};this.events=[];this.pollAt=0;
    }
    event(kind,detail){this.events.push({time_s:this.time,kind,detail});if(this.events.length>12)this.events.shift();}
    setPower(on){on=!!on;if(on===this.power)return;this.power=on;this.device.powerChange(on);this.queue=[];this.feedback=null;this.feedbackAt=this.time;
      this.client.sync=true;this.client.status=null;this.event('power',on?'restored':'lost');}
    setLink(on){on=!!on;if(on===this.link)return;this.link=on;this.queue=[];this.client.sync=true;this.client.status=null;this.event('link',on?'restored':'lost');}
    send(action){
      if(!this.link||!this.power){this.client.response={phase:'rejected',reason:'offline'};return null;}
      if(this.client.sync||!this.client.status){this.client.response={phase:'rejected',reason:'synchronizing'};return null;}
      const r={boot_id:this.client.status.boot_id,seq:++this.client.seq,id:'sim-'+(++this.serial),action,
        deadline_s:this.client.status.time_s+this.data.profile.network.request_validity_s};
      this.queue.push({at:this.time+this.data.profile.network.one_way_latency_s,kind:'command',request:r});
      this.event('request',action);return clone(r);
    }
    operatorCassette(){
      if(this.manual||this.device.active||Math.abs(this.angle)>1e-8||Math.abs(this.servoAngle)>1e-8)throw new Error('Deckel zuerst vollständig schließen.');
      this.device.motor=false;this.cassettePermit=false;this.manual={start:this.time,attach:this.slide>0};this.device.tick(this.time,this.sensors());
      this.event('operator',this.manual.attach?'attach':'remove');
    }
    sensors(){
      return {feedback:this.sensorFault==='missing'?null:clone(this.feedback),
        present:this.slide<.01,retained:this.cassettePermit&&this.release<.01,clear:this.clear};
    }
    tick(dt){
      this.time+=dt;
      if(this.manual){
        const a=this.manual,t=this.time-a.start;
        const ease=(x,d)=>new Motion.Curve([{time_s:0,p:[0],v:[0],a:[0]},{time_s:d,p:[1],v:[0],a:[0]}],['p','v','a']).at(Math.max(0,Math.min(d,x))).p[0];
        if(!a.attach){this.release=this.data.parameters.releaseTravel*ease(t,.2);this.slide=this.data.parameters.detachTravel*ease(t-.2,.35);}
        else{this.slide=this.data.parameters.detachTravel*(1-ease(t,.35));this.release=this.data.parameters.releaseTravel*(1-ease(t-.35,.2));}
        if(t>=.55){this.slide=a.attach?0:this.data.parameters.detachTravel;this.release=a.attach?0:this.data.parameters.releaseTravel;this.cassettePermit=a.attach;this.manual=null;}
      }
      if(this.power&&this.device.motor&&!this.blocked&&!this.manual&&this.slide===0&&this.release===0&&this.device.commandAngle!==null){
        this.servoAngle=this.device.commandAngle;
        if(!this.couplingBroken)this.angle=this.servoAngle;
      }
      if(this.power&&this.time+1e-10>=this.feedbackAt&&this.sensorFault!=='stale'){
        const f=this.data.profile.feedback;
        this.feedback={angle_deg:this.sensorFault==='invalid'?this.data.parameters.lidOpen+f.range_margin_deg+1:
          Math.round(this.servoAngle/f.resolution_deg)*f.resolution_deg,sampled_at_s:this.time};
        this.feedbackAt=this.time+f.sample_period_s;
      }
      this.device.tick(this.time,this.sensors());
      if(this.link&&this.power){
        if(this.time>=this.pollAt){this.queue.push({at:this.time+this.data.profile.network.one_way_latency_s,kind:'poll'});this.pollAt=this.time+.1;}
        const due=this.queue.filter(m=>m.at<=this.time);this.queue=this.queue.filter(m=>m.at>this.time);
        for(const m of due){
          if(m.kind==='command'){const result=this.device.receive(m.request);this.queue.push({at:this.time+this.data.profile.network.one_way_latency_s,kind:'reply',result});}
          else if(m.kind==='reply'){this.client.response=m.result;this.event('reply',m.result.reason||m.result.phase);}
          else{const status=this.device.status();if(this.client.sync||this.client.status?.boot_id!==status.boot_id)this.client.seq=status.seq;
            this.client.status=status;this.client.sync=false;}
        }
      }
    }
    advance(dt){if(!Number.isFinite(dt)||dt<0)throw new Error('Finite nonnegative elapsed time required');
      const step=this.data.profile.controller.tick_s;while(dt>1e-10){const h=Math.min(step,dt);this.tick(h);dt-=h;}return this;}
    joints(){return {LidHinge:this.angle,ServoOutput:this.servoAngle,CassetteSlide:this.slide,ReleaseScrew:this.release};}
  }
  const api={Device,Simulation};if(typeof module!=='undefined'&&module.exports)module.exports=api;global.TB01Simulation=api;
})(typeof globalThis!=='undefined'?globalThis:this);
