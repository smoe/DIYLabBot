/* Exercise the read-only overview and its links in the rendered walkthrough. */
// Usage: node check_station_overview_browser.cjs <preview URL> <playwright> <chrome>
const assert = require('node:assert/strict');
const [url, modulePath, chrome] = process.argv.slice(2);
assert(url && modulePath && chrome, 'Supply the local preview URL, Playwright and Chromium');
const {chromium} = require(modulePath);
const fragment = '#stationsbelegung';

async function check() {
  const browser = await chromium.launch({executablePath: chrome, headless: true,
    args: ['--enable-gpu', '--enable-webgl', '--ignore-gpu-blocklist', '--use-gl=angle',
      '--use-angle=' + (process.platform === 'darwin' ? 'metal' : 'swiftshader'), '--enable-unsafe-swiftshader']});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const writeRequests = [], errors = [];
    page.context().on('request', request => {
      if (!['GET', 'HEAD'].includes(request.method())) {
        writeRequests.push([request.method(), request.url()]);
      }
    });
    page.on('pageerror', error => errors.push(error.message));
    await page.clock.install({time: new Date('2026-12-01T12:00:00Z')});
    const direct = new URL(url);
    direct.hash = fragment;
    const response = await page.goto(direct.href, {waitUntil: 'domcontentloaded', timeout: 120000});
    assert(response.ok());
    await page.waitForFunction(() => window.__buildingWalkthrough?.ready ||
      document.getElementById('walkthrough-error')?.hidden === false, null, {timeout: 120000});
    assert.equal(await page.evaluate(() => window.__buildingWalkthrough?.ready), true,
      await page.locator('#walkthrough-error').textContent());
    await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now() + 100)));

    const configs = await page.evaluate(() => {
      const source = JSON.parse(document.getElementById('walkthrough-data').textContent);
      return {
        station: source.station_monitors.find(row => row.station_id === 'CF01'),
        localJournal: !source.department_order_browser && location.hostname === '127.0.0.1',
        departmentWalls: (source.department_monitor_walls ?? []).filter(wall =>
          wall.monitors.some(monitor => monitor.role === 'orders')),
        cycleStop: source.lab3003_cf01_cycle?.stop_id ?? null,
        stops: source.stops.map(stop => stop.id),
        humanStops: (source.department_monitor_walls ?? []).filter(wall => wall.station_id).map(wall => wall.id),
        pipettingWorkplaces: source.pipetting_workstation_placement?.stations ?? [],
      };
    });
    const schedule = configs.station?.schedule;
    const reference = configs.station?.reference_schedule === true;
    assert.equal(schedule?.clock, 'cf01_cycle_model_seconds');
    const stationCycle = schedule.reservations.find(row => row.resource_id === 'rotor' && row.state === 'cycle');
    const activeStep = schedule.workflow_steps.find(step => step.id === stationCycle.step_id);
    const following = schedule.workflow_steps.find(step =>
      step.kind === 'centrifuge' && step.id !== stationCycle.step_id);
    assert(stationCycle && activeStep && following, 'Expected one current and a subsequent CF01 step');

    const overview = page.getByRole('dialog', {name: 'Stationsübersicht'});
    const overviewLink = page.locator('#walkthrough-station-overview');
    const row = overview.getByRole('table', {name: 'Belegung nach Station'}).locator('tr[data-station-id="CF01"]');
    const detail = page.getByRole('dialog', {name: 'CF01 · Belegung'});
    const close = panel => panel.getByRole('button', {name: 'Schließen', exact: true}).click({force: true});
    const readStatus = surface => Promise.all(['current', 'remaining', 'following'].map(field =>
      surface.locator(`[data-station-status="${field}"]`).textContent()));
    const model = () => page.evaluate(() => ({
      centrifuge: window.__buildingWalkthrough.lab3003CF01,
    }));
    const format = value => new Intl.NumberFormat('de-DE', {maximumFractionDigits: 1}).format(value) + ' s';

    async function openFromToolbar() {
      assert.equal(await overviewLink.getAttribute('href'), fragment);
      assert.equal((await overviewLink.textContent()).trim(), 'Stationsbelegung');
      await overviewLink.click({force: true});
      await overview.waitFor();
      assert.equal(new URL(page.url()).hash, fragment);
    }
    async function visitDetailAndBack(expectedState, before) {
      await row.getByRole('button', {name: 'Details zu CF01'}).click({force: true});
      await detail.waitFor();
      assert.equal(await overview.isVisible(), false, 'Only the requested dialog is visible');
      const detailStatus = await readStatus(detail);
      assert.equal(detailStatus[0], before[0]);
      assert.equal(detailStatus[2], before[2]);
      if (expectedState.centrifuge?.state === 'playing') {
        assert.equal(detailStatus[1], before[1]);
        await detail.getByRole('list', {name: 'Arbeitsfolge'}).locator('[aria-current="step"]').waitFor();
      } else {
        assert.equal(await detail.locator('[data-station-status="remaining"]').isVisible(), false);
      }
      assert.deepEqual(await model(), expectedState, 'Opening details cannot change the active or pending cycle');
      await detail.getByRole('button', {name: 'Zur Übersicht'}).click({force: true});
      await overview.waitFor();
      assert.equal(await detail.isVisible(), false);
      assert.deepEqual(await readStatus(row), before);
      assert.deepEqual(await model(), expectedState, 'Returning to the overview cannot restart the simulation');
    }

    // Deep links have no need to change the model or move to the station.
    await overview.waitFor();
    assert.equal(new URL(page.url()).hash, fragment);
    const entryStops = await page.locator('#walkthrough-stops button').evaluateAll(buttons =>
      buttons.map(button => button.dataset.stop));
    const excluded = new Set(['phd', 'kitchen', 'kitchen3008', 'seating', configs.station.id, ...configs.humanStops]);
    assert.deepEqual(entryStops, configs.stops.filter(id => !excluded.has(id)));
    assert(!configs.stops.includes(configs.station.id), 'The monitor has scene geometry and no separate stop');
    const currentStop = () => page.evaluate(() => window.__buildingWalkthrough.stopId);
    const start = await currentStop(), index = entryStops.indexOf(start);
    assert(index >= 0, 'Initial camera must be at an offered entry point');
    for (const [id, label] of [['PS01', 'Pipettieren · Roboter PS01'],
      ['PipettingManual01', 'Pipettieren · manueller Arbeitsplatz']]) {
      const pipetting = overview.locator(`tr[data-station-id="${id}"]`);
      assert.equal((await readStatus(pipetting))[0], 'Keine Belegungsdaten');
      const workplace = configs.pipettingWorkplaces.find(station => station.id === id);
      if (workplace) {
        await pipetting.getByRole('rowheader', {name: workplace.label}).waitFor();
        await pipetting.getByRole('button', {name: 'Details zu '+id}).click({force: true});
        const installed = page.getByRole('dialog', {name: workplace.label+' · Belegung'});
        await installed.getByText('Übergabe · '+(workplace.dock.lane === 'left' ? 'linker Gang' : 'rechter Gang')).waitFor();
        await installed.getByRole('button', {name: 'Zur Übersicht'}).click({force: true});
        const iegt = configs.departmentWalls.find(wall => wall.department_id === 'IEGT');
        if (id === 'PS01' && iegt && configs.localJournal) {
          await pipetting.getByRole('button', {name: 'Details zu PS01'}).click({force: true});
          assert.equal(new URL(page.url()).hash, fragment);
          const camera = () => page.evaluate(() => window.__buildingWalkthrough.camera);
          const before = await camera();
          const [read] = await Promise.all([
            page.waitForResponse('**/__department_orders/IEGT'),
            installed.getByRole('button', {name: 'Stationsinventar · IEGT', exact: true}).click({force: true}),
          ]);
          assert(read.ok());
          assert.equal(read.request().method(), 'GET');
          const orders = page.getByRole('dialog', {name: iegt.label + ' · Laufende Aufträge', exact: true});
          await orders.locator('[data-inventory-station="PS01"]').waitFor();
          assert.equal(await installed.isVisible(), false);
          assert.equal(new URL(page.url()).hash, '');
          assert.deepEqual(await camera(), before, 'The inventory shortcut leaves the camera in place');
          await close(orders);
          await openFromToolbar();
        }
      } else {
        await pipetting.getByRole('rowheader', {name: label, exact: id === 'PS01'}).waitFor();
        assert.match(await pipetting.textContent(), /Noch kein Stationsmonitor/);
      }
    }
    const initial = await model();
    if (reference) {
      assert.equal(configs.cycleStop, null);
      assert.equal(initial.centrifuge, null);
      await row.getByText('CF01 · Planungsdemo', {exact: true}).waitFor();
    } else {
      assert.equal(initial.centrifuge.state, 'ready');
      assert.equal(initial.centrifuge.time_s, 0);
    }
    await row.getByText(schedule.current_order_id, {exact: false}).first().waitFor();
    const planned = await readStatus(row);
    assert.equal(planned[0], 'Vorgesehen · ' + activeStep.label);
    assert.match(planned[1].trim(), /^[-–—]$/);
    assert(planned[2].includes(following.label));
    await row.getByRole('button', {name: 'Details zu CF01'}).click({force: true});
    const pipettingSteps = detail.locator('[data-step-kind="pipetting"]');
    assert.equal(await pipettingSteps.count(), 3);
    for (const item of await pipettingSteps.allTextContents()) assert.match(item, /Station offen/);
    await detail.getByRole('button', {name: 'Zur Übersicht'}).click({force: true});
    await visitDetailAndBack(initial, planned);
    await close(overview);
    await openFromToolbar();
    assert.deepEqual(await model(), initial, 'The toolbar exposes the plan without starting CF01');
    await close(overview);
    await page.locator('#walkthrough-next').click();
    assert.equal(await currentStop(), entryStops[(index + 1) % entryStops.length]);
    await page.locator('#walkthrough-previous').click();
    assert.equal(await currentStop(), start);

    const departmentShortcuts = [];
    for (const wall of configs.departmentWalls) {
      await page.locator(`#walkthrough-stops button[data-stop="${wall.id}"]`).click({force: true});
      await page.clock.fastForward(18);
      assert.equal(await page.evaluate(() => window.__buildingWalkthrough.stopId), wall.id);
      const screen = wall.monitors.find(row => row.role === 'orders');
      const canvas = page.locator('#walkthrough-canvas');
      const point = await canvas.evaluate((view, origin) => {
        view.scrollIntoView({block: 'center', inline: 'nearest'});
        const projected = window.__buildingWalkthrough.projectPoint(origin);
        const box = view.getBoundingClientRect();
        return {x: box.left + projected.x * view.clientWidth / view.width,
          y: box.top + projected.y * view.clientHeight / view.height, visible: projected.visible};
      }, screen.screen_frame.origin_mm);
      assert(point.visible);
      await page.mouse.click(point.x, point.y);
      const orders = page.getByRole('dialog', {name: wall.label + ' · Laufende Aufträge', exact: true});
      await orders.waitFor();
      await orders.getByRole('button', {name: 'Stationsbelegung', exact: true}).click({force: true});
      await overview.waitFor();
      assert.equal(await orders.isVisible(), false);
      assert.equal(await currentStop(), wall.id, 'The overview keeps the camera at the department wall');
      assert.deepEqual(await readStatus(row), planned, 'The wall opens the same station data as the direct link');
      assert.deepEqual(await model(), initial, 'The department opens a read-only overview');
      await close(overview);
      departmentShortcuts.push(wall.department_id);
    }

    let remaining = null;
    if (!reference) {
      // An explicit playback command is the only source of model time here.
      await page.locator(`#walkthrough-stops button[data-stop="${configs.cycleStop}"]`).click({force: true});
      await page.clock.fastForward(18);
      assert.deepEqual(await model(), initial, 'Selecting the station viewpoint cannot start playback');
      await page.locator('#walkthrough-cf01-play').click({force: true});
      assert.equal((await model()).centrifuge.state, 'playing');
      const targetTime = (stationCycle.start_s + stationCycle.end_s) / 2;
      await page.clock.fastForward(Math.ceil(targetTime * 1000 / initial.centrifuge.playback_rate));
      const running = await model();
      assert.equal(running.centrifuge.state, 'playing');
      assert(running.centrifuge.time_s >= targetTime && running.centrifuge.time_s < stationCycle.end_s);
      await openFromToolbar();
      const live = await readStatus(row);
      assert.equal(live[0], 'Aktueller Schritt · ' + activeStep.label);
      remaining = stationCycle.end_s - running.centrifuge.time_s;
      assert.equal(live[1], 'Restzeit der Stationsbelegung · ' + format(remaining));
      assert.equal(live[2], planned[2]);
      await visitDetailAndBack(running, live);
      await close(overview);
      assert.deepEqual(await model(), running);
    }
    assert.deepEqual(writeRequests, [], 'Overview and detail navigation must issue no write requests');
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({passed: true, hash: fragment, toolbar: true, detail_round_trip: true,
      department_shortcuts: departmentShortcuts, reference_schedule: reference,
      remaining_model_time_s: remaining, write_requests: writeRequests.length}));
  } finally {
    await browser.close();
  }
}

check().catch(error => {console.error(error); process.exitCode = 1;});
