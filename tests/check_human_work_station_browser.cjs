// Usage: node tests/check_human_work_station_browser.cjs [--worker] <fresh preview URL> <playwright> <chrome> [screenshot]
const assert = require('node:assert/strict');
const args = process.argv.slice(2);
const worker = args[0] === '--worker';
const [url, playwright, executablePath, screenshot] = args.slice(worker ? 1 : 0);
const {chromium} = require(playwright);

async function main() {
  const mac = process.platform === 'darwin';
  const browser = await chromium.launch({executablePath, headless: true, args: [
    '--enable-gpu', '--enable-webgl', '--ignore-gpu-blocklist', '--use-gl=angle',
    mac ? '--use-angle=metal' : '--use-angle=swiftshader', ...(!mac ? ['--enable-unsafe-swiftshader'] : []),
  ]});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1100}, reducedMotion: 'reduce'});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const panel = page.getByRole('dialog');
    const department = 'DepartmentWall.IEGT';

    async function open(stop, role) {
      if (await panel.isVisible()) await panel.getByRole('button', {name: 'Schließen', exact: true}).click();
      const entry = page.locator('button[data-stop="'+stop+'"]');
      if (role === 'human_station') {
        // Workplaces are inspection viewpoints, excluded from the public entry list.
        assert.equal(await entry.count(), 0);
        await page.evaluate(id => window.__buildingWalkthrough.viewStop(id), stop);
      } else {
        await entry.click();
      }
      await page.waitForFunction(id => window.__buildingWalkthrough.stopId === id, stop);
      const point = await page.evaluate(({stop, role}) => {
        const data = JSON.parse(document.getElementById('walkthrough-data').textContent);
        const monitor = data.department_monitor_walls.find(wall => wall.id === stop).monitors
          .find(screen => screen.role === role);
        const canvas = document.getElementById('walkthrough-canvas');
        const bounds = canvas.getBoundingClientRect();
        const projected = window.__buildingWalkthrough.projectPoint(monitor.screen_frame.origin_mm);
        return {x: bounds.left + projected.x * canvas.clientWidth / canvas.width,
          y: bounds.top + projected.y * canvas.clientHeight / canvas.height, visible: projected.visible};
      }, {stop, role});
      assert(point.visible);
      await page.mouse.click(point.x, point.y);
      assert.equal(await page.evaluate(() => window.__buildingWalkthrough.lastInteraction?.monitor_role), role);
      await panel.waitFor();
    }

    const fixtures = [
      ['Bearbeitung', 'SYN.Async.Rack01', 'TS01'],
      ['Abholung', 'SYN.Async.Rack02', 'TS01'],
      ['Warteschlange', 'SYN.Assist.Rack03', 'TS01'],
      ['Verbrauchsmaterial', 'SYN.Assist.Supplies01', 'DeliveryEG04'],
    ];
    assert((await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 60000})).ok());
    await page.waitForFunction(() => window.__buildingWalkthrough?.ready);
    await open(department, 'new_order');
    for (const [id, rack, station] of fixtures) {
      if (id === 'Abholung') {
        await panel.getByLabel('Routine oder Workflow').selectOption('HumanStationHandover');
        assert.equal(await panel.getByLabel('Menschliche Station').locator('option[value=""]').count(), 0);
      }
      await panel.getByLabel('Auftragskennung').fill(id);
      await panel.getByLabel('Testrack').selectOption(rack);
      await panel.getByLabel('Menschliche Station').selectOption(station);
      await panel.getByRole('button', {name: 'Auftrag anlegen', exact: true}).click();
      await panel.getByText('Auftrag '+id+' wurde angelegt.', {exact: true}).waitFor();
    }
    await open(department, 'orders');
    const order = id => panel.getByRole('listitem').filter({has: page.getByText(id, {exact: true})});
    for (const [id] of fixtures) {
      await order(id).getByRole('button', {name: 'Rack freigeben', exact: true}).click();
      await order(id).getByRole('button', {name: 'Synthetischen Transport ausführen', exact: true}).click();
      await order(id).getByText(/Annahme durch die Station ausstehend/).waitFor();
    }
    await open('HumanStation.TS01', 'human_station');
    const queue = phase => panel.locator('[data-station-queue="'+phase+'"]');
    const row = (phase, id) => queue(phase).locator('[data-order-id="'+id+'"]');
    for (const [id,,station] of fixtures) {
      if (station === 'TS01') {
        await row('awaiting_station_receipt', id).getByRole('button', {name: 'Lieferung übernehmen'}).click();
        await row('waiting_for_processing', id).waitFor();
      }
    }
    for (const id of ['Bearbeitung', 'Abholung']) {
      await row('waiting_for_processing', id).getByRole('button', {name: 'Bearbeitung beginnen'}).click();
      await row('processing', id).waitFor();
    }
    await row('processing', 'Abholung').getByRole('button', {name: 'Bearbeitung abschließen und zur Abholung freigeben'}).click();
    await row('ready_for_pickup', 'Abholung').waitFor();
    let pickupRequest = null;
    if (!worker) {
      const response = await page.request.get(new URL('/__human_stations/TS01', url).href);
      assert(response.ok());
      const visible = await response.json();
      assert.equal(visible.queues.processing[0].order_id, 'Bearbeitung');
      assert.equal(visible.queues.waiting_for_processing[0].order_id, 'Warteschlange');
      [pickupRequest] = visible.pickup_requests;
      assert.equal(pickupRequest.order_id, 'Abholung');
      assert.equal(visible.pickup_requests.length, 1);
    }
    await row('processing', 'Bearbeitung').getByText(/SYN\.Async\.Material01/).waitFor();
    await row('ready_for_pickup', 'Abholung').getByText(/SYN\.Async\.Material03/).waitFor();
    if (screenshot) await page.screenshot({path: screenshot});

    if (worker) {
      await page.reload({waitUntil: 'domcontentloaded'});
      await page.waitForFunction(() => window.__buildingWalkthrough?.ready);
      await open('HumanStation.TS01', 'human_station');
      await row('processing', 'Bearbeitung').waitFor();
      await row('waiting_for_processing', 'Warteschlange').waitFor();
      await row('ready_for_pickup', 'Abholung').waitFor();
    }

    await open(department, 'orders');
    assert.equal(await order('Bearbeitung').getByRole('button', {name: 'Abholtransport ausführen'}).count(), 0);
    await order('Abholung').getByRole('button', {name: 'Abholtransport ausführen'}).click();
    await order('Abholung').getByRole('button', {name: 'Annahme bestätigen'}).click();
    await order('Abholung').getByText('HumanStationHandover/1 · Abgeschlossen', {exact: true}).waitFor();

    await open('HumanStation.DeliveryEG04', 'human_station');
    await row('awaiting_station_receipt', 'Verbrauchsmaterial').getByText(/Verbrauchsmaterial SYN\.Assist\.Supplies01\.Material01/).waitFor();
    await row('awaiting_station_receipt', 'Verbrauchsmaterial').getByRole('button', {name: 'Lieferung übernehmen'}).click();
    await row('waiting_for_processing', 'Verbrauchsmaterial').waitFor();
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({passed: true, browser: browser.version(), worker, processes: fixtures.map(([id]) => id),
      pickup_request: pickupRequest}));
  } finally { await browser.close(); }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
