/* Department displays in the local synthetic work-order walkthrough. */
const DepartmentOrderSession = (() => {
  const timeoutMs=35000,legacy=/^solidcraftbot\.order-demo\.[a-f0-9]{64}$/;
  function create(config){
    const calls=new Map(),absolute=path=>new URL(path,document.baseURI).href;
    const workerConfig={...config,python_url:absolute(config.python_url),archive_url:absolute(config.archive_url)};
    let worker=null,boot=null,serial=0,activeKey=null,expected=null,forced=null,blocked=null;
    let choices=new Set();
    function problem(message,journals){
      const error=Error(message);error.journalProblem=true;
      if(journals)error.journals=journals;
      return error;
    }
    function reset(error){
      worker?.terminate();worker=null;boot=null;activeKey=null;
      for(const call of calls.values()){clearTimeout(call.timeout);call.reject(error);}
      calls.clear();
    }
    function unchanged(){
      if(sessionStorage.getItem(activeKey)!==expected)
        throw problem('Der gespeicherte Journalstand wurde inzwischen verändert. Bitte neu laden.');
    }
    function invoke(message){
      return new Promise((resolve,reject)=>{
        const id=++serial;
        const timeout=setTimeout(()=>reset(Error('Der Browser-Auftragsdienst antwortet nicht.')),timeoutMs);
        calls.set(id,{resolve,reject,timeout});
        worker.postMessage({id,...message});
      });
    }
    async function inspect(key){
      const database=sessionStorage.getItem(key);
      if(database===null)throw problem('Das gemerkte Demo-Journal fehlt. Gespeicherte Stände werden nicht ersetzt.');
      const check=await invoke({operation:'inspect',config:workerConfig,database});
      return {key,database,...check};
    }
    async function checked(key){
      const row=await inspect(key);
      if(!row.compatible)throw problem('Das gespeicherte Demo-Journal kann mit diesen Quellen nicht geöffnet werden. '+
        (row.message||'Die gespeicherten Daten bleiben unverändert.'));
      return row;
    }
    async function open(){
      const contract=await invoke({operation:'prepare',config:workerConfig});
      if(!/^[a-f0-9]{64}$/.test(contract.identity))throw Error('Ungültige Journalbindung des Browserdienstes.');
      const journalKey=id=>'solidcraftbot.order-demo.journal.v1.'+id;
      const activeIndex=id=>'solidcraftbot.order-demo.active.v1.'+id;
      // Reopen the original CF01-only session in place when no current session exists.
      const exists=id=>sessionStorage.getItem(activeIndex(id))!==null||sessionStorage.getItem(journalKey(id))!==null;
      const prior=contract.previous_identity;
      const identity=!exists(contract.identity)&&/^[a-f0-9]{64}$/.test(prior)&&exists(prior)?prior:contract.identity;
      const stableKey=journalKey(identity);
      const indexKey=activeIndex(identity);
      const previousIndex=sessionStorage.getItem(indexKey);
      let selected=null,incompatible=0;
      if(forced){
        selected=await checked(forced);
      }else if(previousIndex!==null){
        if(previousIndex!==stableKey&&!legacy.test(previousIndex))
          throw problem('Der gespeicherte Journalverweis ist ungültig. Es wird keine neue Sitzung darüber geschrieben.');
        selected=await checked(previousIndex);
      }else if(sessionStorage.getItem(stableKey)!==null){
        selected=await checked(stableKey);
      }else{
        const keys=[];
        for(let i=0;i<sessionStorage.length;i++){
          const key=sessionStorage.key(i);
          if(legacy.test(key))keys.push(key);
        }
        const candidates=new Map();let invalid=0;
        for(const key of keys.sort()){
          const row=await inspect(key);
          if(row.compatible){
            if(!/^[a-f0-9]{64}$/.test(row.database_sha256))throw Error('Ungültige Journalprüfung des Browserdienstes.');
            if(!candidates.has(row.database_sha256))candidates.set(row.database_sha256,row);
          }else if(row.kind==='incompatible')incompatible++;
          else invalid++;
        }
        const available=[...candidates.values()];
        if(available.length>1||available.length&&invalid){
          choices=new Set(available.map(row=>row.key));
          throw problem('Bitte einen geprüften Journalstand wählen. Die Stände werden nicht zusammengeführt.',
            available.map(({key,order_ids,events})=>({key,order_ids,events})));
        }
        if(invalid)throw problem('Ein gespeichertes Demo-Journal ist nicht prüfbar. Die Daten bleiben unverändert; '+
          'es wird keine neue Sitzung automatisch angelegt.');
        selected=available[0]||null;
      }
      activeKey=selected?.key||stableKey;
      expected=selected?.database??null;
      unchanged();
      const answer=await invoke({operation:'init',config:workerConfig,...(selected?{database:expected}:{})});
      unchanged();
      if(sessionStorage.getItem(indexKey)!==previousIndex)
        throw problem('Die Journalauswahl wurde inzwischen verändert. Bitte neu laden.');
      if(previousIndex!==activeKey)sessionStorage.setItem(indexKey,activeKey);
      backend.sessionNotice=selected?'Kompatibles Demo-Journal weiterverwendet.':
        incompatible?'Neue Demo-Sitzung mit aktuellen Quellen. Ältere Journale bleiben unverändert.':'';
      forced=null;choices.clear();
      return answer;
    }
    function start(){
      if(blocked)return Promise.reject(blocked);
      if(boot)return boot;
      worker=new Worker(absolute(config.worker_url),{type:'module'});
      worker.addEventListener('error',()=>reset(Error('Der Browser-Auftragsdienst konnte nicht geladen werden.')));
      worker.addEventListener('message',({data:reply})=>{
        const call=calls.get(reply.id);if(!call)return;
        clearTimeout(call.timeout);calls.delete(reply.id);
        try{
          if(reply.database!==undefined){
            if(!activeKey||typeof reply.database!=='string')throw Error('Unerwartete Journalantwort des Browserdienstes.');
            unchanged();
            sessionStorage.setItem(activeKey,reply.database);expected=reply.database;
          }
        }catch(error){call.reject(error);reset(error);return;}
        if(reply.error)call.reject(Error(reply.error));else call.resolve(reply.result);
      });
      boot=open().catch(error=>{
        if(error.journalProblem)blocked=error;
        reset(error);throw error;
      });
      return boot;
    }
    const backend=async(operation,department_id,args)=>{
      await start();
      return invoke({operation,department_id,...(args?{arguments:args}:{})});
    };
    backend.selectJournal=async key=>{
      if(!choices.has(key))throw problem('Dieser Journalstand wurde nicht zur Auswahl geprüft.');
      forced=key;blocked=null;
      await start();
    };
    window.addEventListener('pageshow',event=>{
      if(event.persisted){
        blocked=null;forced=null;choices.clear();
        reset(Error('Die Browser-Demo wird aus der Sitzung wiederhergestellt.'));
      }
    });
    return backend;
  }
  return {create,timeoutMs};
})();

