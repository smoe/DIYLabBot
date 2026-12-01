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

    await navigate(url);
    if(screenshot)await page.screenshot({path:screenshot});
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
