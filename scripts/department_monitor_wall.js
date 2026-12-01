/* Department displays in the local synthetic work-order walkthrough. */
const DepartmentMonitorWall = (() => {
  const titles = {orders:'Laufende Aufträge',new_order:'Neuer Auftrag',routines:'Routinen'};
  const states = {
    requested:'Angelegt',released:'Für Transport freigegeben',transporting:'Unterwegs',
    awaiting_acceptance:'Wartet auf Annahme',reconciliation_required:'Abgleich erforderlich',
    awaiting_reconciled_acceptance:'Wartet auf Annahme nach Abgleich',
    completed:'Abgeschlossen',completed_after_reconciliation:'Nach Abgleich abgeschlossen',
    cancelled_reconciled:'Abgeglichen beendet'
  };
  const advanceLabels={release:'Rack freigeben',transport:'Synthetischen Transport ausführen',
    accept:'Annahme bestätigen'};
  const stepStates = {pending:'Offen',completed:'Abgeschlossen',ready:'Bereit',
    reserved:'Reserviert',in_progress:'In Arbeit',held:'Gesperrt',
    reconciled:'Abgeglichen',closed_without_delivery:'Ohne Lieferung beendet'};
  function element(tag,text){
    const node=document.createElement(tag);
    if(text!==undefined)node.textContent=text;
    return node;
  }
  function browserBackend(config){
    const key='solidcraftbot.order-demo.'+config.archive_sha256;
    const calls=new Map();
    let worker=null,boot=null,serial=0;
    const absolute=path=>new URL(path,document.baseURI).href;
    function reset(error){
      worker?.terminate();worker=null;boot=null;
      for(const call of calls.values()){clearTimeout(call.timeout);call.reject(error);}
      calls.clear();
    }
    function invoke(message){
      return new Promise((resolve,reject)=>{
        const id=++serial;
        const timeout=setTimeout(()=>reset(Error('Der Browser-Auftragsdienst antwortet nicht.')),35000);
        calls.set(id,{resolve,reject,timeout});
        worker.postMessage({id,...message});
      });
    }
    function start(){
      if(boot)return boot;
      const database=sessionStorage.getItem(key);
      worker=new Worker(absolute(config.worker_url),{type:'module'});
      worker.addEventListener('error',()=>reset(Error('Der Browser-Auftragsdienst konnte nicht geladen werden.')));
      worker.addEventListener('message',({data:reply})=>{
        const call=calls.get(reply.id);
        if(!call)return;
        clearTimeout(call.timeout);calls.delete(reply.id);
        try{
          if(reply.database!==undefined)sessionStorage.setItem(key,reply.database);
        }catch{
          const error=Error('Der Browser konnte den Demo-Auftrag für diese Sitzung nicht speichern.');
          call.reject(error);reset(error);
          return;
        }
        if(reply.error)call.reject(Error(reply.error));
        else call.resolve(reply.result);
      });
      boot=invoke({operation:'init',
        config:{...config,python_url:absolute(config.python_url),archive_url:absolute(config.archive_url)},
        ...(database?{database}:{})}).catch(error=>{reset(error);throw error;});
      return boot;
    }
    window.addEventListener('pageshow',event=>{
      if(event.persisted)reset(Error('Die Browser-Demo wird aus der Sitzung wiederhergestellt.'));
    });
    return async (operation,department_id,args)=>{
      await start();
      return invoke({operation,department_id,...(args?{arguments:args}:{})});
    };
  }
  function localBackend(operation,department,args){
    const url='/__department_orders/'+encodeURIComponent(department);
    const options=operation==='read'?{cache:'no-store',signal:AbortSignal.timeout(4000)}:
      {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args),
        signal:AbortSignal.timeout(6000)};
    return fetch(url,options).then(async response=>{
      const result=await response.json();
      if(!response.ok)throw Error(result.error||'Auftrag wurde abgelehnt.');
      return result;
    });
  }
  function create({walls,host,gl,visible,requestRender,focusCanvas,browserConfig,openStationOverview}){
    const textures=new Map(),monitors=new Map(),snapshots=new Map(),updates=new Map();
    const width=512,height=288,aspect=width/height;
    const demo=Boolean(browserConfig);
    const backend=demo?browserBackend(browserConfig):
      location.protocol==='http:'&&location.hostname==='127.0.0.1'?localBackend:null;
    const panel=element('section');
    panel.className='camera-wall-panel department-wall-panel';
    panel.hidden=true;
    panel.setAttribute('role','dialog');
    panel.setAttribute('aria-labelledby','department-panel-title');
    const closeButton=element('button','Schließen'),heading=element('h2');
    closeButton.className='quiet-button';
    heading.id='department-panel-title';
    const content=element('div'),connection=element('p'),notice=element('p');
    connection.setAttribute('role','status');
    notice.setAttribute('role','status');
    panel.append(closeButton,heading);
    const stationShortcut=typeof openStationOverview==='function'?element('div'):null;
    if(stationShortcut){
      stationShortcut.hidden=true;
      const stationButton=element('button','Stationsbelegung');
      stationButton.type='button';stationButton.className='quiet-button';
      stationButton.addEventListener('click',()=>{
        if(selected?.monitor.role!=='orders')return;
        close();
        openStationOverview();
      });
      stationShortcut.append(stationButton);
      panel.append(stationShortcut);
    }
    panel.append(content,connection,notice);host.append(panel);
    let selected=null,form=null;
    let pending=null;
    let advancing=null;

    function paint(wall,monitor){
      const {surface,ctx,texture}=monitors.get(monitor.id);
      const data=snapshots.get(wall.department_id);
      ctx.fillStyle='#10282a';ctx.fillRect(0,0,width,height);
      ctx.fillStyle='#5eaba0';ctx.fillRect(0,0,9,height);
      ctx.font='600 19px system-ui';ctx.fillStyle='#bde8d8';
      ctx.fillText(wall.label+' · '+wall.floor_label,26,41,width-48);
      ctx.font='bold 32px system-ui';ctx.fillStyle='#fffdf2';
      ctx.fillText(titles[monitor.role],26,92,width-48);
      ctx.font='22px system-ui';
      if(monitor.role==='orders'&&data?.orders){
        const open=data.orders.filter(row=>!['completed','completed_after_reconciliation','cancelled_reconciled'].includes(row.status));
        ctx.fillText(String(open.length)+' offen',26,145);
        for(const [i,row] of (open.length?open:data.orders).slice(0,2).entries()){
          ctx.font='18px system-ui';
          ctx.fillText(row.order_id+' · '+(states[row.status]||row.status),26,181+i*27,width-48);
        }
      }else if(monitor.role==='routines'){
        for(const [i,row] of wall.routines.slice(0,2).entries())ctx.fillText(row.label,26,143+i*32,width-48);
      }else if(monitor.role==='new_order'&&data?.write_enabled){
        ctx.fillText('Routine oder Workflow auswählen',26,145,width-48);
      }
      ctx.font='17px system-ui';ctx.fillStyle='#bde8d8';
      const status=monitor.role==='routines'?'Synthetischer Pilot':
        data?.error?'Journalzugriff unterbrochen':demo?'Browser-Demo · synthetisch':!backend?'Lokale Vorschau':
        !data?'Journal wird geladen':data.write_enabled?'Lokales Pilotjournal':'Journal · Lesezugriff';
      ctx.fillText(status,26,257,width-48);
      gl.bindTexture(gl.TEXTURE_2D,texture);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
      gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,gl.RGBA,gl.UNSIGNED_BYTE,surface);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false);
    }
    for(const wall of walls){
      for(const monitor of wall.monitors){
        const surface=element('canvas');surface.width=width;surface.height=height;
        const texture=gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D,texture);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,width,height,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
        monitors.set(monitor.id,{wall,monitor,surface,ctx:surface.getContext('2d'),texture});
        textures.set(monitor.screen_body_id,texture);
        paint(wall,monitor);
      }
    }

    function showOrders(data,wall){
      content.replaceChildren();
      if(!data?.orders){
        content.append(element('p',demo?'Das Browser-Journal lädt.':
          backend?'Das lokale Journal wird abgefragt.':'Der Live-Status ist im lokalen Monitorserver verfügbar.'));
      }else if(!data.orders.length){
        content.append(element('p',demo?'In dieser Browser-Sitzung sind noch keine Aufträge angelegt.':
          'Keine laufenden Aufträge für diese Abteilung.'));
      }else{
        const list=element('ul');list.className='department-order-list';
        for(const row of data.orders){
          const item=element('li');
          item.append(element('strong',row.order_id),element('span',row.plan_label+' · '+(states[row.status]||row.status)));
          const steps=element('span',row.steps.map(step=>step.routine_id+' '+step.routine_version+
            ' ('+(stepStates[step.status]||step.status)+')').join(' → '));
          item.append(steps);
          if(demo&&row.next_step&&advanceLabels[row.next_step]){
            const action=element('button',advanceLabels[row.next_step]);
            action.type='button';action.className='quiet-button';
            action.disabled=Boolean(advancing?.sending);
            action.addEventListener('click',()=>advanceOrder(wall,row));
            item.append(action);
          }
          list.append(item);
        }
        content.append(list);
      }
    }
    function showRoutines(wall){
      content.replaceChildren();
      for(const row of wall.routines){
        const section=element('section');
        section.append(element('h3',row.label+' · Version '+row.version),element('p',row.description));
        content.append(section);
      }
      if(!wall.routines.length)content.append(element('p','Für diese Abteilung sind noch keine Routinen hinterlegt.'));
    }
    function addOptions(select,options,prior){
      if(JSON.stringify([...select.options].map(o=>[o.value,o.textContent]))===JSON.stringify(options))return;
      select.replaceChildren();
      for(const [value,label] of options){
        const option=element('option',label);option.value=value;select.append(option);
      }
      if(options.some(([value])=>value===prior))select.value=prior;
    }
    function showForm(data){
      const permitted=Boolean(data?.write_enabled);
      if(!form){
        const node=element('form'),name=element('input'),plan=element('select'),rack=element('select');
        const submit=element('button','Auftrag anlegen');
        name.required=true;name.maxLength=160;name.pattern='[A-Za-z0-9_.\\-]{1,160}';
        name.name='order_id';name.placeholder='z. B. IEGT.Rack.01';
        submit.className='quiet-button';submit.type='submit';
        for(const [label,field] of [['Auftragskennung',name],['Routine oder Workflow',plan],['Testrack',rack]]){
          const wrapper=element('label',label);wrapper.append(field);node.append(wrapper);
        }
        node.append(submit);node.addEventListener('submit',submitOrder);
        content.replaceChildren(node);
        form={name,plan,rack,submit};
      }
      const {name,plan,rack,submit}=form;
      addOptions(plan,(data?.create_options?.plans||[]).map(row=>[row.routine_id||'',row.label]),plan.value);
      addOptions(rack,(data?.create_options?.racks||[]).map(row=>[row.rack_id,row.label]),rack.value);
      const busy=pending?.sending===true;
      name.disabled=plan.disabled=rack.disabled=!permitted||busy;
      submit.disabled=!permitted||busy||!plan.options.length||!rack.options.length;
    }
    function updatePanel(){
      if(!selected)return;
      const {monitor,wall}=selected,data=snapshots.get(wall.department_id);
      if(monitor.role==='routines'){showRoutines(wall);return;}
      if(monitor.role==='orders')showOrders(data,wall);
      if(monitor.role==='new_order')showForm(data);
      connection.textContent=data?.error?(demo?'Das Browser-Journal ist momentan nicht erreichbar.':
        'Das lokale Journal ist momentan nicht erreichbar.'):
        demo?'Synthetischer Lauf in dieser Browser-Sitzung.':
        !backend?'Der Monitorserver stellt das lokale Journal bereit.':
        data&&!data.write_enabled&&monitor.role==='new_order'?'Diese Sitzung hat Lesezugriff.':'';
    }
    async function refresh(wall){
      if(!backend||updates.has(wall.department_id))return;
      updates.set(wall.department_id,true);
      let snapshot;
      try{
        snapshot=await backend('read',wall.department_id);
      }catch{
        snapshot={error:true,write_enabled:false};
      }finally{
        updates.delete(wall.department_id);
      }
      if(JSON.stringify(snapshot)===JSON.stringify(snapshots.get(wall.department_id)))return;
      snapshots.set(wall.department_id,snapshot);
      for(const monitor of wall.monitors)paint(wall,monitor);
      if(selected?.wall===wall)updatePanel();
      requestRender();
    }
    async function submitOrder(event){
      event.preventDefault();
      const {wall}=selected;
      if(!snapshots.get(wall.department_id)?.write_enabled||pending?.sending)return;
      const values={order_id:form.name.value.trim(),rack_id:form.rack.value};
      if(form.plan.value)values.routine_id=form.plan.value;
      const fingerprint=JSON.stringify([wall.department_id,values]);
      if(pending?.fingerprint!==fingerprint){
        pending={fingerprint,request_id:'Department.'+crypto.randomUUID(),sending:false};
      }
      pending.sending=true;
      const request=pending;
      updatePanel();
      notice.textContent='Auftrag wird gespeichert …';
      try{
        await backend('request',wall.department_id,{...values,request_id:request.request_id});
        pending=null;
        if(selected?.wall===wall&&selected.monitor.role==='new_order'){
          form.name.value='';
          notice.textContent='Auftrag '+values.order_id+' wurde angelegt.';
        }
        await refresh(wall);
      }catch(error){
        if(selected?.wall===wall&&selected.monitor.role==='new_order')notice.textContent=error.message;
      }finally{
        request.sending=false;
        if(selected?.wall===wall)updatePanel();
      }
    }
    async function advanceOrder(wall,row){
      if(advancing?.sending)return;
      const signature=JSON.stringify([wall.department_id,row.order_id,row.next_step]);
      if(advancing?.signature!==signature){
        advancing={signature,request_id:'Department.Step.'+crypto.randomUUID()};
      }
      const request=advancing;
      request.sending=true;
      updatePanel();notice.textContent='Routineschritt wird ausgeführt …';
      try{
        await backend('advance',wall.department_id,{order_id:row.order_id,step:row.next_step,
          request_id:request.request_id});
        advancing=null;
        if(selected?.wall===wall&&selected.monitor.role==='orders')notice.textContent='';
        await refresh(wall);
      }catch(error){
        if(selected?.wall===wall&&selected.monitor.role==='orders')notice.textContent=error.message;
      }finally{
        request.sending=false;
        if(selected?.wall===wall)updatePanel();
      }
    }
    function close(restoreFocus=false){
      if(panel.hidden)return;
      selected=null;form=null;panel.hidden=true;
      if(restoreFocus)focusCanvas();
    }
    closeButton.addEventListener('click',()=>close(true));
    panel.addEventListener('keydown',event=>{if(event.code==='Escape')close(true);});
    if(backend)setInterval(()=>{
      if(document.hidden)return;
      for(const wall of walls)if(selected?.wall===wall||visible(wall))refresh(wall);
    },2000);
    return {textures,aspect,close,refresh,
      open(id){
        const row=monitors.get(id);
        if(!row)return {status:'unavailable'};
        selected=row;form=null;panel.hidden=false;
        content.replaceChildren();connection.textContent='';notice.textContent='';
        if(stationShortcut)stationShortcut.hidden=row.monitor.role!=='orders';
        heading.textContent=row.wall.label+' · '+titles[row.monitor.role];
        updatePanel();closeButton.focus();
        if(row.monitor.role!=='routines')refresh(row.wall);
        return {status:'accepted',department_id:row.wall.department_id,monitor_role:row.monitor.role};
      }
    };
  }
  return {create,titles};
})();
