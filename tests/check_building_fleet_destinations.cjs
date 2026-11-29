// Observe actual mission acknowledgements and room visits in a fresh WebGL walkthrough.
// node tests/check_building_fleet_destinations.cjs URL REPORT PLAYWRIGHT CHROME MAX_WALL_SECONDS
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');

function watchFleet(observationPolicy) {
    const visits = window.__fleetVisitEvidence = {
        session: null, start: null, time: 0, states: [], events: [], landingUses: {}, failure: null,
    };
    const seen = new Set();
    const Original = window.Worker;
    window.Worker = class extends Original {
        constructor(...args) {
            super(...args);
            if (!new URL(args[0], location.href).pathname.endsWith('/building_fleet_browser_worker.mjs')) return;
            this.addEventListener('message', ({data}) => {
                if (data.type === 'error') visits.failure = data.error;
                if (data.type !== 'state') return;
                const s = data.state;
                if (visits.session === null) {
                    visits.session = s.session_id;
                    visits.start = s.model_time_s;
                }
                if (s.session_id !== visits.session || s.model_time_s < visits.time ||
                    s.execution_host !== 'browser_wasm_worker' || s.recording_fallback !== false ||
                    s.traffic_policy !== 'local_sight') visits.failure = 'Unexpected session or execution source';
                visits.time = s.model_time_s;
                visits.clearance = s.interval_clearance;
                for (const v of s.states) {
                    const o = v.own_landing_observation;
                    if (!o) continue;
                    const age = o.confirmed_s - o.captured_s;
                    if (!observationPolicy.owners.includes(v.id) || o.state !== 'closed' ||
                        ![o.captured_s, o.confirmed_s, o.valid_until_s].every(Number.isFinite) ||
                        !Number.isInteger(o.matched_returns) || o.matched_returns < 1 ||
                        age < observationPolicy.latency - 1e-8 || age > observationPolicy.maxAge + 1e-8 ||
                        Math.abs(o.valid_until_s - o.captured_s - observationPolicy.maxAge) > 1e-8 ||
                        o.confirmed_s > s.model_time_s + 1e-8) {
                        visits.failure = 'Unscoped or stale closed-landing observation';
                    }
                    const key = JSON.stringify([v.id, o.mission_id, o.booking_id, o.port_id, o.slot]);
                    const use = visits.landingUses[key] ??= {vehicle:v.id, first:o, snapshots:0};
                    if (use.last?.confirmed_s !== o.confirmed_s) use.snapshots++;
                    use.last = o;
                }
                const preparation = s.background_preparation;
                visits.preparation = preparation && {pending:preparation.pending,
                    requests:preparation.requests, failures:preparation.failures};
                visits.lift = s.lift;
                visits.states = s.states.map(v => ({id:v.id, level:v.level_id, xy:v.pose_xyz_mm.slice(0,2),
                    progress:v.progress_mm, reason:v.hold_reason ?? v.controller_reason, horizon:v.own_route_horizon_mm,
                    observed_gap_mm:v.observed_gap_mm, required_gap_mm:v.required_gap_mm}));
                for (const m of s.received_messages) {
                    if (m.kind !== 'event' || !['mission_assigned','inspection_completed'].includes(m.payload.event)) continue;
                    const key = m.vehicle_id + ':' + m.seq;
                    if (seen.has(key)) continue;
                    seen.add(key);
                    visits.events.push({id:m.vehicle_id, seq:m.seq, sent:m.sent_s, received:m.received_s,
                        event:m.payload.event, details:m.payload.details});
                }
            });
        }
    };
}

function destinations(events, depot, vehicles) {
    const result = {};
    for (const id of vehicles) {
        const own = events.filter(e => e.id === id);
        const assignment = own.find(e => e.event === 'mission_assigned' && e.details.acknowledged === true &&
            e.details.goal.kind === 'inspection_pass' &&
            (e.details.goal.level !== depot.level || !depot.areas.includes(e.details.goal.area)));
        if (!assignment) continue;
        const {mission_id, goal} = assignment.details;
        const reached = own.find(e => e.event === 'inspection_completed' && e.details.mission_id === mission_id);
        if (reached) {
            assert.equal(reached.details.level, goal.level);
            assert.equal(reached.details.area, goal.area);
            assert(reached.seq > assignment.seq && reached.sent >= assignment.sent && reached.received >= reached.sent);
        }
        result[id] = {mission_id, level:goal.level, area:goal.area, acknowledged_s:assignment.received,
            reached_s:reached?.sent ?? null, completion_received_s:reached?.received ?? null};
    }
    return result;
}

