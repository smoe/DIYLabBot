// Usage: node tests/check_lab3003_protocol_browser.cjs <managed/index.html> <playwright> <chrome> [loopback URL]
'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const [file, modulePath, chrome, servedUrl] = process.argv.slice(2);
const {chromium} = require(modulePath || 'playwright');
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const routine = 'Lab3003.TR01.CF01';
const order = 'IEGT.Browser.Lab3003';
const cabinet = 'Lab3003.IslandRight.Door1';

async function serve(index) {
  const root = path.dirname(index);
  const mime = {'.html':'text/html; charset=utf-8', '.js':'text/javascript', '.mjs':'text/javascript',
    '.json':'application/json', '.wasm':'application/wasm', '.zip':'application/zip', '.gz':'application/gzip'};
  const server = http.createServer((request, response) => {
    try {
      const url = decodeURIComponent(new URL(request.url, 'http://127.0.0.1').pathname);
      if (url === '/favicon.ico') return response.writeHead(204).end();
      if (request.method !== 'GET') return response.writeHead(405).end();
      let source;
      if (url === '/index.html') source = index;
      else if (/^\/(bf01|department-orders)\//.test(url)) {
        const resolved = fs.realpathSync(path.join(root, url));
        if (resolved.startsWith(root + path.sep) && fs.statSync(resolved).isFile()) source = resolved;
      }
      if (!source) return response.writeHead(404).end();
      response.writeHead(200, {'Content-Type':mime[path.extname(source)] || 'application/octet-stream',
        'Content-Length':fs.statSync(source).size});
      fs.createReadStream(source).on('error', () => response.destroy()).pipe(response);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
  return server;
}

async function check() {
  const index = fs.realpathSync(file);
  const bytes = fs.readFileSync(index);
  const data = JSON.parse(bytes.toString().match(/<script id="walkthrough-data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
  const {lab3003_cf01_cycle:cycle, tr01_lap:lap} = data;
  assert.equal(data.lab_protocol.id, routine);
  assert(cycle?.docked_start && cycle.return_samples.length === 2 && lap?.half_turn && !lap.autoplay,
    'Expected the order-driven dock, return transfers and half-turn lap.');
  const wall = data.department_monitor_walls.find(row => row.department_id === 'IEGT');
  const door = data.objects.find(row => row.id === cabinet);
  const [begin, end] = data.lab_door_blocked_intervals_s[cabinet][0];
  assert(begin > 0 && end < lap.half_turn.start_s);
  const server = servedUrl ? null : await serve(index);
  let browser;
  const errors = [];
  try {
    const url = servedUrl || 'http://127.0.0.1:' + server.address().port + '/index.html';
    assert.equal(new URL(url).hostname, '127.0.0.1');
    browser = await chromium.launch({executablePath:chrome, headless:true,
      args:['--enable-gpu', '--enable-webgl', '--ignore-gpu-blocklist',
        ...(process.platform === 'darwin' ? ['--use-angle=metal'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])]});
    const page = await browser.newPage({viewport:{width:1440, height:1000}});
    page.setDefaultTimeout(45000);
    page.on('pageerror', error => errors.push(error.message));
    const favicon = new URL('/favicon.ico', url).href;
    page.on('console', message => {
      if (message.type() === 'error' && message.location().url !== favicon) errors.push(message.text());
    });
    page.on('response', response => { if (!response.ok()) errors.push(response.status() + ' ' + response.url()); });
    if (servedUrl) {
      // The embedded native scene is larger than Chromium's inspector cache.
      const response = await page.request.get(url, {timeout:120000});
      assert.equal(digest(await response.body()), digest(bytes), 'The server must provide the supplied export.');
    }
    assert((await page.goto(url, {timeout:120000})).ok());
    await page.waitForFunction(() => window.__buildingWalkthrough?.ready ||
      !document.querySelector('#walkthrough-error').hidden, null, {timeout:120000});
    assert(await page.evaluate(() => window.__buildingWalkthrough?.ready), await page.locator('#walkthrough-error').innerText());
    const canvas = page.locator('#walkthrough-canvas');
    assert(await canvas.evaluate(node => node.getContext('webgl2') instanceof WebGL2RenderingContext));
    const imageHash = async () => digest(await canvas.evaluate(node => node.toDataURL()));
    const snapshot = () => page.evaluate(id => {
      const view = window.__buildingWalkthrough;
      return {stop:view.stopId, frames:view.frames, station:view.lab3003CF01, truck:view.tr01Lap,
        door:view.objects.find(object => object.id === id).state};
    }, cabinet);
    const panel = page.locator('.department-wall-panel');
    async function visitWall() {
      const frames = (await snapshot()).frames;
      await page.locator('button[data-stop="' + wall.id + '"]').click();
      await page.waitForFunction(([id, prior]) => {
        const view = window.__buildingWalkthrough;
        return view.stopId === id && view.frames > prior;
      }, [wall.id, frames]);
    }
    async function monitor(role, title) {
      const origin = wall.monitors.find(row => row.role === role).screen_frame.origin_mm;
      const pixel = await canvas.evaluate((node, point) => {
        const p = window.__buildingWalkthrough.projectPoint(point), rect = node.getBoundingClientRect();
        return {x:rect.left + p.x*rect.width/node.width, y:rect.top + p.y*rect.height/node.height, visible:p.visible};
      }, origin);
      assert(pixel.visible);
      await page.mouse.click(pixel.x, pixel.y);
      const hit = await page.evaluate(() => window.__buildingWalkthrough.lastInteraction);
      assert.equal(hit?.monitor_role, role, JSON.stringify(hit));
      assert.equal(hit.department_id, 'IEGT');
      await panel.getByRole('heading', {name:new RegExp(title + '$')}).waitFor();
    }
    async function idle() {
      const {truck, station} = await snapshot();
      assert.equal(truck.state, 'ready');
      assert.equal(station.state, 'ready');
      assert.equal(truck.time_s, 0);
      assert.equal(station.time_s, 0);
    }
    await idle();
    await visitWall();
    await monitor('new_order', 'Neuer Auftrag');
    await panel.getByLabel('Routine oder Workflow').selectOption({value:routine});
    const rack = panel.getByLabel('Testrack');
    assert(!await rack.isVisible() || await rack.isDisabled(), 'The protocol does not bind a rack.');
    await panel.getByLabel('Auftragskennung').fill(order);
    await panel.getByRole('button', {name:'Auftrag anlegen'}).click();
    await panel.getByText('Auftrag ' + order + ' wurde angelegt.', {exact:true}).waitFor();
    await panel.getByRole('button', {name:'Schließen'}).click();
    await monitor('orders', 'Laufende Aufträge');
    const item = panel.locator('.department-order-list > li').filter({has:page.getByText(order, {exact:true})});
    const start = item.getByRole('button', {name:'Protokoll starten'});
    await start.waitFor();
    await idle();
    if (process.env.LAB3003_SCREENSHOTS)
      await page.screenshot({path:path.join(path.dirname(index), 'order.png')});

    // Advance only the viewer's time inputs. Worker replies, storage, timers,
    // rendering, interlocks and station observations still come from the page.
    await page.evaluate(() => {
      const frame = requestAnimationFrame.bind(window);
      let now = performance.now();
      performance.now = () => now;
      window.requestAnimationFrame = callback => frame(() => callback(now));
      window.advanceViewerTime = ms => new Promise(resolve => {
        now += ms;
        frame(() => resolve());
      });
    });
    async function advance(ms) {
      await page.evaluate(delta => window.advanceViewerTime(delta), ms);
      return snapshot();
    }
    async function until(track, target) {
      // The order journal must acknowledge a reached phase before model time resumes.
      if(track==='station')await page.waitForFunction(()=>
        document.querySelector('#walkthrough-order-progress').textContent.includes('Simulation · Labor'));
      await page.waitForFunction(key => {
        const view = window.__buildingWalkthrough;
        return (key === 'station' ? view.lab3003CF01 : view.tr01Lap).state === 'playing';
      }, track);
      const before = await snapshot();
      const state = before[track];
      assert.equal(state.state, 'playing');
      assert(target > state.time_s && state.playback_rate > 0);
      const after = await advance((target - state.time_s)*1000/state.playback_rate + 1);
      assert(after.frames > before.frames);
      assert(after[track].time_s >= target, track + ' did not reach ' + target);
      return after;
    }
    await start.click();
    await page.waitForFunction(() => window.__buildingWalkthrough.lab3003CF01.state === 'playing');
    const initial = await advance(0);
    assert.equal(initial.stop, cycle.docked_start.stop_id);
    assert.equal(initial.truck.state, 'ready');
    const dockImage = await imageHash();
    for (const sample of cycle.samples) {
      const {station, truck} = await until('station', (sample.grip_s + sample.support_release_s)/2);
      assert.equal(station.held_tube, sample.id);
      assert.equal(truck.time_s, 0);
      assert.notEqual(await imageHash(), dockImage);
      if (process.env.LAB3003_SCREENSHOTS && sample === cycle.samples[0])
        await page.screenshot({path:path.join(path.dirname(index), 'handoff.png')});
    }
    const loaded=await until('station',cycle.steps.filter(step=>step.phase==='seated').at(-1).time_s);
    assert.deepEqual(loaded.station.seated,cycle.samples.map(sample=>sample.id));
    const spinning = await until('station', (cycle.spin_started_s + cycle.brake_started_s)/2);
    assert.deepEqual(spinning.station.seated, cycle.samples.map(sample => sample.id));
    assert(spinning.station.rpm > 0 && spinning.station.lid_locked);
    const braking = await until('station', (cycle.brake_started_s + cycle.stopped_s)/2);
    assert(braking.station.rpm > 0 && braking.station.rpm < spinning.station.rpm);
    const stopped = await until('station', cycle.stopped_s);
    assert.equal(stopped.station.rpm, 0);
    assert.equal(stopped.station.brake_held, true);
    for (const sample of cycle.return_samples) {
      const {station, truck} = await until('station', (sample.grip_s + sample.cassette_release_s)/2);
      assert.equal(station.held_tube, sample.id);
      assert.equal(truck.time_s, 0);
    }
    const {station} = await until('station', cycle.duration_s);
    assert.equal(station.state, 'completed');
    assert.deepEqual(station.returned, cycle.return_samples.map(sample => sample.id));
    assert(station.transport_ready && !station.cover_removed);
    await page.waitForFunction(() => window.__buildingWalkthrough.tr01Lap.state === 'playing');
    // At this point in the aisle the entire bank of doors is clear.
    const moving = await until('truck', 220);
    assert.notDeepEqual(moving.truck.matrix, initial.truck.matrix);
    const leaves = new Set(data.scenes.building.groups
      .filter(group => group.role === 'hinged_cabinet_door')
      .map(group => group.id));
    const cabinets = data.objects.filter(row => Object.hasOwn(lap.fixture_states, row.id)
      && row.moving_body_ids.some(id => leaves.has(id)));
    assert.equal(cabinets.length, 34);
    for (const [action, target] of [['open','open'], ['close','closed']]) {
      const results = await page.evaluate(([ids, command]) =>
        ids.map(id => window.__buildingWalkthrough.command(id, command)), [cabinets.map(row => row.id), action]);
      for (const result of results) assert.equal(result.status, 'accepted', JSON.stringify(result));
      const running = await advance(Math.max(...cabinets.map(row => row.duration_s))*1000 + 1);
      assert.equal(running.truck.state, 'playing');
      const states = await page.evaluate(() => Object.fromEntries(
        window.__buildingWalkthrough.objects.map(row => [row.id, row.state])));
      for (const row of cabinets) assert.equal(states[row.id], target, row.id);
    }

    // Use the ordinary Space picker at the camera derived from the cabinet.
    const view = await page.evaluate(id => window.__buildingWalkthrough.viewObject(id), cabinet);
    assert.equal(view.status, 'accepted');
    async function toggle(expected) {
      await canvas.focus();
      await page.keyboard.press('Space');
      const hit = await page.evaluate(() => window.__buildingWalkthrough.lastInteraction);
      assert.equal(hit?.id, cabinet, JSON.stringify(hit));
      assert.equal(hit.status, 'accepted');
      const result = await advance(door.duration_s*1000 + 1);
      assert.equal(result.door, expected);
      return result.truck;
    }
    const opened = await toggle('open');
    assert.equal(opened.state, 'playing');
    assert(opened.time_s < begin);
    const paused = await advance((end + 1 - opened.time_s)*1000/opened.playback_rate);
    assert.equal(paused.truck.state, 'paused');
    assert(paused.truck.time_s < begin && paused.truck.time_s > begin - 0.01);
    assert.match(await page.locator('#walkthrough-lap-status').innerText(), /schließen/);
    const resume = page.locator('#walkthrough-lap-play');
    await resume.click();
    assert.deepEqual((await advance(1000)).truck, paused.truck, 'An open leaf must prevent resume.');
    assert.equal((await toggle('closed')).state, 'paused');
    await resume.click();
    await until('truck', (begin + end)/2);
    assert.equal(await page.evaluate(id => window.__buildingWalkthrough.command(id, 'open').status, cabinet),
      'rejected_lap_active');
    const pivot = await until('truck', (lap.half_turn.start_s + lap.half_turn.end_s)/2);
    assert.equal(pivot.truck.direction, 'pivot');
    const final = await until('truck', lap.duration_s);
    assert.equal(final.truck.state, 'docked');
    assert.deepEqual(final.truck.pose_mm_rad, lap.points.at(-1).pose_mm_rad);
    assert.deepEqual((await advance(1000)).truck, final.truck, 'The completed lap must not repeat.');
    await visitWall();
    await monitor('orders', 'Laufende Aufträge');
    await item.getByText(data.lab_protocol.label + ' · Abgeschlossen', {exact:true}).waitFor();
    const steps = data.lab_protocol.steps.map(step => step.label + 'Abgeschlossen');
    const completed = item.locator('.protocol-steps > li[data-status="completed"]');
    assert.deepEqual(await completed.allTextContents(), steps);
    assert.equal(await item.getByRole('button').count(), 0);
    await panel.getByRole('button', {name:'Schließen'}).click();

    // The shortcut uses the same journal. A new run can be cancelled,
    // and a reload must preserve both terminal records without replaying.
    const orders = page.locator('#walkthrough-orders');
    const cancelled = order + '.Cancel';
    const second = panel.locator('.department-order-list > li').filter({has:page.getByText(cancelled, {exact:true})});
    await orders.click();
    await panel.getByRole('button', {name:'Neuer Auftrag'}).click();
    await panel.getByLabel('Routine oder Workflow').selectOption({value:routine});
    await panel.getByLabel('Auftragskennung').fill(cancelled);
    await panel.getByRole('button', {name:'Auftrag anlegen'}).click();
    await panel.getByText('Auftrag ' + cancelled + ' wurde angelegt.', {exact:true}).waitFor();
    await panel.getByRole('button', {name:'Aufträge anzeigen'}).click();
    await second.getByRole('button', {name:'Protokoll starten'}).click();
    await page.waitForFunction(() => window.__buildingWalkthrough.lab3003CF01.state === 'playing');
    await until('station', cycle.samples[0].grip_s);
    await orders.click();
    await second.getByRole('button', {name:'Protokoll abbrechen'}).click();
    const cancelledStatus = second.getByText(data.lab_protocol.label + ' · Abgebrochen', {exact:true});
    await cancelledStatus.waitFor();
    await idle();
    await panel.getByRole('button', {name:'Schließen'}).click();
    // Exercise both protocols in one real tab journal. The paused fleet must
    // neither restart the old dock cycle nor lose its independent track timing.
    let fleetResult=null;
    if(data.l01_fleet){
      const config=data.l01_fleet, fleet=config.fleet;
      const controls=page.getByRole('region',{name:'L01-Flottenfahrt'});
      const state=()=>page.evaluate(()=>window.__buildingWalkthrough.l01Fleet);
      const button=name=>controls.getByRole('button',{name});
      async function launch(id){
        await orders.click();
        await panel.getByRole('button',{name:'Neuer Auftrag'}).click();
        await panel.getByLabel('Routine oder Workflow').selectOption({value:config.protocol.id});
        assert(await panel.getByLabel('Testrack').isDisabled());
        await panel.getByLabel('Auftragskennung').fill(id);
        await panel.getByRole('button',{name:'Auftrag anlegen'}).click();
        await panel.getByText('Auftrag '+id+' wurde angelegt.',{exact:true}).waitFor();
        await panel.getByRole('button',{name:'Aufträge anzeigen'}).click();
        const row=panel.locator('.department-order-list > li').filter({has:page.getByText(id,{exact:true})});
        await row.getByRole('button',{name:'Protokoll starten'}).click();
        await controls.waitFor();
        await advance(0);
        const first=await state();
        assert.equal(first.order_id,id);
        assert.equal(first.time_s,0);
        assert.equal(first.playback_rate,1);
        assert.equal(await page.evaluate(()=>window.__buildingWalkthrough.isolated),true);
        return row;
      }
      async function moveTo(seconds){
        await advance(0);
        const before=await state();
        assert(before.playing && before.time_s<seconds, JSON.stringify(before));
        // Cross a receipt boundary by a fraction of a millisecond to avoid
        // rounding below it after the preceding long CF01 test.
        const receiptBoundary=Object.values(config.protocol.checkpoints_s).includes(seconds);
        await advance((seconds-before.time_s)*1000+(receiptBoundary ? .01 :0));
        const current=await state();
        assert(Math.abs(current.time_s-seconds)<1e-6,'Unexpected fleet time '+current.time_s+' at '+seconds);
        return current;
      }
      async function receipt(){
        await page.waitForFunction(()=>!window.__buildingWalkthrough.l01Fleet.pending);
        const current=await state();
        assert.equal(current.error,'');
        return current;
      }
      async function capture(name){
        if(process.env.LAB3003_SCREENSHOTS)
          await page.locator('#walkthrough-stage').screenshot({path:path.join(path.dirname(index),name+'.png')});
      }
      const fleetOrder=await launch(order+'.Fleet');
      const parallel=await moveTo(12);
      assert.deepEqual(parallel.vehicles.map(row=>row.mode),['loading','loading','loading']);
      assert.deepEqual(parallel.owners.map(row=>row.type),['arm','arm','arm']);
      assert.deepEqual(parallel.covers,[false,false,false]);
      assert.equal(await page.locator('.l01-tag:visible').count(),3);
      await capture('loading');
      const overviewImage=await imageHash();
      await button('Pause').click();
      await advance(2000);
      assert.equal((await state()).time_s,12);
      for(const [i,mission] of fleet.missions.entries()){
        await button(new RegExp(mission.id)).click();
        await advance(0);
        assert.equal((await state()).focus,i);
        assert.notEqual(await imageHash(),overviewImage);
        await capture(mission.id);
      }
      await button('Übersicht').click();
      await button('Fortsetzen').click();
      await moveTo(config.protocol.checkpoints_s.load);
      assert.equal((await receipt()).step,'arrive');
      const encounter=await moveTo(46);
      assert.deepEqual(encounter.vehicles.map(v=>v.mode),['driving','retreating','driving']);
      const {room_to_world:frame}=config.binding;
      for(const [index,mission] of fleet.missions.entries()){
        const id='Lab3003_L01_'+mission.id+'_Chassis';
        const matrix=await page.evaluate(id=>window.__buildingWalkthrough.bodyMatrix(id),id);
        const [x,y]=encounter.poses[index];
        for(let i=0;i<3;i++)assert(Math.abs(1000*matrix[12+i]-(frame[i][0]*x+frame[i][1]*y+frame[i][3]))<.01);
      }
      await capture('encounter');
      const command=(id,name)=>page.evaluate(([id,name])=>window.__buildingWalkthrough.command(id,name).status,[id,name]);
      const leaf='Lab3003.RightBench.Door8';
      const [a,b]=config.door_intervals_s[leaf][0];
      assert.equal(await command(leaf,'open'),'accepted');
      await advance(1500);
      await advance((b-46)*1000);
      const blocked=await state();
      assert.equal(blocked.blocked_by,leaf);
      assert(!blocked.playing&&blocked.time_s<a&&blocked.time_s>a-.001);
      assert.equal(await command(leaf,'close'),'accepted');
      await advance(1500);
      await button('Fortsetzen').click();
      await moveTo((a+b)/2);
      assert.equal(await command(leaf,'open'),'rejected_lap_active');
      const mixed=await moveTo(74);
      assert.deepEqual(mixed.vehicles.map(row=>row.mode),['unloading','rerouted','driving']);
      await moveTo(config.protocol.checkpoints_s.arrive);
      assert.equal((await receipt()).step,'unload');
      const last=await moveTo(92);
      assert.equal(last.vehicles.filter(row=>row.mode==='unloading').length,2);
      await capture('unloading');
      await moveTo(fleet.duration_s);
      const done=await receipt();
      assert(done.complete&&!done.playing);
      assert.deepEqual(done.owners.map(row=>row.station),fleet.missions.map(m=>m.to));
      await orders.click();
      await fleetOrder.getByText(config.protocol.label+' · Abgeschlossen',{exact:true}).waitFor();
      assert.deepEqual(await fleetOrder.locator('.protocol-steps > li[data-status="completed"]').allTextContents(),
        config.protocol.steps.map(step=>step.label+'Abgeschlossen'));
      await panel.getByRole('button',{name:'Schließen'}).click();
      await button('Zum Labor').click();
      assert.equal(await state(),null);
      const interrupted=await launch(order+'.Interrupted');
      await moveTo(12);
      await page.reload({timeout:120000});
      await page.waitForFunction(()=>window.__buildingWalkthrough?.ready);
      await orders.click();
      await interrupted.getByText(/Wiedergabe unterbrochen/).waitFor();
      assert.equal(await state(),null);
      await interrupted.getByRole('button',{name:'Protokoll abbrechen'}).click();
      await interrupted.getByText(config.protocol.label+' · Abgebrochen',{exact:true}).waitFor();
      await fleetOrder.getByText(config.protocol.label+' · Abgeschlossen',{exact:true}).waitFor();
      await idle();
      fleetResult={duration_s:done.time_s,parallel_arms:parallel.active_jobs.length,door_pause_s:blocked.time_s,
        program_sha256:fleet.program_sha256};
    }
    await page.reload({timeout:120000});
    await page.waitForFunction(() => window.__buildingWalkthrough?.ready);
    await orders.click();
    await cancelledStatus.waitFor();
    assert.deepEqual(await completed.allTextContents(), steps);
    await idle();
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({passed:true, html_sha256:digest(bytes), order, routine, fleetResult,
      renderer:'webgl2', controlled_viewer_clock:true, returned:station.returned, cancelled, reloaded:true,
      cabinet_count:cabinets.length, cabinet, paused_s:paused.truck.time_s, blocked_s:[begin,end], docked_s:final.truck.time_s}));
  } catch (error) {
    if (errors.length) console.error(errors);
    throw error;
  } finally {
    await browser?.close();
    if (server) {
      server.closeAllConnections();
      await new Promise(resolve => server.close(resolve));
    }
  }
}

check().catch(error => { console.error(error); process.exitCode = 1; });
