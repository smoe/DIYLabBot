/* Render explicit synthetic station reservations on the screen and its detail view. */
const StationScheduleMonitor=(()=>{
  const width=768,height=432,aspect=width/height;
  const colors={
    background:'#102829',foreground:'#f2f7f3',muted:'#b2cdc5',
    cycle:'#80b6d2',forecast:'#92c8a9',active:'#ffd18b',
  };
  const formatSeconds=new Intl.NumberFormat('de-DE',{maximumFractionDigits:1});
  const states={ready:'Bereit',playing:'Läuft',paused:'Pausiert',completed:'Wiedergabe beendet'};
  const kinds={cycle:'Demoablauf',forecast:'Prognose'};
  const seconds=value=>formatSeconds.format(value)+' s';
  const fullName=entry=>(entry.wall.station_name||entry.wall.station_id)+' · Belegung';
  const handoverLabel=handover=>'Übergabe · '+(handover.aisle==='left'?'linker Gang':'rechter Gang');
  const isText=value=>typeof value==='string'&&value.length>0;
  function element(tag,text,className){
    const node=document.createElement(tag);
    if(text!==undefined)node.textContent=text;
    if(className)node.className=className;
    return node;
  }
  function compile(schedule){
    if(schedule===null)return null;
    if(schedule?.format!=='solidcraftbot.station-monitor-schedule/2'||
        schedule.mode!=='synthetic_demo'||schedule.clock!=='cf01_cycle_model_seconds'||
        !isText(schedule.current_order_id)||!isText(schedule.order_label)||typeof schedule.cycle_release_observed!=='boolean'||
        !Array.isArray(schedule.window_s)||
        schedule.window_s.length!==2||!schedule.window_s.every(Number.isFinite)||
        !Array.isArray(schedule.rows)||!schedule.rows.length||
        !Array.isArray(schedule.workflow_steps)||!schedule.workflow_steps.length||
        !Array.isArray(schedule.reservations)||!Array.isArray(schedule.undated)){
      throw Error('Station monitor requires an explicit synthetic model-time schedule.');
    }
    const [start,end]=schedule.window_s;
    if(start<0||end<=start)throw Error('Station schedule needs a nonempty model-time window.');
    const rows=new Map();
    for(const row of schedule.rows){
      if(!isText(row.id)||!isText(row.label)||rows.has(row.id))throw Error('Station schedule rows need unique resource IDs.');
      rows.set(row.id,{...row,reservations:[]});
    }
    const steps=new Map();
    for(const step of schedule.workflow_steps){
      const {id,label,kind,start_s,end_s}=step;
      const dated=Number.isFinite(start_s)&&Number.isFinite(end_s)&&start<=start_s&&start_s<end_s&&end_s<=end;
      if(!isText(id)||!isText(label)||steps.has(id)||!['centrifuge','pipetting'].includes(kind)||
          !(dated||(start_s===null&&end_s===null))){
        throw Error('Station workflow needs explicit steps and bound model intervals.');
      }
      steps.set(id,step);
    }
    const first=schedule.workflow_steps[0];
    if(first.kind!=='centrifuge'||first.start_s===null||!rows.has('rotor')){
      throw Error('The station schedule must start with a timed CF01 reservation.');
    }
    for(const reservation of schedule.reservations){
      const {resource_id,order_id,step_id,start_s,end_s,state}=reservation,step=steps.get(step_id);
      if(!rows.has(resource_id)||order_id!==schedule.current_order_id||step?.kind!=='centrifuge'||
          step.start_s===null||state!==(step===first?'cycle':'forecast')||
          !Number.isFinite(start_s)||!Number.isFinite(end_s)||
          start_s<step.start_s||end_s>step.end_s||end_s<=start_s||
          (resource_id==='rotor'&&(start_s!==step.start_s||end_s!==step.end_s))){
        throw Error('Station reservation needs an explicit interval on a known resource.');
      }
      rows.get(resource_id).reservations.push(reservation);
    }
    const undated=schedule.undated.map(({order_id,step_id,resource_ids})=>{
      if(order_id!==schedule.current_order_id||steps.get(step_id)?.kind!=='centrifuge'||
          !Array.isArray(resource_ids)||!resource_ids.length||
          !resource_ids.every(id=>rows.has(id)))throw Error('Undated orders require known resources.');
      return steps.get(step_id).label+' · '+resource_ids.map(id=>rows.get(id).label).join(', ');
    });
    const station={id:'station',label:'CF01',reservations:rows.get('rotor').reservations};
    const cycle=station.reservations.find(bar=>bar.state==='cycle');
    if(!cycle)throw Error('The CF01 demo has no station reservation.');
    const next=schedule.workflow_steps.slice(1).find(step=>step.kind==='centrifuge');
    const nextWindow=next&&station.reservations.find(bar=>bar.step_id===next.id&&bar.state==='forecast');
    const ratio=time=>Math.max(0,Math.min(1,(time-start)/(end-start)));
    const ticks=Array.from({length:5},(_,index)=>start+(end-start)*index/4);
    return {rows:[...rows.values()],undated,ratio,ticks,steps,station,cycle,next,nextWindow,
      order:schedule.current_order_id+' · '+schedule.order_label,releaseObserved:schedule.cycle_release_observed};
  }
  function projection(schedule,snapshot){
    const time=Number.isFinite(snapshot?.time_s)&&snapshot.time_s>=0?snapshot.time_s:null;
    const state=Object.hasOwn(states,snapshot?.state)?snapshot.state:null;
    const active=new Set();
    if(time!==null&&(state==='playing'||state==='paused')){
      for(const row of schedule.rows)for(const bar of row.reservations){
        if(bar.state==='cycle'&&bar.start_s<=time&&time<bar.end_s)active.add(bar);
      }
    }
    const released=state==='completed'&&snapshot.transport_ready===true&&schedule.releaseObserved;
    return {time,state,active,released};
  }
  function clockLabel({time,state}){
    return time===null?'Keine aktuelle Modellzeit':'Modellzeit '+seconds(time)+(state?' · '+states[state]:'');
  }
  function stationStatus(schedule,projected){
    const step=schedule.steps.get(schedule.cycle.step_id),active=projected.active.has(schedule.cycle);
    let current='Vorgesehen · '+step.label;
    if(active)current='Aktueller Schritt · '+step.label;
    else if(projected.released){
      current=schedule.nextWindow?.start_s>projected.time?'CF01 im Plan frei bis zum nächsten Fenster':
        'Stationsbelegung im Modell beendet';
    }else if(projected.state==='completed'||projected.time>=schedule.cycle.end_s)current='Freigabe unbekannt';
    const remaining=active?'Restzeit der Stationsbelegung · '+seconds(schedule.cycle.end_s-projected.time):'';
    const {next,nextWindow}=schedule;
    const following=!next?'Kein weiteres Stationsfenster im Plan':
      nextWindow?'Prognose · '+next.label+' · '+seconds(nextWindow.start_s)+' bis '+seconds(nextWindow.end_s):
        'Nächstes Fenster · '+next.label+' · Termin offen';
    return {current,remaining,following,activeStep:active?step.id:null};
  }
  function showSummary(nodes,summary,missing=''){
    for(const key of ['current','remaining','following']){
      const text=summary[key]||missing;
      if(nodes[key].textContent!==text)nodes[key].textContent=text;
    }
  }
  function installStyles(){
    const style=element('style',`
      .station-schedule-panel>button{margin:0 0 8px 8px}
      .station-schedule-meta{color:#405f53;margin:0 0 4px}
      .station-schedule-panel output{display:block;font-variant-numeric:tabular-nums;font-weight:650}
      .station-schedule-summary{clear:both;border-left:3px solid #5b8b76;padding-left:10px;margin:12px 0}
      .station-schedule-summary p{margin:3px 0}
      .station-schedule-summary [data-station-status=current]{font-size:14px;font-weight:700}
      .station-schedule-summary [hidden]{display:none}
      .station-schedule-panel h3{margin:14px 0 6px;font-size:14px}
      .station-schedule-workflow{display:grid;grid-template-columns:repeat(auto-fit,minmax(11em,1fr));gap:6px 12px;margin:0;padding-left:22px;font-size:12px}
      .station-schedule-workflow li{padding:4px 5px}
      .station-schedule-workflow li[data-current=true]{background:#ffedc8;border-radius:4px;font-weight:700}
      .station-schedule-workflow li span{display:block;color:#405f53;font-size:11px}
      .station-overview{clear:both;overflow-x:auto}
      .station-overview table{width:100%;min-width:40em;border-collapse:collapse;font-size:12px;line-height:1.45}
      .station-overview th,.station-overview td{padding:9px 8px;text-align:left;vertical-align:top;border-bottom:1px solid #d5e0d6}
      .station-overview thead{background:#e8f0e9;color:#244738}
      .station-overview small{display:block;font-weight:400;color:#405f53}
      .station-overview strong{display:block}
      .station-overview td button{min-height:32px}
      .station-schedule-chart{clear:both;margin:14px 0;color:#eaf5ed;background:#102829;padding:14px;border-radius:8px;overflow-x:auto}
      .station-schedule-chart figcaption{font-size:12px;color:#c5ded1;margin-bottom:8px}
      .station-schedule-axis,.station-schedule-lane{display:grid;grid-template-columns:9em minmax(240px,1fr);gap:10px;align-items:center;font-size:12px}
      .station-schedule-axis{margin-bottom:5px;color:#c5ded1}
      .station-schedule-axis div{position:relative;height:1.2em;font-variant-numeric:tabular-nums}
      .station-schedule-axis div span{position:absolute;transform:translateX(-50%);white-space:nowrap}
      .station-schedule-axis div span:first-child{transform:none}
      .station-schedule-axis div span:last-child{transform:translateX(-100%)}
      .station-schedule-track{position:relative;min-height:32px;margin-bottom:6px;background:#203d3c;border-bottom:1px solid #44645e}
      .station-schedule-lane ul{margin:0;padding:0;list-style:none}
      .station-schedule-lane li{position:absolute;box-sizing:border-box;top:3px;bottom:4px;padding:2px 6px;border:2px solid transparent;border-radius:4px;overflow:hidden;white-space:nowrap;line-height:16px;background:#80b6d2;color:#102829}
      .station-schedule-lane li[data-kind=forecast]{background:#24483e;color:#bce6ce;border:2px dashed #92c8a9}
      .station-schedule-lane li[data-active=true]{background:#ffd18b;color:#102829}
      .station-schedule-cursor{position:absolute;z-index:1;top:0;bottom:0;width:2px;background:#ffd18b;pointer-events:none}
      .station-schedule-legend{display:flex;gap:8px 16px;flex-wrap:wrap;font-size:11px;margin:9px 0 0;color:#c5ded1}
      .station-schedule-legend span:before{content:'';display:inline-block;width:10px;height:7px;margin-right:5px;border-radius:2px;background:var(--swatch)}
      .station-schedule-undated{margin:10px 0 0;padding-left:1.45em;font-size:13px}
    `);
    document.head.append(style);
  }
  function chart(schedule,rows,scope,caption){
    const figure=element('figure',undefined,'station-schedule-chart');
    figure.dataset.scheduleScope=scope;
    figure.append(element('figcaption',caption+' · Modellsekunden'));
    const axis=element('div',undefined,'station-schedule-axis');
    const ticks=element('div');
    axis.setAttribute('aria-hidden','true');
    for(const time of schedule.ticks){
      const label=element('span',seconds(time));
      label.style.left=schedule.ratio(time)*100+'%';
      ticks.append(label);
    }
    axis.append(element('span'),ticks);
    figure.append(axis);
    const bars=new Map(),cursors=[];
    for(const row of rows){
      const lane=element('div',undefined,'station-schedule-lane');
      lane.dataset.resourceId=row.id;
      const track=element('div',undefined,'station-schedule-track');
      const reservations=element('ul');
      reservations.setAttribute('aria-label','Belegungsintervalle · '+row.label);
      for(const bar of row.reservations){
        const item=element('li');
        item.dataset.orderId=bar.order_id;item.dataset.stepId=bar.step_id;item.dataset.kind=bar.state;
        item.dataset.startS=String(bar.start_s);item.dataset.endS=String(bar.end_s);
        const span=schedule.ratio(bar.end_s)-schedule.ratio(bar.start_s);
        item.style.left=schedule.ratio(bar.start_s)*100+'%';item.style.width=span*100+'%';
        const step=schedule.steps.get(bar.step_id).label;
        const description=step+' · '+bar.order_id+' · '+kinds[bar.state]+' · '+seconds(bar.start_s)+' bis '+seconds(bar.end_s);
        item.title=description;
        const label=element('span',step);
        label.setAttribute('aria-hidden','true');
        item.append(element('span',description,'visually-hidden'),label);
        reservations.append(item);
        bars.set(bar,item);
      }
      const cursor=element('span',undefined,'station-schedule-cursor');
      cursor.setAttribute('aria-hidden','true');
      track.append(reservations,cursor);
      cursors.push(cursor);
      lane.append(element('strong',row.label),track);
      figure.append(lane);
    }
    const legend=element('div',undefined,'station-schedule-legend');
    for(const [color,label] of [[colors.cycle,kinds.cycle],[colors.forecast,kinds.forecast],[colors.active,'Aktuell']]){
      const key=element('span',label);
      key.style.setProperty('--swatch',color);
      legend.append(key);
    }
    figure.append(legend);
    return {figure,bars,cursors};
  }
  function workflow(schedule,pipettingStations){
    const list=element('ol',undefined,'station-schedule-workflow'),items=new Map();
    list.setAttribute('aria-label','Arbeitsfolge');
    for(const step of schedule.steps.values()){
      const item=element('li',step.label);
      item.dataset.stepId=step.id;item.dataset.stepKind=step.kind;
      if(step.start_s!==null){
        const interval=seconds(step.start_s)+' bis '+seconds(step.end_s);
        item.append(element('span',step.id===schedule.cycle.step_id?interval:'Prognose · '+interval));
      }else if(step.kind==='pipetting'&&pipettingStations.size){
        const station=pipettingStations.get(step.station_id);
        item.append(element('span',station?.label||'Station offen'));
      }
      list.append(item);items.set(step.id,item);
    }
    return {list,items};
  }
  function draw(entry,projected,summary){
    const {ctx,schedule,wall}=entry;
    ctx.fillStyle=colors.background;ctx.fillRect(0,0,width,height);
    ctx.fillStyle=colors.foreground;ctx.font='650 30px system-ui';
    ctx.fillText(fullName(entry),28,48,width-56);
    ctx.font='19px system-ui';
    if(!schedule){
      ctx.fillText('Keine Belegungsdaten',28,94,width-56);
      if(wall.handover)ctx.fillText(handoverLabel(wall.handover),28,144,width-56);
      for(const [index,step] of (wall.planned_steps||[]).slice(0,4).entries()){
        ctx.fillText(step.order_id+' · '+step.label+' · Termin offen',28,190+32*index,width-56);
      }
      return;
    }
    ctx.fillStyle=colors.muted;
    ctx.fillText(schedule.order,28,83,width-56);
    ctx.fillStyle=colors.foreground;ctx.font='650 25px system-ui';
    ctx.fillText(summary.current,28,128,width-56);
    ctx.fillStyle=colors.muted;ctx.font='19px system-ui';
    if(summary.remaining)ctx.fillText(summary.remaining,28,159,width-56);

    const plot=28,span=width-2*plot,top=223,barHeight=48;
    ctx.fillStyle='#203d3c';ctx.fillRect(plot,top,span,barHeight);
    for(const time of schedule.ticks){
      const x=plot+schedule.ratio(time)*span;
      ctx.fillStyle=colors.muted;ctx.font='15px system-ui';
      ctx.textAlign=time===schedule.ticks.at(-1)?'right':time===schedule.ticks[0]?'left':'center';
      ctx.fillText(seconds(time),x,210);
    }
    ctx.textAlign='left';
    for(const bar of schedule.station.reservations){
      const start=schedule.ratio(bar.start_s);
      const x=plot+start*span,w=(schedule.ratio(bar.end_s)-start)*span;
      const forecast=bar.state==='forecast';
      ctx.fillStyle=forecast?'#24483e':projected.active.has(bar)?colors.active:colors.cycle;
      ctx.fillRect(x,top,w,barHeight);
      if(forecast){
        ctx.setLineDash([6,3]);ctx.strokeStyle=colors.forecast;
        ctx.strokeRect(x,top,w,barHeight);ctx.setLineDash([]);
      }
      ctx.fillStyle=forecast?colors.forecast:colors.background;ctx.font='650 16px system-ui';
      if(w>36)ctx.fillText(schedule.steps.get(bar.step_id).label,x+6,top+30,w-12);
    }
    if(projected.time!==null){
      const x=plot+schedule.ratio(projected.time)*span;
      ctx.fillStyle=colors.active;ctx.fillRect(x-1,top-5,2,barHeight+10);
    }
    ctx.font='16px system-ui';
    for(const [index,[color,label]] of [[colors.cycle,kinds.cycle],[colors.forecast,kinds.forecast],[colors.active,'Aktuell']].entries()){
      const x=28+index*140;ctx.fillStyle=color;ctx.fillRect(x,293,12,10);
      ctx.fillStyle=colors.muted;ctx.fillText(label,x+20,303);
    }
    ctx.fillStyle=colors.foreground;ctx.font='650 19px system-ui';
    ctx.fillText(summary.following,28,351,width-56);
    ctx.fillStyle=colors.muted;ctx.font='16px system-ui';
    ctx.fillText('Synthetischer Plan · '+clockLabel(projected),28,402,width-56);
  }
  function create({walls,host,gl,requestRender,focusCanvas,pendingStations=[],onClose,departmentOrders}){
    const textures=new Map(),monitors=new Map(),entries=[];
    const pipettingStations=new Map([...pendingStations,...walls].filter(row=>row.routine_kind==='pipetting')
      .map(row=>[row.station_id||row.id,row]));
    installStyles();
    const panel=element('section',undefined,'camera-wall-panel station-schedule-panel');
    const title=element('h2'),content=element('div'),button=element('button','Schließen','quiet-button');
    const back=element('button','Zur Übersicht','quiet-button');
    title.id='station-schedule-title';button.type=back.type='button';back.hidden=true;
    panel.hidden=true;panel.setAttribute('role','dialog');panel.setAttribute('aria-labelledby',title.id);
    panel.append(button,back,title,content);host.append(panel);
    let selected=null,details=null,overviewRows=null,snapshot=null;
    function updateDetails(projected,summary){
      if(!details)return;
      const label=clockLabel(projected);
      if(details.clock.textContent!==label)details.clock.textContent=label;
      showSummary(details,summary);
      details.remaining.hidden=!summary.remaining;
      for(const view of details.charts){
        for(const cursor of view.cursors){
          cursor.hidden=projected.time===null;
          if(projected.time!==null)cursor.style.left=selected.schedule.ratio(projected.time)*100+'%';
        }
        for(const [bar,item] of view.bars)item.dataset.active=String(projected.active.has(bar));
      }
      for(const [id,item] of details.steps){
        const current=id===summary.activeStep;
        item.dataset.current=String(current);
        if(current)item.setAttribute('aria-current','step');
        else item.removeAttribute('aria-current');
      }
    }
    function paint(entry){
      const projected=entry.schedule?projection(entry.schedule,snapshot):null;
      const summary=projected?stationStatus(entry.schedule,projected):null;
      const key=projected?JSON.stringify([clockLabel(projected),summary.current,summary.remaining,
        [...projected.active].map(bar=>[bar.resource_id,bar.start_s]),
        projected.time===null?null:Math.round(width*entry.schedule.ratio(projected.time))]):'missing';
      if(key===entry.key)return false;
      entry.key=key;
      draw(entry,projected,summary);
      gl.bindTexture(gl.TEXTURE_2D,entry.texture);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
      gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,gl.RGBA,gl.UNSIGNED_BYTE,entry.surface);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false);
      if(selected===entry&&projected)updateDetails(projected,summary);
      const overview=overviewRows?.get(entry);
      if(overview&&summary)showSummary(overview,summary,'—');
      return true;
    }
    for(const wall of walls){
      const surface=element('canvas');surface.width=width;surface.height=height;
      const texture=gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D,texture);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,width,height,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      const entry={wall,texture,surface,ctx:surface.getContext('2d'),schedule:compile(wall.schedule)};
      entries.push(entry);
      for(const monitor of wall.monitors){
        textures.set(monitor.screen_body_id,texture);
        monitors.set(monitor.id,entry);
      }
      paint(entry);
    }
    function close(restoreFocus=false){
      if(panel.hidden)return;
      panel.hidden=true;selected=null;details=null;overviewRows=null;
      if(restoreFocus){focusCanvas();onClose?.();}
    }
    button.addEventListener('click',()=>close(true));
    back.addEventListener('click',openOverview);
    panel.addEventListener('keydown',event=>{if(event.key==='Escape')close(true);});
    function openOverview(){
      const previous=selected;
      selected=null;details=null;overviewRows=new Map();
      title.textContent='Stationsübersicht';back.hidden=true;panel.hidden=false;
      content.replaceChildren();
      const container=element('div',undefined,'station-overview'),table=element('table');
      table.setAttribute('aria-label','Belegung nach Station');
      const headers=element('tr'),head=element('thead'),body=element('tbody');
      for(const label of ['Station','Auftrag und Schritt','Bis Freigabe','Nächstes Fenster','Datenstand','Ansicht']){
        const header=element('th',label);header.scope='col';headers.append(header);
      }
      head.append(headers);table.append(head,body);container.append(table);content.append(container);
      const stations=entries.map(entry=>({entry,id:entry.wall.station_id,label:entry.wall.station_name,
        location:entry.wall.location_label,planned_steps:entry.wall.planned_steps}));
      const mounted=new Set(stations.map(station=>station.id));
      for(const pending of pendingStations){
        if(!mounted.has(pending.id))stations.push({...pending,location:pending.location_label});
      }
      for(const {entry,id,label,location,planned_steps:plannedSteps=[]} of stations){
        const row=element('tr'),identity=element('th',label||id),order=element('td');
        row.dataset.stationId=id;identity.scope='row';
        if(location)identity.append(element('small',location));
        if(entry?.schedule)order.append(element('strong',entry.schedule.order));
        const current=element('div'),remaining=element('td'),following=element('td');
        current.dataset.stationStatus='current';remaining.dataset.stationStatus='remaining';
        following.dataset.stationStatus='following';order.append(current);
        const source=element('td',entry?.schedule?(entry.wall.reference_schedule?'CF01 · Planungsdemo':'CF01-Demo · Modellzeit'):
          entry?'Kein Zeitplan eingebettet':'Noch kein Stationsmonitor');
        const actions=element('td');
        const monitor=entry?.wall.monitors[0];
        const detail=monitor?element('button','Details','quiet-button'):null;
        if(detail){
          detail.type='button';detail.setAttribute('aria-label','Details zu '+id);
          detail.addEventListener('click',()=>open(monitor.id));
          actions.append(detail);
        }
        const cells={current,remaining,following,detail};
        const summary=entry?.schedule?stationStatus(entry.schedule,projection(entry.schedule,snapshot)):
          {current:'Keine Belegungsdaten'};
        showSummary(cells,summary,'—');
        if(plannedSteps.length){
          const list=element('ul');
          for(const step of plannedSteps)list.append(element('li',step.order_id+' · '+step.label));
          order.append(list);
          following.textContent='Termin offen';
        }
        if(entry)overviewRows.set(entry,cells);
        row.append(identity,order,remaining,following,source,actions);body.append(row);
      }
      (overviewRows.get(previous)?.detail||button).focus();
      return {status:'accepted'};
    }
    function open(monitorId){
      const entry=monitors.get(monitorId);
      if(!entry)return {status:'unavailable'};
      selected=entry;details=null;overviewRows=null;
      title.textContent=fullName(entry);panel.hidden=false;back.hidden=false;
      content.replaceChildren();
      const department=entry.wall.inventory_department_id;
      const openOrders=isText(department)&&departmentOrders?.get(department);
      if(openOrders){
        const inventory=element('button','Stationsinventar · '+department,'quiet-button');
        inventory.type='button';
        inventory.addEventListener('click',()=>{close(true);openOrders();});
        content.append(inventory);
      }
      if(!entry.schedule){
        content.append(element('p','Keine Belegungsdaten'));
        if(entry.wall.handover)content.append(element('p',handoverLabel(entry.wall.handover)));
        if(entry.wall.planned_steps?.length){
          const list=element('ul');
          for(const step of entry.wall.planned_steps)list.append(element('li',step.order_id+' · '+step.label));
          content.append(element('h3','Geplant · Termin offen'),list);
        }
      }else{
        const schedule=entry.schedule;
        const meta=element('p',schedule.order,'station-schedule-meta');
        const clock=element('output'),current=element('p'),remaining=element('p'),following=element('p');
        const summary=element('div',undefined,'station-schedule-summary');
        current.dataset.stationStatus='current';remaining.dataset.stationStatus='remaining';
        following.dataset.stationStatus='following';
        clock.setAttribute('aria-label','Modellzeit der Station');
        clock.setAttribute('aria-live','off');
        summary.append(current,remaining,following,clock);
        const overview=chart(schedule,[schedule.station],'station','Stationsfenster');
        const resources=chart(schedule,schedule.rows,'resources','Belegungsplan der Ressourcen');
        const {list,items}=workflow(schedule,pipettingStations);
        details={clock,current,remaining,following,charts:[overview,resources],steps:items};
        content.append(meta,element('p','Synthetischer Plan'),summary,overview.figure,element('h3','Arbeitsfolge'),list,
          element('p','Pipettierarbeiten haben im Plan keine eigene CF01-Belegung. Ihre Dauer ist hier offen.'),
          element('h3','Ressourcen im Detail'),resources.figure);
        if(schedule.undated.length){
          const list=element('ul',undefined,'station-schedule-undated');
          for(const row of schedule.undated)list.append(element('li',row));
          content.append(element('h3','Ohne Termin'),list);
        }
        const projected=projection(schedule,snapshot);
        updateDetails(projected,stationStatus(schedule,projected));
      }
      button.focus();
      return {status:'accepted',monitor_id:monitorId,station_id:entry.wall.station_id};
    }
    return {textures,aspect,close,open,openOverview,
      update(cf01Snapshot){
        snapshot=cf01Snapshot;
        let changed=false;
        for(const entry of entries)changed=paint(entry)||changed;
        if(changed)requestRender();
      },
    };
  }
  return {create};
})();
