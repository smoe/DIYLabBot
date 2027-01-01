/* Exercise projected monitors with the local journal or the staged Pages demo. */
// Usage: node check_department_monitor_wall_browser.cjs [--public] <URL or Pages directory> <playwright> <chrome> [screenshot]
const assert=require('node:assert/strict');
const fs=require('node:fs');
const http=require('node:http');
const path=require('node:path');
const args=process.argv.slice(2);
const publicMode=args[0]==='--public';
if(publicMode)args.shift();
const [target,modulePath,chrome,screenshot]=args;
assert(target&&modulePath&&chrome,'Supply the viewer URL or Pages directory, Playwright and Chromium');
const {chromium}=require(modulePath);
const wallStop='DepartmentWall.IEGT';
const journalRequest=url=>new URL(url,'http://127.0.0.1').pathname.split('/').includes('__department_orders');

async function servePages(directory,journalRequests){
  const root=await fs.promises.realpath(directory);
  const prefix='/DIYLabBot/';
  const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.mjs':'text/javascript',
    '.json':'application/json','.wasm':'application/wasm','.zip':'application/zip','.gz':'application/gzip'};
  const server=http.createServer(async (request,response)=>{
    if(journalRequest(request.url))journalRequests.add(request.url);
    try{
      const requested=decodeURIComponent(new URL(request.url,'http://127.0.0.1').pathname);
      if(!['GET','HEAD'].includes(request.method)||!requested.startsWith(prefix)){
        response.writeHead(404).end();return;
      }
      const relative=requested.slice(prefix.length);
      const file=await fs.promises.realpath(path.join(root,relative,requested.endsWith('/')?'index.html':''));
      if(!file.startsWith(root+path.sep)){response.writeHead(404).end();return;}
      const info=await fs.promises.stat(file);
      if(!info.isFile()){response.writeHead(404).end();return;}
      response.writeHead(200,{'Content-Type':mime[path.extname(file)]??'application/octet-stream',
        'Content-Length':info.size});
      if(request.method==='HEAD'){response.end();return;}
      fs.createReadStream(file).on('error',()=>response.destroy()).pipe(response);
    }catch{
      response.writeHead(404).end();
    }
  });
  await new Promise((resolve,reject)=>server.once('error',reject).listen(0,'127.0.0.1',resolve));
  return {server,url:`http://127.0.0.1:${server.address().port}${prefix}`};
}