async function run() {
    const [url, out, playwright, chrome, seconds] = process.argv.slice(2);
    const limit = Number(seconds);
    assert(Number.isFinite(limit) && limit > 0 && !fs.existsSync(out), 'Supply a deadline and a fresh report path');
    const source = fs.readFileSync(path.join(__dirname, '../model/building-fleet-demo.shared.json'));
    const profileBytes = fs.readFileSync(path.join(__dirname, '../model/building-fleet-patrol.shared.json'));
    const profile = JSON.parse(profileBytes);
    const modelHash = createHash('sha256').update(source).digest('hex');
    const ids = Array.from({length:6}, (_,i) => 'BF0' + (i+1));
    const report = {url, passed:false, depot:JSON.parse(source).depot, vehicles:ids,
        test_sha256:createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),
        scope:'First acknowledged inspection outside the depot for each vehicle in this synthetic session.'};
    const browser = await require(playwright).chromium.launch({headless:true, executablePath:chrome,
        args:['--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle', ...(process.platform === 'darwin' ? ['--use-angle=metal'] : [])]});
    try {
        const page = await browser.newPage({viewport:{width:1024,height:768}});
        const errors = [];
        page.on('pageerror', err => errors.push(err.message));
        const manifestResponse = await page.request.get(new URL('runtime-manifest.json', url).href);
        assert(manifestResponse.ok(), 'Fleet runtime manifest must load');
        const manifestBytes = await manifestResponse.body();
        const manifest = JSON.parse(manifestBytes);
        const expectedPins = Object.fromEntries(Object.entries(manifest.files).map(([name, entry]) => [name, entry.sha256]));
        assert.equal(expectedPins['model/building-fleet-demo.shared.json'], modelHash);
        assert.equal(expectedPins['model/building-fleet-patrol.shared.json'], createHash('sha256').update(profileBytes).digest('hex'));
        report.runtime_manifest_sha256 = createHash('sha256').update(manifestBytes).digest('hex');
        await page.addInitScript(watchFleet, {owners:profile.booked_landing_observers,
            latency:profile.timing.scan_latency_ms/1000, maxAge:profile.timing.maximum_scan_age_ms/1000});
        await page.route(url, async route => {
            const original = await route.fetch();
            const bytes = await original.body();
            report.html_sha256 = createHash('sha256').update(bytes).digest('hex');
            await route.fulfill({response:original, body:bytes});
        }, {times:1});
        const response = await page.goto(url, {timeout:120000});
        assert(response.ok(), 'Walkthrough must load');
        const deadline = Date.now() + limit*1000;
        let nextLog = 0;
        do {
            const evidence = await page.evaluate(() => window.__fleetVisitEvidence);
            if (evidence?.failure != null) {
                report.worker_failure = evidence.failure;
                throw new Error('Fleet worker failed: ' + JSON.stringify(evidence.failure));
            }
            if (evidence?.session) {
                assert.equal(evidence.start, 0);
                assert.deepEqual(evidence.states.map(v=>v.id).sort(), ids);
                report.session = evidence.session;
                report.model_s = evidence.time;
                report.interval_clearance = evidence.clearance;
                report.preparation = evidence.preparation;
                report.lift = evidence.lift;
                report.latest = evidence.states;
                report.events = evidence.events;
                report.landing_observations = Object.values(evidence.landingUses);
                report.targets = destinations(evidence.events, report.depot, ids);
                if (Date.now() > nextLog) {
                    console.log(JSON.stringify({model_s:report.model_s, states:report.latest, targets:report.targets,
                        preparation:report.preparation, lift:report.lift}));
                    nextLog = Date.now() + 30000;
                }
                if (ids.every(id => report.targets[id]?.reached_s != null)) break;
            }
            assert.deepEqual(errors, []);
            await page.waitForTimeout(1000);
        } while (Date.now() < deadline);
        const presentation = await page.evaluate(pins => {
            const f = window.__buildingFleet;
            const actual = f?.snapshot?.source_files_sha256 ?? {};
            return {renderer:window.__buildingWalkthrough?.renderer, drawn:f?.renderer_stats?.last_instance_count,
                pins_match:Object.keys(actual).length === Object.keys(pins).length &&
                    Object.keys(pins).every(key => actual[key] === pins[key])};
        }, expectedPins);
        report.presentation = presentation;
        assert.equal(presentation.renderer, 'webgl2');
        assert.equal(presentation.drawn, ids.length);
        assert(presentation.pins_match, 'Worker must run the exact pinned package');
        assert.deepEqual(errors, []);
        assert(ids.every(id => report.targets?.[id]?.reached_s != null), 'Missing confirmed destination visits');
        assert(report.landing_observations.some(use => use.vehicle === 'BF02' &&
            use.first.mission_id === report.targets.BF02.mission_id && use.first.port_id === 'LiftPort_EG_inward' &&
            use.first.slot === 1 && use.first.booking_id && use.snapshots > 0),
        'BF02 must use a fresh observation of its booked landing on its original trip');
        const clearance = report.interval_clearance;
        assert.equal(clearance?.required_mm, 85, 'Existing body clearance must apply throughout the session');
        assert(clearance.intervals >= Math.ceil(report.model_s / .4 - 1e-8));
        for (const key of ['vehicle_vehicle', 'vehicle_static']) {
            const bound = clearance.lower_bounds_mm[key];
            assert(Number.isFinite(bound) && bound >= clearance.required_mm - 1e-6, key);
        }
        report.passed = true;
    } catch (err) {
        report.error = err.message;
        throw err;
    } finally {
        await browser.close();
        fs.writeFileSync(out, JSON.stringify(report,null,2)+'\n', {flag:'wx'});
    }
}

if (require.main === module) run().catch(err => { console.error(err); process.exitCode = 1; });
