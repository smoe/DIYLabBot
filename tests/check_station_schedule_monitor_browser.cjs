/* Exercise the CF01 station monitor in its rendered walkthrough. */
// Usage: node check_station_schedule_monitor_browser.cjs <preview URL> <playwright> <chrome>
const assert = require('node:assert/strict');
const [url, modulePath, chrome] = process.argv.slice(2);
assert(url && modulePath && chrome, 'Supply the local preview URL, Playwright and Chromium');
const {chromium} = require(modulePath);

async function check() {
  const browser = await chromium.launch({executablePath: chrome, headless: true,
    args: ['--enable-gpu', '--enable-webgl', '--ignore-gpu-blocklist', '--use-gl=angle',
      '--use-angle=' + (process.platform === 'darwin' ? 'metal' : 'swiftshader'), '--enable-unsafe-swiftshader']});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const requests = new Set(), errors = [];
    page.on('request', request => requests.add(request.url()));
    page.on('pageerror', error => errors.push(error.message));
    await page.clock.install({time: new Date('2026-12-01T12:00:00Z')});
    const response = await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 120000});
    assert(response.ok());
    await page.waitForFunction(() => window.__buildingWalkthrough?.ready ||
      document.getElementById('walkthrough-error')?.hidden === false, null, {timeout: 120000});
    assert.equal(await page.evaluate(() => window.__buildingWalkthrough?.ready), true,
      await page.locator('#walkthrough-error').textContent());
    await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now() + 100)));

    const {wall, cycleStop, sensitivity} = await page.evaluate(() => {
      const source = JSON.parse(document.getElementById('walkthrough-data').textContent);
      return {wall: source.station_monitors.find(row => row.station_id === 'CF01'),
        cycleStop: source.lab3003_cf01_cycle.stop_id, sensitivity: source.settings.look_sensitivity};
    });
    const schedule = wall?.schedule;
    assert.equal(schedule?.format, 'solidcraftbot.station-monitor-schedule/2');
    assert.equal(schedule?.mode, 'synthetic_demo');
    assert.equal(schedule.clock, 'cf01_cycle_model_seconds');
    assert.deepEqual(schedule.rows.map(row => row.id), ['rotor', 'gripper']);
    assert.deepEqual(schedule.workflow_steps.map(step => step.kind),
      ['centrifuge', 'pipetting', 'centrifuge', 'pipetting', 'centrifuge', 'pipetting', 'centrifuge']);
    assert(schedule.workflow_steps.filter(step => step.kind === 'pipetting')
      .every(step => step.start_s === null && step.end_s === null));
    const steps = new Map(schedule.workflow_steps.map(step => [step.id, step]));
    const firstStep = schedule.workflow_steps[0], nextStep = schedule.workflow_steps[2];
    const stationBars = schedule.reservations.filter(bar => bar.resource_id === 'rotor');
    assert(stationBars.every(bar => bar.order_id === schedule.current_order_id));
    const screen = wall.monitors[0];
    const panel = page.getByRole('dialog', {name: 'CF01 · Belegung'});
    const station = panel.locator('[data-schedule-scope="station"]');
    const resources = panel.locator('[data-schedule-scope="resources"]');
    const workflow = panel.getByRole('list', {name: 'Arbeitsfolge'});
    const current = panel.locator('[data-station-status="current"]');
    const remaining = panel.locator('[data-station-status="remaining"]');
    const following = panel.locator('[data-station-status="following"]');
    const canvas = page.locator('#walkthrough-canvas');
    const snapshot = () => page.evaluate(() => window.__buildingWalkthrough.lab3003CF01);
    const activeCount = surface => surface.locator('[data-active="true"]').count();
    const timeLabel = value => new Intl.NumberFormat('de-DE', {maximumFractionDigits: 1}).format(value) + ' s';
    const prognosis = nextStep.start_s === null?'Nächstes Fenster · '+nextStep.label+' · Termin offen':
      'Prognose · '+nextStep.label+' · '+timeLabel(nextStep.start_s)+' bis '+timeLabel(nextStep.end_s);

    async function openScreen() {
      await page.locator(`#walkthrough-stops button[data-stop="${cycleStop}"]`).click({force: true});
      await page.clock.fastForward(18);
      assert.equal(await page.evaluate(() => window.__buildingWalkthrough.stopId), cycleStop);
      await canvas.scrollIntoViewIfNeeded();
      const camera = await page.evaluate(() => window.__buildingWalkthrough.camera);
      const [x,y,z] = screen.screen_frame.origin_mm.map((value,axis) => value-camera.eye_mm[axis]);
      const turn = Math.atan2(y,x)-camera.yaw_rad;
      const dx = -Math.atan2(Math.sin(turn),Math.cos(turn))/sensitivity;
      const dy = (camera.pitch_rad-Math.atan2(z,Math.hypot(x,y)))/sensitivity;
      const box = await canvas.boundingBox(), cx = box.x+box.width/2, cy = box.y+box.height/2;
      const drags = Math.max(1,Math.ceil(Math.abs(dx)/(box.width/4)),Math.ceil(Math.abs(dy)/(box.height/4)));
      for (let index=0;index<drags;index++){
        await page.mouse.move(cx,cy);await page.mouse.down();
        await page.mouse.move(cx+dx/drags,cy+dy/drags,{steps:4});await page.mouse.up();
      }
      await page.clock.fastForward(18);
      const point = await canvas.evaluate((view, origin) => {
        view.scrollIntoView({block: 'center', inline: 'nearest'});
        const projected = window.__buildingWalkthrough.projectPoint(origin);
        const bounds = view.getBoundingClientRect();
        return {x: bounds.left + projected.x * view.clientWidth / view.width,
          y: bounds.top + projected.y * view.clientHeight / view.height, visible: projected.visible};
      }, screen.screen_frame.origin_mm);
      assert(point.visible, 'The CF01 monitor must be visible by looking up from the workplace');
      await page.mouse.click(point.x, point.y);
      const hit = await page.evaluate(() => window.__buildingWalkthrough.lastInteraction);
      assert.equal(hit?.status, 'accepted', JSON.stringify(hit));
      assert.equal(hit.monitor_id, screen.id);
      await panel.waitFor();
      assert.equal(await page.evaluate(() => window.__buildingWalkthrough.stopId), cycleStop,
        'Opening the monitor details leaves the camera at the workplace');
    }

    await openScreen();
    const first = await snapshot();
    assert.equal(first?.state, 'ready');
    assert.equal(first.time_s, 0);
    assert.equal(await activeCount(panel), 0, 'Demo without playback must not show active occupancy');
    assert.equal(await remaining.isVisible(), false);
    await panel.getByText(schedule.current_order_id + ' · ' + schedule.order_label, {exact: true}).waitFor();
    await panel.getByText('Modellzeit 0 s · Bereit', {exact: true}).waitFor();
    assert.equal(await current.textContent(), 'Vorgesehen · ' + firstStep.label);
    assert.equal(await following.textContent(), prognosis);
    assert.deepEqual(await workflow.locator('[data-step-id]').evaluateAll(items => items.map(item =>
      [item.dataset.stepId, item.dataset.stepKind, item.firstChild.textContent.trim()])),
    schedule.workflow_steps.map(step => [step.id, step.kind, step.label]));
    await panel.getByText(/Pipettierarbeiten haben im Plan keine eigene CF01-Belegung/).waitFor();
    assert.equal(await station.locator('[data-resource-id]').count(), 1);
    assert.deepEqual(await station.locator('[data-order-id]').evaluateAll(items => items.map(item => item.dataset.stepId)),
      stationBars.map(bar => bar.step_id));
    for (const row of schedule.rows) await resources.getByText(row.label, {exact: true}).waitFor();
    const names = new Map(schedule.rows.map(row => [row.id, row.label]));
    for (const row of schedule.undated) {
      await panel.getByText(steps.get(row.step_id).label + ' · ' + row.resource_ids.map(id => names.get(id)).join(', '),
        {exact: true}).waitFor();
    }
    const rendered = await resources.locator('[data-order-id]').evaluateAll(items => items.map(item => [
      item.closest('[data-resource-id]').dataset.resourceId, item.dataset.orderId, item.dataset.stepId, item.dataset.kind,
      Number(item.dataset.startS), Number(item.dataset.endS),
    ]));
    assert.deepEqual(rendered.sort(), schedule.reservations.map(bar =>
      [bar.resource_id, bar.order_id, bar.step_id, bar.state, bar.start_s, bar.end_s]).sort());

    await panel.getByRole('button', {name: 'Schließen'}).click({force: true});
    const play = page.locator('#walkthrough-cf01-play');
    await play.click({force: true});
    assert.equal((await snapshot()).state, 'playing');
    const firstInterval = schedule.reservations.filter(row =>
      row.resource_id === 'gripper' && row.state === 'cycle' && row.end_s - row.start_s > 0.25)
      .sort((a, b) => a.start_s - b.start_s)[0];
    assert(firstInterval, 'A visible demo interval is required for the runtime-clock check');
    const target = (firstInterval.start_s + firstInterval.end_s) / 2;
    await page.clock.fastForward(Math.ceil(target * 1000 / first.playback_rate));
    await openScreen();
    const running = await snapshot();
    assert(running.time_s >= target && running.state === 'playing');
    const active = schedule.reservations.filter(bar =>
      bar.state === 'cycle' && bar.start_s <= running.time_s && running.time_s < bar.end_s);
    assert(active.length > 0, 'The test must reach an explicit current interval');
    assert.equal(await activeCount(resources), active.length);
    assert.equal(await activeCount(station), 1);
    assert.equal(await panel.locator('[data-active="true"][data-kind="forecast"]').count(), 0);
    assert.equal(await workflow.locator('[aria-current="step"]').getAttribute('data-step-id'), firstStep.id);
    assert.equal(await current.textContent(), 'Aktueller Schritt · ' + firstStep.label);
    assert.equal(await remaining.textContent(),
      'Restzeit der Stationsbelegung · ' + timeLabel(firstStep.end_s - running.time_s));
    await panel.getByText('Modellzeit ' + timeLabel(running.time_s) + ' · Läuft', {exact: true}).waitFor();
    await panel.getByRole('button', {name: 'Schließen'}).click({force: true});

    await page.clock.fastForward(Math.ceil((running.duration_s - running.time_s) * 1000 / running.playback_rate) + 32);
    await openScreen();
    const finished = await snapshot();
    assert.equal(finished.state, 'completed');
    assert.equal(finished.time_s, finished.duration_s);
    const released = schedule.cycle_release_observed && finished.transport_ready;
    const after = released?(nextStep.start_s > finished.time_s?'CF01 im Plan frei bis zum nächsten Fenster':
      'Stationsbelegung im Modell beendet'):'Freigabe unbekannt';
    assert.equal(await current.textContent(), after);
    assert.equal(await remaining.isVisible(), false);
    assert.equal(await following.textContent(), prognosis, 'The next station window stays a forecast');
    assert.equal(await activeCount(panel), 0);
    assert.equal(await workflow.locator('[aria-current="step"]').count(), 0);
    await panel.getByRole('button', {name: 'Schließen'}).press('Escape');
    assert.equal(await panel.isVisible(), false);
    const additionalRequests = [...requests].filter(value =>
      value !== response.url() && new URL(value).pathname !== '/favicon.ico');
    assert.deepEqual(additionalRequests, [], 'Synthetic schedule requires no external requests');
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({passed: true, monitor: screen.id, rows: schedule.rows.length,
      workflow_steps: steps.size, station_windows: stationBars.length,
      timed_intervals: rendered.length, undated_orders: schedule.undated.length,
      active_model_time_s: running.time_s, remaining_model_time_s: firstStep.end_s - running.time_s,
      cf01_model_release: Boolean(released), extra_requests: additionalRequests.length}));
  } finally {
    await browser.close();
  }
}

check().catch(error => {console.error(error); process.exitCode = 1;});
