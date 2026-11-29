// Usage: node tests/check_building_fleet_lab3003_browser.cjs <bundle dir | walkthrough URL> <playwright> <chrome> [report.json] [trace.jsonl]
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {chromium} = require(process.argv[3] || 'playwright');
const sha256 = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const readJSON = bytes => JSON.parse(bytes.toString('utf8'));
const buildReportName = 'browser-build-report.json';
const motionFields = ['format', 'session_id', 'status', 'model_time_s', 'paused', 'execution_host',
  'recording_fallback', 'adapter_config_sha256', 'integration_step_s', 'snapshot_interval_steps',
  'lab3003_reservation_id', 'lab3003_reserved', 'states', 'executed_window', 'lift'];

async function serve(input) {
  if (/^https?:\/\//.test(input)) {
    const url = new URL(input);
    return {
      url: url.href,
      localBundle: false,
      async get(name) {
        const response = await fetch(new URL(name, url));
        assert(response.ok, name + ': ' + response.status);
        return Buffer.from(await response.arrayBuffer());
      },
      close: async () => {},
    };
  }
  const directory = path.resolve(fs.statSync(input).isDirectory() ? input : path.dirname(input));
  const get = name => fs.readFileSync(path.join(directory, name));
  const report = readJSON(get(buildReportName));
  for (const [name, expected] of Object.entries(report.files)) {
    assert(name.split('/').every(part => part && part !== '.' && part !== '..') && !name.includes('\\'), name);
    const bytes = get(name);
    assert.equal(bytes.length, expected.bytes, name);
    assert.equal(sha256(bytes), expected.sha256, name);
  }
  const html = get('index.html');
  const htmlHash = sha256(html);
  const types = {'.html':'text/html; charset=utf-8', '.js':'text/javascript', '.mjs':'text/javascript',
    '.json':'application/json', '.wasm':'application/wasm', '.gz':'application/gzip'};
  const server = http.createServer((request, response) => {
    if (!['GET', 'HEAD'].includes(request.method)) { response.writeHead(405).end(); return; }
    const name = new URL(request.url, 'http://127.0.0.1').pathname.slice(1) || 'index.html';
    if (name === 'favicon.ico') { response.writeHead(204).end(); return; }
    if (!Object.hasOwn(report.files, name) && name !== buildReportName) {
      response.writeHead(404).end();
      return;
    }
    if (name === 'index.html') {
      response.writeHead(200, {'Content-Type': types['.html'], 'Content-Length': html.length,
        'Cache-Control': 'no-store', 'X-Content-SHA256': htmlHash});
      response.end(request.method === 'HEAD' ? undefined : html);
      return;
    }
    const file = path.join(directory, name);
    response.writeHead(200, {'Content-Type': types[path.extname(name)] || 'application/octet-stream',
      'Content-Length': fs.statSync(file).size, 'Cache-Control': 'no-store'});
    if (request.method === 'HEAD') response.end();
    else fs.createReadStream(file).pipe(response);
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  return {url: 'http://127.0.0.1:' + server.address().port + '/index.html', localBundle: true, get,
    close: () => new Promise(resolve => { server.close(resolve); server.closeAllConnections(); })};
}

async function attachObserver(page) {
  // Read the actual worker messages and visible playback clocks. The observer
  // neither supplies simulation states nor replaces timing or drawing.
  await page.addInitScript(fields => {
    const rows = [];
    let sequence = 0, sourceRecorded = false;
    const add = (type, values) => rows.push({type, sequence: ++sequence, wall_s: performance.now()/1000, ...values});
    const nativeWorker = Worker;
    const liveWorkers = new WeakSet();
    globalThis.Worker = class extends nativeWorker {
      constructor(url, options) {
        super(url, options);
        if (options?.name !== 'BF01 live patrol') return;
        liveWorkers.add(this);
        this.addEventListener('error', error => add('worker_error', {error: error.message}));
        this.addEventListener('messageerror', () => add('worker_error', {error: 'Unreadable worker message'}));
        this.addEventListener('message', ({data: packet}) => {
          if (packet?.type === 'state') {
            const state = Object.fromEntries(fields.map(key => [key, packet.state[key]]));
            if (!sourceRecorded) {
              state.source_files_sha256 = packet.state.source_files_sha256;
              sourceRecorded = true;
            }
            add('worker_state', {state});
          } else if (packet?.type === 'command_ack') {
            add('worker_ack', {ack: packet});
          } else if (['error', 'command_error'].includes(packet?.type)) {
            add('worker_error', {error: packet});
          }
        });
      }
      postMessage(packet, ...args) {
        super.postMessage(packet, ...args);
        if (liveWorkers.has(this) && packet?.type === 'command') add('worker_command', {command: packet});
      }
    };
    function presentation() {
        const view = globalThis.__buildingWalkthrough, fleet = globalThis.__buildingFleet;
        const data = document.getElementById('building-walkthrough')?.dataset;
        return {
          ready: view?.ready === true, renderer: view?.renderer,
          station: view?.lab3003CF01, lap: view?.tr01Lap,
          model_s: fleet?.time_s, display_s: fleet?.display_time_s,
          connected: fleet?.connected, frozen: fleet?.frozen, states: fleet?.states,
          release: data?.lab3003Release, frames: view?.frames, stop: view?.stopId,
          drawn: fleet?.renderer_stats.last_instance_count, geometry: view?.visualGeometry,
          error: document.querySelector('#walkthrough-error:not([hidden])')?.textContent,
        };
    }
    // A short rendered pivot may fall entirely between two host-side polls.
    // Capture its first actual browser frame without advancing either clock.
    requestAnimationFrame(function witnessPivot() {
      const lap = globalThis.__buildingWalkthrough?.tr01Lap;
      if (lap?.state === 'playing' && lap.direction === 'pivot') {
        add('presentation', presentation());
      } else {
        requestAnimationFrame(witnessPivot);
      }
    });
    globalThis.__labFleetObservation = {
      sample() {
        add('presentation', presentation());
        return rows.splice(0);
      },
    };
  }, motionFields);
}

async function main() {
  const [input, , executablePath, reportPath, explicitTrace] = process.argv.slice(2);
  assert(input, 'A compact source-bound shared browser build is required');
  const tracePath = explicitTrace || (reportPath && reportPath.replace(/\.json$/, '') + '.trace.jsonl');
  const traceFd = tracePath ? fs.openSync(tracePath, 'wx') : null;
  const traceDigest = crypto.createHash('sha256');
  const write = rows => {
    if (traceFd === null || !rows.length) return;
    const content = Buffer.from(rows.map(row => JSON.stringify(row) + '\n').join(''));
    traceDigest.update(content);
    fs.writeFileSync(traceFd, content);
  };

  let target, browser, page;
  const errors = [];
  const report = {format: 'solidcraftbot.building-fleet-lab3003-live-webgl/1', passed: false,
    scope: 'One local synthetic WebGL2 co-playback session with an autonomous WASM fleet, measured with native browser timing. Motion is not evaluated for collision, hardware or safety by this browser check.'};
  try {
    target = await serve(input);
    const buildBytes = await target.get(buildReportName);
    const build = readJSON(buildBytes);
    assert.equal(build.format, 'solidcraftbot.building-fleet-browser-build/1');
    assert(build.passed && !build.bundle_only && build.inputs.lab3003_preview);
    assert.equal(build.vehicle_count, 6);
    const runtimeBytes = await target.get('runtime-manifest.json');
    const runtime = readJSON(runtimeBytes);
    assert.equal(build.files['runtime-manifest.json'].sha256, sha256(runtimeBytes));
    assert.equal(build.runtime_manifest.sha256, sha256(runtimeBytes));
    assert.equal(runtime.inputs.lab3003_reserved, true);
    const html = await target.get('index.html');
    assert.equal(build.files['index.html'].sha256, sha256(html));
    const data = html.toString('utf8').match(/<script id="walkthrough-data" type="application\/json">([\s\S]*?)<\/script>/);
    assert(data, 'The checked progressive presentation is missing');
    const {lab3003_cf01_cycle: cycle, tr01_lap: plannedLap} = JSON.parse(data[1]);
    assert(cycle.synthetic && !cycle.hardware_qualified && cycle.arm_motion_checked);
    assert(plannedLap.half_turn && cycle.return_samples.length === 2);
    const {duration_s: stationDuration, playback_rate: stationRate} = cycle;
    const {duration_s: lapDuration, default_playback_rate: lapRate} = plannedLap;
    const expectedReturn = cycle.return_samples.map(sample => sample.id);
    const dock = plannedLap.points[0].pose_mm_rad;
    const finalDock = plannedLap.points.at(-1).pose_mm_rad;
    report.inputs = {build_report_sha256: sha256(buildBytes), html_sha256: sha256(html),
      runtime_manifest_sha256: sha256(runtimeBytes), test_sha256: sha256(fs.readFileSync(__filename))};
    write([{type:'header', format:'solidcraftbot.building-fleet-lab3003-motion-trace/1', ...report.inputs,
      vehicle_count: build.vehicle_count, qualification: build.qualification}]);
    const gpu = process.env.SOLIDCRAFTBOT_WALKTHROUGH_GPU || 'metal';
    assert(['metal', 'swiftshader'].includes(gpu));
    browser = await chromium.launch({headless:true, executablePath,
      args:['--enable-gpu','--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle='+gpu,
        ...(gpu==='swiftshader' ? ['--enable-unsafe-swiftshader'] : [])]});
    report.browser = {engine:'chromium', version:browser.version(), gpu};
    report.playback = {station_model_s:stationDuration, station_rate:stationRate, lap_model_s:lapDuration, lap_rate:lapRate,
      page_clock_overridden:false};
    page = await browser.newPage({viewport:{width:1440,height:1000}});
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', event => {
      if (event.type()==='error' || /GL_INVALID|WebGL drawing error/.test(event.text())) errors.push(event.text());
    });
    await attachObserver(page);
    if (!target.localBundle) {
      // Browser inspector response buffers can evict a large HTML document.
      // The API request preserves the entire response before Chromium parses it.
      await page.route(target.url, async route => {
        const received = await route.fetch();
        const bytes = await received.body();
        if (!received.ok() || sha256(bytes) !== report.inputs.html_sha256) {
          await route.abort();
          return;
        }
        await route.fulfill({response: received, body: bytes});
      });
    }
    const response = await page.goto(target.url, {timeout:120000});
    assert(response.ok(), 'The checked walkthrough document must load');
    if (target.localBundle) assert.equal(response.headers()['x-content-sha256'], report.inputs.html_sha256);
    await page.waitForFunction(() => globalThis.__buildingWalkthrough?.ready ||
      document.querySelector('#walkthrough-error:not([hidden])'), null, {timeout:180000});

    let firstWorker, lastWorker, ack, releaseCommand, workerCount = 0;
    async function collect() {
      const rows = await page.evaluate(() => globalThis.__labFleetObservation.sample());
      write(rows);
      for (const row of rows) {
        if (row.type === 'worker_state') {
          firstWorker ??= row;
          lastWorker = row;
          workerCount++;
        } else if (row.type === 'worker_command' && row.command.command?.action === 'lab3003_docked') {
          assert(!releaseCommand, 'Exactly one release request belongs to this run');
          releaseCommand = row;
        } else if (row.type === 'worker_ack' && row.ack.action === 'lab3003_docked') {
          assert(!ack, 'Exactly one release acknowledgement belongs to this run');
          ack = row;
        } else if (row.type === 'presentation' && row.lap?.state === 'playing' && row.lap.direction === 'pivot') {
          report.pivot ??= row;
        } else if (row.type === 'worker_error') {
          errors.push(JSON.stringify(row.error));
        }
      }
      const current = rows.at(-1);
      assert(!current.error, current.error);
      assert.deepEqual(errors, []);
      return current;
    }

    report.start = await collect();
    assert(report.start.ready && firstWorker?.state.lab3003_reserved);
    assert.equal(firstWorker.state.model_time_s, 0);
    assert.equal(firstWorker.state.execution_host, 'browser_wasm_worker');
    assert.equal(firstWorker.state.recording_fallback, false);
    assert.deepEqual(firstWorker.state.source_files_sha256,
      Object.fromEntries(Object.entries(runtime.files).map(([name, record]) => [name, record.sha256])));
    assert.equal(report.start.renderer, 'webgl2');
    assert.equal(report.start.stop, 'camera-wall');
    const renderer = await page.evaluate(() => {
      const gl = document.getElementById('walkthrough-canvas').getContext('webgl2');
      const debug = gl?.getExtension('WEBGL_debug_renderer_info');
      return gl && !gl.isContextLost() ? {
        driver: gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER),
        version: gl.getParameter(gl.VERSION),
      } : null;
    });
    assert(renderer?.version.includes('WebGL 2.0'), 'An active WebGL2 context is required');
    report.browser.renderer = renderer;
    await page.locator('button[data-stop="cf01-zyklus"]').click();

    const different = (a, b) => a && b && a.some((x, i) => Math.abs(x-b[i]) > 1e-5);
    const moving = (a, b) => a && b && a.some(before => {
      const after = b.find(row => row.id === before.id);
      return after && different(before.pose_xyz_mm, after.pose_xyz_mm);
    });
    let before = report.start;
    const deadline = Date.now() + 1000*(180 + 2*(stationDuration/stationRate + lapDuration/lapRate));
    let selectedLap = false;
    while (Date.now() < deadline) {
      await page.waitForTimeout(350);
      const now = await collect();
      if (!report.arm_overlap && before.stop === 'cf01-zyklus' && now.stop === 'cf01-zyklus' &&
          different(before.station?.arm_joints_deg, now.station?.arm_joints_deg) &&
          moving(before.states, now.states) && now.model_s > before.model_s &&
          now.frames > before.frames && now.drawn === 6) {
        assert(now.geometry.loaded_levels.includes('OG3'));
        assert.equal(now.release, 'reserved');
        report.arm_overlap = [before, now];
        console.log('ArmC and the live fleet moved in the same rendered interval.');
      }
      if (now.lap?.state === 'playing' && !selectedLap) {
        await page.locator('button[data-stop="tr01-runde"]').click();
        selectedLap = true;
      }
      if (!report.lap_overlap && before.stop === 'tr01-runde' && now.stop === 'tr01-runde' &&
          now.lap?.state === 'playing' && different(before.lap?.pose_mm_rad, now.lap.pose_mm_rad) &&
          moving(before.states, now.states) && now.model_s > before.model_s &&
          now.frames > before.frames && now.drawn === 6) {
        assert.deepEqual(now.station.returned, expectedReturn);
        assert.equal(now.release, 'reserved');
        report.lap_overlap = [before, now];
        console.log('TR01 and the live fleet moved in the same rendered interval.');
      }
      if (now.lap?.state === 'playing' && now.lap.direction === 'pivot') report.pivot ??= now;
      if (now.release === 'failed') throw Error('The browser could not confirm the laboratory release');
      if (now.release === 'confirmed') {
        report.end = now;
        break;
      }
      before = now;
    }

    const end = report.end;
    assert(report.arm_overlap && report.lap_overlap, 'Both forms of simultaneous simulated motion must be visible');
    assert(report.pivot && end && releaseCommand && ack, 'Require observed TR01 pivot, dock and worker acknowledgement');
    assert.equal(end.lap.state, 'docked');
    assert.equal(end.lap.time_s, lapDuration);
    assert.deepEqual(end.lap.pose_mm_rad, finalDock);
    assert(Math.hypot(end.lap.pose_mm_rad[0]-dock[0], end.lap.pose_mm_rad[1]-dock[1]) < 1e-7);
    assert.equal(end.station.state, 'completed');
    assert.equal(end.station.time_s, stationDuration);
    assert.equal(end.station.transport_ready, true);
    assert.deepEqual(end.station.returned, expectedReturn);
    assert.equal(lastWorker.state.lab3003_reserved, false);
    assert.equal(firstWorker.state.session_id, lastWorker.state.session_id);
    assert.equal(releaseCommand.command.id, ack.ack.id);
    assert.equal(releaseCommand.command.command.reservation_id, firstWorker.state.lab3003_reservation_id);
    assert.equal(ack.ack.reservation_id, firstWorker.state.lab3003_reservation_id);
    assert.equal(ack.ack.session_id, firstWorker.state.session_id);
    assert(releaseCommand.sequence < ack.sequence && ack.sequence < end.sequence);
    report.worker_observations = workerCount;
    report.worker_model_s = lastWorker.state.model_time_s;
    report.release_command = releaseCommand;
    report.release_ack = ack;
    report.passed = true;
    console.log('Full WebGL2 run completed. Both tubes returned, TR01 redocked, worker confirmed release.',
      report.worker_model_s, 'fleet model seconds');
  } catch (error) {
    report.failure = String(error.message);
    if (page) {
      const lastRows = await page.evaluate(() => globalThis.__labFleetObservation?.sample() ?? []).catch(() => []);
      write(lastRows);
    }
    throw error;
  } finally {
    try {
      report.errors = errors;
      write([{type:'end', passed:report.passed, sequence:report.end?.sequence,
        worker_model_s:report.worker_model_s, failure:report.failure, errors}]);
      if (traceFd !== null) {
        fs.closeSync(traceFd);
        report.trace_sha256 = traceDigest.digest('hex');
      }
      if (reportPath) fs.writeFileSync(reportPath, JSON.stringify(report, null, 2)+'\n', {flag:'wx'});
    } finally {
      await browser?.close();
      await target?.close();
    }
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
