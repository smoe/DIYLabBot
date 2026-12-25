/* Native-mesh TB01 view. Geometry and joint frames are supplied by the compiler. */
(function(global){
  'use strict';
  const identity=()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
  function multiply(a,b){const r=new Array(16).fill(0);for(let c=0;c<4;c++)for(let i=0;i<4;i++)for(let k=0;k<4;k++)r[c*4+i]+=a[k*4+i]*b[c*4+k];return r;}
  const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),sub=(a,b)=>a.map((v,i)=>v-b[i]);
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const unit=a=>{const n=Math.hypot(...a);return a.map(v=>v/n);};
  const point=(m,p)=>[0,1,2].map(i=>m[i]*p[0]+m[4+i]*p[1]+m[8+i]*p[2]+m[12+i]);
  function matrices(joints,values){
    const result={Base:identity()};
    function get(id){if(result[id])return result[id];const j=joints.find(j=>j.child===id);if(!j)return identity();
      const m=identity(),v=values[j.id];
      if(j.type==='slider')j.axis.forEach((a,i)=>m[12+i]=a*v);
      else{const a=j.axis,c=Math.cos(v*Math.PI/180),s=Math.sin(v*Math.PI/180),o=j.origin;
        const skew=[[0,-a[2],a[1]],[a[2],0,-a[0]],[-a[1],a[0],0]];
        for(let i=0;i<3;i++){for(let k=0;k<3;k++)m[k*4+i]=(i===k?c:0)+(1-c)*a[i]*a[k]+s*skew[i][k];
          m[12+i]=o[i]-[0,1,2].reduce((r,k)=>r+m[k*4+i]*o[k],0);}}
      return result[id]=multiply(get(j.parent),m);
    }
    for(const j of joints)get(j.child);return result;
  }
  async function decode(text){
    const bytes=Uint8Array.from(atob(text),c=>c.charCodeAt(0));
    const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')).getReader();
    const decoder=new TextDecoder();let result='';
    while(true){const {value,done}=await reader.read();if(done)break;result+=decoder.decode(value,{stream:true});}
    return JSON.parse(result+decoder.decode());
  }
  class View{
    constructor(canvas,mesh,data){
      this.canvas=canvas;this.mesh=mesh;this.data=data;this.yaw=-2.15;this.pitch=.48;
      const gl=this.gl=canvas.getContext('webgl',{alpha:true,antialias:true,preserveDrawingBuffer:true});
      if(!gl)throw new Error('Diese Ansicht benötigt WebGL. Die Testbefehle bleiben bedienbar.');
      const shader=(type,text)=>{const s=gl.createShader(type);gl.shaderSource(s,text);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s;};
      const program=this.program=gl.createProgram();
      gl.attachShader(program,shader(gl.VERTEX_SHADER,'attribute vec3 p;attribute vec3 n;uniform mat4 model;uniform mat4 vp;varying vec3 normal;void main(){normal=mat3(model)*n;gl_Position=vp*model*vec4(p,1.);}'));
      gl.attachShader(program,shader(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 normal;uniform vec4 color;void main(){float l=.64+.36*abs(dot(normalize(normal),normalize(vec3(-.3,-.4,.9))));gl_FragColor=vec4(color.rgb*l,color.a);}'));
      gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(program));
      this.attrs=['p','n'].map(n=>gl.getAttribLocation(program,n));this.uniforms=Object.fromEntries(['model','vp','color'].map(n=>[n,gl.getUniformLocation(program,n)]));
      this.buffers=mesh.bodies.map(body=>{
        const vertices=[],normals=[];
        for(const face of body.faces){const pts=face.map(i=>body.vertices[i]),normal=unit(cross(sub(pts[1],pts[0]),sub(pts[2],pts[0])));
          for(const p of pts){vertices.push(...p);normals.push(...normal);}}
        const make=data=>{const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);return b;};
        return {body,p:make(vertices),n:make(normals),count:vertices.length/3};
      });
      this.transforms=matrices(data.joints,data.poses.closed);
    }
    camera(){
      const c=this.canvas,aspect=c.width/c.height,target=[10,50,this.data.parameters.height/2+32],d=370*Math.max(1,1/aspect);
      const eye=[target[0]+d*Math.cos(this.pitch)*Math.cos(this.yaw),target[1]+d*Math.cos(this.pitch)*Math.sin(this.yaw),target[2]+d*Math.sin(this.pitch)];
      const forward=unit(sub(target,eye)),right=unit(cross(forward,[0,0,1])),up=cross(right,forward);
      const z=forward.map(v=>-v),view=[right[0],up[0],z[0],0,right[1],up[1],z[1],0,right[2],up[2],z[2],0,-dot(right,eye),-dot(up,eye),-dot(z,eye),1];
      const f=1/Math.tan(.62/2),near=1,far=2000,projection=[f/aspect,0,0,0,0,f,0,0,0,0,(far+near)/(near-far),-1,0,0,2*far*near/(near-far),0];
      return {eye,forward,right,up,aspect,vp:multiply(projection,view)};
    }
    color(body){
      const css=getComputedStyle(this.canvas),tokens=['--viz-series-1','--viz-series-2','--foreground'];
      const key=tokens.map(t=>css.getPropertyValue(t)).join('|')+css.color+css.colorScheme;
      if(key!==this.paletteKey){
        const paint=document.createElement('canvas').getContext('2d');paint.canvas.width=paint.canvas.height=1;
        this.palette=tokens.map(t=>{const probe=document.createElement('span');probe.style.color=css.getPropertyValue(t).trim()||css.color;this.canvas.parentNode.append(probe);
          paint.clearRect(0,0,1,1);paint.fillStyle=getComputedStyle(probe).color;paint.fillRect(0,0,1,1);probe.remove();
          return [...paint.getImageData(0,0,1,1).data].slice(0,3).map(v=>v/255);});this.paletteKey=key;
      }
      return [...this.palette[body.component==='Base'?0:body.component==='Cassette'?1:2],body.id==='LidPlate'?.55:1];
    }
    draw(values){
      const gl=this.gl,c=this.canvas,rect=c.getBoundingClientRect(),ratio=Math.min(2,global.devicePixelRatio||1);
      const width=Math.round(rect.width*ratio),height=Math.round(rect.height*ratio);
      if(c.width!==width)c.width=width;if(c.height!==height)c.height=height;gl.viewport(0,0,c.width,c.height);
      gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.useProgram(this.program);
      this.transforms=matrices(this.data.joints,values);gl.uniformMatrix4fv(this.uniforms.vp,false,new Float32Array(this.camera().vp));
      const ordered=[...this.buffers].sort((a,b)=>(a.body.id==='LidPlate')-(b.body.id==='LidPlate'));
      for(const b of ordered){
        const alpha=b.body.id==='LidPlate';gl.depthMask(!alpha);if(alpha){gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);}else gl.disable(gl.BLEND);
        for(const [i,name]of ['p','n'].entries()){gl.bindBuffer(gl.ARRAY_BUFFER,b[name]);gl.enableVertexAttribArray(this.attrs[i]);gl.vertexAttribPointer(this.attrs[i],3,gl.FLOAT,false,0,0);}
        gl.uniformMatrix4fv(this.uniforms.model,false,new Float32Array(this.transforms[b.body.component]||identity()));
        gl.uniform4fv(this.uniforms.color,this.color(b.body));gl.drawArrays(gl.TRIANGLES,0,b.count);
      }
      gl.depthMask(true);
    }
    hit(x,y){
      const rect=this.canvas.getBoundingClientRect(),cam=this.camera(),nx=2*(x-rect.left)/rect.width-1,ny=1-2*(y-rect.top)/rect.height;
      const ray=unit(cam.forward.map((v,i)=>v+cam.right[i]*nx*cam.aspect*Math.tan(.62/2)+cam.up[i]*ny*Math.tan(.62/2)));
      let nearest=Infinity,result=null;
      for(const body of this.mesh.bodies){const m=this.transforms[body.component]||identity();
        for(const face of body.faces){const [a,b,c]=face.map(i=>point(m,body.vertices[i])),e1=sub(b,a),e2=sub(c,a),h=cross(ray,e2),det=dot(e1,h);
          if(Math.abs(det)<1e-8)continue;const s=sub(cam.eye,a),u=dot(s,h)/det;if(u<0||u>1)continue;
          const q=cross(s,e1),v=dot(ray,q)/det;if(v<0||u+v>1)continue;const t=dot(e2,q)/det;
          if(t>0&&t<nearest){nearest=t;result=body.id;}}
      }return result;
    }
  }
  async function mount(root,data,compressed){
    const mesh=await decode(compressed),sim=new global.TB01Simulation.Simulation(data),canvas=root.querySelector('canvas');
    let view=null;try{view=new View(canvas,mesh,data);}catch(e){root.querySelector('[data-error]').textContent=e.message;}
    let current=sim,last=performance.now(),drag=null,lastText='',live='',keyReady=false;
    const reduced=global.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const label={ready:'Bereit',opening:'Öffnet',closing:'Schließt',initializing:'Initialisiert',fault:'Fehler',detached:'Servokassette gelöst',reference_required:'Endlage unbestätigt',power_off:'Ohne Spannung'};
    const reasons={offline:'Keine Verbindung.',synchronizing:'Verbindung wird abgeglichen.',busy:'Bewegung läuft bereits.',workspace_occupied:'Schließbereich belegt.',
      cassette_not_retained:'Servokassette ist nicht verriegelt.',position_timeout:'Zielwinkel nicht rechtzeitig erreicht.',
      feedback_missing:'Servo-Rückmeldung fehlt.',feedback_stale:'Servo-Rückmeldung ist veraltet.',feedback_invalid:'Servo-Rückmeldung ist ungültig.',
      fault_requires_acknowledgment:'Fehler zuerst quittieren.',reference_required:'Keine bestätigte Endlage. Für diesen Versuch einen neuen Simulationslauf starten.',
      power_recovery:'Nach Spannungsrückkehr bewusst quittieren; keine automatische Fortsetzung.',cassette_lost:'Servokassette während der Bewegung gelöst.'};
    const inputs=Object.fromEntries(['power','link','clear','fault'].map(n=>[n,root.querySelector('[data-input="'+n+'"]')]));
    function remember(){if(global.openai?.setWidgetState)global.openai.setWidgetState({modelContent:{simulation:'TB01',power:current.power,link:current.link,workspace_clear:current.clear,fault:current.sensorFault==='none'?(current.blocked?'blocked':'none'):current.sensorFault},privateContent:null}).catch(()=>{});}
    function apply(saved){if(saved?.simulation!=='TB01')return;inputs.power.checked=saved.power!==false;inputs.link.checked=saved.link!==false;inputs.clear.checked=saved.workspace_clear!==false;inputs.fault.value=saved.fault||'none';change(false);}
    function change(save=true){current.setPower(inputs.power.checked);if(current.link!==inputs.link.checked)current.setLink(inputs.link.checked);current.clear=inputs.clear.checked;
      current.blocked=inputs.fault.value==='blocked';current.sensorFault=['missing','stale','invalid'].includes(inputs.fault.value)?inputs.fault.value:'none';if(save)remember();}
    Object.values(inputs).forEach(el=>el.addEventListener('change',()=>change()));
    function operate(){current.send(current.client.status?.lid_state==='open'?'close':'open');remember();}
    root.querySelector('[data-operate]').addEventListener('click',operate);
    root.querySelector('[data-ack]').addEventListener('click',()=>current.send('acknowledge'));
    root.querySelector('[data-cassette]').addEventListener('click',()=>{try{current.operatorCassette();}catch(e){root.querySelector('[data-error]').textContent=e.message;}});
    root.querySelector('[data-new]').addEventListener('click',()=>{current=new global.TB01Simulation.Simulation(data);inputs.power.checked=inputs.link.checked=inputs.clear.checked=true;inputs.fault.value='none';live='';root.querySelector('[data-error]').textContent='';remember();});
    canvas.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,lastX:e.clientX,lastY:e.clientY,moved:false};canvas.setPointerCapture(e.pointerId);keyReady=true;});
    canvas.addEventListener('pointermove',e=>{if(!drag||!view)return;const dx=e.clientX-drag.lastX,dy=e.clientY-drag.lastY;
      if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>5)drag.moved=true;if(drag.moved){view.yaw-=dx*.008;view.pitch=Math.max(.12,Math.min(1.3,view.pitch+dy*.005));}drag.lastX=e.clientX;drag.lastY=e.clientY;});
    canvas.addEventListener('pointerup',e=>{if(drag&&!drag.moved&&view?.hit(e.clientX,e.clientY)==='LidPlate')operate();drag=null;});
    canvas.addEventListener('pointercancel',()=>drag=null);
    document.addEventListener('keydown',e=>{if(e.code==='Space'&&keyReady&&document.activeElement?.tagName==='BODY'){e.preventDefault();operate();}});
    apply(global.openai?.widgetState?.modelContent);
    global.addEventListener('openai:set_globals',e=>apply(e.detail?.globals?.widgetState?.modelContent));
    function frame(now){
      const clock=Number.isFinite(now)?now:performance.now();
      const dt=document.hidden?0:Math.max(0,Math.min(.1,(clock-last)/1000));last=clock;current.advance(dt);
      const d=current.client.status,s=d?.sensors||{},phase=!current.power?'Ohne PoE-Strom':!current.link?'Datenverbindung getrennt':d?(label[d.phase]||d.phase):'Verbindung wird abgeglichen';
      const text=phase+' · '+(d?.lid_state==='open'?'Deckel offen':d?.lid_state==='closed'?'Deckel geschlossen':'Stellung unbestätigt');
      if(text!==lastText){root.querySelector('[data-status]').textContent=text;lastText=text;}
      const info='Servo-Istwinkel: '+(s.feedback_valid?s.feedback.angle_deg.toFixed(1)+'°':'unbestätigt')+' · Kassette: '+(s.present&&s.retained?'verriegelt':'gelöst')+' · Deckellage über intakte Kupplung abgeleitet';
      root.querySelector('[data-sensors]').textContent=d?info:'Keine aktuelle Rückmeldung';
      const error=d?.fault||current.client.response?.reason;
      if(error&&error!==live){root.querySelector('[data-error]').textContent=reasons[error]||error;live=error;}
      if(!error&&live){root.querySelector('[data-error]').textContent='';live='';}
      root.querySelector('[data-cassette]').textContent=current.slide>0?'Kassette einsetzen':'Kassette abnehmen';
      root.querySelector('[data-cassette]').disabled=!!current.manual||!!current.device.active;
      root.querySelector('[data-ack]').hidden=!d?.fault;
      root.querySelector('[data-events]').textContent=current.events.slice(-4).map(e=>e.time_s.toFixed(2)+' s · '+e.kind+': '+e.detail).join('\n');
      if(view){const values=current.joints();if(!reduced||!current.device.active)view.draw(values);}
      global.requestAnimationFrame(frame);
    }
    global.requestAnimationFrame(frame);root.querySelector('[data-status]').textContent='Bereit';
    root.tb01={get simulation(){return current;},view};
  }
  const api={matrices,point,mount};if(typeof module!=='undefined'&&module.exports)module.exports=api;global.TB01View=api;
})(typeof globalThis!=='undefined'?globalThis:this);
