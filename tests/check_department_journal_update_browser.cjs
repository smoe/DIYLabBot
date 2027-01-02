/* Check an actual archive update, ambiguous saved states and failed restoration. */
// Usage: node check_department_journal_update_browser.cjs <old site> <new site> <playwright> <chrome>
const assert=require('node:assert/strict');
const fs=require('node:fs');
const http=require('node:http');
const path=require('node:path');
const [oldSite,newSite,modulePath,chrome]=process.argv.slice(2);
assert(oldSite&&newSite&&modulePath&&chrome,'Supply two static sites, Playwright and Chromium');
const {chromium}=require(modulePath);

async function check(){
  const roots={old:await fs.promises.realpath(oldSite),new:await fs.promises.realpath(newSite)};
  const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json',
    '.wasm':'application/wasm','.zip':'application/zip','.gz':'application/gzip'};
  const server=http.createServer(async(request,response)=>{
    try{
      assert(['GET','HEAD'].includes(request.method));
      const url=new URL(request.url,'http://127.0.0.1');
      const match=/^\/(old|new)\/(.*)$/.exec(decodeURIComponent(url.pathname));
      assert(match);
      const root=roots[match[1]];
      const file=await fs.promises.realpath(path.join(root,match[2],url.pathname.endsWith('/')?'index.html':''));
      assert(file.startsWith(root+path.sep));
      response.writeHead(200,{'Content-Type':mime[path.extname(file)]??'application/octet-stream'});
      if(request.method==='HEAD')response.end();else fs.createReadStream(file).pipe(response);
    }catch{response.writeHead(404).end();}
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const origin='http://127.0.0.1:'+server.address().port;
  const browser=await chromium.launch({executablePath:chrome,headless:true,
    args:['--enable-gpu','--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle',
      '--use-angle='+(process.platform==='darwin'?'metal':'swiftshader'),'--enable-unsafe-swiftshader']});
  const errors=[];
  let diagnosticPage;
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    diagnosticPage=page;
    page.setDefaultTimeout(60000);
    page.on('pageerror',error=>errors.push(error.message));
    async function visit(page,url){
      const response=await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});assert(response.ok());
      await page.waitForFunction(()=>window.__buildingWalkthrough?.ready,null,{timeout:120000});
      await page.locator('button[data-stop="DepartmentWall.IEGT"]').click();
      await page.waitForFunction(()=>window.__buildingWalkthrough.stopId==='DepartmentWall.IEGT');
    }
    async function open(page,role){
      const canvas=page.locator('#walkthrough-canvas');await canvas.scrollIntoViewIfNeeded();
      const point=await page.evaluate(role=>{
        const data=JSON.parse(document.getElementById('walkthrough-data').textContent);
        const wall=data.department_monitor_walls.find(row=>row.department_id==='IEGT'&&!row.station_id);
        const monitor=wall.monitors.find(row=>row.role===role);
        const view=document.getElementById('walkthrough-canvas'),bounds=view.getBoundingClientRect();
        const p=window.__buildingWalkthrough.projectPoint(monitor.screen_frame.origin_mm);
        return {x:bounds.left+p.x*view.clientWidth/view.width,y:bounds.top+p.y*view.clientHeight/view.height,visible:p.visible};
      },role);
      assert(point.visible);await page.mouse.click(point.x,point.y);
      const panel=page.getByRole('dialog');await panel.waitFor();return panel;
    }
    const storage=page=>page.evaluate(()=>Object.fromEntries(Object.keys(sessionStorage).map(key=>[key,sessionStorage.getItem(key)])));
    const item=(panel,id)=>panel.locator('.department-order-list > li').filter({hasText:id});
    const close=panel=>panel.getByRole('button',{name:'Schließen',exact:true}).click();
    const archive=page=>page.evaluate(()=>JSON.parse(document.getElementById('walkthrough-data').textContent).department_order_browser.archive_sha256);

    await visit(page,origin+'/old/');
    const oldArchive=await archive(page),oldKey='solidcraftbot.order-demo.'+oldArchive;
    let panel=await open(page,'new_order');
    await panel.getByLabel('Routine oder Workflow').selectOption({label:'RackHandover/1'});
    await panel.getByLabel('Auftragskennung').fill('Compat.Release');
    await panel.getByRole('button',{name:'Auftrag anlegen',exact:true}).click();
    await panel.getByText('Auftrag Compat.Release wurde angelegt.',{exact:true}).waitFor();
    await close(panel);panel=await open(page,'orders');
    await item(panel,'Compat.Release').getByRole('button',{name:'Rack freigeben',exact:true}).click();
    await item(panel,'Compat.Release').getByRole('button',{name:'Synthetischen Transport ausführen',exact:true}).waitFor();
    const firstSaved=(await storage(page))[oldKey];assert(firstSaved);
    console.error('Old archive: released order saved.');

    await visit(page,origin+'/new/');
    const newArchive=await archive(page);assert.notEqual(newArchive,oldArchive);
    panel=await open(page,'orders');
    await item(panel,'Compat.Release').getByRole('button',{name:'Synthetischen Transport ausführen',exact:true}).waitFor();
    await panel.getByText('Kompatibles Demo-Journal weiterverwendet.',{exact:true}).waitFor();
    let saved=await storage(page);
    const pointer=Object.keys(saved).find(key=>key.startsWith('solidcraftbot.order-demo.active.v1.'));
    assert(pointer);assert.equal(saved[pointer],oldKey);assert.equal(saved[oldKey],firstSaved);
    assert(!saved['solidcraftbot.order-demo.'+newArchive]);
    console.error('New archive: existing bytes and legacy storage key retained.');
    await item(panel,'Compat.Release').getByRole('button',{name:'Synthetischen Transport ausführen',exact:true}).click();
    await item(panel,'Compat.Release').getByRole('button',{name:'Annahme bestätigen',exact:true}).waitFor();
    await visit(page,origin+'/new/bf01/');panel=await open(page,'orders');
    await item(panel,'Compat.Release').getByRole('button',{name:'Annahme bestätigen',exact:true}).click();
    await item(panel,'Compat.Release').getByText(/ · Abgeschlossen$/).waitFor();
    assert.equal((await storage(page))[pointer],oldKey);
    await close(panel);panel=await open(page,'new_order');
    await panel.getByLabel('Routine oder Workflow').selectOption({label:'RackHandover/1'});
    await panel.getByLabel('Testrack').selectOption('SYN.Async.Rack02');
    await panel.getByLabel('Auftragskennung').fill('Choice.Second');
    await panel.getByRole('button',{name:'Auftrag anlegen',exact:true}).click();
    await panel.getByText('Auftrag Choice.Second wurde angelegt.',{exact:true}).waitFor();
    const secondSaved=(await storage(page))[oldKey];assert.notEqual(secondSaved,firstSaved);
    console.error('Root/fleet continuation: transport and acceptance completed.');

    const choicePage=await browser.newPage({viewport:{width:1440,height:900}});
    diagnosticPage=choicePage;
    choicePage.setDefaultTimeout(60000);choicePage.on('pageerror',error=>errors.push(error.message));
    const first='solidcraftbot.order-demo.'+'a'.repeat(64),second='solidcraftbot.order-demo.'+'b'.repeat(64);
    await choicePage.addInitScript(({first,second,firstSaved,secondSaved})=>{
      if(sessionStorage.getItem('qa.seeded'))return;
      sessionStorage.setItem(first,firstSaved);sessionStorage.setItem(second,secondSaved);
      sessionStorage.setItem('qa.seeded','1');
    },{first,second,firstSaved,secondSaved});
    await visit(choicePage,origin+'/new/');panel=await open(choicePage,'orders');
    await panel.getByLabel('Gespeichertes Demo-Journal').waitFor();
    saved=await storage(choicePage);
    assert(!Object.keys(saved).some(key=>key.startsWith('solidcraftbot.order-demo.active.v1.')));
    assert.equal(saved[first],firstSaved);assert.equal(saved[second],secondSaved);
    await panel.getByLabel('Gespeichertes Demo-Journal').selectOption(second);
    await panel.getByRole('button',{name:'Journal weiterverwenden',exact:true}).click();
    await item(panel,'Choice.Second').getByText(/ · Angelegt$/).waitFor();
    saved=await storage(choicePage);
    const chosen=Object.keys(saved).find(key=>key.startsWith('solidcraftbot.order-demo.active.v1.'));
    assert.equal(saved[chosen],second);assert.equal(saved[first],firstSaved);assert.equal(saved[second],secondSaved);
    console.error('Explicit choice: selected journal retained without a rewrite.');

    await choicePage.evaluate(second=>sessionStorage.setItem(second,'corrupt journal'),second);
    await visit(choicePage,origin+'/new/');panel=await open(choicePage,'orders');
    await panel.getByText(/Das gespeicherte Demo-Journal kann mit diesen Quellen nicht geöffnet werden/).waitFor();
    assert.equal(await panel.locator('[data-inventory-station]').count(),0);
    saved=await storage(choicePage);
    assert.equal(saved[second],'corrupt journal');assert.equal(saved[chosen],second);
    assert.equal(saved[first],firstSaved);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({passed:true,old_archive:oldArchive,new_archive:newArchive,
      clean_restore_keeps_exact_storage_bytes:true,legacy_key_reused:true,
      root_fleet_continuation:true,explicit_selection:true,corruption_blocks_without_replacement:true}));
  }catch(error){
    console.error('Panel at failure:',await diagnosticPage?.getByRole('dialog').textContent().catch(()=>''));
    console.error('Page errors:',JSON.stringify(errors));
    throw error;
  }finally{
    await browser.close();
    const closed=new Promise(resolve=>server.close(resolve));server.closeAllConnections();await closed;
  }
}
check().catch(error=>{console.error(error);process.exitCode=1;});