async function check(){
  const journalRequests=new Set();
  const pages=publicMode?await servePages(target,journalRequests):null;
  const url=pages?.url??target;
  let browser;
  try{
    browser=await chromium.launch({executablePath:chrome,headless:true,
      args:['--enable-gpu','--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle',
        '--use-angle='+(process.platform==='darwin'?'metal':'swiftshader'),'--enable-unsafe-swiftshader']});
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    page.setDefaultTimeout(publicMode?45000:10000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    if(publicMode)page.context().on('request',request=>{
      if(journalRequest(request.url()))journalRequests.add(request.url());
    });
    const panel=page.getByRole('dialog');
    const orderId=publicMode?'IEGT.Browser.Public':'IEGT.Browser.Test';
    async function ready(){
      await page.waitForFunction(()=>window.__buildingWalkthrough?.ready,null,
        {timeout:publicMode?120000:10000});
      if(publicMode){
        const frames=await page.evaluate(()=>window.__buildingWalkthrough.frames);
        await page.locator(`button[data-stop="${wallStop}"]`).click();
        await page.waitForFunction(({stop,frames})=>{
          const view=window.__buildingWalkthrough;
          return view.stopId===stop&&view.frames>frames;
        },{stop:wallStop,frames},{timeout:120000});
      }
      assert.equal(await page.evaluate(()=>window.__buildingWalkthrough.stopId),wallStop);
    }
    async function clickMonitor(role){
      const point=await page.evaluate(role=>{
        const data=JSON.parse(document.getElementById('walkthrough-data').textContent);
        const monitor=data.department_monitor_walls[0].monitors.find(row=>row.role===role);
        const view=document.getElementById('walkthrough-canvas');
        const bounds=view.getBoundingClientRect();
        const p=window.__buildingWalkthrough.projectPoint(monitor.screen_frame.origin_mm);
        return {x:bounds.left+p.x*view.clientWidth/view.width,
          y:bounds.top+p.y*view.clientHeight/view.height,visible:p.visible};
      },role);
      assert(point.visible,'Screen center must be visible from its wall viewpoint');
      await page.mouse.click(point.x,point.y);
      const hit=await page.evaluate(()=>window.__buildingWalkthrough.lastInteraction);
      assert.equal(hit?.monitor_role,role,JSON.stringify(hit));
      await panel.waitFor();
    }
    async function navigate(destination){
      const response=await page.goto(destination,{waitUntil:'domcontentloaded',timeout:45000});
      assert(response.ok());
      await ready();
    }
    async function expectOrder(status,steps,nextAction){
      const item=panel.getByRole('listitem').filter({has:page.getByText(orderId,{exact:true})});
      await item.getByText('RackHandover/1 · '+status,{exact:true}).waitFor();
      const trace=['ReleaseRack','TransferRack','AcceptRack']
        .map((routine,i)=>routine+' 1 ('+steps[i]+')').join(' → ');
      await item.getByText(trace,{exact:true}).waitFor();
      if(nextAction){
        const button=item.getByRole('button',{name:nextAction,exact:true});
        await button.waitFor();
        return button;
      }
      assert.equal(await item.getByRole('button').count(),0,'Completed order has no next action');
    }
    async function checkServices(){
      const routine=panel.getByLabel('Routine oder Workflow');
      const item=id=>panel.locator('.department-order-list > li').filter({has:page.getByText(id,{exact:true})});
      const step=(id,name)=>item(id).locator('button[data-step="'+name+'"]');
      const metric=(station,name)=>panel.locator(
        `[data-inventory-station="${station}"] [data-metric="${name}"] td[data-variant="tip_10_ul"]`).innerText();
      async function submitService(id,plan,fields){
        await routine.selectOption(plan);
        assert(await panel.getByLabel('Testrack').isHidden());
        assert(await panel.getByLabel('Menschliche Station').isHidden());
        for(const [name,value] of Object.entries(fields)){
          await panel.locator('select[name="'+name+'"]').selectOption(value);
        }
        await panel.getByLabel('Auftragskennung').fill(id);
        await submit.click();
        await panel.getByText('Auftrag '+id+' wurde angelegt.',{exact:true}).waitFor();
      }
      const create=panel.getByRole('button',{name:'Neuer Auftrag'});
      const orders=panel.getByRole('button',{name:'Aufträge anzeigen'});
      for(const plan of ['ReturnRack','CentrifugeReturn']){
        await create.click();
        await submitService(plan,plan,{rack_id:'SYN.Async.Rack02'});
        await orders.click();
        const cycle=plan==='CentrifugeReturn'?['cycle']:[];
        for(const action of ['release','transport','accept',...cycle,'dispatch_return','receive_return']){
          await step(plan,action).click();
        }
        await item(plan).getByText(/ · Abgeschlossen$/).waitFor();
      }
      await create.click();
      await routine.selectOption('TipBoxReplenishment');
      assert.deepEqual((await panel.locator('select[name=variant] option').evaluateAll(rows=>rows.map(r=>r.value))).sort(),
        ['tip_10_ul','tip_200_ul','tip_1000_ul'].sort());
      for(const station_id of ['PS01','PS02']){
        await submitService('Box.'+station_id,'TipBoxReplenishment',{station_id,variant:'tip_10_ul'});
      }
      await submitService('Report','MeasurementReport',{instrument_id:'Qubit'});
      await submitService('Plate','PreparePlate',{});
      await orders.click();
      await item('Box.PS01').getByText(/ · Reserviert$/).waitFor();
      await item('Box.PS02').getByText(/ · Wartet auf Bestand$/).waitFor();
      // Staged Pages builds can still use an older worker without inventory.
      if(!publicMode){
        assert.equal(await metric('PS01','incoming_boxes'),'1');
        assert.equal(await metric('PS02','waiting_boxes'),'1');
        assert.equal(await metric('RF02','reserved_boxes'),'1');
      }
      assert.equal(await step('Box.PS02','supply').count(),0);
      await step('Box.PS01','cancel').click();
      await item('Box.PS02').getByText(/ · Reserviert$/).waitFor();
      await navigate(url);
      await clickMonitor('orders');
      for(const [id,steps] of [
        ['Box.PS02',['supply','deliver','seat']],
        ['Report',['import_report','review_report']],
        ['Plate',['record_plate','receive_plate']]
      ]){
        for(const action of steps)await step(id,action).click();
        await item(id).getByText(/ · Abgeschlossen$/).waitFor();
        if(!publicMode&&id==='Box.PS02'){
          assert.equal(await metric('PS02','free'),'96');
          assert.equal(await metric('PS02','pending_boxes'),'0');
          assert.equal(await metric('PS02','demand'),'—');
        }
        assert.equal(await item(id).getByRole('button').count(),0);
        if(id!=='Box.PS02'){
          await item(id).getByText('Prüfbericht anzeigen').click();
          const result=JSON.parse(await item(id).locator('pre').innerText());
          assert(result.acceptance);
          assert.deepEqual(result.issues,[]);
          if(id==='Plate')assert.equal(Object.keys(result.wells).length,96);
          else assert(Object.keys(result.results).length>0);
        }
      }
      if(!publicMode){
        // Hold the opening read so the pending state is observable even on loopback.
        const path='**/__department_orders/IEGT';
        const pending=panel.getByText('Stand wird aktualisiert …',{exact:true});
        assert.equal(await metric('PS02','free'),'96');
        await panel.getByRole('button',{name:'Schließen'}).click();
        let resume,unavailable=false;
        const gate=new Promise(resolve=>{resume=resolve;});
        await page.route(path,async route=>{
          if(unavailable)return route.fulfill({status:503,json:{error:'Unavailable'}});
          await gate;
          await route.continue();
        });
        try{
          await clickMonitor('orders');
          await pending.waitFor();
          resume();
          await pending.waitFor({state:'hidden'});
          assert.equal(await metric('PS02','free'),'96','An unchanged snapshot must restore the inventory');

          // Fail periodic reads with the inventory still open.
          unavailable=true;
          await panel.getByText('Das lokale Journal ist momentan nicht erreichbar.',{exact:true}).waitFor();
          assert.equal(await panel.locator('[data-inventory-station]').count(),0,'Stale inventory must be removed');
        }finally{
          resume();
          await page.unroute(path);
        }
      }
    }

    await navigate(url);
    if(screenshot)await page.screenshot({path:screenshot});
    if(!publicMode){
      await clickMonitor('orders');
      await panel.locator('[data-inventory-station="PS01"]').getByText(/Noch nicht aufgenommen/).waitFor();
      await panel.getByRole('button',{name:'Schließen'}).click();
    }
    await clickMonitor('routines');
    await panel.getByRole('heading',{name:'Rack freigeben · Version 1'}).waitFor();
    await panel.getByRole('button',{name:'Schließen'}).click();
    await clickMonitor('new_order');
    const submit=panel.getByRole('button',{name:'Auftrag anlegen'});
    if(publicMode)await panel.getByLabel('Routine oder Workflow').selectOption({label:'RackHandover/1'});
    await panel.getByLabel('Auftragskennung').fill(orderId);
    await submit.click();
    await panel.getByText('Auftrag '+orderId+' wurde angelegt.',{exact:true}).waitFor();
    await panel.getByRole('button',{name:'Schließen'}).click();
    await clickMonitor('orders');
    if(publicMode){
      const release=await expectOrder('Angelegt',['Offen','Offen','Offen'],'Rack freigeben');
      await release.click();
      await expectOrder('Für Transport freigegeben',['Abgeschlossen','Reserviert','Offen'],
        'Synthetischen Transport ausführen');

      await navigate(new URL('bf01/',url).href);
      await clickMonitor('orders');
      const transport=await expectOrder('Für Transport freigegeben',['Abgeschlossen','Reserviert','Offen'],
        'Synthetischen Transport ausführen');
      await transport.click();
      const accept=await expectOrder('Wartet auf Annahme',['Abgeschlossen','Abgeschlossen','Bereit'],
        'Annahme bestätigen');
      await accept.click();
      const complete=['Abgeschlossen','Abgeschlossen','Abgeschlossen'];
      await expectOrder('Abgeschlossen',complete);

      await navigate(url);
      await clickMonitor('orders');
      await expectOrder('Abgeschlossen',complete);
      await checkServices();
      assert.deepEqual([...journalRequests],[],'Static demo requested the local journal endpoint');
      assert.deepEqual(errors,[]);
      console.log(JSON.stringify({passed:true,wall:'W057',routines:true,created:orderId,
        steps:['release','transport','accept'],persisted_between_root_and_bf01:true,local_journal_requests:0}));
      return;
    }
    await panel.getByText(orderId,{exact:true}).waitFor();
    await panel.getByText('RackHandover/1 · Angelegt',{exact:true}).waitFor();
    await page.reload({waitUntil:'domcontentloaded'});
    await ready();
    await clickMonitor('orders');
    await panel.getByText(orderId,{exact:true}).waitFor();
    await checkServices();
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({passed:true,wall:'W057',routines:true,created:orderId,persisted_after_reload:true}));
  }finally{
    await browser?.close();
    if(pages){
      const closed=new Promise(resolve=>pages.server.close(resolve));
      pages.server.closeAllConnections();
      await closed;
    }
  }
}

check().catch(error=>{console.error(error);process.exitCode=1;});
