// Usage: node tests/check_walkthrough_visitor_lift_browser.cjs <URL> [playwright] [chrome] [report.json]
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require(process.argv[3] || 'playwright');

(async () => {
  const browser = await chromium.launch({
    headless: true, executablePath: process.argv[4],
    args: ['--enable-webgl', '--ignore-gpu-blocklist', '--use-gl=angle',
      `--use-angle=${process.platform === 'darwin' ? 'metal' : 'swiftshader'}`],
  });
  const report = {passed: false, checkpoints: [], page_errors: []};
  function checkpoint(name) {
    report.checkpoints.push(name);
    console.log(name);
  }
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 950}});
    page.on('pageerror', error => report.page_errors.push(error.message));
    await page.goto(process.argv[2], {timeout: 120000});
    await page.waitForFunction(() => window.__buildingWalkthrough?.ready &&
      window.__buildingFleet?.snapshot?.states.length === 6 &&
      window.__bf01EarlyTransport?.transport.visitorLiftState, null, {timeout: 120000});
    const data = await page.evaluate(() => {
      const manifest = JSON.parse(document.getElementById('walkthrough-data').textContent);
      return {lift: manifest.elevator, sensitivity: manifest.settings.look_sensitivity,
        speed: manifest.settings.walk_speed_mm_s, nav: manifest.navigation};
    });
    const read = () => page.evaluate(() => {
      const walk = window.__buildingWalkthrough, fleet = window.__buildingFleet.snapshot;
      return {camera: walk.camera, lift: walk.elevator,
        visitor: window.__bf01EarlyTransport.transport.visitorLiftState,
        model_s: fleet.model_time_s, paused: fleet.paused, host: fleet.execution_host,
        states: window.__buildingFleet.states.map(item => ({id: item.id, pose: item.pose_xyz_mm}))};
    });
    const canvas = page.locator('#walkthrough-canvas');
    const bounds = await canvas.boundingBox();
    async function align(point) {
      const {camera} = await read();
      const angle = Math.atan2(point[1] - camera.eye_mm[1], point[0] - camera.eye_mm[0]);
      const offset = Math.atan2(Math.sin(camera.yaw_rad-angle), Math.cos(camera.yaw_rad-angle)) / data.sensitivity;
      const x = bounds.x + bounds.width / 2, y = bounds.y + bounds.height / 2;
      const chunks = Math.ceil(Math.abs(offset) / Math.min(400, bounds.width / 3));
      for (let i = 0; i < chunks && Math.abs(offset / chunks) > 7; i++) {
        await page.mouse.move(x, y);
        await page.mouse.down();
        await page.mouse.move(x + offset / chunks, y);
        await page.mouse.up();
      }
    }
    async function walk(point, tolerance = 70) {
      for (let i = 0; i < 35; i++) {
        const before = await read();
        const distance = Math.hypot(...before.camera.eye_mm.slice(0, 2).map((value,j) => value - point[j]));
        if (distance < tolerance) return before;
        await align(point);
        await canvas.focus();
        await page.keyboard.down('w');
        await page.waitForTimeout(Math.max(24, Math.min(350, distance / data.speed * 1000 - 17)));
        await page.keyboard.up('w');
        await page.waitForTimeout(40);
      }
      throw Error('Could not reach ' + JSON.stringify({point, state: await read()}));
    }
    const waitForVisit = (state, level) => page.waitForFunction(([state, level]) => {
      const visit = window.__bf01EarlyTransport.transport.visitorLiftState;
      return visit?.state === state && (!level || visit.level_id === level);
    }, [state, level], {timeout: 115000});

    assert.equal((await read()).host, 'browser_wasm_worker');
    checkpoint('Live browser fleet ready');
    assert.equal(await page.evaluate(id => window.__buildingWalkthrough.viewObject(id).status, data.lift.object_id), 'accepted');
    const call = page.locator('[data-lift-call]');
    await call.click();
    const originId = await call.getAttribute('data-lift-call');
    const origin = data.lift.ports.find(port => port.id === originId);
    assert(origin?.active && origin.level_id === 'EG');
    await waitForVisit('ready', 'EG');
    await page.locator('[data-lift-cancel]').click();
    await waitForVisit('idle');
    await call.click();
    await waitForVisit('ready', 'EG');
    await page.waitForFunction(() => document.querySelector('[data-lift-enter]:enabled'));
    const openLeaves = await page.evaluate(() => window.__buildingWalkthrough.objects
      .filter(item => item.state === 'open').map(item => item.id));
    const groundPorts = data.lift.ports.filter(port => port.active && port.level_id === 'EG');
    assert.equal(groundPorts.length, 2);
    assert(groundPorts.every(port => port.door_object_ids.length === 4 &&
      port.door_object_ids.every(id => openLeaves.includes(id))), 'Both EG lift sides must be open when boarding');
    checkpoint('Call and cancellation acknowledged, both EG doors open');

    const cabin = data.lift.walking.cabin_interior_bounds_mm;
    const inward = origin.side === 'inward';
    const threshold = [cabin[inward ? 'max' : 'min'][0] + (inward ? -55 : 55), origin.cabin_entry_mm[1]];
    const entered = await walk(threshold, 25);
    await waitForVisit('aboard', 'EG');
    assert(entered.lift.boarded || (await read()).lift.boarded, 'Walking enters the same cabin and attaches the camera');
    const destination = 'OG1', floorButton = page.locator('[data-lift-floor="' + destination + '"]');
    await floorButton.click();
    await page.waitForFunction(() => window.__buildingWalkthrough.elevator.last_command?.status === 'rejected_doorway_occupied');
    assert.equal((await read()).visitor.state, 'aboard', 'The worker may not start a ride while the visitor occupies the threshold');
    checkpoint('Keyboard boarding and threshold interlock confirmed');
    await walk(origin.cabin_entry_mm);
    await floorButton.click();
    await waitForVisit('riding', 'EG');
    const out = data.lift.ports.find(port => port.active && port.level_id === destination);
    assert(out);
    await page.waitForFunction(z => {
      const lift = window.__buildingWalkthrough.elevator;
      return lift.value_mm > 50 && lift.value_mm < z - 50;
    }, out.z_mm, {timeout: 90000});
    const during = await read();
    await canvas.focus();
    await page.keyboard.down('w');
    try {
      await page.waitForFunction(({model_s, lift}) => {
        const frame = window.__buildingFleet.snapshot;
        const rendered = window.__buildingWalkthrough.elevator;
        return !frame.paused && rendered.state === 'moving' && rendered.value_mm > lift.value_mm + 1 &&
          frame.model_time_s > model_s;
      }, during, {timeout: 40000});
    } finally {
      await page.keyboard.up('w');
    }
    const progress = await read();
    assert(!progress.paused && progress.lift.boarded);
    assert.equal(progress.camera.level_id, 'EG', 'The camera reports the last real floor during travel');
    assert.deepEqual(progress.camera.eye_mm.slice(0, 2), during.camera.eye_mm.slice(0, 2),
      'Walking translation is locked while the cabin moves');
    assert(progress.camera.eye_mm.every((value, i) => Math.abs(value-progress.lift.attached_eye_mm[i]) < .01),
      'The camera uses the absolute displayed cabin attachment: ' + JSON.stringify(progress));
    report.during_ride = {start_model_s: during.model_s, end_model_s: progress.model_s,
      start_elevation_mm: during.lift.value_mm, end_elevation_mm: progress.lift.value_mm,
      moved_vehicles: progress.states.filter((row, i) => row.pose.some((v, j) =>
        Math.abs(v - during.states[i].pose[j]) > 1)).map(row => row.id)};
    checkpoint('Camera attached to a moving cabin while the autonomous fleet clock advanced');

    await waitForVisit('aboard', destination);
    await page.waitForFunction(() => window.__buildingWalkthrough.elevator.walking_allowed);
    await walk(out.exit_eye_mm);
    await waitForVisit('idle');
    await page.waitForFunction(() => !window.__buildingWalkthrough.elevator.boarded);
    const final = await read();
    assert(!final.lift.boarded && final.camera.level_id === destination && !final.paused);
    assert.deepEqual(report.page_errors, []);
    report.destination = destination;
    checkpoint('Keyboard exit cleared the threshold and released the cabin');
    report.passed = true;
  } finally {
    await browser.close();
    if (process.argv[5]) fs.writeFileSync(process.argv[5], JSON.stringify(report, null, 2) + '\n');
  }
  console.log(JSON.stringify(report));
})().catch(error => { console.error(error); process.exitCode = 1; });
