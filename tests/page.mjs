// Opens the page in muted, headless Chrome and uses it. Needs the files that `uv run python -m seattle.export` writes.
//   node tests/page.mjs            checks, frame rate, build/page.png
import { spawn, execFileSync } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gunzipSync, gzipSync } from 'node:zlib';

const root = join(dirname(fileURLToPath(import.meta.url)), '..'), web = join(root, 'web');
const chromePath = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const wait = ms => new Promise(r => setTimeout(r, ms));
const percent = v => `${Math.round(v * 100)}%`;
let failed = 0;
const check = (ok, name, more = '') => { if (!ok) failed++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${more !== '' ? ': ' + more : ''}`); };

// Worked out in Python from the raw points and the city's outlines.
const truth = JSON.parse(execFileSync(join(root, '.venv/bin/python'), ['tests/page_truth.py'], { cwd: root, maxBuffer: 1e8 }));

const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.jpg': 'image/jpeg', '.gz': 'application/octet-stream' };
const limit = setTimeout(() => { console.log('FAIL the page test took over 8 minutes and was stopped'); chrome.kill('SIGKILL'); process.exit(1); }, 480000); limit.unref();
const meta0 = (([x, z]) => ({ x, z }))(JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')).block);
const crashes = []; // what Chrome says when its own graphics process falls over. Seen in Chrome 159, in its text drawing, about once in 11 runs when it draws text on the graphics card: run again
const asked = [], swap = {}; // swap: a file served changed
const server = createServer((q, a) => {
  const path = normalize(decodeURIComponent(new URL(q.url, 'http://x').pathname)); asked.push(path);
  try { let body = readFileSync(join(web, path === '/' ? 'index.html' : path)); if (swap[path]) body = swap[path](body); a.writeHead(200, { 'content-type': types[extname(path)] ?? 'text/html' }); a.end(body); } catch { a.writeHead(404); a.end(); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const home = mkdtempSync(join(tmpdir(), 'page-'));
const chrome = spawn(chromePath, ['--headless=new', '--mute-audio', '--enable-logging=stderr', '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0', `--user-data-dir=${home}`,
  '--use-angle=metal', '--disable-gpu-rasterization', // text and buttons by the processor: the graphics path for them (Skia Graphite) crashes now and then in Chrome 159 and takes the page with it
  '--enable-gpu', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit', '--window-size=1440,900', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
try {
  const socket = await new Promise((yes, no) => { let text = ''; chrome.stderr.on('data', d => { text += d; for (const l of String(d).split('\n')) if (/\[skia\]|insertRecording|unrecoverable error|has crashed/.test(l)) crashes.push(l.replace(/^.*?\] /, '').slice(0, 130)); const m = text.match(/ws:\/\/\S+/); if (m) yes(m[0]); }); chrome.on('exit', () => no(Error('Chrome stopped: ' + text))); setTimeout(() => no(Error('Chrome did not start')), 20000); });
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
  const began = Date.now(); await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/?still#clockSpeed=0` }); await ready();
  console.log(`     ready in ${((Date.now() - began) / 1000).toFixed(1)} s, on ${await run('lab.gpu')}`);

  // Measuring
  const got = await run(`${JSON.stringify(truth.pairs)}.map(p => lab.measure(p.a, p.b))`);
  const off = Math.max(...got.map((m, k) => Math.max(Math.abs(m.distance - truth.pairs[k].distance), Math.abs(m.rise - truth.pairs[k].rise), Math.abs(m.slope - truth.pairs[k].rise / truth.pairs[k].distance))));
  check(off < .02, 'measure agrees with Python on 10 pairs', `worst ${off.toFixed(4)} m`);
  check(got.every((m, k) => truth.pairs[k].source === m.source) && new Set(truth.pairs.map(t => t.source)).size > 1, 'a result is as good as its worse end');
  const { errors: known, curbs } = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')), middleOf = c => c.line.length > 1 && c.line[0].map((v, k) => (v + c.line[1][k]) / 2);
  check(got.every(m => !/agrees with city/.test(m.error.text) && /^.*Distance: .*No distance here was checked/.test(m.error.text) && (m.source === 'measured' || m.error.rise_m === null)), 'no error bound is claimed for a distance');
  const found = middleOf(curbs.find(c => c.placed === 'LiDAR')), guessed = middleOf(curbs.find(c => c.placed === 'city width')), edges = await run(`lab.measure(${JSON.stringify(found)}, ${JSON.stringify(guessed)})`);
  check(edges.error.ends.join() === 'measured,city width' && /found by laser/.test(edges.error.text) && edges.error.text.includes(`typically ${known.edge_m.median.toFixed(1)} m off, up to ${known.edge_m.worst.toFixed(0)} m`), 'each end says how its road edge was placed', edges.error.text);
  check(await run('lab.measure([0, 0], [150, 80])') === null && /no data/.test(await text()), 'a pair outside the block is null and says "no data"');
  const same = await run('lab.measure([150, 118], [150, 118])'); check(same.distance === 0 && same.slope === 0, 'the same point twice has no slope');
  const curb = await run('lab.measure(' + JSON.stringify(truth.beside[0]) + ', ' + JSON.stringify(truth.beside[1]) + ')'); check(curb.source === 'modelled', 'beside a curb it says modelled', curb.source);

  // Clicking two points
  await run('lab.set("camera", "orbit"); lab.look([150, 60, 170], [150, 0, 118])'); await wait(300);
  const ends = [[140, 118], [158, 119.5]]; for (const p of ends) await click(...await run(`lab.pixel(${JSON.stringify(p)})`));
  const read = await text(), long = Math.hypot(ends[1][0] - ends[0][0], ends[1][1] - ends[0][1]);
  check(/slope/.test(read) && /measured|modelled|estimated/i.test(read) && Math.abs(parseFloat(read) - long) < .1, 'two clicks on the road measure', read.slice(0, 60));
  await run('lab.set("overlay", "curbs")'); for (const p of await run('lab.curbs().map(lab.pixel)')) if (p[0] > 400 && p[0] < 1400 && p[1] > 60 && p[1] < 800) { await click(...p); if (/Curb/.test(await text())) break; } check(/Curb \d+ cm/.test(await text()) && /12 runs/.test(await text()), 'a click on a curb tells its height and stability', (await text()).slice(0, 80)); await run('lab.set("overlay", "none")');

  // What is drawn, against the raw data. The camera looks straight down, or along the ground, and where a place must
  // appear is worked out here, not by the page.
  await run('lab.home()'); const W = 1440, half = 450 / Math.tan(25 * Math.PI / 180), scene = (x, z) => [x - truth.middle[0], z - truth.middle[1]];
  const above = async ([x, z], height) => { const [a, b] = scene(x, z), eye = await run(`lab.camera([${a}, ${height}, ${b + .001}], [${a}, 0, ${b}])`); await wait(120); return ([px, pz, py]) => [W / 2 + (px - x) * half / (eye[1] - py), 450 + (pz - z) * half / (eye[1] - py)]; };
  const drawn = (spots, trees = false) => run(`${JSON.stringify(spots)}.map(p => lab.drawn(...p, ${trees}))`), colours = spots => run(`lab.colours(${JSON.stringify(spots)})`);
  await run('lab.fold(true)');
  { // Buildings: just inside a wall there is roof at the laser's height, just outside there is ground
    let bad = [], count = 0;
    for (const w of truth.walls) {
      const to = await above(w.roof, 90), [inn, out] = await drawn([to(w.roof), to(w.ground)]); count++;
      if (inn?.what !== 'building' || Math.abs(inn.y - w.roof[2]) > 1.2 || out?.what !== 'ground' || Math.abs(out.y - w.ground[2]) > .3) bad.push(`${w.building}: ${inn?.what} ${(inn?.y - w.roof[2]).toFixed(1)} ${out?.what}`);
    }
    check(count >= 8 && !bad.length, 'buildings stand where the city outlines and the laser put them', `${count - bad.length} of ${count} walls; ${bad.slice(0, 3)}`);
  }
  { // Trees: something green over the trunk, and nothing much above the laser's height
    let place = 0, tall = 0; const off = [];
    for (const t of truth.trees) {
      const to = await above(t.at, 120), [x, z] = t.at, grid = []; for (const a of [-.3, -.15, 0, .15, .3]) for (const b of [-.3, -.15, 0, .15, .3]) grid.push(to([x + a * t.crown, z + b * t.crown, t.top]));
      const seen = (await drawn(grid, true)).filter(s => s?.what === 'tree'), top = Math.max(...seen.map(s => s.y)), size = (top - t.at[2]) / (t.top - t.at[2]);
      if (seen.length > 12) place++; if (size > .6 && size < 1.25) tall++; off.push(size.toFixed(2));
    }
    check(truth.trees.length >= 10 && place >= truth.trees.length * .9, 'trees stand at the city\'s points', `${place} of ${truth.trees.length}`);
    check(tall >= truth.trees.length * .9, 'trees are as tall as the laser saw', `${tall} of ${truth.trees.length}; drawn over laser: ${off.join(' ')}`);
  }
  const look = async overlay => { await run(`lab.set("overlay", "${overlay}")`); return above([...truth.middle], 175); };
  const at = async (to, spots) => { const p = spots.map(to).filter(([x, y]) => x > 5 && x < W - 5 && y > 5 && y < 895), seen = await drawn(p); return colours(p.filter((_, k) => seen[k]?.what === 'ground')); }; // not behind a roof
  const share = (list, f) => list.length > 20 ? list.filter(f).length / list.length : 0, middle = list => [...list].sort((a, b) => a - b)[list.length >> 1], light = c => c[0] + c[1] + c[2];
  { // Pictures of asphalt and grass lie on the road and on the green, and shadows fall away from the afternoon sun
    { // Yards as the city's surface map has them, with all detail
      const to = await look('none'); await wait(600); const paved = await at(to, truth.paved_yard), lawn = await at(to, truth.lawn), leafy = c => c[1] > c[2] * 1.15;
      check(share(paved, c => !leafy(c)) > .9 && share(lawn, leafy) > .9, 'paved yards look paved and lawns green', `${percent(share(paved, c => !leafy(c)))} and ${percent(share(lawn, leafy))}`);
      await run('lab.set("detail", "low")'); // what follows was worked out without hedges and paved yards
    }
    const to = await look('none'), road = await at(to, truth.road), green = await at(to, truth.green), shaded = await at(to, truth.shaded), leafy = c => c[1] > c[2] * 1.15;
    check(share(road, c => !leafy(c)) > .9 && share(green, leafy) > .9, 'roads look like asphalt and yards like grass', `${percent(share(road, c => !leafy(c)))} and ${percent(share(green, leafy))}`);
    const line = middle(green.map(light)) * .75; check(share(green, c => light(c) > line) > .85 && share(shaded, c => light(c) < line) > .8, 'shadows of buildings fall away from the sun', `${percent(share(green, c => light(c) > line))} of sunny spots are light, ${percent(share(shaded, c => light(c) < line))} of shaded spots dark`);
    await run('lab.set("detail", "high")'); await shot('page-above.png');
  }
  const dots = () => run('[...document.querySelectorAll(".legend .dots span")].map(s => [s.textContent, getComputedStyle(s.querySelector("i")).backgroundColor.match(/\\d+/g).map(Number)])').then(Object.fromEntries);
  { // Colours of the overlays, on the ground and in the legend
    const isGreen = c => c[1] > c[0] * 1.1, isRed = c => c[0] > c[1] * 1.3, isBlue = c => c[2] > c[0] * 1.2, isOrange = c => c[0] > c[2] * 1.3;
    let to = await look('network'), key = await dots(), yes = await at(to, truth.reached), no = await at(to, truth.cut);
    check(share(yes, isGreen) > .9 && share(no, isRed) > .9 && isGreen(key['largest connected part']) && isRed(key['cut off from it']), 'the part a robot can reach is green, the rest red', `${percent(share(yes, isGreen))} and ${percent(share(no, isRed))}`);
    to = await look('source'); key = await dots(); yes = await at(to, truth.measured); no = await at(to, truth.estimated);
    check(share(yes, isBlue) > .9 && share(no, isOrange) > .9 && isBlue(key.measured) && isOrange(key.estimated), 'measured ground is blue, estimated orange', `${percent(share(yes, isBlue))} and ${percent(share(no, isOrange))}`);
    await run('lab.set("overlay", "none")');
  }
  { // Winter: the same block under snow, read back from what is drawn
    const spots = truth.snow.map(q => q.at), rest = [...truth.walls.map(w => w.roof), ...truth.walls.map(w => w.ground)], curbLine = JSON.stringify([found, guessed]);
    const heights = async (to, list, only) => (await drawn(list.map(to))).map(q => only && q?.what !== only ? NaN : q?.y), measured = () => run(`lab.measure(...${curbLine})`);
    let to = await look('none'); const before = await heights(to, spots, 'ground'), roofs = await heights(to, rest), was = await measured(), bare = await at(to, truth.roofs);
    { // The page's own sun against Python's, at the two times that Python has
      const { sun: told } = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')), angles = []; for (const [date, hour, name] of [['07-15', 15.5, 'summer'], ['01-15', 12 + 20 / 60, 'winter']]) { const d = await run(`lab.set("date", "${date}"); lab.set("hour", ${hour}); lab.world.sun.direction.toArray()`), v = told[name]; angles.push(Math.acos(Math.min(1, d.reduce((t, q, k) => t + q * v[k], 0))) * 180 / Math.PI); }
      check(Math.max(...angles) < 1, "the page's sun is where Python puts it", angles.map(a => `${a.toFixed(2)} degrees off`).join(', '));
    }
    await run('lab.set("season", "winter")'); to = await look('none'); const after = await heights(to, spots, 'ground'), miss = after.map((y, k) => Math.abs(y - before[k] - truth.snow[k].depth * .02)).filter(Number.isFinite);
    check(miss.length > 150 && Math.max(...miss) < .012, 'snow is drawn as deep as it should lie', `${miss.length} places, worst ${(Math.max(...miss) * 100).toFixed(1)} cm off`);
    for (const d of [.05, .1]) { await run(`lab.set("snowDepth", ${d})`); const list = await heights(to, spots, 'ground'), off = list.map((y, k) => Math.abs(y - before[k] - truth.snow[k].depth * d)).filter(Number.isFinite); check(off.length > 150 && Math.max(...off) < .012 + d * .2, `also at ${d * 100} cm`, `worst ${(Math.max(...off) * 100).toFixed(1)} cm off`); }
    check(/belly drags/.test(await run('document.querySelector("#climbing").textContent')), 'in 10 cm of snow the page says the belly drags'); await run('lab.set("snowDepth", .02)'); check(/belly clears/.test(await run('document.querySelector("#climbing").textContent')), 'in 2 cm it clears');
    const wetRoad = await at(to, truth.wet_road), whiteRoad = await at(to, truth.white_road), split = (middle(wetRoad.map(light)) + middle(whiteRoad.map(light))) / 2;
    check(middle(whiteRoad.map(light)) > middle(wetRoad.map(light)) * 1.3 && share(wetRoad, c => light(c) < split) > .9 && share(whiteRoad, c => light(c) > split) > .9 && (await run('lab.salted()')).streets.sort().join() === truth.streets.join(), 'salted streets are bare, the others white', `${percent(share(wetRoad, c => light(c) < split))} and ${percent(share(whiteRoad, c => light(c) > split))}: ${truth.streets.join(', ')}`);
    const now = await heights(to, rest), is = await measured(); check(now.slice(0, truth.walls.length).every((y, k) => y === roofs[k]), 'winter moves no building');
    check(is.distance === was.distance && is.rise === was.rise && is.slope === was.slope, 'winter changes no curb measurement');
    const swept = await at(to, truth.swept), kept = await at(to, truth.unswept), between = (middle(swept.map(light)) + middle(kept.map(light))) / 2, dark = c => light(c) < between;
    check(middle(kept.map(light)) > middle(swept.map(light)) * 1.3 && share(swept, dark) > .95 && share(kept, c => !dark(c)) > .95, 'salted fronts are bare, the others white', `${percent(share(swept, dark))} and ${percent(share(kept, c => !dark(c)))}`);
    const bright = await at(to, truth.bright), dim = await at(to, truth.dim), line = (middle(bright.map(light)) + middle(dim.map(light))) / 2;
    check(middle(bright.map(light)) > middle(dim.map(light)) * 1.1 && share(bright, c => light(c) > line) > .85 && share(dim, c => light(c) < line) > .85, 'shadows fall away from the midday sun of January', `${percent(share(bright, c => light(c) > line))} and ${percent(share(dim, c => light(c) < line))}`);
    const p = truth.roofs.map(to), top = await drawn(p), white = await colours(p.filter((_, k) => top[k]?.what === 'building'));
    check(share(white, c => light(c) > line) > .9, 'flat roofs in the sun are white', percent(share(white, c => light(c) > line)));
    { // each patch against the bare pavement right beside it, or sun and shade would decide
      const p = truth.ice.map(to), q = truth.beside_ice.map(to), a = await drawn(p), b = await drawn(q), both = p.map((_, k) => k).filter(k => a[k]?.what === 'ground' && b[k]?.what === 'ground'), icy = await colours(both.map(k => p[k])), clear = await colours(both.map(k => q[k]));
      const off = [0, 1, 2].map(c => middle(icy.map((v, k) => v[c] - clear[k][c]))); check(both.length > 20 && off.every(v => Math.abs(v) < 4), 'ice does not show in the plain view', `${both.length} patches, typically ${off.map(Math.round)} off the pavement beside them`);
    }
    { // With all detail: where green shows over a bare tree, an evergreen stands on the line of sight; the tree alone is checked below
      const { trees } = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')), bare = trees.filter(t => !t.evergreen && t.crown_m > 3), high = await run(`${JSON.stringify(bare.map(t => [t.x, t.z]))}.map(p => lab.world.up(...p))`), odd = [], known = [];
      for (const [k, t] of bare.entries()) { const p = to([t.x, t.z, high[k] + .8 * t.height]), [c] = await colours([p]); if (!(c[1] > c[0] * 1.15 && c[1] > c[2] * 1.15)) continue; const met = await run(`lab.along(${p})`); const green = met.find(q => q.evergreen); (green ? known : odd).push(`${t.id} under ${green?.id ?? 'a yard plant'}`); }
      check(bare.length > 40 && !odd.length && known.length < bare.length * .2, 'with all detail, green over a bare tree is an evergreen beside it', `${known.length} of ${bare.length}: ${known.join(', ')}; unexplained: ${odd.join(', ') || 'none'}`);
    }
    await run('lab.set("detail", "low")'); // the listed trees alone: real hedges and evergreens stand under some of them
    let leafy = 0, count = 0; const { trees } = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')); for (const t of trees.filter(t => !t.evergreen && t.crown_m > 3)) { const c = await colours([to([t.x, t.z, t.height + 5])]); count++; if (c[0][1] > c[0][0] * 1.15 && c[0][1] > c[0][2] * 1.15) leafy++; }
    check(count > 10 && leafy < count * .05, 'trees that drop their leaves are bare', `${leafy} green of ${count}`);
    await run('lab.set("detail", "high")');
    await shot('page-winter-above.png');
    to = await look('grip'); const key = await dots(), up = await at(to, truth.climbs), slip = await at(to, truth.slips), marked = await at(to, truth.ice), purple = c => c[0] > c[1] * 1.15 && c[2] > c[1] * 1.15;
    check(share(up, c => c[1] > c[0] * 1.1) > .9 && share(slip, c => c[0] > c[1] * 1.2) > .9 && share(marked, purple) > .85 && purple(key.ice), 'the grip view shows where it can climb, where not, and ice', `${percent(share(up, c => c[1] > c[0] * 1.1))}, ${percent(share(slip, c => c[0] > c[1] * 1.2))}, ${percent(share(marked, purple))}`);
    const shares = {}; for (const c of ['low', 'normal', 'high']) { await run(`lab.set("winterCase", "${c}")`); shares[c] = { within: await run('lab.within()'), area: (await run('lab.reached()')).area }; }
    const same = (a, b) => Math.abs(a.within - b.within) < 1e-6 && Math.abs(a.area - b.area) < .003, tell = a => `${percent(a.within)}, ${a.area.toFixed(0)} m2`;
    check(Object.entries(truth.cases).every(([c, q]) => same(shares[c], q)), 'the page and Python agree on what can be climbed and where it gets, in every case', Object.values(shares).map(tell).join('; '));
    await run('lab.set("winterCase", "normal")'); const mixed = []; for (const q of truth.mixed) { await run(Object.entries(q.set).map(([k, v]) => `lab.set("${k}", ${JSON.stringify(v)})`).join(';')); mixed.push({ within: await run('lab.within()'), area: (await run('lab.reached()')).area }); }
    check(truth.mixed.every((q, k) => same(mixed[k], q)), 'and for other shares, depths, draws, curbs and corners', mixed.map(tell).join('; '));
    await run(`lab.set("saltedSidewalks", .5); lab.set("seed", ${JSON.parse(readFileSync(join(web, "data/meta.json"), "utf8")).seasons.seed}); lab.set("robot.climb", .08); lab.set("robot.crossing", "mapped"); lab.set("robot.wheels", "mean")`); await run('lab.set("saltedRoads", .5); lab.set("snowDepth", .02)');
    { // What the page must not claim
      const seed = () => run('[...document.querySelectorAll("aside b")].map(l => l.textContent).find(t => /draw 83/.test(t))'), say = () => run('document.querySelector("#climbing").textContent'), near = () => run('document.querySelector("#snow small").textContent');
      const usual = []; for (const c of ['low', 'normal', 'high']) { await run(`lab.set("winterCase", "${c}")`); usual.push(/usual/.test(await seed())); } check(`${usual}` === 'false,true,false', 'the draw is called a usual one only where it is', `${usual}`);
      await run('lab.set("winterCase", "normal")'); const two = [await say(), await near()]; await run('lab.set("snowDepth", .03)'); const three = [await say(), await near()]; check(/any depth up to 2.5 cm gives the same/.test(two[0]) && /up to 2.5 cm/.test(two[1]) && !/any depth up to/.test(three[0]) && three[1] === '', 'beside the slider it says where depth changes nothing');
      check(/0.05 less or more grip/.test(two[0]) && /no sign that ice is harmless/.test(two[0]), 'it says what hangs on the grip we guessed, and on taking the mean of six wheels');
      await run('lab.set("snowDepth", 0)'); const bare = await run('(() => { const w = lab.world; for (let k = 0; k < w.S.length; k += 7) if (w.S[k] === 2 && !w.open[w.zone[k]] && w.lies(k) === 1) return [w.x0 + (k % w.n) * w.cell, w.z0 + (k / w.n | 0) * w.cell]; })()'); check(!!bare && /wet, no snow/.test(await say()) && !/salted, wet/.test(await say()), 'without snow nothing is called salted'); await run('lab.set("snowDepth", .02)');
    }
    { // One source: the picture of the network, its text and the number in the panel
      to = await look('network'); const { area } = await run('lab.reached()'), said = await run('document.querySelector(".legend").textContent'), gets = await at(to, truth.gets), stuck = await at(to, truth.stuck);
      check(share(gets, c => c[1] > c[0] * 1.1) > .9 && share(stuck, c => c[0] > c[1] * 1.2) > .9, 'in winter the network view shows the winter network', `${percent(share(gets, c => c[1] > c[0] * 1.1))} and ${percent(share(stuck, c => c[0] > c[1] * 1.2))}`);
      check(Math.abs(area - truth.cases.normal.area) < .003 && said.includes(`${area.toFixed(0)} of 1870 m2`) && (await run('document.querySelector("#piece").textContent')).includes(`${area.toFixed(0)} m2`), 'its text and the panel give the same number', `${area.toFixed(0)} m2`);
    }

    await run('lab.set("saltedSidewalks", 0); lab.set("overlay", "none")'); const walks = [...truth.swept, ...truth.unswept], covered = await at(to, walks); await run('lab.set("saltedSidewalks", 1)'); const all = await at(to, walks), darker = all.map((c, k) => light(c) / light(covered[k])); // each place against itself: some are in the sun
    check(share(darker, v => v < .85) > .97, 'the slider clears nothing at 0 and all at 100%', `${percent(share(darker, v => v < .85))} of places turn dark, middle ${middle(darker).toFixed(2)}`);
    await run('lab.set("winterCase", "normal"); lab.set("weather", "overcast")'); const flatLight = await at(to, truth.bright), flatDim = await at(to, truth.dim);
    check(Math.abs(middle(flatLight.map(light)) - middle(flatDim.map(light))) < middle(flatLight.map(light)) * .06, 'under clouds there are no shadows'); await run('lab.set("weather", "clear")');
    const table = await run('document.querySelector("#climbing").textContent'), meta = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')).seasons, [two, five] = meta.winter.map(w => w.cases.normal);
    const normals = await run('[...document.querySelectorAll(".mixes .normal")].map(e => [...e.parentElement.children].slice(0, 3).map(c => c.textContent).join(""))');
    check(Object.entries(two.surfaces).every(([k, q]) => table.includes(k + q.grip + q.drag)) && ['within', 'connected', 'salted'].every(k => table.includes([two, five].map(q => `${percent(q.spread[k][1])} (${(q.spread[k][0] * 100).toFixed(0)} to ${percent(q.spread[k][2])})`).join(''))) && ['connected', 'run_up', 'no_ice'].every(k => table.includes(percent(two[k]) + percent(five[k]))) && normals.join() === '0.250.115%,0.250.25%', 'the tables show grip, drag and climb at 2 and 5 cm, and mark the normal case');
    await run('lab.set("season", "summer")'); to = await look('none'); const back = await heights(to, spots, 'ground'), roofNow = await at(to, truth.roofs);
    check(back.every((y, k) => Object.is(y, before[k])) && roofNow.length === bare.length && await run('[...document.querySelectorAll(".setting")].filter(s => s.hidden).length === 4'), 'summer comes back as it was');
  }
  { // A click on open ground inside a building outline gives that spot, not one behind it
    let tried = 0, worst = 0; const step = Math.ceil(truth.yards.length / 60);
    for (const p of truth.yards.filter((_, k) => k % step === 0)) for (const [dx, dz] of [[6, 9], [-6, -9], [9, -6], [-9, 6]]) {
      const [x, z, y] = p, [a, b] = scene(x, z), eye = await run(`lab.camera([${a + dx}, ${y + 25}, ${b + dz}], [${a}, ${y}, ${b}])`), [s] = await drawn([[W / 2, 450]]); // looking right at it
      if (s?.what !== 'ground' || Math.hypot(s.x - a, s.y - y, s.z - b) > .3) continue; tried++; const q = await run(`lab.picked(${W / 2}, 450)`); worst = Math.max(worst, Array.isArray(q) ? Math.hypot(q[0] - x, q[1] - z) : 99);
    }
    check(tried >= 10 && worst < .1, 'a click on open ground inside an outline hits that ground', `${tried} spots, worst ${worst.toFixed(3)} m`);
  }
  const slow = await run(`(() => { const t = performance.now(); for (let k = 0; k < 20; k++) lab.picked(700 + k, 450); return (performance.now() - t) / 20; })()`); check(slow < 30, 'a click is answered quickly', `${slow.toFixed(1)} ms`);
  await run('lab.fold(false); lab.home()');

  { // A click on a ramp tells its slope and where that comes from
    const { ramps } = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')); let told = 0;
    for (const r of truth.ramps) {
      const [a, b] = scene(r.at[0], r.at[1]); await run('lab.set("measure", "on"); lab.set("overlay", "none")'); await run(`lab.camera([${a}, ${r.at[2] + 25}, ${b + .001}], [${a}, ${r.at[2]}, ${b}])`); await wait(80); await click(W / 2, 450);
      const m = ramps.find(q => q.id === r.id), said = await text(); if (said.includes(r.id) && said.includes(`${(m.slope * 100).toFixed(1)}% steep, ${m.source === 'LiDAR' ? 'from laser' : 'an estimate'}`)) told++;
      await run('lab.set("measure", "off"); lab.set("measure", "on")');
    }
    check(told === truth.ramps.length && told === 13, 'a click on a ramp tells its slope and source', `${told} of ${truth.ramps.length}`); await run('lab.home()');
  }

  // The page never hides what is not real
  const limits = JSON.parse(readFileSync(join(web, 'data/limits.json'), 'utf8')).items, body = await run('document.body.textContent');
  check(limits.every(i => body.includes(i.title) && body.includes(i.text)), 'every limit is on the page', limits.length);
  check(await run('(() => { const b = document.querySelector("#notreal").getBoundingClientRect(); return b.width > 0 && b.right <= innerWidth && b.bottom <= innerHeight && b.top >= 0 })()'), 'the button to them is in view');
  for (const name of ['City of Seattle', 'USGS 3DEP', 'Elm Street Lab', '2021-04-13']) check(body.includes(name), 'credits name ' + name);

  // Settings
  check(await run('Object.keys(lab.state).sort().join()') === 'buildings,camera,cars,changingWeather,clockSpeed,date,detail,hour,measure,overlay,people,placed,quality,robot,saltedRoads,saltedSidewalks,season,seed,snowDepth,weather,winterCase', 'one state object holds every setting');
  check(await run('[...document.querySelectorAll(".coming")].length === 2 && [...document.querySelectorAll(".coming :is(button, input)")].every(e => e.disabled)'), 'what is not built is disabled');
  await run('lab.set("overlay", "network")'); const rows = JSON.parse(readFileSync(join(web, "data/meta.json"), "utf8")).network, told = [];
  for (const row of rows) { await run(`lab.set("robot.climb", ${row.climb_m}); lab.set("robot.crossing", "${row.corners}")`); told.push(await run('document.querySelector(".legend").textContent')); }
  check(rows.length === 4 && rows.every((row, i) => told[i].includes(`${row.parts[0].area_m2.toFixed(0)} as recorded`) && Object.entries(row.cases_m2).slice(2).every(([k, v]) => told[i].includes(`${v.toFixed(0)} if curbs are ${k}`)) && told[i].includes(`${row.cases_m2['measured curbs only'].toFixed(0)} with measured curbs only`)), 'the network follows the climb height and the crossing rule', rows.map(r => r.parts[0].area_m2.toFixed(0)).join(' '));
  await run('lab.set("robot.climb", .08); lab.set("robot.crossing", "mapped")');
  const pictures = { source: 'page-source.png', network: 'page-network.png', curbs: 'page-curbs.png' };
  await run('lab.home()'); for (const [overlay, file] of Object.entries(pictures)) { await run(`lab.set("overlay", "${overlay}")`); await shot(file); }
  await run('lab.set("overlay", "none")'); await shot('page.png');
  await run('lab.set("season", "winter")'); await shot('page-winter.png');

  // Frame rate: every frame drawn while the camera turns, waiting for the graphics card each time
  const rate = async name => { const f = await run('lab.fps(3)'); check(f.mean >= 30 && f.slowest5 >= 30 && f.mean < 2000 && !await run('lab.world.renderer.getContext().isContextLost()'), `frames per second, ${name}`, `${f.mean.toFixed(0)} on average, ${f.slowest5.toFixed(0)} in the slowest 5%`); };
  await rate('orbit, 1440 x 900 at double density');
  await run('lab.set("season", "winter")'); await rate('winter'); await run('lab.set("season", "summer")'); await wait(200);
  // Walking, with the mouse and the keys only
  const button = (name, panel = false) => run(`(() => { document.querySelector("aside").hidden = ${!panel}; const b = [...document.querySelectorAll("button")].find(b => b.textContent === ${JSON.stringify(name)}); b.scrollIntoView({ block: "center" }); const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
  const press = async (code, key, ms) => { await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', code, key }); await wait(ms); await send('Input.dispatchKeyEvent', { type: 'keyUp', code, key }); await wait(60); };
  const where = () => run('lab.eye()'), gone = (a, b) => Math.hypot(a.x - b.x, a.z - b.z);
  await click(...await button('Walk')); await shot('page-walk.png'); let spot = await where(), said = await text();
  await press('KeyW', 'w', 700); let next = await where(); check(gone(spot, next) > .5, 'W walks at once after a click on Walk', `${gone(spot, next).toFixed(2)} m`);
  await press('ArrowDown', 'ArrowDown', 700); check(gone(next, await where()) > .5, 'so does an arrow key');
  await click(900, 700); await click(1000, 700); check(await text() === said && !/point|slope/.test((await text()).replace('Turn measuring on to click two points', '')), 'a click while walking measures nothing', (await text()).slice(0, 60));
  await click(...await button('On', true)); await click(900, 700); check(/second point/.test(await text()), 'unless measuring is on', (await text()).slice(0, 60));
  await click(...await button('Above')); await click(...await button('Walk'));
  const eye = await run('lab.eye()'); check(Math.abs(eye.above - 1.6) < .01, 'walking eye height', eye.above.toFixed(2));
  await run('lab.walk(1, 2)'); const moved = await run('lab.eye()'); check(Math.hypot(moved.x - eye.x, moved.z - eye.z) > 1 && Math.abs(moved.above - 1.6) < .01, 'walking moves over the ground');
  await run('lab.walk(1, 600)'); check(await run('(() => { const e = lab.eye(); return e.x > 70.3 && e.x < 230.4 && e.z > 3.3 && e.z < 163.4 && lab.surface([e.x, e.z]) !== "building" })()'), 'walking stops at walls and at the edge');
  await rate('walk');

  { // The controls, used as a visitor does
    const key = async (code, k, modifiers = 0) => { for (const type of ['rawKeyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, code, key: k, modifiers }); await wait(60); };
    const now = k => run(`JSON.stringify(lab.state.${k})`).then(JSON.parse), before = await run('JSON.stringify(lab.state)');
    await run('lab.home(); document.activeElement.blur()'); const had = await run('lab.measure([150, 60], [165, 75])'); await click(...await button('Winter')); check(await now('season') === 'winter' && await now('date') === '01-15', 'the season brings its own day');
    await key('KeyZ', 'z', 4); check(await now('season') === 'summer' && await now('date') === '06-21', 'undo takes it back'); await key('KeyZ', 'z', 12); check(await now('season') === 'winter', 'redo brings it again'); await key('KeyZ', 'z', 4);
    const hour = await now('hour'); await key('BracketRight', ']'); check(Math.abs(await now('hour') - hour - 1) < 1e-9, 'the key ] is an hour on'); await key('BracketLeft', '[');
    await key('Space', ' '); await wait(600); const ran = await now('hour'); await key('Space', ' '); const still = await now('hour'); await wait(300); check(ran > hour && await now('hour') === still, 'Space starts and stops the clock', `${((ran - hour) * 3600).toFixed(0)} world seconds`);
    const to = await run('(() => { const b = document.querySelector("#scrub").getBoundingClientRect(); return [b.x + b.width * .25, b.y + b.height / 2, b.x + b.width * .9]; })()'), view = await run('lab.world.camera.position.toArray().join()');
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: to[0], y: to[1], button: 'left', clickCount: 1 }); for (let k = 1; k <= 8; k++) await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: to[0] + (to[2] - to[0]) * k / 8, y: to[1], button: 'left', buttons: 1 }); const live = await run('[lab.state.hour, lab.world.sun.dark]');
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: to[2], y: to[1], button: 'left', clickCount: 1 }); await wait(100);
    check(Math.abs(live[0] - 21.6) < .3 && await run('lab.world.camera.position.toArray().join()') === view, 'dragging the hour changes it live and leaves the camera alone', live[0].toFixed(1)); await key('KeyZ', 'z', 4); check(Math.abs(await now('hour') - still) < .02, 'one undo for the whole drag');
    await run('lab.look([176, 60, 118], [176, 0, 117])'); const spot = async name => { const q = await run(`(() => { for (let x = 168; x < 184; x += .5) for (let z = 110; z < 126; z += .5) if (lab.surface([x, z]) === 'sidewalk') { const p = lab.pixel([x, z]), h = lab.picked(...p); if (Array.isArray(h) && Math.hypot(h[0] - x, h[1] - z) < .3 && document.elementFromPoint(...p)?.tagName === 'CANVAS') return p; } return null; })()`); await click(...await button(name)); await click(...q); return q; };
    await spot('Start'); await spot('Goal'); const placed = await now('placed'); check(placed.start && placed.goal && /Start: the robot can get there/.test(await run('document.querySelector("#trip").textContent')), 'two clicks set the start and the goal, and the card says if it can get there', (await run('document.querySelector("#trip").textContent')).slice(0, 70));
    await key('KeyB', 'b'); const q = await run('lab.pixel([176, 117])'); await click(...q); await key('Escape', 'Escape'); check((await now('placed')).obstacles.length === 1, 'B and a click put a box'); await key('KeyX', 'x'); await click(...q); await key('Escape', 'Escape'); check((await now('placed')).obstacles.length === 0, 'X and a click take it away');
    await wait(600); const hash = await run('location.hash'), all = await run('JSON.stringify({ ...lab.state, hour: +lab.state.hour.toFixed(4) })'); await run('delete document.body.dataset.ready'); await send('Page.reload'); await wait(300); await ready(); check(hash.length > 10 && !/seed/.test(hash) && await run('JSON.stringify(lab.state)') === all, 'the link brings the whole scene back', hash.slice(0, 90));
    check(JSON.stringify(await run('lab.measure([150, 60], [165, 75])')) === JSON.stringify(had), 'and the same measurement');
    for (const name of await run('[...document.querySelector("#scenes").options].slice(1).map(o => o.textContent)')) await run(`(() => { const s = document.querySelector("#scenes"); s.value = ${JSON.stringify(name)}; s.onchange(); })()`);
    await shot('page-night.png'); await run(`lab.set("camera", "robot")`); check(await run('getComputedStyle(document.querySelector("#lens")).display === "block" && /illustration/.test(document.querySelector("output").textContent)'), "the robot's eye is called an illustration"); await shot('page-robot.png');
    await click(...await button('Reset')); const back = JSON.parse(await run('JSON.stringify(lab.state)')), start = JSON.parse(before); for (const s of [back, start]) for (const k of ['clockSpeed', 'hour', 'camera', 'measure']) delete s[k]; check(JSON.stringify(back) === JSON.stringify(start), 'Reset goes back to the start', JSON.stringify(back) === JSON.stringify(start) ? '' : JSON.stringify(back)); await run('lab.set("clockSpeed", 0); lab.set("hour", 15.5); lab.home()');
  }

  { // Rain is physics too, and snow that is still falling
    const meta = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')).seasons, k = meta.names.indexOf('salted, wet'), walk = truth.gets[0], lie = () => run(`lab.lies(${JSON.stringify(walk)})`), before = await run('lab.measure([150, 60], [165, 75])');
    await run('lab.set("season", "summer"); lab.set("weather", "clear")'); const dry = await lie(); await run('lab.set("weather", "rain")'); await wait(400); const wet = await lie();
    check(k > 0 && dry.what === 'dry concrete' && wet.what === 'salted, wet' && wet.grip === meta.grip['salted, wet'][1] && wet.drag === meta.drag['salted, wet'][1] && dry.grip > wet.grip, 'in the rain the pavement has the wet grip of the table', `${dry.grip} dry, ${wet.grip} wet`);
    await run('lab.set("overlay", "network")'); check(/on wet pavement/.test(await run('document.querySelector(".legend").textContent')), 'and the network says so'); await run('lab.set("overlay", "none")');
    check(JSON.stringify(await run('lab.measure([150, 60], [165, 75])')) === JSON.stringify(before), 'rain moves no height');
    await run('lab.set("weather", "clear"); lab.set("season", "winter"); lab.set("changingWeather", true)'); const depths = []; for (let h = 0; h < 30; h += 1) depths.push(await run('lab.world.clock.seconds += 3600, lab.tick(), lab.deep()'));
    check(depths[0] < .0021 && depths.at(-1) > .0199 && depths.every((d, k) => !k || d >= depths[k - 1]), 'in changing weather the snow builds up to the setting', depths.filter((d, k) => !k || d !== depths[k - 1]).map(d => (d * 100).toFixed(1)).join(', ') + ' cm');
    await run('lab.set("changingWeather", false)'); check(await run('lab.deep()') === .02, 'and is all there when the weather is fixed'); await run('lab.set("season", "summer"); lab.set("hour", 15.5)');
    const shapes = () => run('(() => { let a = 0; lab.world.scene.traverse(o => { if (o.isMesh && o.castShadow && o.geometry.attributes.position.count > 20000) { const p = o.geometry.attributes.position.array; for (let k = 0; k < p.length; k += 97) a = (a * 31 + Math.round(p[k] * 1000)) | 0; } }); return a; })()');
    const still = await shapes(), t0 = errors.length; for (let h = 0; h < 24; h += .5) await run('lab.set("hour", ' + h + ')'); check(await shapes() === still && errors.length === t0, 'a whole day runs without errors and moves nothing');
    const lamps = []; for (const h of [0, 12]) lamps.push(await run(`lab.set("hour", ${h}); lab.world.sun.dark`)); check(lamps[0] > .9 && lamps[1] === 0, 'lights are on at midnight and off at noon', lamps.map(v => v.toFixed(2)).join(' and ')); await run('lab.set("hour", 15.5); lab.home()');
  }

  { // Links: what opens is what was sent, also in rain, in changing weather, and where one stands
    let tab_ = 0; const visit = async hash => { await run('delete document.body.dataset.ready'); await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/?still&${++tab_}#${hash}` }); await wait(300); await ready(); await wait(300); };
    const walk = truth.gets[0], lie = () => run(`lab.lies(${JSON.stringify(walk)})`), card = () => run('document.querySelector("#trip").hidden ? "" : document.querySelector("#trip").textContent'), link = async () => { await run('lab.desk.sync()'); await wait(600); return (await run('location.hash')).slice(1); };
    await visit('clockSpeed=0&weather=rain'); check((await lie()).grip === .6, 'a paused link in the rain opens with wet grip', String((await lie()).grip));
    await visit('clockSpeed=0&weather=fog'); check((await lie()).grip === .8, 'fog leaves the pavement dry enough');
    await visit('clockSpeed=0&season=winter&snowDepth=0.05&changingWeather=true'); let depth = 0; for (let h = 0; h < 40 && !(depth > .01 && depth < .045); h++) depth = await run('lab.world.clock.seconds += 1800, lab.tick(), lab.deep()');
    const sent = { depth, area: (await run('lab.reached()')).area }; await visit(await link()); const got = { depth: await run('lab.deep()'), area: (await run('lab.reached()')).area };
    check(depth > .01 && depth < .045 && got.depth === sent.depth && got.area === sent.area, 'a link in changing weather brings the same snow and the same reach', `${(got.depth * 100).toFixed(1)} cm, ${got.area.toFixed(0)} m2`);
    await run('lab.set("changingWeather", false); lab.set("snowDepth", .05)'); const whole = (await run('lab.reached()')).area; check(Math.abs(whole - sent.area) > 1, 'snow that is still falling changes the reach', `${sent.area.toFixed(0)} and ${whole.toFixed(0)} m2`);
    await run('lab.set("overlay", "network")'); check(/with this snow, salt and ice/.test(await run('document.querySelector(".legend").textContent')), 'in winter the network speaks of snow, not of wet pavement'); await run('lab.set("overlay", "none")');
    await run('lab.set("camera", "robot"); lab.walk(1, 3)'); const stood = await run('lab.eye()'), turned = await link(); check(Math.abs(stood.above - .5) < .01, "the robot's eye is half a metre up", stood.above.toFixed(2));
    await visit(turned); const again = await run('lab.eye()'); check(Math.hypot(again.x - stood.x, again.z - stood.z) < .02 && /illustration/.test(await text()), 'a link brings back where one stands, and says the robot\'s eye is an illustration');
    await visit('clockSpeed=0'); await run('lab.look([150, 40, 170], [150, 0, 118])'); const seen = await run('lab.seen()'); await visit(await link()); const now = await run('lab.seen()'); check(seen.every((v, k) => Math.abs(v - now[k]) < .05), 'and the view from above');
    for (const bad of ['a=%', 'placed.start=99999,99999', 'view=1,2', 'time=-5']) { await visit(`clockSpeed=0&${bad}`); check(/cannot use/.test(await text()) && await run('lab.state.placed.start') === null, `a link with ${bad} opens the block and says so`); }
    await visit('clockSpeed=0'); await run('location.hash = "#clockSpeed=0&season=winter&snowDepth=0.05"'); await wait(700); check(await run('lab.state.season') === 'winter' && await run('lab.state.snowDepth') === .05, 'a link pasted into an open page is followed'); await run('document.querySelector("canvas").focus()'); await run('[...document.querySelectorAll("#bar button")].find(b => b.textContent === "Undo").click()'); check(await run('lab.state.season') === 'summer' && await run('lab.state.snowDepth') === .02, 'and is one step to undo');

    // The card of a delivery follows the settings
    await run(`lab.set("placed.start", ${JSON.stringify(walk.slice(0, 2))}); lab.set("placed.goal", ${JSON.stringify(truth.stuck[0].slice(0, 2))})`); const dry = await card(); await run('lab.set("season", "winter")'); await wait(500); const snowed = await card(); await run('lab.set("winterCase", "low"); lab.set("saltedSidewalks", 0); lab.set("snowDepth", .1)'); await wait(500); const none = await card();
    check((dry.match(/there and back/g) ?? []).length === 2 && /Start: the robot can get there/.test(snowed) && /Goal: out of reach/.test(snowed) && (none.match(/out of reach/g) ?? []).length >= 1, 'the delivery card follows every setting', `${snowed.slice(0, 100)}`);
    await visit(`clockSpeed=0&season=winter&placed.start=${walk.slice(0, 2)}&placed.goal=${truth.stuck[0].slice(0, 2)}`); check(/Goal: out of reach/.test(await card()), 'and is there when a link opens');

    // Undo knows what a setting brought with it; measuring stays as it was
    await visit('clockSpeed=0&season=winter&saltedSidewalks=0.8'); const undo = () => run('[...document.querySelectorAll("#bar button")].find(b => b.textContent === "Undo").click()'); await run('lab.desk.commit({ winterCase: "low" })'); const low = await run('lab.state.saltedSidewalks'); await undo(); check(low === .3 && await run('lab.state.saltedSidewalks') === .8, 'undoing the winter case brings back the salted share', `${low}, then ${await run('lab.state.saltedSidewalks')}`);
    await run('lab.set("measure", "off"); lab.set("camera", "walk"); lab.set("camera", "orbit")'); check(await run('lab.state.measure') === 'off', 'measuring that was off stays off after a walk'); await run('lab.set("measure", "on")');
    await visit('clockSpeed=0&season=winter&snowDepth=0.05&changingWeather=true'); await run('lab.look([150, 60, 170], [150, 0, 118])'); await wait(200); await click(...await run('lab.pixel([140, 118])')); const first = await run('lab.deep()'); let steps = 0; for (; steps < 60 && await run('lab.deep()') === first; steps++) await run('lab.world.clock.seconds += 1800, lab.tick()'); await click(...await run('lab.pixel([158, 119.5])')); check(steps < 60 && /slope/.test(await text()), 'snow that falls between two clicks does not lose the first', (await text()).slice(0, 50));

    // What is only a picture says so
    const note = () => run('document.querySelector("#note").hidden ? "" : document.querySelector("#note").textContent'); await visit('clockSpeed=0&weather=snowfall'); const summer = await note(); await run('lab.set("season", "winter"); lab.set("weather", "rain")'); const winter = await note(); await run('lab.set("weather", "clear")'); check(/Snow in summer is a picture/.test(summer) && /Rain in winter is a picture/.test(winter) && await note() === '', 'snow in summer and rain in winter are called a picture only');
    await run('lab.set("season", "summer")'); const bright = async () => { const c = await run('lab.colours([[720, 200]])'); return c[0]; }, sky = [await bright()]; await run('lab.set("weather", "overcast")'); sky.push(await bright()); const some = [[720, 200], [500, 500], [720, 600], [900, 450]], soon = await run(`lab.colours(${JSON.stringify(some)})`); await run('lab.set("quality", "high"); lab.set("quality", "auto")'); const later = await run(`lab.colours(${JSON.stringify(some)})`); check(soon.every((c, k) => c.every((v, i) => Math.abs(v - later[k][i]) < 2)), 'and completely: drawing all anew changes nothing more', `${soon.map(c => c.map(Math.round))} then ${later.map(c => c.map(Math.round))}`); check(Math.hypot(...sky[0].map((v, k) => v - sky[1][k])) > 8 && await run('lab.world.weather.name') === 'overcast', 'another weather changes the picture at once, also while paused', sky.map(c => c.map(Math.round).join()).join(' to ')); await run('lab.set("weather", "clear")');

    // The robot's eye: grain on the street, none on the sky, and a street that can be read at night
    await visit('clockSpeed=0&camera=robot&hour=0'); { const spread = async (x0, y0) => { const d = await run(`lab.dots(${x0}, ${y0}, 24)`), m = d.reduce((a, b) => a + b) / d.length; return [m, Math.sqrt(d.reduce((a, b) => a + (b - m) ** 2, 0) / d.length)]; }, ground = await spread(720, 800), skies = []; for (let x = 420; x < 1000; x += 30) if ((await drawn([[x, 40], [x + 24, 40], [x, 16], [x + 24, 16]], true)).every(s => !s)) skies.push(await spread(x, 40)); const up = skies.sort((a, b) => a[1] - b[1])[0]; check(ground[0] > 25 && ground[1] > 1.5 && ground[1] < ground[0] * .4, 'at night the robot still sees the sidewalk, with grain on it', ground.map(v => v.toFixed(1)).join(' give or take ')); check(up[1] < .6, 'and hardly any on the sky', up.map(v => v.toFixed(1)).join(' give or take ')); }
    // The camera glides, and lands where it was sent
    await run('delete document.body.dataset.ready'); await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/?${++tab_}#clockSpeed=0` }); await wait(300); await ready(); await wait(2500); { const way = await run('(async () => { const p = () => lab.world.camera.position.toArray(), all = [p()]; lab.set("camera", "top"); let same = 0; const end = performance.now() + 8000; while (same < 10 && performance.now() < end) { await new Promise(requestAnimationFrame); const q = p(), b = all.at(-1); same = all.length > 3 && q.every((v, k) => v === b[k]) ? same + 1 : 0; all.push(q); } return all; })()'), last = way.at(-1), far = way.map(q => Math.hypot(...q.map((v, k) => v - last[k]))); check(far[0] > 50 && far.every((d, k) => !k || d <= far[k - 1] + 1e-6) && new Set(far.map(d => d.toFixed(1))).size > 10 && Math.abs(last[0]) < .1, 'the camera glides to another view', `${new Set(far.map(d => d.toFixed(1))).size} places on the way`); }

    // The robot: driven with the keys, driving by itself, and what it sees
    await visit('clockSpeed=0&robot.mode=drive&camera=chase'); await run('lab.bot.need()'); await wait(300); { const where = () => run('lab.bot.where().at'), said = () => run('document.querySelector("#bot")?.innerText ?? ""'), key = (type, code) => send('Input.dispatchKeyEvent', { type, code, key: 'w', windowsVirtualKeyCode: 87 }), from = await where();
      check(/Light simulation, not the physics test/.test(await said()), 'the card says that driving here is the light simulation', (await said()).slice(0, 90).replaceAll('\n', ' '));
      await key('keyDown', 'KeyW'); await wait(1500); await key('keyUp', 'KeyW'); const to = await where(), far = Math.hypot(to[0] - from[0], to[1] - from[1]); check(far > .4 && far < 3, 'W drives the robot', `${far.toFixed(2)} m in 1.5 s`); await wait(900); const still = await where(); await wait(300); check(Math.hypot(...(await where()).map((v, k) => v - still[k])) < .02, 'and it stands when the key is let go');
      await shot('page-robot.png'); await run('lab.set("robot.mode", "off")'); await wait(200); check(await run('!document.querySelector("#bot") || document.querySelector("#bot").hidden || !document.querySelector("#bot").offsetHeight') && await run('lab.state.camera') === 'orbit', 'switched off, the robot and its card are gone'); }
    { // A recorded run: real physics, said so, in the run's own season, and it moves
      await visit('clockSpeed=0&robot.mode=replay&robot.run=0'); await run('lab.bot.need()'); await wait(400); const n = await run('lab.world.detail("robot").then(f => f.facts.runs.length)'), winter = await run('lab.world.detail("robot").then(f => f.facts.runs.findIndex(r => r.season === "winter"))'); check(n >= 20 && winter > 0, 'the page has recorded runs of both seasons', `${n}`);
      check(/Driven in the physics program/.test(await run('document.querySelector("#bot").innerText')), 'and says they were driven in the physics program'); await run('lab.bot.seek(2)'); await wait(200); const a = await run('lab.bot.where().at'); await run('lab.bot.seek(12)'); await wait(200); const b = await run('lab.bot.where().at'); check(Math.hypot(a[0] - b[0], a[1] - b[1]) > 1, 'the scrubber moves the robot along its run');
      await run(`(() => { const s = document.querySelector('#bot select[title="Recorded runs"]'); s.value = ${winter}; s.dispatchEvent(new Event("change")); })()`); await wait(600); check(await run('lab.state.season') === 'winter' && await run('lab.state.weather') === 'clear', 'a winter run brings its winter along'); }
    { const far = async more => { await visit(`clockSpeed=0&robot.mode=drive&robot.sees=normal${more}`); await run('lab.bot.need()'); await wait(300); return run('document.querySelector("#bot").innerText.match(/(person|curb|laser) [\\d.]+/g).map(q => +q.split(" ")[1])'); }, day = await far(''), bad = await far('&weather=rain&hour=1'); check(day.length === 3 && bad.every((v, k) => v < day[k]), 'rain at night shortens what the robot sees', `person, curb, laser: ${day} m and ${bad} m`); check(/guess/i.test(await run('document.body.innerText')), 'and the page calls these ranges guesses'); check(day[2] === 6 && Math.abs(bad[2] - 5.5) < .06, 'the laser shown is the one a driver has', `${day[2]} and ${bad[2]} m`); check(/people and cars are not there yet, so at night only how it sees the ground changes/.test(await run('document.querySelector("#bot").textContent')), 'and it says what night changes for a driver');
      const told = await run('[...document.querySelectorAll("details")].find(q => /Tests of the robot/.test(q.textContent))?.textContent || ""'); check(/same block it practised on/.test(told) && /no driver had practised/.test(told) && /any route passable/.test(told) && /follows the map, knows the season/.test(told) && /not at all on average over six winters/.test(told), 'the results say where they were driven, and count the possible routes apart', told.slice(0, 120)); const room = await run('(() => { const d = document.querySelector("#trials"), side = document.querySelector("aside"), was = side.hidden; side.hidden = false; for (let p = d; p; p = p.parentElement) if (p.tagName === "DETAILS") p.open = true; const t = d.querySelector("table"), out = [t.getBoundingClientRect().width, d.getBoundingClientRect().width, t.rows.length]; d.open = false; side.hidden = was; return out; })()'); check(room[0] > 100 && room[0] <= room[1] + 1 && room[2] > 40, 'and the table fits its panel', `${room}`); }

    // Inferred road paint: one line of dashes, gone with what is not measured, with low detail and under unsalted snow
    await visit('clockSpeed=0'); await run('lab.world.detail("markings")'); await wait(300); { const paint = `(() => { let m; lab.world.scene.traverse(o => { if (o.userData.cells && o.geometry.attributes.bare) m = o; }); if (!m) return null; let on = m.visible; for (let p = m.parent; p; p = p.parent) on = on && p.visible; const b = m.geometry.attributes.bare.array; return [on, b.reduce((a, v) => a + v, 0) / b.length]; })()`, after = async (...pairs) => { for (const [k, v] of pairs) await run(`lab.set(${JSON.stringify(k)}, ${JSON.stringify(v)})`); await wait(200); return run(paint); };
      const first = await run(paint); check(first?.[0] && first[1] === 1, 'the guessed road paint is there in summer', JSON.stringify(first));
      check((await after(['buildings', 'measured']))[0] === false, 'and not in Measured only'); check((await after(['buildings', 'illustrative'], ['detail', 'low']))[0] === false, 'nor with low detail');
      const snow = await after(['detail', 'high'], ['season', 'winter'], ['saltedRoads', 0]); check(snow[0] && snow[1] === 0, 'nor under snow that nobody salted', JSON.stringify(snow)); }
    // The picture is solid: no leaf or glass lets the colour of the page through
    for (const more of ['', '&camera=walk', '&camera=walk&season=winter', '&camera=robot&hour=0']) { await visit(`clockSpeed=0${more}`); await wait(300); const least = await run('lab.solid()'); check(least === 255, 'no pixel of the picture is see-through', `${more || 'from above'}: ${least}`); }
    await visit('clockSpeed=0'); await run('Promise.all(["objects", "greenery", "markings", "beyond", "looks"].map(k => lab.world.detail(k)))'); await wait(600);

    // Street objects stand where the records and the laser put them, and made-up ones can be taken away
    const poles = truth.poles, tops = await run(`(() => { const all = [], v = new lab.world.THREE.Vector3(); lab.objects.traverse(o => { if (o.isMesh && o.castShadow) { o.updateWorldMatrix(true, false); const p = o.geometry.attributes.position; for (let k = 0; k < p.count; k++) { v.fromBufferAttribute(p, k).applyMatrix4(o.matrixWorld); all.push([v.x, v.y, v.z]); } } }); return ${JSON.stringify(poles)}.map(q => { const [x, y, z] = lab.world.put(q[0], q[2], q[1]).toArray(); let high = -1e9; for (const p of all) if (Math.hypot(p[0] - x, p[2] - z) < .25) high = Math.max(high, p[1]); return high - y; }); })()`);
    check(tops.length >= 15 && tops.every(d => Math.abs(d) < .35), 'every pole stands in its place, as high as the laser saw', `worst ${Math.max(...tops.map(Math.abs)).toFixed(2)} m of ${tops.length}`);
    const count = () => run('(() => { let n = 0, glow = 0; lab.objects.traverseVisible(o => { const g = o.geometry; if (!g) return; const size = Math.min(g.drawRange.count, g.index ? g.index.count : g.attributes.position.count); if (o.isPoints) glow += size; else n += size; }); return [n, glow]; })()'), noon = await run('lab.state.hour'); await run('lab.set("hour", 0)'); const full = await count(); await run('lab.set("buildings", "measured")'); const sure = await count(); await run(`lab.set("buildings", "illustrative"); lab.set("hour", ${noon})`);
    check(sure[0] < full[0] * .95 && sure[1] === truth.lamps_seen && full[1] === truth.lamps, 'Measured only takes away arms, wires and lamps that were made up', `${full} to ${sure}`);

    // Trees in the Measured? view, the line of a guessed curb, low quality, the small map
    await run('lab.fold(true); lab.set("detail", "low"); lab.set("overlay", "source")'); { const to = await above([...truth.middle], 175), { trees } = JSON.parse(readFileSync(join(web, 'data/meta.json'), 'utf8')), alone = trees.filter(q => q.crown_m > 2 && trees.every(o => o === q || Math.hypot(o.x - q.x, o.z - q.z) > (o.crown_m + q.crown_m) / 2)), spot = q => to([q.x, q.z, q.height + 5]), hit = await drawn(alone.map(spot), true), all = alone.filter((q, k) => hit[k]?.what === 'tree'), c = await colours(all.map(spot)), blue = q => q[2] > q[0]; const right = all.filter((q, k) => blue(c[k]) === (q.height_from === 'LiDAR' && q.crown_from === 'LiDAR')).length, kinds = new Set(all.map(q => q.crown_from === 'LiDAR' && q.height_from === 'LiDAR')); check(all.length > 10 && kinds.size === 2 && right >= all.length * .85, 'trees are blue only where the laser measured them', `${right} of ${all.length}`); }
    await run('lab.fold(false); lab.set("detail", "high"); lab.set("overlay", "curbs"); lab.home()'); { const said = []; for (const c of curbs.filter(c => c.placed === 'city width' && c.line.length > 1).slice(0, 8)) { const m = middleOf(c); await run(`lab.look([${m[0]}, 30, ${m[1] + 1}], [${m[0]}, 0, ${m[1]}])`); await wait(150); await click(...await run(`lab.pixel(${JSON.stringify(m)})`)); said.push(await text()); } const curbsSaid = said.filter(s => /^Curb/.test(s)); check(curbsSaid.length > 1 && curbsSaid.every(s => /not found by laser/.test(s)), 'a curb whose line is a guess says so', `${curbsSaid.length} of ${said.length}`); } await run('lab.set("overlay", "none")');
    const ratio = () => run('lab.world.renderer.getPixelRatio()'), cheap = () => run('(() => { let size = 0; lab.world.scene.traverse(o => { if (o.isDirectionalLight && o.castShadow) size = o.shadow.mapSize.x; }); return [lab.world.plain(), size]; })()'); await run('lab.set("quality", "high")'); const fine = await ratio(), rich = await cheap(); await run('lab.set("quality", "low")'); const coarse = await ratio(), poor = await cheap(); check(`${rich}` === 'false,4096' && `${poor}` === 'true,2048', 'and has plainer ground and softer shadows', `${rich} to ${poor}`); await run('dispatchEvent(new Event("resize"))'); check(coarse <= 1.25 && coarse < fine && await ratio() === coarse, 'low quality draws fewer dots, also after the window changes', `${fine} to ${coarse}`); await run('lab.set("quality", "auto"); lab.home()');
    { const b = await run('(() => { const b = document.querySelector("#map").getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; })()'), aim = [.7, .4], want = [meta0.x + aim[0] * 160, meta0.z + aim[1] * 160]; await click(b[0] + aim[0] * b[2], b[1] + aim[1] * b[3]); const v = await run('lab.seen()'), at = [v[3] + truth.middle[0], v[5] + truth.middle[1]]; check(Math.hypot(at[0] - want[0], at[1] - want[1]) < 2, 'a click on the small map goes there', `${Math.hypot(at[0] - want[0], at[1] - want[1]).toFixed(1)} m off`); }
    await visit('clockSpeed=0');
  }

  // Files of two exports
  swap['/data/network.bin.gz'] = body => { const raw = gunzipSync(body); raw[raw.length - 1] ^= 1; return gzipSync(raw); };
  await run('delete document.body.dataset.ready'); const before = errors.length; await send('Page.reload'); for (let k = 0; k < 200 && !await run('!!(document.querySelector("#stop") || document.body?.dataset.ready)').catch(() => false); k++) await wait(100);
  check(await run('document.body.dataset.ready === undefined && /different exports/.test(document.querySelector("#stop")?.textContent)'), 'a file from another export stops the page'); delete swap['/data/network.bin.gz']; errors.splice(before);

  // Phone
  await size(390, 844, true); await run('delete document.body.dataset.ready'); await send('Page.reload'); await wait(500); await ready();
  await run('document.querySelector("#notreal").click()'); check(await run('(() => { const d = [...document.querySelectorAll("details")].find(d => /What is not real/.test(d.firstChild.textContent)), a = document.querySelector("aside").getBoundingClientRect(), b = d.getBoundingClientRect(); return d.open && b.top < a.bottom - 60 })()'), 'on a phone one tap shows what is not real');
  await shot('page-phone-list.png'); await run('document.querySelector("aside").scrollTop = 0');
  check(await run('document.documentElement.scrollWidth <= 390 && document.querySelector("aside").scrollWidth <= document.querySelector("aside").clientWidth'), 'no sideways scrolling at 390 px');
  check(await run('(() => { const a = document.querySelector("aside").getBoundingClientRect(); return a.height < innerHeight * .5 })()'), 'the panel leaves half the phone for the block');
  await run('document.querySelector("#fold").click()'); check(await run('["#bar", "#card", "#top", "#notreal"].map(q => document.querySelector(q).getBoundingClientRect()).every((a, k, all) => a.height && a.left >= 0 && a.right <= innerWidth && all.every((b, j) => j === k || a.bottom <= b.top || b.bottom <= a.top))'), 'on a phone the bar, the card and the top row do not cover each other');
  { // Every control of the bar can be seen and touched, one group at a time
    const lost = []; let many = 0; for (const tab of ['Weather', 'View', 'Delivery']) { await run(`[...document.querySelectorAll('#tabs button')].find(b => b.textContent === '${tab}').click(); lab.set('season', 'winter')`); await wait(150);
      const seen = await run(`[...document.querySelectorAll('#bar button, #bar select, #bar input, #top button, #top select, #card h1, #less')].map(e => { const b = e.getBoundingClientRect(); return b.width ? [e.textContent.slice(0, 12) || e.id, b.left, b.top, b.right, b.bottom, document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2)?.closest('button, select, input, h1') === e] : null; }).filter(Boolean)`); many += seen.length; lost.push(...seen.filter(([, l, a, r, b, top]) => l < 0 || a < 0 || r > 390 || b > 844 || !top).map(q => `${tab}: ${q[0]}`)); }
    await run('[...document.querySelectorAll("#tabs button")][2].click()'); await wait(150); check(await run('document.querySelector("#notreal").getBoundingClientRect().bottom <= document.querySelector("#bar").getBoundingClientRect().top'), 'and the list of what is not real stays above the bar');
    check(many > 40 && !lost.length, 'on a phone every control of the bar is on the screen', `${many} looked at; lost: ${lost.slice(0, 6).join(', ') || 'none'}`);
    const tall = () => run('document.querySelector("#card").offsetHeight'), full = await tall(); await run('document.querySelector("#less").click()'); const small = await tall(); check(small < 60 && full < 844 * .3 && full > small, 'the card is small there and can be hidden', `${full} and ${small} px`); await run('document.querySelector("#less").click(); lab.set("season", "summer")');
  }
  await shot('page-phone.png'); await rate('phone size, on this laptop');

  check(!crashes.some(l => /has crashed|unrecoverable/.test(l)), "Chrome's graphics process stayed up", crashes.slice(0, 3).join(' | '));
  check(!errors.length, 'no console errors or warnings', errors.slice(0, 4).join(' | '));
  check(!outside.length, 'nothing is loaded from the internet', outside.join(' '));
  ws.close();
} catch (e) { // say why, if it was Chrome
  if (crashes.length) console.log(`Chrome's graphics process fell over, so this run says nothing about the page. Run it again. ${crashes.slice(0, 3).join(' | ')}`); throw e;
} finally {
  chrome.kill(); server.close(); server.closeAllConnections(); await new Promise(r => chrome.exitCode !== null || chrome.signalCode ? r() : chrome.once('exit', r));
  try { rmSync(home, { recursive: true, force: true, maxRetries: 5 }); } catch { /* Chrome may still be tidying up */ }
}
console.log(failed ? `${failed} failed` : 'all passed'); process.exit(failed ? 1 : 0);
