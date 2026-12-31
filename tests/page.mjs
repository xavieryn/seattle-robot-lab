// Opens the page in muted, headless Chrome and uses it. Needs the files that `uv run python -m seattle.export` writes.
//   node tests/page.mjs            checks, frame rate, build/page.png
import { spawn, execFileSync } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..'), web = join(root, 'web');
const chromePath = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const wait = ms => new Promise(r => setTimeout(r, ms));
let failed = 0;
const check = (ok, name, more = '') => { if (!ok) failed++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${more !== '' ? ': ' + more : ''}`); };

// Ten pairs, measured in Python on the grid the export was made from.
const truth = JSON.parse(execFileSync(join(root, '.venv/bin/python'), ['-c', `
import json, numpy as np
f = np.load("build/ground.npz"); H, Q, x, z = f["H"], f["Q"], f["x"], f["z"]
r = np.random.default_rng(5); out = []
at = lambda p: (abs(z - p[1]).argmin(), abs(x - p[0]).argmin())
for _ in range(10):
    a, b = ([float(r.uniform(x[0], x[-1])), float(r.uniform(z[0], z[-1]))] for _ in range(2))
    out.append(dict(a=a, b=b, distance=float(np.hypot(b[0] - a[0], b[1] - a[1])), rise=float(H[at(b)]) - float(H[at(a)]), source=["measured", "modelled", "estimated"][max([2, 0, 1][Q[at(p)]] for p in (a, b))]))
i, j = (v[len(v) // 2] for v in np.nonzero(Q == 2)); p = [float(x[j]), float(z[i])]  # beside a curb, and a measured place
i, j = (v[len(v) // 2] for v in np.nonzero(Q == 1)); out.append(dict(a=p, b=[float(x[j]), float(z[i])]))
print(json.dumps(out))`], { cwd: root })), beside = truth.pop();

const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.jpg': 'image/jpeg', '.gz': 'application/octet-stream' };
const asked = [];
const server = createServer((q, a) => {
  const path = normalize(decodeURIComponent(new URL(q.url, 'http://x').pathname)); asked.push(path);
  try { const body = readFileSync(join(web, path === '/' ? 'index.html' : path)); a.writeHead(200, { 'content-type': types[extname(path)] ?? 'text/html' }); a.end(body); } catch { a.writeHead(404); a.end(); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const home = mkdtempSync(join(tmpdir(), 'page-'));
const chrome = spawn(chromePath, ['--headless=new', '--mute-audio', '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0', `--user-data-dir=${home}`,
  '--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit', '--window-size=1440,900', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
try {
  const socket = await new Promise((yes, no) => { let text = ''; chrome.stderr.on('data', d => { text += d; const m = text.match(/ws:\/\/\S+/); if (m) yes(m[0]); }); chrome.on('exit', () => no(Error('Chrome stopped: ' + text))); setTimeout(() => no(Error('Chrome did not start')), 20000); });
  const { port } = new URL(socket), tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page');
  const ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const open = new Map(), errors = [], outside = [];
  ws.onmessage = m => {
    const d = JSON.parse(m.data); if (d.id) { const p = open.get(d.id); open.delete(d.id); return d.error ? p.no(Error(d.error.message)) : p.yes(d.result); }
    if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception?.description ?? d.params.exceptionDetails.text);
    if (d.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(d.params.type)) errors.push(d.params.args.map(a => a.value ?? a.description).join(' '));
    if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') errors.push(d.params.entry.text + ' ' + (d.params.entry.url ?? ''));
    if (d.method === 'Network.requestWillBeSent' && !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(d.params.request.url)) outside.push(d.params.request.url);
  };
  const send = (method, params = {}) => new Promise((yes, no) => { open.set(++id, { yes, no }); ws.send(JSON.stringify({ id, method, params })); });
  const run = async code => { const r = await send('Runtime.evaluate', { expression: code, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text); return r.result.value; };
  const size = (width, height, mobile = false) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 3 : 2, mobile });
  const shot = async name => { await wait(400); const r = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync(join(root, 'build', name), Buffer.from(r.data, 'base64')); };
  const ready = async () => { for (let k = 0; k < 300; k++) { if (await run('document.body?.dataset.ready ?? ""')) return; await wait(100); } throw Error('the page never got ready: ' + errors.join('; ')); };
  const click = async (x, y) => { for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 }); await wait(100); };
  const text = () => run('document.querySelector("output").textContent');
  for (const d of ['Runtime', 'Log', 'Page', 'Network']) await send(d + '.enable');
  await size(1440, 900);
  const began = Date.now(); await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/` }); await ready();
  console.log(`     ready in ${((Date.now() - began) / 1000).toFixed(1)} s, on ${await run('lab.gpu')}`);

  // Measuring
  const got = await run(`${JSON.stringify(truth)}.map(p => lab.measure(p.a, p.b))`);
  const off = Math.max(...got.map((m, k) => Math.max(Math.abs(m.distance - truth[k].distance), Math.abs(m.rise - truth[k].rise), Math.abs(m.slope - truth[k].rise / truth[k].distance))));
  check(off < .02, 'measure agrees with Python on 10 pairs', `worst ${off.toFixed(4)} m`);
  check(got.every((m, k) => truth[k].source === m.source) && new Set(truth.map(t => t.source)).size > 1, 'a result is as good as its worse end');
  check(got.every(m => /agrees with city/.test(m.error.text)), 'the error of a distance is given');
  check(await run('lab.measure([0, 0], [150, 80])') === null && /no data/.test(await text()), 'a pair outside the block is null and says "no data"');
  const same = await run('lab.measure([150, 118], [150, 118])'); check(same.distance === 0 && same.slope === 0, 'the same point twice has no slope');
  const curb = await run('lab.measure(' + JSON.stringify(beside.a) + ', ' + JSON.stringify(beside.b) + ')'); check(curb.source === 'modelled', 'beside a curb it says modelled', curb.source);

  // Clicking two points
  await run('lab.set("view", "orbit"); lab.look([150, 60, 170], [150, 0, 118])'); await wait(300);
  const ends = [[140, 118], [158, 119.5]]; for (const p of ends) await click(...await run(`lab.pixel(${JSON.stringify(p)})`));
  const read = await text(), long = Math.hypot(ends[1][0] - ends[0][0], ends[1][1] - ends[0][1]);
  check(/slope/.test(read) && /measured|modelled|estimated/i.test(read) && Math.abs(parseFloat(read) - long) < .1, 'two clicks on the road measure', read.slice(0, 60));
  await run('lab.set("overlay", "curbs")'); for (const p of await run('lab.curbs().map(lab.pixel)')) if (p[0] > 400 && p[0] < 1400 && p[1] > 60 && p[1] < 800) { await click(...p); if (/Curb/.test(await text())) break; } check(/Curb \d+ cm/.test(await text()) && /12 runs/.test(await text()), 'a click on a curb tells its height and stability', (await text()).slice(0, 80)); await run('lab.set("overlay", "none")');

  // The page never hides what is not real
  const limits = JSON.parse(readFileSync(join(web, 'data/limits.json'), 'utf8')), body = await run('document.body.textContent');
  check(limits.every(i => body.includes(i.title) && body.includes(i.text)), 'every limit is on the page', limits.length);
  check(await run('(() => { const b = document.querySelector("#notreal").getBoundingClientRect(); return b.width > 0 && b.right <= innerWidth && b.bottom <= innerHeight && b.top >= 0 })()'), 'the button to them is in view');
  for (const name of ['City of Seattle', 'USGS 3DEP', 'Elm Street Lab', '2021-04-14']) check(body.includes(name), 'credits name ' + name);

  // Settings
  check(await run('Object.keys(lab.state).sort().join()') === 'cars,cleared,climb,corners,overlay,people,season,view', 'one state object holds every setting');
  check(await run('[...document.querySelectorAll(".coming")].length === 4 && [...document.querySelectorAll(".coming :is(button, input)")].every(e => e.disabled)'), 'what is not built is disabled');
  await run('lab.set("overlay", "network")'); const rows = JSON.parse(readFileSync(join(web, "data/meta.json"), "utf8")).network, told = [];
  for (const row of rows) { await run(`lab.set("climb", ${row.climb_m}); lab.set("corners", "${row.corners}")`); told.push(await run('document.querySelector(".legend").textContent')); }
  check(rows.length === 4 && rows.every((row, i) => told[i].includes(`${row.parts[0].area_m2.toFixed(0)} of`) && Object.values(row.cases_m2).slice(1).every(v => told[i].includes(`${v.toFixed(0)} m2`))), 'the network follows the climb height and the crossing rule', rows.map(r => r.parts[0].area_m2.toFixed(0)).join(' '));
  await run('lab.set("climb", .08); lab.set("corners", "mapped")');
  const pictures = { source: 'page-source.png', network: 'page-network.png', curbs: 'page-curbs.png' };
  await run('lab.home()'); for (const [overlay, file] of Object.entries(pictures)) { await run(`lab.set("overlay", "${overlay}")`); await shot(file); }
  await run('lab.set("overlay", "none")'); await shot('page.png');

  // Frame rate: every frame drawn while the camera turns, waiting for the graphics card each time
  const rate = async name => { const f = await run('lab.fps(3)'); check(f.mean >= 30 && f.slowest5 >= 30, `frames per second, ${name}`, `${f.mean.toFixed(0)} on average, ${f.slowest5.toFixed(0)} in the slowest 5%`); };
  await rate('orbit, 1440 x 900 at double density');
  await run('lab.set("view", "walk")'); await shot('page-walk.png');
  const eye = await run('lab.eye()'); check(Math.abs(eye.above - 1.6) < .01, 'walking eye height', eye.above.toFixed(2));
  await run('lab.walk(1, 2)'); const moved = await run('lab.eye()'); check(Math.hypot(moved.x - eye.x, moved.z - eye.z) > 1 && Math.abs(moved.above - 1.6) < .01, 'walking moves over the ground');
  await run('lab.walk(1, 600)'); check(await run('(() => { const e = lab.eye(); return e.x > 70.3 && e.x < 230.4 && e.z > 3.3 && e.z < 163.4 && lab.surface([e.x, e.z]) !== "building" })()'), 'walking stops at walls and at the edge');
  await rate('walk');

  // Phone
  await size(390, 844, true); await run('delete document.body.dataset.ready'); await send('Page.reload'); await wait(500); await ready();
  await run('document.querySelector("#notreal").click()'); check(await run('(() => { const d = [...document.querySelectorAll("details")][0], a = document.querySelector("aside").getBoundingClientRect(), b = d.getBoundingClientRect(); return d.open && b.top < a.bottom - 60 })()'), 'on a phone one tap shows what is not real');
  await shot('page-phone-list.png'); await run('document.querySelector("#fold").click(); document.querySelector("aside").scrollTop = 0');
  check(await run('document.documentElement.scrollWidth <= 390 && document.querySelector("aside").scrollWidth <= document.querySelector("aside").clientWidth'), 'no sideways scrolling at 390 px');
  check(await run('(() => { const a = document.querySelector("aside").getBoundingClientRect(); return a.height < innerHeight * .5 })()'), 'the panel leaves half the phone for the block');
  await shot('page-phone.png'); await rate('phone size, on this laptop');

  check(!errors.length, 'no console errors or warnings', errors.slice(0, 4).join(' | '));
  check(!outside.length, 'nothing is loaded from the internet', outside.join(' '));
  ws.close();
} finally {
  chrome.kill(); server.close(); server.closeAllConnections(); await new Promise(r => chrome.exitCode !== null || chrome.signalCode ? r() : chrome.once('exit', r));
  try { rmSync(home, { recursive: true, force: true, maxRetries: 5 }); } catch { /* Chrome may still be tidying up */ }
}
console.log(failed ? `${failed} failed` : 'all passed'); process.exit(failed ? 1 : 0);