const DepartmentMonitorWall = (() => {
  const titles = {orders:'Laufende Aufträge',new_order:'Neuer Auftrag',routines:'Routinen',human_station:'Arbeitsstation'};
  const stationQueues = [
    ['processing','In Bearbeitung'],['waiting_for_processing','Wartet auf Bearbeitung'],
    ['ready_for_pickup','Wartet auf Abholung'],['awaiting_station_receipt','Zur Annahme'],
    ['incoming','Erwartete Lieferungen'],['reconciliation_required','Abgleich erforderlich'],
    ['cancelled_reconciled','Auftrag beendet · Rack bleibt an der Station']
  ];
  const materialLabels = {reagent:'Verbrauchsmaterial',sample:'Probe',control:'Kontrolle'};
  const states = {
    running:'In Ausführung',cancelled:'Abgebrochen',
    reserved:'Reserviert',waiting_for_stock:'Wartet auf Bestand',staged:'Bereit zur Auslieferung',
    delivering:'In Auslieferung',delivered:'Zugestellt',
    opened:'Boxen geöffnet',started:'Platte gestartet',consumed:'Verbrauch bestätigt',
    consumption_mismatch:'Abweichender Verbrauch',rejected:'Abgelehnt',
    awaiting_review:'Wartet auf Prüfung',awaiting_cycle:'Wartet auf Zentrifugation',
    ready_for_return:'Bereit zur Rückgabe',awaiting_return_receipt:'Wartet auf Rücknahme',
    requested:'Angelegt',released:'Für Transport freigegeben',transporting:'Unterwegs',
    awaiting_acceptance:'Wartet auf Annahme',reconciliation_required:'Abgleich erforderlich',
    awaiting_reconciled_acceptance:'Wartet auf Annahme nach Abgleich',
    completed:'Abgeschlossen',completed_after_reconciliation:'Nach Abgleich abgeschlossen',
    cancelled_reconciled:'Abgeglichen beendet',
    awaiting_station_receipt:'Annahme durch die Station ausstehend',waiting_for_processing:'Wartet auf Bearbeitung',
    processing:'In menschlicher Bearbeitung',ready_for_pickup:'Wartet auf Abholung'
  };
  const waitReasons={
    prior_plate:'Eine frühere Platte hat Vorrang.',station_busy:'Der Arbeitsbereich ist belegt.',
    insufficient_tips:'Auf dem Deck fehlen noch Spitzen.',closed_boxes:'Das Öffnen der Boxen muss bestätigt werden.',
    stock_shortage:'Im Lager fehlt eine passende volle Box.',outfeed_occupied:'Der Bereitstellplatz ist belegt.',
    infeed_occupied:'Der Spitzeneingang ist belegt.',insufficient_deck_space:'Es fehlt ein freier Deckplatz.',
    reconciliation_required:'Die Übergabe oder der Verbrauch muss abgeglichen werden.'
  };
  const advanceLabels={start:'Protokoll starten',cancel:'Protokoll abbrechen',
    release:'Rack freigeben',transport:'Synthetischen Transport ausführen',
    accept:'Annahme bestätigen',pickup:'Abholtransport ausführen',
    cycle:'Zentrifugation bestätigen',dispatch_return:'Rücktransport ausführen',receive_return:'Rücknahme bestätigen',
    station_receive:'Lieferung übernehmen',station_start:'Bearbeitung beginnen',
    station_finish:'Bearbeitung abschließen und zur Abholung freigeben'};
  const stepStates = {pending:'Offen',completed:'Abgeschlossen',ready:'Bereit',running:'In Arbeit',cancelled:'Abgebrochen',
    reserved:'Reserviert',in_progress:'In Arbeit',held:'Gesperrt',in_custody:'Bei der Person',
    pickup_pending:'Entnahme ausstehend',delivery_pending:'Ablage ausstehend',
    reconciled:'Abgeglichen',closed_without_delivery:'Ohne Lieferung beendet'};
  function element(tag,text){
    const node=document.createElement(tag);
    if(text!==undefined)node.textContent=text;
    return node;
  }
  function inventoryTable(station){
    const table=element('table');
    table.setAttribute('aria-label','Bestand '+station.station_id);
    table.style.cssText='width:100%;table-layout:fixed;border-collapse:collapse;text-align:right;'+
      'font:12px/1.35 system-ui;font-variant-numeric:tabular-nums';
    const head=table.createTHead().insertRow(),body=table.createTBody();
    const header=(name,labels)=>{
      head.style.background='#e8eee7';
      for(const text of [name,...labels]){
        const cell=element('th',text);cell.scope='col';head.append(cell);
      }
      head.firstChild.style.cssText='width:46%;text-align:left';
    };
    if(station.kind==='staffed'){
      table.style.textAlign='left';
      header('Rack und Material',['Platz und Status','Menge']);
      for(const item of station.items){
        const row=body.insertRow();
        row.style.verticalAlign='top';
        row.insertCell().textContent=[item.id,...(item.materials||[])].join(' · ');
        row.insertCell().textContent=[item.location,item.state,item.order_id].filter(Boolean).join(' · ');
        row.insertCell().textContent='unbekannt';
      }
      if(!station.items.length){
        const cell=body.insertRow().insertCell();cell.colSpan=3;cell.textContent='Keine Racks vor Ort.';
      }
      return table;
    }
    const store=station.kind==='store';
    header(store?'Reserve · Boxen':'Spitzen · Stück',station.tips.map(tip=>tip.label));
    function metric(key,label){
      const row=body.insertRow(),title=element('th',label);
      row.dataset.metric=key;title.scope='row';row.append(title);
      title.style.cssText='text-align:left;font-weight:inherit';
      if(key==='deficit'||key==='order_boxes')row.style.fontWeight='bold';
      for(const tip of station.tips){
        const cell=row.insertCell();
        cell.dataset.variant=tip.variant;
        cell.textContent=tip[key]??'—';
      }
    }
    if(store){
      metric('free_boxes','Frei');
      metric('reserved_boxes','Reserviert');
    }else{
      metric('free','Frei auf Deck');
      metric('reserved','Gebunden');
      metric('demand','Offener Bedarf');
      metric('deficit','Fehlmenge auf Deck');
      const divider=body.insertRow().insertCell();
      divider.colSpan=head.cells.length;divider.textContent='Boxen';
      divider.style.cssText='background:#e8eee7;text-align:left;font-weight:bold';
    }
    metric('blocked_boxes','Vor Ort gesperrt');
    if(!store){
      metric('pending_boxes','Offene Bestellungen');
      metric('incoming_boxes','· zugeteilt');
      metric('waiting_boxes','· wartet auf Bestand');
      metric('held_boxes','· nicht gesichert');
      metric('order_boxes','Weitere laut Automatik');
    }
    return table;
  }
  function inventoryStation(station,expanded){
    const section=element('section'),id=station.station_id;
    section.dataset.inventoryStation=id;
    const title=station.label.includes(id)?station.label:id+' · '+station.label;
    if(station.kind==='unbound'||station.tips===null){
      const note=station.kind==='unbound'?'Kein Bestandsnachweis':'Noch nicht aufgenommen';
      section.append(element('div',title+' · '+note));
      return section;
    }
    section.append(element('h3',title),inventoryTable(station));
    if(station.kind==='receiver'){
      const note=element('div','„Frei“ zählt auch Spitzen in geschlossenen Boxen. '+
        (station.tips.some(tip=>tip.demand===null)?'— bedeutet „nicht geführt“.':
          '„Weitere“ zeigt den Restbedarf der Automatik nach Abzug offener Bestellungen.'));
      note.style.cssText='margin-top:4px;color:var(--color-text-secondary)';
      section.append(note);
    }
    const items=station.kind==='staffed'?[]:station.items,orders=station.orders||[];
    if(items.length||orders.length){
      const details=element('details');
      details.open=expanded;
      const summary=element('summary',items.length?'Bestand und Lieferaufträge':'Lieferaufträge');
      summary.style.cursor='pointer';details.append(summary);
      for(const row of [...items,...orders]){
        const line=element('div',[row.id,row.label,row.state,row.location,row.order_id].filter(Boolean).join(' · '));
        line.style.cssText='padding:4px 0;border-top:1px solid #ced8cc';
        details.append(line);
      }
      section.append(details);
    }
    return section;
  }
  // A single plate request may commit several box orders before it returns.
  const journalTimeoutMs=DepartmentOrderSession.timeoutMs;
  const browserBackend=DepartmentOrderSession.create;
  function localBackend(operation,scope,args){
    const station=operation.endsWith('_station');
    const url=(station?'/__human_stations/':'/__department_orders/')+encodeURIComponent(scope)+
      (operation==='advance'?'/advance':'');
    const options=operation.startsWith('read')?{cache:'no-store',signal:AbortSignal.timeout(4000)}:
      {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args),
        signal:AbortSignal.timeout(journalTimeoutMs)};
    return fetch(url,options).then(async response=>{
      const result=await response.json();
      if(!response.ok)throw Error(result.error||'Auftrag wurde abgelehnt.');
      return result;
    });
  }
  function create({walls,host,gl,visible,requestRender,focusCanvas,browserConfig,openStationOverview,protocol}){
    const definitions=protocol?.definitions||[];
    const available=id=>definitions.some(definition=>definition.id===id);
    const textures=new Map(),monitors=new Map(),snapshots=new Map(),updates=new Map();
    const width=512,height=288,aspect=width/height;
    const demo=Boolean(browserConfig);
    const backend=demo?browserBackend(browserConfig):
      location.protocol==='http:'&&location.hostname==='127.0.0.1'?localBackend:null;
    const panel=element('section');
    panel.className='camera-wall-panel department-wall-panel';
    panel.style.maxHeight='calc(100% - 92px)';
    panel.style.overflowWrap='anywhere';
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
    let selected=null,form=null,inventory=null,waitingForRead=false;
    let pending=null;
    let advancing=null;

    const snapshotKey=wall=>wall.station_id?'station:'+wall.station_id:wall.department_id;
    function paintStation(ctx,data){
      for(const [index,[phase,label]] of stationQueues.slice(0,3).entries()){
        const rows=data.queues[phase],y=87+49*index;
        ctx.font='600 19px system-ui';ctx.fillStyle='#bde8d8';
        ctx.fillText(label+' · '+rows.length,26,y,width-48);
        ctx.font='17px system-ui';ctx.fillStyle='#fffdf2';
        const ids=rows.flatMap(row=>row.materials.map(item=>item.id));
        ctx.fillText(ids.length?ids.join(' · '):'—',26,y+22,width-48);
      }
      ctx.font='16px system-ui';ctx.fillStyle='#bde8d8';
      const reconciliation=data.queues.reconciliation_required.length;
      const retained=data.queues.cancelled_reconciled?.length||0;
      ctx.fillText(data.available_slots.length+' freie Plätze · '+data.queues.awaiting_station_receipt.length+' zur Annahme · '+
        data.queues.incoming.length+' erwartet'+(reconciliation?' · '+reconciliation+' im Abgleich':'')+
        (retained?' · '+retained+' beendet, Platz belegt':''),26,244,width-48);
    }

    function paint(wall,monitor){
      const {surface,ctx,texture}=monitors.get(monitor.id);
      const data=snapshots.get(snapshotKey(wall));
      ctx.fillStyle='#10282a';ctx.fillRect(0,0,width,height);
      ctx.fillStyle='#5eaba0';ctx.fillRect(0,0,9,height);
      ctx.font='600 19px system-ui';ctx.fillStyle='#bde8d8';
      ctx.fillText(wall.label+' · '+wall.floor_label,26,41,width-48);
      ctx.font='bold 32px system-ui';ctx.fillStyle='#fffdf2';
      if(monitor.role!=='human_station'||!data?.queues)ctx.fillText(titles[monitor.role],26,92,width-48);
      ctx.font='22px system-ui';
      if(monitor.role==='orders'&&data?.orders){
        const open=data.orders.filter(row=>!['completed','completed_after_reconciliation','cancelled_reconciled','cancelled','rejected'].includes(row.status));
        ctx.fillText(String(open.length)+' offen',26,145);
        for(const [i,row] of (open.length?open:data.orders).slice(0,2).entries()){
          ctx.font='18px system-ui';
          ctx.fillText(row.order_id+' · '+(states[row.status]||row.status),26,181+i*27,width-48);
        }
      }else if(monitor.role==='human_station'&&data?.queues){
        paintStation(ctx,data);
      }else if(monitor.role==='routines'){
        for(const [i,row] of wall.routines.slice(0,2).entries())ctx.fillText(row.label,26,143+i*32,width-48);
      }else if(monitor.role==='new_order'&&data?.write_enabled){
        ctx.fillText('Routine oder Workflow auswählen',26,145,width-48);
      }
      ctx.font='17px system-ui';ctx.fillStyle='#bde8d8';
      const status=monitor.role==='routines'?'Synthetischer Pilot':
        data?.error?'Journalzugriff unterbrochen':demo?'Browser-Demo · synthetisch':!backend?'Lokale Vorschau':
        !data?'Journal wird geladen':data.write_enabled?'Lokales Pilotjournal':'Journal · Lesezugriff';
      ctx.fillText(status,26,monitor.role==='human_station'?273:257,width-48);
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

    function showTipDemand(item,row){
      const demand=row.tip_demand;
      if(demand){
        const sizes=Object.keys(demand.required).sort((a,b)=>a.localeCompare(b,'de',{numeric:true}));
        const table=element('table');
        table.style.cssText='font-size:13px;font-variant-numeric:tabular-nums;text-align:right';
        const head=table.createTHead().insertRow();
        const heading=element('th','Spitzen');heading.style.textAlign='left';head.append(heading);
        for(const size of sizes)head.append(element('th',size.split('_')[1]+' µl'));
        const body=table.createTBody();
        const counts=(label,values)=>{
          const line=body.insertRow(),title=element('th',label);
          title.scope='row';title.style.textAlign='left';line.append(title);
          for(const size of sizes)line.append(element('td',values?.[size]??'Ungeklärt'));
        };
        counts('Bedarf',demand.required);
        counts('Frei auf Deck',demand.free);
        if(Object.keys(demand.deficit).length)counts('Fehlmenge',demand.deficit);
        if(demand.consumption)counts('Verbraucht',demand.consumption.confirmed);
        item.append(table);
        const unknown=demand.consumption?.unknown_carriers;
        if(unknown?.length)item.append(element('span','Verbrauch ungeklärt · '+unknown.join(', ')));
      }
      const assignments=demand?.orders||row.plate_allocations;
      for(const [id,count] of Object.entries(assignments)){
        const note=element('span',(demand?'Nachschub ':'Für Platte ')+id+' · '+count+(count===1?' Spitze':' Spitzen'));
        note.style.overflowWrap='anywhere';item.append(note);
      }
      const reason=row.waiting_reason||demand?.waiting_reason;
      if(reason)item.append(element('span',waitReasons[reason]||reason));
    }

    function showInventory(data){
      if(!data?.inventory?.length)return;
      const expanded=new Set();
      for(const section of inventory?.querySelectorAll('[data-inventory-station]')||[]){
        if(section.querySelector('details[open]'))expanded.add(section.dataset.inventoryStation);
      }
      const view=element('details'),summary=element('summary','Stationsinventar');
      view.className='station-inventory';view.open=inventory?.open??true;
      view.style.cssText='margin:10px 0;border-block:1px solid #ced8cc;padding:8px 0;font-size:12px;line-height:1.55';
      summary.style.cssText='cursor:pointer;font-size:14px;font-weight:bold';
      view.append(summary);
      for(const station of data.inventory)view.append(inventoryStation(station,expanded.has(station.station_id)));
      content.append(view);inventory=view;
    }
    function showOrders(data,wall){
      content.replaceChildren();
      if(definitions.some(definition=>definition.department_id===wall.department_id)||
         (data?.write_enabled&&data.create_options.plans.some(plan=>plan.fields))){
        const create=element('button','Neuer Auftrag');
        create.type='button';create.className='quiet-button';
        create.addEventListener('click',()=>selectMonitor(wall,'new_order'));
        content.append(create);
      }
      if(data?.error||waitingForRead)return;
      showInventory(data);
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
          if(row.detail)item.append(element('span',row.detail));
          else if(row.station_id&&row.rack_id)item.append(element('span','Station '+row.station_id+' · '+row.rack_id));
          if(row.tip_demand||row.plate_allocations)showTipDemand(item,row);
          if(row.protocol||row.steps.some(step=>step.label)){
            const steps=element('ol');
            steps.className='protocol-steps';
            for(const step of row.steps){
              const entry=element('li');
              entry.dataset.status=step.status;
              entry.append(element('span',step.label||step.routine_id),element('span',stepStates[step.status]||states[step.status]||step.status));
              steps.append(entry);
            }
            item.append(steps);
            if(row.protocol&&!available(row.routine_id))item.append(element('span','Bedienung im Gebäuderundgang mit diesem Protokoll unter Aufträge.'));
            else if(row.protocol&&row.status==='running'&&!protocol.attached(row.order_id))
              item.append(element('span','Wiedergabe unterbrochen. Zum Neustart abbrechen und einen neuen Auftrag anlegen.'));
          }else{
            item.append(element('span',row.steps.map(step=>step.routine_id+' '+step.routine_version+
              ' ('+(stepStates[step.status]||step.status)+')').join(' → ')));
          }
          if(row.result){
            const details=element('details'),report=element('pre',JSON.stringify(row.result,null,2));
            report.style.cssText='max-height:30vh;overflow:auto;white-space:pre-wrap;font-size:12px';
            details.append(element('summary','Prüfbericht anzeigen'),report);
            item.append(details);
          }
          const actions=row.actions??(row.next_step?[{id:row.next_step}]:[]);
          if(!row.actions&&row.protocol&&['requested','running'].includes(row.status))actions.push({id:'cancel'});
          for(const {id:step,label=advanceLabels[step]} of actions){
            if(!data.write_enabled||!label||(row.protocol&&!available(row.routine_id)))continue;
            const action=element('button',label);
            action.type='button';action.className='quiet-button';
            action.dataset.step=step;
            if(row.protocol&&step==='start')action.classList.add('protocol-start');
            action.disabled=Boolean(advancing?.sending);
            action.addEventListener('click',()=>advanceOrder(wall,{...row,next_step:step}));
            item.append(action);
          }
          list.append(item);
        }
        content.append(list);
      }
    }
    function showStation(data,wall){
      content.replaceChildren();
      if(data?.error||waitingForRead)return;
      showInventory(data);
      if(!data?.queues){
        content.append(element('p',backend?'Der Stationsstatus wird geladen.':'Der Stationsstatus ist im Monitorserver verfügbar.'));
        return;
      }
      content.append(element('p',data.available_slots.length+' freie Übergabeplätze'));
      for(const [phase,label] of stationQueues){
        const section=element('section'),rows=data.queues[phase]||[];
        if(!rows.length&&['awaiting_station_receipt','incoming','reconciliation_required','cancelled_reconciled'].includes(phase))continue;
        section.dataset.stationQueue=phase;
        section.append(element('h3',label+' · '+rows.length));
        if(rows.length){
          const list=element('ul');list.className='department-order-list';
          for(const row of rows){
            const item=element('li');
            item.dataset.orderId=row.order_id;
            item.append(element('strong',row.order_id+' · '+row.rack_id),
              element('span',row.materials.map(material=>
                materialLabels[material.kind]+' '+material.id).join(' · ')));
            if(row.slot_id)item.append(element('span',row.slot_id+(row.pickup_dispatched?' · Abholung beauftragt':'')));
            if(phase==='cancelled_reconciled'){
              item.append(element('span','Abgleich abgeschlossen. Der Platz bleibt belegt. Im Pilot ist keine weitere Abholung möglich.'));
            }
            if(data.write_enabled&&row.next_step){
              const button=element('button',advanceLabels[row.next_step]);
              button.type='button';button.className='quiet-button';button.disabled=Boolean(advancing?.sending);
              button.addEventListener('click',()=>advanceOrder(wall,row));item.append(button);
            }
            list.append(item);
          }
          section.append(list);
        }
        content.append(section);
      }
    }
    function showRoutines(wall,data){
      content.replaceChildren();
      for(const {id,department_id,label,version,steps} of definitions){
        if(department_id!==wall.department_id)continue;
        if(data&&!data.create_options?.plans?.some(row=>row.routine_id===id))continue;
        const section=element('section');
        section.append(element('h3',label+' · Version '+version),element('p',steps.map(row=>row.label).join(' → ')));
        content.append(section);
      }
      const plans=(data?.create_options?.plans||[]).filter(plan=>plan.routine_id&&!plan.protocol&&
        !wall.routines.some(row=>row.id===plan.routine_id));
      for(const row of [...wall.routines,...plans]){
        const section=element('section');
        section.append(element('h3',row.label+(row.version?' · Version '+row.version:'')));
        if(row.description)section.append(element('p',row.description));
        else if(row.fields?.length)section.append(element('p',row.fields.map(field=>field.label).join(' · ')));
        content.append(section);
      }
      if(!wall.routines.length&&!plans.length)content.append(element('p','Für diese Abteilung sind noch keine Routinen hinterlegt.'));
    }
    function addOptions(select,options,prior){
      if(JSON.stringify([...select.options].map(o=>[o.value,o.textContent]))===JSON.stringify(options))return;
      select.replaceChildren();
      for(const [value,label] of options){
        const option=element('option',label);option.value=value;select.append(option);
      }
      if(options.some(([value])=>value===prior))select.value=prior;
    }
    function showFields(fields,disabled){
      // Keep user selections across journal refreshes. Discard fields on plan changes.
      if(form.routine!==form.plan.value){
        for(const field of form.fields)field.parentElement.remove();
        form.fields=(fields||[]).map(spec=>{
          const wrapper=element('label',spec.label),field=element('select');
          wrapper.style.minWidth='0';
          field.name=spec.name;field.required=true;
          wrapper.append(field);form.submit.before(wrapper);
          return field;
        });
        form.routine=form.plan.value;
      }
      for(const [index,field] of form.fields.entries()){
        addOptions(field,fields[index].options.map(option=>[option.id,option.label]),field.value);
        field.disabled=disabled;
      }
    }
    function showForm(data){
      const permitted=Boolean(data?.write_enabled);
      if(!form){
        const node=element('form'),name=element('input'),plan=element('select'),rack=element('select'),
          station=element('select'),stationLabel=element('label','Menschliche Station');
        const submit=element('button','Auftrag anlegen');
        name.required=true;name.maxLength=160;name.pattern='[A-Za-z0-9_.\\-]{1,160}';
        name.name='order_id';name.placeholder='z. B. IEGT.Rack.01';
        submit.className='quiet-button';submit.type='submit';
        for(const [label,field] of [['Auftragskennung',name],['Routine oder Workflow',plan],['Testrack',rack]]){
          const wrapper=element('label',label);wrapper.style.minWidth='0';wrapper.append(field);node.append(wrapper);
        }
        stationLabel.append(station);node.append(stationLabel);
        for(const field of [plan,rack])field.addEventListener('change',updatePanel);
        node.append(submit);node.addEventListener('submit',submitOrder);
        if(selected.wall.monitors.some(monitor=>monitor.role==='orders')){
          const orders=element('button','Aufträge anzeigen');
          orders.type='button';orders.className='quiet-button';
          orders.addEventListener('click',()=>selectMonitor(selected.wall,'orders'));
          node.append(orders);
        }
        content.replaceChildren(node);
        form={name,plan,rack,station,stationLabel,submit,fields:[]};
      }
      const {name,plan,rack,station,stationLabel,submit}=form;
      const plans=(data?.create_options?.plans||[]).filter(row=>!row.protocol||available(row.routine_id));
      addOptions(plan,plans.map(row=>[row.routine_id||'',row.label]),plan.value);
      const fields=plans.find(row=>row.routine_id===plan.value)?.fields;
      const managed=available(plan.value)||Boolean(fields);
      addOptions(rack,(data?.create_options?.racks||[]).map(row=>[row.rack_id,row.label]),rack.value);
      const stations=data?.create_options?.stations||[];
      const allowed=data?.create_options?.racks.find(row=>row.rack_id===rack.value)?.station_ids||[];
      const human=plan.value==='HumanStationHandover';
      const choices=stations.filter(row=>allowed.includes(row.id)).map(row=>[row.id,row.label]);
      if(!human)choices.unshift(['','Direkter Transport']);
      addOptions(station,choices,station.value);
      const busy=pending?.sending===true;
      name.disabled=plan.disabled=!permitted||busy;
      showFields(fields,!permitted||busy);
      rack.parentElement.hidden=managed;
      rack.disabled=!permitted||busy||managed;
      stationLabel.hidden=!stations.length||Boolean(plan.value)&&!human;
      station.required=human;
      station.disabled=!permitted||busy||stationLabel.hidden;
      submit.disabled=!permitted||busy||!plan.options.length||(!managed&&!rack.options.length)||
        (human&&!station.options.length)||form.fields.some(field=>!field.options.length);
    }
    function showJournalSelection(data,wall){
      if(!demo||!data?.journals?.length)return;
      const label=element('label','Gespeichertes Demo-Journal');
      const select=element('select');
      for(const [index,row] of data.journals.entries()){
        const names=row.order_ids.length?row.order_ids.slice(0,4).join(', '):'Ohne Aufträge';
        const option=element('option',(index+1)+' · '+names+' · '+row.events+' Ereignisse');
        option.value=row.key;select.append(option);
      }
      label.append(select);
      const choose=element('button','Journal weiterverwenden');choose.type='button';
      choose.addEventListener('click',async()=>{
        choose.disabled=true;
        try{
          await backend.selectJournal(select.value);
          if(selected?.wall===wall){waitingForRead=true;updatePanel();}
          await refresh(wall,true);
        }catch(error){notice.textContent=error.message;choose.disabled=false;}
      });
      content.append(label,choose);
    }
    function updatePanel(){
      if(!selected)return;
      const {monitor,wall}=selected,data=waitingForRead?undefined:snapshots.get(snapshotKey(wall));
      if(monitor.role==='routines')showRoutines(wall,data);
      // Keep the order list in place when inventory details above the viewport change height.
      const offset=inventory?.isConnected?panel.scrollTop-inventory.offsetTop-inventory.offsetHeight:-1;
      if(monitor.role==='orders')showOrders(data,wall);
      if(monitor.role==='new_order')showForm(data);
      if(monitor.role==='human_station')showStation(data,wall);
      if(offset>=0&&inventory?.isConnected)panel.scrollTop=inventory.offsetTop+inventory.offsetHeight+offset;
      connection.textContent=waitingForRead?'Stand wird aktualisiert …':
        data?.error?(demo?data.message||'Das Browser-Journal ist momentan nicht erreichbar.':
        'Das lokale Journal ist momentan nicht erreichbar.'):
        demo?backend.sessionNotice||'Synthetischer Lauf in dieser Browser-Sitzung.':
        !backend?'Der Monitorserver stellt das lokale Journal bereit.':
        data&&!data.write_enabled&&monitor.role==='new_order'?'Diese Sitzung hat Lesezugriff.':'';
      showJournalSelection(data,wall);
    }
    async function refresh(wall,fresh=false){
      const key=snapshotKey(wall);
      if(!backend||(updates.has(key)&&!fresh))return;
      // Discard older background reads after opening a panel or committing a change.
      const request={};
      updates.set(key,request);
      let snapshot;
      try{
        snapshot=await backend(wall.station_id?'read_station':'read',wall.station_id||wall.department_id);
      }catch(error){
        snapshot={error:true,write_enabled:false};
        if(demo){
          snapshot.message=error.message;
          if(error.journals)snapshot.journals=error.journals;
        }
      }
      if(updates.get(key)!==request)return;
      updates.delete(key);
      const current=selected?.wall===wall;
      if(!(current&&waitingForRead)&&JSON.stringify(snapshot)===JSON.stringify(snapshots.get(key)))return;
      snapshots.set(key,snapshot);
      for(const monitor of wall.monitors)paint(wall,monitor);
      if(current){waitingForRead=false;updatePanel();}
      requestRender();
    }
    async function submitOrder(event){
      event.preventDefault();
      const {wall}=selected;
      if(!snapshots.get(snapshotKey(wall))?.write_enabled||pending?.sending||form.submit.disabled)return;
      const values={order_id:form.name.value.trim()};
      if(!form.rack.disabled)values.rack_id=form.rack.value;
      for(const field of form.fields)values[field.name]=field.value;
      if(form.plan.value)values.routine_id=form.plan.value;
      if(!form.station.disabled&&form.station.value)values.station_id=form.station.value;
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
        await refresh(wall,true);
      }catch(error){
        if(selected?.wall===wall&&selected.monitor.role==='new_order')notice.textContent=error.message;
      }finally{
        request.sending=false;
        if(selected?.wall===wall)updatePanel();
      }
    }
    async function advanceOrder(wall,row){
      if(advancing?.sending)return;
      const signature=JSON.stringify([snapshotKey(wall),row.order_id,row.next_step]);
      if(advancing?.signature!==signature){
        advancing={signature,request_id:'Department.Step.'+crypto.randomUUID()};
      }
      const request=advancing;
      request.sending=true;
      updatePanel();notice.textContent='Routineschritt wird ausgeführt …';
      try{
        if(row.protocol&&row.next_step==='start')protocol.checkStart(row.routine_id);
        const reply=await backend(wall.station_id?'advance_station':'advance',wall.station_id||wall.department_id,
          {order_id:row.order_id,step:row.next_step,
          request_id:request.request_id});
        advancing=null;
        if(row.protocol){
          if(reply.request_id!==request.request_id||reply.order.order_id!==row.order_id||!reply.order.protocol||
             reply.order.routine_id!==row.routine_id)
            throw Error('Auftragskennung stimmt nicht überein.');
          if(row.next_step==='start'&&reply.order.status==='running'){
            protocol.start(row.routine_id,row.order_id,async args=>{
              const result=await backend('advance',wall.department_id,args);
              if(result.request_id!==args.request_id||result.order.order_id!==row.order_id||!result.order.protocol||
                 result.order.routine_id!==row.routine_id||
                 result.order.status!==(args.step===row.steps.at(-1).id?'completed':'running')||
                 !result.order.steps.some(s=>s.id===args.step&&s.status==='completed'))
                throw Error('Bestätigung für '+args.step+' fehlt.');
              await refresh(wall);
            });
          }else if(row.next_step==='cancel'&&reply.order.status==='cancelled')protocol.cancel(row.order_id);
          else throw Error('Der Protokollstatus wurde nicht bestätigt.');
        }
        if(selected?.wall===wall)notice.textContent='';
        await refresh(wall,true);
      }catch(error){
        if(selected?.wall===wall)notice.textContent=error.message;
      }finally{
        request.sending=false;
        if(selected?.wall===wall)updatePanel();
      }
    }
    function close(restoreFocus=false){
      if(panel.hidden)return;
      selected=null;form=null;inventory=null;waitingForRead=false;panel.hidden=true;
      if(restoreFocus)focusCanvas();
    }
    closeButton.addEventListener('click',()=>close(true));
    panel.addEventListener('keydown',event=>{if(event.code==='Escape')close(true);});
    if(backend)setInterval(()=>{
      // The local journal serializes reads and writes. The writer requests a fresh view on completion.
      if(document.hidden||pending?.sending||advancing?.sending)return;
      for(const wall of walls)if(selected?.wall===wall||visible(wall))refresh(wall);
    },2000);
    function selectMonitor(wall,role){
      ui.open(wall.monitors.find(row=>row.role===role).id);
    }
    const ui={textures,aspect,close,refresh,
      open(id){
        const row=monitors.get(id);
        if(!row)return {status:'unavailable'};
        selected=row;form=null;inventory=null;panel.hidden=false;
        waitingForRead=Boolean(backend&&['orders','human_station'].includes(row.monitor.role));
        content.replaceChildren();connection.textContent='';notice.textContent='';
        if(stationShortcut)stationShortcut.hidden=row.monitor.role!=='orders';
        heading.textContent=row.wall.label+' · '+titles[row.monitor.role];
        updatePanel();closeButton.focus();panel.scrollTop=0;
        refresh(row.wall,waitingForRead);
        return {status:'accepted',department_id:row.wall.department_id,monitor_role:row.monitor.role};
      }
    };
    return ui;
  }
  return {create,titles};
})();
