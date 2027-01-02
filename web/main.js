// One block of Queen Anne: draws it, measures it, and says what is measured and what is not.
import * as THREE from 'three';
import { OrbitControls } from './vendor/three/addons/OrbitControls.js';
import { shell, make, VIRIDIS, blend } from './shell.js';
import { ways } from './reach.js';
import { advance, defaults, get, put as putIn, random, unpack } from './state.js';
import { decode } from './session.js';
import { controls as bar } from './controls.js';
import { snowfall } from './weather.js';
import { senses, sky } from './sky.js';
import { ground } from './ground.js';
import { buildings } from './buildings.js';
import { plants } from './trees.js';
import { objects } from './objects.js';
import { greenery } from './greenery.js';
import { markings, CROSSING } from './markings.js';
import { beyond } from './beyond.js';
import { robot } from './robot.js';

const state = defaults();
const ROAD = 0, CURB = 1, SIDEWALK = 2, RAMP = 3, BUILDING = 6, MEASURED = 1, MODELLED = 2;
const SURFACES = ['road', 'curb', 'sidewalk', 'ramp', 'verge', 'yard', 'building'];
const EYE = { walk: 1.6, robot: .5 }, SPEED = 1.6; // metres, metres per second; where the robot's camera sits is a guess
const COLOURS = { measured: '#2f7fd1', modelled: '#8a6fd0', estimated: '#f08c1a', reach: '#1fa35b', cut: '#d8433b', ice: '#b13be0' };
const DRY = 0, WET = 1, FRESH = 2, PACKED = 3, ICE = 4, HIDDEN = 5; // what lies on the ground, in the order of meta.seasons.names

const load = async (f, how) => { const r = await fetch(f, how); if (!r.ok) throw Error(`${f} did not load`); return r; };
const unzip = async f => new Uint8Array(await new Response((await load(f)).body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
const metres = (v, k = 2) => `${v.toFixed(k)} m`, percent = v => `${Math.round(v * 100)}%`;
const colour = c => new THREE.Color(c);

let change = () => {};
const ui = shell({ title: 'One block of Queen Anne, Seattle', lead: 'Real scale, 160 by 160 m, from public data. Click two points to measure.', state, change: keys => change(keys) });
ui.say.textContent = 'Loading the block…';

async function start() {
  // Without the list of what is not real there is no page.
  const meta = await (await load('data/meta.json', { cache: 'no-cache' })).json(), version = meta.version;
  const [told, ...files] = await Promise.all([load(`data/limits.json?v=${version}`).then(r => r.json()), ...['grid', 'ground', 'buildings', 'network', 'snow'].map(f => unzip(`data/${f}.bin.gz?v=${version}`))]);
  // Every file of one export ends with the same stamp: old and new files together would draw a block that never was.
  if (!version || told.version !== version || files.some(f => new TextDecoder().decode(f.subarray(-version.length)) !== version)) throw Error('its files come from different exports. Reload the page without the cache');
  const limits = told.items, [grid, groundFile, solidFile, networkFile, snowFile] = files.map(f => f.subarray(0, -version.length));
  const { n, x0, z0, lowest, step } = meta.grid, cell = meta.cell, phone = innerWidth <= 700;
  const [left, back, right, front] = meta.block, mid = [(left + right) / 2, (back + front) / 2]; // the scene is centred on the block, y from the lowest ground

  // The grids: height in steps, surface, quality
  const H = new Uint16Array(n * n), S = grid.subarray(2 * n * n, 3 * n * n), Q = grid.subarray(3 * n * n, 4 * n * n);
  for (let i = 0; i < n; i++) for (let j = 0, v = 0, k = i * n; j < n; j++, k++) H[k] = v += grid[k] * 256 + grid[n * n + k];
  const column = x => Math.min(n - 1, Math.max(0, Math.round((x - x0) / cell))), row = z => Math.min(n - 1, Math.max(0, Math.round((z - z0) / cell)));
  const at = (x, z) => row(z) * n + column(x), inside = ([x, z]) => x >= left && x <= right && z >= back && z <= front;
  const up = (x, z) => H[at(x, z)] * step, put = (x, y, z) => new THREE.Vector3(x - mid[0], y, z - mid[1]);

  // Snow: how deep it lies if nobody clears, who clears it, where ice forms first, and how steep the ground is
  const winter = meta.seasons, half = n / 2, tile = winter.tile; let from = 0; const layers = [n, n, n, n, half, half, half, half, tile].map(w => { const a = new Uint8Array(w * w); for (let i = 0, k = 0; i < w; i++) for (let j = 0, v = 0; j < w; j++, k++) a[k] = v += snowFile[from + k]; from += w * w; return a; });
  const [drape, reaches, zone, home0, slopeCode, turnCode, freezes, islands, pattern] = layers, block = k => ((k / n | 0) >> 1) * half + ((k % n) >> 1), open = new Uint8Array(256); let fronts = 0, salty = [], saltedArea = 0; if (state.seed !== winter.seed) throw Error('the first winter is not the one of the export'); const initial = structuredClone(state), link = decode(location.hash); // what the link asks for, if it is allowed
  for (const k of ['placed.start', 'placed.goal', 'placed.obstacles']) if (link.changes[k] && ![k === 'placed.obstacles' ? link.changes[k] : [link.changes[k]]].flat().every(inside)) { delete link.changes[k]; link.refused.push(k); }
  for (const k in link.changes) putIn(state, k, link.changes[k]);
  const luck = () => winter.draws[state.seed], frozen = k => { const i = (k / n | 0) >> 1, j = (k % n) >> 1; if (!freezes[i * half + j]) return false; const [a, b] = luck().shift; return pattern[(i + a) % tile * tile + (j + b) % tile] === 1; };
  const packed = Uint8Array.from({ length: 256 }, (_, z) => { const k = z - winter.needs.length - 1; return k >= 0 && k < 2 * winter.streets.length && k % 2 ? 1 : 0; }); // zones of road that cars pack
  const walks = new Uint32Array(S.reduce((s, v) => s + (v === SIDEWALK || v === RAMP), 0));
  for (let k = 0, w = 0; k < n * n; k++) if (S[k] === SIDEWALK || S[k] === RAMP) walks[w++] = k;
  let fallen = 1, soaked = false; const deep = () => state.snowDepth * fallen; // in changing weather the snow builds up to the setting; in rain the pavement is wet
  const snowy = () => state.season === 'winter', snowAt = k => { if (!snowy() || open[zone[k]]) return 0; const d = deep(), more = (drape[k] - winter.drape_zero) * winter.drape_step; return (d + Math.max(-.7 * d, Math.min(d, more))) * reaches[k] * winter.cover_step * (packed[zone[k]] ? 1 - winter.sink : 1); };
  function streetsFor(share) { // whole streets, as many as come closest to the share of road area
    const all = winter.road_cells.reduce((a, b) => a + b, 0); let sum = 0, best = 0, count = 0; luck().road_order.forEach((k, i) => { sum += winter.road_cells[k]; if (Math.abs(sum - share * all) < Math.abs(best - share * all)) { best = sum; count = i + 1; } });
    return { streets: luck().road_order.slice(0, count), real: best / all };
  }
  function salt() { // the same rule as seasons.py: fronts in a fixed order, a ramp when both its fronts are done, whole streets
    fronts = Math.floor(state.saltedSidewalks * luck().order.length + .5); const done = new Set(luck().order.slice(0, fronts)); open.fill(0); winter.needs.forEach((q, k) => { open[k + 1] = q.every(f => done.has(f)) ? 1 : 0; });
    salty = streetsFor(state.saltedRoads).streets; for (const k of salty) open[winter.needs.length + 1 + 2 * k] = open[winter.needs.length + 2 + 2 * k] = 1;
    let some = 0; for (const k of walks) some += open[zone[k]]; saltedArea = some / walks.length;
  }
  function lies(k) { // what lies on a cell
    if (!snowy()) return soaked && (S[k] === ROAD || S[k] === SIDEWALK || S[k] === RAMP) ? WET : DRY; const cleared = open[zone[k]], s = S[k], icy = (cleared || s === ROAD) && (s === ROAD || s === SIDEWALK || s === RAMP) && frozen(k);
    return cleared || !deep() ? icy ? ICE : WET : icy ? HIDDEN : packed[zone[k]] ? PACKED : FRESH;
  }
  const caseOf = () => ['low', 'normal', 'high'].indexOf(state.winterCase), slopes = new Uint32Array(256); for (const k of walks) slopes[slopeCode[block(k)]]++;
  const upTo = climb => { const most = Math.floor(climb / winter.slope_step + 1e-6); let ok = 0; for (let v = 0; v <= Math.min(most, 255); v++) ok += slopes[v]; return ok / walks.length; };
  function limit(what) { // grip, drag, steepest climb and the share of sidewalk no steeper, as in seasons.py
    if (!snowy() && what !== DRY && what !== WET) return undefined; const name = winter.names[what], c = snowy() ? caseOf() : 1, grip = winter.grip[name][c], base = winter.drag[name][c];
    const drag = what === FRESH || what === HIDDEN ? Math.max(Math.round(base * deep() / winter.drag_depth * 1e6) / 1e6, winter.drag['packed snow'][c]) : base, climb = Math.round((grip - drag) * 1e6) / 1e6; return { grip, drag, climb, share: upTo(climb) };
  }
  const steepest = () => winter.names.map((_, v) => Math.floor((limit(v)?.climb ?? -1) / winter.slope_step + 1e-6)); // in steps of the slopes, below 0 where it is stuck
  function within() { const most = steepest(); let ok = 0; for (const k of walks) if (slopeCode[block(k)] <= most[lies(k)]) ok++; return ok / walks.length; }
  // The network: where it gets there and back. Worked out once for each set of settings; the picture and the number are the same.
  const travel = ways({ n, cell, edge: [x0 - cell / 2, z0 - cell / 2], islands, slope: slopeCode, turn: turnCode, home: home0, slopeStep: winter.slope_step, reach: winter.reach }); let trip = null, tripFor = '';
  function reached() {
    const now = fallen + `${soaked}` + JSON.stringify(['season', 'robot.climb', 'robot.crossing', 'robot.wheels', ...(snowy() ? ['winterCase', 'saltedSidewalks', 'saltedRoads', 'snowDepth', 'seed'] : [])].map(k => get(state, k))); if (now === tripFor) return trip; tripFor = now;
    const what = winter.names.map((_, k) => limit(k) ?? { grip: 0, drag: 0 }); return trip = travel({ lies, grip: what.map(q => q.grip), drag: what.map(q => q.drag), climb: state.robot.climb, any: state.robot.crossing === 'any', least: state.robot.wheels === 'worst' });
  }

  // Measuring
  const off = (c, p) => { let best = Infinity; for (let k = 0; k + 1 < c.line.length; k++) { const [a, b] = [c.line[k], c.line[k + 1]], l = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2, t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / l)) : 0; best = Math.min(best, Math.hypot(a[0] + t * (b[0] - a[0]) - p[0], a[1] + t * (b[1] - a[1]) - p[1])); } return best; };
  const nearest = p => meta.curbs.reduce((a, b) => off(b, p) < off(a, p) ? b : a);
  function place(p) { // what is known about where this end is
    const r = Math.round(.5 / cell), i = row(p[1]), j = column(p[0]); let edge = false;
    for (let a = Math.max(0, i - r); a <= Math.min(n - 1, i + r) && !edge; a++) for (let b = Math.max(0, j - r); b <= Math.min(n - 1, j + r); b++) if (S[a * n + b] === CURB && Math.hypot(a - i, b - j) <= r) { edge = true; break; }
    if (!edge) return { edge: null, text: 'is not at a road edge' };
    const c = nearest(p), { median, worst } = meta.errors.edge_m;
    if (off(c, p) > .7) return { edge: 'corner', text: `is at a corner drawn with an assumed radius of ${meta.errors.corner_radius_m} m` };
    return c.placed === 'LiDAR' ? { edge: 'measured', text: 'is at a road edge that was found by laser' } : { edge: 'city width', text: `is at a road edge placed from a street width, typically ${metres(median, 1)} off, up to ${metres(worst, 0)}` };
  }
  function measure(a, b) {
    if (![a, b].every(p => p?.length === 2 && p.every(Number.isFinite) && inside(p))) { ui.say.textContent = 'There is no data outside the block.'; return null; }
    const cells = [at(...a), at(...b)], kinds = cells.map(k => SURFACES[S[k]]), q = cells.map(k => Q[k]);
    const distance = Math.hypot(b[0] - a[0], b[1] - a[1]), rise = (H[cells[1]] - H[cells[0]]) * step, slope = distance ? rise / distance : 0;
    const source = q.every(v => v === MEASURED) ? 'measured' : q.every(v => v === MEASURED || v === MODELLED) ? 'modelled' : 'estimated';
    const why = kinds.includes('building') ? 'one end is inside a building outline, where the ground is not checked' : q.includes(0) ? 'one end has too few laser points near it' : `one end is within 0.5 m of a curb, where the surface is modelled`;
    const known = kinds.map(k => meta.errors.rise_m[k]), rise_m = source === 'measured' && known.every(v => v !== undefined) ? Math.hypot(...known) : null;
    const [from, to] = [place(a), place(b)];
    const error = { rise_m, ends: [from.edge, to.edge], text: (rise_m === null ? 'The error of the height difference is unknown. ' : `Height difference: within about ${metres(rise_m)} in 95 of 100 cases, from laser points left out of the model. `)
      + (from.text === to.text ? `Distance: each end ${from.text}. ` : `Distance: the first end ${from.text}; the second ${to.text}. `) + 'No distance here was checked on the street.' };
    ui.say.replaceChildren(make('b', { textContent: `${metres(distance)}, ${rise < 0 ? 'down' : 'up'} ${metres(Math.abs(rise))}` }), `slope ${(Math.abs(slope) * 100).toFixed(1)}%. ${source === 'measured' ? 'Measured.' : `${source === 'modelled' ? 'Modelled' : 'Estimated'}: ${why}.`} `, make('small', { textContent: error.text + (snowy() ? ' Heights are of the ground under the snow.' : '') }));
    return { distance, rise, slope, source, error };
  }

  // The scene
  const renderer = new THREE.WebGLRenderer({ canvas: ui.canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = .82;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.shadowMap.autoUpdate = false;
  ui.canvas.addEventListener('webglcontextlost', () => { console.error('the graphics card dropped the page'); ui.say.textContent = 'The browser lost its graphics and the picture stopped. Reload the page, or close this tab and open it again. The link in the address bar keeps your settings.'; });
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, 1, .15, 6000), haze = new THREE.Color('#dbe4e6');
  scene.fog = new THREE.Fog(haze, 260, 1700);
  // What every part of the page may use. docs/PAGE.md says what each is.
  const over = (x, z) => up(x, z) + snowAt(at(x, z)); // what is drawn: the ground, or the snow on it
  const world = { THREE, scene, camera, renderer, haze, state, meta, version, phone, redraw, colour, random, put, at, up, over, inside, snowy, snowAt, deep, lies, limit, open, zone, packed, n, half, cell, step, lowest, mid, block, H, S, Q, x0, z0 };
  const details = {}; world.detail = name => details[name] ??= unzip(`data/${name}.gz?v=${version}`).then(b => unpack(b, version)); // a detail file, loaded when asked for
  world.sun = { direction: new THREE.Vector3(...meta.sun.summer), dark: 0 }; world.wet = 0; // set by sky.js: dark goes from 0 by day to 1 at night, wet from 0 to 1
  world.clock = { seconds: link.now.time ?? 0 }; // world seconds since the page opened: the one time base
  const light = sky(world), air = light.dress;

  const land = ground(world, groundFile), { four, each, uniforms, paint, paintMap } = land;

  const solid = buildings(world, solidFile);

  const trees = plants(world), things = objects(world), yard = greenery(world), paintwork = markings(world), around = beyond(world, { instead: [land.far, land.sides] }), bot = robot(world, { main: ui.main, card: ui.card, more: ui.more, commit: c => desk.commit(c) }), more = [things, yard, paintwork, around, bot], parts = [light, land, solid, trees, ...more];

  // A flat band that lies on the ground along a line
  const extra = new THREE.Group(); scene.add(extra);
  function band(line, width, tint, { lift = .05, dashed = false } = {}) {
    const p = [], c = colour(tint);
    for (let k = 0; k + 1 < line.length; k++) {
      const [a, b] = [line[k], line[k + 1]], long = Math.hypot(b[0] - a[0], b[1] - a[1]), parts = Math.max(1, Math.ceil(long / .3)), sx = -(b[1] - a[1]) / long * width / 2, sz = (b[0] - a[0]) / long * width / 2;
      const q = (t, s) => { const x = a[0] + (b[0] - a[0]) * t, z = a[1] + (b[1] - a[1]) * t, y = Math.max(over(x + sx, z + sz), over(x - sx, z - sz)); return [x + s * sx - mid[0], y + lift, z + s * sz - mid[1]]; };
      if (long) for (let i = 0; i < parts; i++) { if (dashed && i % 4 > 1) continue; const t = i / parts, u = (i + 1) / parts; p.push(...q(t, 1), ...q(t, -1), ...q(u, 1), ...q(u, 1), ...q(t, -1), ...q(u, -1)); }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    return new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: c, side: THREE.DoubleSide, toneMapped: false }));
  }
  const clear = group => { for (const e of [...group.children]) { e.geometry.dispose(); e.material.dispose(); group.remove(e); } };

  // Overlays
  function cover(tint) { // colour for a cell, or nothing
    const list = new Map(), rgb = c => { if (!list.has(c)) { const q = colour(c); list.set(c, [q.r, q.g, q.b].map(v => v * 255)); } return list.get(c); };
    each((o, k) => { let r = 0, g = 0, b = 0, a = 0; for (const c of four(k)) { const t = tint(c); if (t) { const q = rgb(t); r += q[0]; g += q[1]; b += q[2]; a++; } } paint[o * 4] = r / 4; paint[o * 4 + 1] = g / 4; paint[o * 4 + 2] = b / 4; paint[o * 4 + 3] = a * 63.75; });
    paintMap.needsUpdate = true; uniforms.painted.value = .72;
  }
  const rules = 'Going across a slope takes less grip than going up it, so it may cross a slope, or zigzag up one, that it cannot climb straight. Ice counts only under the wheels that are on it.';
  const count = (list, f) => list.filter(f).length;
  const network = () => meta.network.findIndex(q => q.climb_m === state.robot.climb && q.corners === state.robot.crossing);
  const overlays = {
    none() { ui.dots([]); },
    source() {
      cover(k => S[k] === BUILDING ? null : Q[k] === MEASURED ? COLOURS.measured : Q[k] === MODELLED ? COLOURS.modelled : COLOURS.estimated);
      solid.tint([colour(COLOURS.measured), colour(COLOURS.estimated), solid.plain[2]]);
      const seen = t => t.height_from === 'LiDAR' && t.crown_from === 'LiDAR'; trees.paint((c, t) => c.set(seen(t) ? COLOURS.measured : COLOURS.estimated)); yard.paint(c => c.set('#12a594')); paintwork.source(true);
      for (const c of meta.curbs) extra.add(band(c.line, .3, COLOURS[c.source], { dashed: c.placed !== 'LiDAR' }));
      ui.dots([[COLOURS.measured, 'measured'], [COLOURS.modelled, 'modelled beside a curb'], [COLOURS.estimated, 'estimated'], ['#12a594', 'plants: shape measured, kind guessed'], [CROSSING, 'mapped crossings, painted or not']], `Trees are blue only if height and crown are both measured: ${count(meta.trees, seen)} of ${meta.trees.length}. A dashed curb line was not found by laser. Walls have no colour: their place is the city's, their look is ours.`);
    },
    network() {
      const k = network(), { parts, cases_m2 } = meta.network[k], all = parts.reduce((s, p) => s + p.area_m2, 0), sizes = Object.values(cases_m2), least = Math.min(...sizes).toFixed(0), most = Math.max(...sizes).toFixed(0);
      const { area, share, inside, walk, crossings } = reached(), on = new Uint8Array(n * n); walk.forEach((c, q) => { on[c] = inside(q) ? 1 : 2; });
      cover(c => on[c] === 1 ? COLOURS.reach : on[c] ? COLOURS.cut : null);
      for (const c of crossings) extra.add(band(c.ends, .67, COLOURS.reach, { lift: .06, dashed: true }));
      const where = state.robot.crossing === 'any' ? 'Crossing where the city has no ramp is not allowed by our rules. ' : 'It crosses only at corners where the city has a ramp. ';
      if (snowy() || soaked) return ui.dots([[COLOURS.reach, 'it gets there and back'], [COLOURS.cut, 'it does not']], `${area.toFixed(0)} of ${winter.reach.total.toFixed(0)} m2 (${percent(share)}) in one piece for a 0.67 m wide robot that climbs ${state.robot.climb * 100} cm curbs, ${snowy() ? 'with this snow, salt and ice' : 'on wet pavement'}; ${cases_m2['as recorded'].toFixed(0)} when dry. ${crossings.length} crossings (dashed). ${where}${rules} Click a red part to see why.`);
      ui.dots([[COLOURS.reach, 'largest connected part'], [COLOURS.cut, 'cut off from it']], `${least === most ? most : `Between ${least} and ${most}`} of ${all.toFixed(0)} m2 connected for a 0.67 m wide robot that climbs ${state.robot.climb * 100} cm, ${least === most ? 'whatever we assume about curb heights' : 'depending on the real curb heights'}: ${Object.entries(cases_m2).map(([k, v]) => `${v.toFixed(0)} ${k === 'as recorded' ? 'as recorded (drawn here)' : k === 'measured curbs only' ? 'with measured curbs only' : `if curbs are ${k}`}`).join(', ')}. ${parts.length} parts, ${crossings.length} crossings to the largest (dashed). ${where}Every ramp counts, steep ones too. Click a red part to see why it is cut off.`);
    },
    curbs() {
      for (const c of meta.curbs) extra.add(band(c.line, .8, new THREE.Color().setRGB(...blend(VIRIDIS, c.height_m / .2), THREE.SRGBColorSpace), { lift: .08, dashed: c.source !== 'measured' }));
      ui.bar(VIRIDIS, '0 cm', '20 cm or more', 'Whole lines are measured, dashed ones estimated. Click a line for its height and how steady it is.');
    },
  };
  const about = { get [WET]() { return !snowy() ? 'wet' : deep() ? 'salted, wet' : 'wet, no snow'; }, [FRESH]: 'fresh snow', [PACKED]: 'snow packed by cars', [ICE]: 'ice on salted pavement', [HIDDEN]: 'ice under fresh snow', [DRY]: 'dry' }, cm = v => `${(v * 100).toFixed(1)} cm`, climbs = v => v < 0 ? 'none, stuck on the flat' : v === 0 ? 'flat only' : percent(v);
  overlays.grip = () => {
    const most = steepest(); cover(k => { const what = lies(k); return what === ICE || what === HIDDEN ? COLOURS.ice : S[k] !== SIDEWALK && S[k] !== RAMP ? null : slopeCode[block(k)] <= most[what] ? COLOURS.reach : COLOURS.cut; });
    ui.dots([[COLOURS.reach, 'sidewalk it has the grip to climb'], [COLOURS.cut, 'too steep for the grip there'], ...(snowy() ? [[COLOURS.ice, 'ice']] : [])], `${percent(within())} of the sidewalk is no steeper than the robot can climb on what lies there. By grip alone: motors, balance and run-up are not looked at. ${snowy() ? 'The robot cannot see the ice, so other views do not show it. Where it lies is a guess.' : ''}`);
  };
  let soon = 0; function later() { clearTimeout(soon); soon = setTimeout(() => { if (state.overlay === 'network') show(); tellReach(); trip2(); redraw(); }, 150); }
  function show() { uniforms.painted.value = 0; clear(extra); solid.dress(); trees.paint(trees.natural); yard.paint(yard.natural); paintwork.source(false); overlays[state.overlay](); }

  // Points and clicks
  const pins = new THREE.Group(); scene.add(pins); let first = null, pinned = [];
  const unpin = () => { clear(pins); pinned = []; }, repin = () => { const all = pinned; unpin(); for (const q of all) pin(...q); }; // the snow under them may have changed
  function pin(p, q) { pinned.push([p, q]); const s = new THREE.Mesh(new THREE.SphereGeometry(.14, 16, 12), new THREE.MeshBasicMaterial({ color: '#ff2d6f', toneMapped: false })); s.position.copy(put(p[0], over(...p) + .1, p[1])); pins.add(s); if (q && Math.hypot(p[0] - q[0], p[1] - q[1])) pins.add(band([p, q], .1, '#ff2d6f', { lift: .1 })); }
  const ray = new THREE.Raycaster();
  const patches = []; // the ground in 750 pieces, neighbours together, so that a click does not try every triangle
  for (let k = 0; k < land.index.length; k += 3072) {
    const g = new THREE.BufferGeometry(), box = new THREE.Box3(), v = new THREE.Vector3(), end = Math.min(land.index.length, k + 3072); g.setAttribute('position', land.shape.attributes.position); g.setIndex(land.shape.index); g.setDrawRange(k, end - k);
    for (let c = k; c < end; c++) box.expandByPoint(v.fromBufferAttribute(land.shape.attributes.position, land.index[c])); g.boundingSphere = box.expandByScalar(.2).getBoundingSphere(new THREE.Sphere()); /* room for snow */ patches.push(new THREE.Mesh(g, land.material));
  }
  const kindOf = new Map([[solid.mesh, 'building'], [land.sides, 'side'], [land.far, 'beyond'], ...trees.crowns.map(q => [q, 'tree']), [trees.trunks, 'tree'], ...patches.map(p => [p, 'ground'])]);
  function under(px, py, leaves = false) { // the first thing drawn under a pixel
    const b = ui.canvas.getBoundingClientRect(); camera.updateMatrixWorld(); ray.setFromCamera(new THREE.Vector2((px - b.left) / b.width * 2 - 1, 1 - (py - b.top) / b.height * 2), camera);
    const kinds = new Map([...kindOf, ...things.pickable, ...yard.pickable, ...paintwork.pickable]); // plants and objects let a click through
    const s = ray.intersectObjects([...kinds.keys()].filter(o => o.visible && (leaves || !['tree', 'object'].includes(kinds.get(o)))), false)[0]; return s ? { what: kinds.get(s.object), x: s.point.x, y: s.point.y, z: s.point.z } : null;
  }
  function hit(px, py) { // the ground as [x, z], or 'building', or null. Trees let a click through.
    const s = under(px, py), p = s && [s.x + mid[0], s.z + mid[1]]; return s?.what === 'building' ? 'building' : s?.what === 'ground' && inside(p) ? p : null;
  }
  function describe(p) { // what an overlay has to say about a place; true if it said something
    if (state.overlay === 'grip') {
      const k = at(...p), what = lies(k), q = limit(what), paved = [ROAD, SIDEWALK, RAMP].includes(S[k]); if (!paved) return false;
      ui.say.replaceChildren(make('b', { textContent: `${SURFACES[S[k]]}: ${about[what]}` }), `Slope here ${percent(slopeCode[block(k)] * winter.slope_step)}. Grip ${q.grip} minus drag ${q.drag}: the robot can climb ${climbs(q.climb)}.`); return true;
    }
    if (state.overlay === 'curbs') {
      const c = nearest(p); if (off(c, p) > .8) return false;
      ui.say.replaceChildren(make('b', { textContent: `Curb ${(c.height_m * 100).toFixed(0)} cm, ${c.source}` }), `${c.street}. ${c.why ? `Why estimated: ${c.why}. ` : ''}${c.placed === 'LiDAR' ? '' : 'Its line is drawn from a street width, not found by laser. '}With a tenth of the points left out it passed as measured in ${Math.round(c.runs_measured * 12)} of 12 runs${c.lowest_m === null ? '' : `, with heights from ${(c.lowest_m * 100).toFixed(0)} to ${(c.highest_m * 100).toFixed(0)} cm`}.`); return true;
    }
    if (state.overlay === 'network') {
      const k = network(), c = at(...p), label = networkFile[k * n * n + c], { walk, inside } = reached(), q = walk.indexOf(c); if (q < 0 || inside(q)) return false;
      if (label < 2) { ui.say.replaceChildren(make('b', { textContent: 'Out of reach now' }), 'When it is dry the robot gets here. Now it has too little grip somewhere on the way here or back.'); return true; }
      const part = meta.network[k].parts[label - 1]; ui.say.replaceChildren(make('b', { textContent: `Cut off: ${part.area_m2} m2` }), part.why + '.'); return true;
    }
    return false;
  }
  function aboutRamp(p) {
    const r = meta.ramps.reduce((a, b) => Math.hypot(b.x - p[0], b.z - p[1]) < Math.hypot(a.x - p[0], a.z - p[1]) ? b : a), pc = v => `${(v * 100).toFixed(1)}%`;
    return `Ramp ${r.id}, drawn ${pc(r.slope)} steep, ${r.source === 'LiDAR' ? 'from laser points' : 'an estimate'}: ${r.why}. The points alone give ${pc(r.lidar_slope)}, give or take ${pc(r.lidar_slope_error)}. `;
  }
  function pick(px, py) {
    if (desk.tool) { const p = hit(px, py); if (Array.isArray(p)) desk.place(p.map(v => +v.toFixed(2))); else ui.say.textContent = 'Only on the ground of the block.'; return; }
    if (state.measure !== 'on' && !['curbs', 'network', 'grip'].includes(state.overlay)) return;
    const p = hit(px, py); if (p === 'building') { ui.say.textContent = 'That is a building. Click the ground to measure.'; return; } if (!p) { ui.say.textContent = 'There is no data outside the block.'; return; }
    if (!first && describe(p)) return;
    if (state.measure !== 'on') return;
    if (!first) { unpin(); pin(p); first = p; const q = Q[at(...p)]; ui.say.replaceChildren(make('b', { textContent: `On the ${SURFACES[S[at(...p)]]}` }), `${q === MEASURED ? 'measured' : q === MODELLED ? 'modelled beside a curb' : 'estimated'}, ${metres(lowest + up(...p), 1)} above sea level. ${snowy() ? (d => d ? `Under ${cm(d)} of ${packed[zone[at(...p)]] ? 'packed ' : ''}snow. ` : open[zone[at(...p)]] ? 'Salted, wet. ' : '')(snowAt(at(...p))) : ''}${S[at(...p)] === RAMP ? aboutRamp(p) : ''}Click a second point.`); }
    else { pin(p, first); measure(first, p); first = null; }
    redraw();
  }

  // Looking around
  function onFoot() { return state.camera === 'walk' || state.camera === 'robot'; }
  const orbit = new OrbitControls(camera, ui.canvas); Object.assign(orbit, { enableDamping: true, dampingFactor: .12, maxPolarAngle: 1.52, minDistance: 3, maxDistance: 420 });
  const person = { x: 0, z: 0, turn: 0, tilt: 0 }, keys = new Set(), held = new Set(); let dirty = 3;
  function redraw() { dirty = 3; }
  orbit.addEventListener('change', redraw);
  const home = () => { orbit.target.set(phone ? 0 : -14, phone ? -25 : 10, phone ? 30 : 8); camera.position.set(phone ? 105 : 74, phone ? 190 : 82, phone ? 235 : 132); orbit.update(); redraw(); };
  const free = (x, z) => x > left + .3 && x < right - .3 && z > back + .3 && z < front - .3 && [[0, 0], [.3, 0], [-.3, 0], [0, .3], [0, -.3]].every(([a, b]) => S[at(x + a, z + b)] !== BUILDING);
  function stand() { camera.position.copy(put(person.x, up(person.x, person.z) + EYE[state.camera], person.z)); camera.rotation.set(person.tilt, person.turn, 0, 'YXZ'); redraw(); }
  function go(ahead, aside, seconds) { // in short steps, sliding along walls
    for (let t = seconds; t > 0; t -= .05) { const d = SPEED * Math.min(t, .05), x = person.x + (-Math.sin(person.turn) * ahead + Math.cos(person.turn) * aside) * d, z = person.z + (-Math.cos(person.turn) * ahead - Math.sin(person.turn) * aside) * d; if (free(x, person.z)) person.x = x; if (free(person.x, z)) person.z = z; }
    stand();
  }
  let down = null; const fingers = new Set();
  ui.canvas.addEventListener('pointerdown', e => { fingers.add(e.pointerId); down = fingers.size === 1 ? { x: e.clientX, y: e.clientY, moved: 0, lx: e.clientX, ly: e.clientY } : null; });
  addEventListener('pointermove', e => { if (!down) return; down.moved = Math.max(down.moved, Math.hypot(e.clientX - down.x, e.clientY - down.y)); if (onFoot() && down.moved > 5) { person.turn += (e.clientX - down.lx) * .004; person.tilt = Math.max(-1.3, Math.min(1.3, person.tilt + (e.clientY - down.ly) * .004)); stand(); } down.lx = e.clientX; down.ly = e.clientY; });
  addEventListener('pointerup', e => { fingers.delete(e.pointerId); if (down && down.moved < 6 && e.target === ui.canvas) pick(e.clientX, e.clientY); down = null; }); addEventListener('pointercancel', e => { fingers.delete(e.pointerId); down = null; });
  const moves = { KeyW: [1, 0], ArrowUp: [1, 0], KeyS: [-1, 0], ArrowDown: [-1, 0], KeyA: [0, -1], ArrowLeft: [0, -1], KeyD: [0, 1], ArrowRight: [0, 1] };
  addEventListener('keydown', e => { if (moves[e.code] && onFoot() && !(e.target.tagName === 'INPUT' && e.code.startsWith('Arrow'))) { keys.add(e.code); e.preventDefault(); } }); addEventListener('keyup', e => keys.delete(e.code)); addEventListener('blur', () => { keys.clear(); held.clear(); });
  const pad = make('div', { id: 'pad' }); for (const [text, name, code] of [['\u2191', 'Walk ahead', 'KeyW'], ['\u2193', 'Walk back', 'KeyS']]) { const b = make('button', { textContent: text }); b.setAttribute('aria-label', name); b.onpointerdown = () => held.add(code); b.onpointerup = b.onpointerleave = b.onpointercancel = () => held.delete(code); pad.append(b); }
  ui.main.append(pad);

  const hints = { none: 'Click two points on the ground to measure between them.', source: 'Blue was measured, purple is modelled from a curb height, orange was estimated. Click two points to measure.', network: 'Click a red part to see why a robot cannot get there.', curbs: 'Click a curb line for its height.', grip: 'Click the road or the sidewalk for its slope and grip.' };
  const hint = () => state.measure === 'on' || ['curbs', 'network', 'grip'].includes(state.overlay) ? hints[state.overlay] : bot.holds() ? state.camera === 'robot' ? 'The camera sits on the robot, 0.5 m above the ground.' : 'The camera follows the robot. Drag to look around it.' : onFoot() ? `Walk with W A S D or the arrow keys, and drag to look around. ${state.camera === 'robot' ? 'This is an illustration of what a camera 0.5 m above the ground gets. Press Drive to ride on the robot. ' : ''}Turn measuring on to click two points.` : 'Measuring is off.';
  let fromOrbit = null, controls, busy = false;
  function weather() { // snow as the settings say, on everything that is drawn
    salt(); land.dress(); trees.dress(); for (const p of more) p.dress(); repin(); air(); if (state.overlay !== 'network') show(); tell(); later(); for (const c of controls) c.hidden = !snowy();
  }
  // The robot's eye: an illustration of what a small camera adds. Nothing measured.
  const lens = make('div', { id: 'lens' }), glare = make('div'), drops = make('div'); lens.append(glare, drops); ui.canvas.after(lens);
  // Grain on everything but the sky: dots the size of the picture's own, brighter and darker, hardly coloured. It lies on the far plane and is drawn only where something is nearer.
  const grain = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    uniforms: { much: { value: 0 }, turn: { value: 0 } }, transparent: true, depthWrite: false, depthFunc: THREE.GreaterDepth, blending: THREE.CustomBlending, blendSrc: THREE.DstColorFactor, blendDst: THREE.SrcColorFactor, toneMapped: false,
    vertexShader: 'void main() { gl_Position = vec4(position.xy, .999999, 1.); }',
    fragmentShader: 'uniform float much, turn; float dice(vec3 p) { p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); } void main() { vec3 at = vec3(floor(gl_FragCoord.xy), turn); float grey = dice(at) + dice(at + 17.) - 1.; vec3 own = vec3(dice(at + 31.), dice(at + 47.), dice(at + 59.)) - .5; gl_FragColor = vec4(.5 + much * .5 * (grey + .25 * own), 1.); }' }));
  grain.frustumCulled = false; grain.renderOrder = 1000; grain.visible = false; grain.raycast = () => {}; grain.userData.air = true; scene.add(grain);
  { const r = random(5); for (let k = 0; k < 26; k++) { const e = make('i'), w = 8 + 30 * r() ** 2; e.style.cssText = `left:${(r() * 100).toFixed(1)}%;top:${(r() * 100).toFixed(1)}%;width:${w.toFixed(0)}px;height:${(w * 1.15).toFixed(0)}px`; drops.append(e); } }
  let looked = -1e9, sunny = false; const eye = new THREE.Raycaster();
  function look() {
    const { dark, direction } = world.sun, sky = world.weather ?? {}, camera_ = senses(state, dark, world.weather).camera, robot = state.camera === 'robot'; grain.visible = robot; world.eye = robot ? camera_.gain : onFoot() ? 1 + .4 * dark : 1; renderer.toneMappingExposure = (world.exposure ?? .82) * world.eye; // on foot the eye gets used to the dark
    if (!robot) return; grain.material.uniforms.much.value = camera_.noise; grain.material.uniforms.turn.value = Math.floor(world.clock.seconds / Math.max(1, state.clockSpeed) * 15) % 1000; drops.style.display = sky.rain > .05 || sky.snow > .05 ? '' : 'none';
    const at = direction.clone().multiplyScalar(1000).add(camera.position).project(camera), ahead = at.z < 1 && Math.abs(at.x) < 1.3 && Math.abs(at.y) < 1.3 && direction.y > 0 && (sky.cloud ?? 0) < .5;
    if (ahead && Math.abs(performance.now() - looked) > 250) { looked = performance.now(); eye.set(camera.position, direction); sunny = !eye.intersectObject(solid.mesh, false).length; }
    glare.style.background = ahead && sunny ? `radial-gradient(circle at ${((at.x + 1) * 50).toFixed(1)}% ${((1 - at.y) * 50).toFixed(1)}%, rgba(255,246,225,.95), rgba(255,240,210,.45) 12%, rgba(255,240,210,.12) 40%, transparent 70%)` : 'none';
  }

  // Start, goal and boxes, on the ground or the snow
  const marks = new THREE.Group(), ghost = new THREE.Mesh(new THREE.RingGeometry(.28, .4, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ toneMapped: false, depthTest: false, transparent: true })); ghost.visible = false; scene.add(marks, ghost); world.marks = marks;
  function mark() {
    clear(marks); const { start, goal, obstacles } = state.placed;
    for (const [p, tint] of [[start, '#1fa35b'], [goal, '#1f6bff']]) if (p) { const g = new THREE.ConeGeometry(.45, 1.5, 20).rotateX(Math.PI).translate(0, .8, 0), m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: tint, toneMapped: false })); m.position.copy(put(p[0], over(...p), p[1])); marks.add(m); }
    for (const p of obstacles) { const m = new THREE.Mesh(new THREE.BoxGeometry(.5, .5, .5).translate(0, .25, 0), new THREE.MeshStandardMaterial({ color: '#b98a54', roughness: .9 })); m.position.copy(put(p[0], over(...p), p[1])); m.castShadow = m.receiveShadow = true; marks.add(m); }
    renderer.shadowMap.needsUpdate = true;
  }
  const good = p => [SIDEWALK, RAMP].includes(S[at(...p)]);
  function trip2() { // what is known about the two ends of a delivery
    const { start, goal } = state.placed; ui.trip.hidden = !start && !goal; if (ui.trip.hidden) return; const { walk, inside: gets } = reached(), near = p => { let best = -1, far = 4; walk.forEach((c, q) => { const d = Math.hypot(x0 + c % n * cell - p[0], z0 + (c / n | 0) * cell - p[1]); if (d < far) { far = d; best = q; } }); return best; };
    const tell = (name, p) => { if (!p) return `${name}: not set. `; const q = near(p); return q < 0 ? `${name}: no sidewalk within 4 m. ` : `${name}: ${gets(q) ? 'the robot can get there and back' : 'out of reach with these settings'}. `; };
    ui.trip.replaceChildren(make('b', { textContent: 'Delivery' }), tell('Start', start) + tell('Goal', goal), make('small', { textContent: 'By grip and curbs alone, to the nearest sidewalk. Press Go to see it drive there. Boxes count then, not here.' }));
  }

  // The camera glides to where it was sent. The place is set at once; only the picture follows. `?still` in the address, or a visitor who asked for less motion, turns it off.
  const still = /[?&]still\b/.test(location.search) || matchMedia('(prefers-reduced-motion: reduce)').matches, LONG = .6; let ride = null;
  function glide(send) {
    const from = ride ? [camera.position.clone(), camera.quaternion.clone()] : null, was = from ?? [camera.position.clone(), camera.quaternion.clone()]; land_(); send(); if (still || busy) return;
    ride = { was, to: [camera.position.clone(), camera.quaternion.clone()], gone: 0 }; camera.position.copy(was[0]); camera.quaternion.copy(was[1]); redraw();
  }
  function land_() { if (!ride) return; camera.position.copy(ride.to[0]); camera.quaternion.copy(ride.to[1]); ride = null; redraw(); }
  function riding(dt) { if (!ride) return false; ride.gone += Math.min(dt, .05); const t = ride.gone / LONG; // a long frame slows the glide and does not swallow it
    if (t >= 1) { land_(); return false; } const e = t * t * (3 - 2 * t); camera.position.lerpVectors(ride.was[0], ride.to[0], e); camera.quaternion.slerpQuaternions(ride.was[1], ride.to[1], e); redraw(); return true; }
  for (const type of ['pointerdown', 'wheel', 'keydown']) addEventListener(type, land_, { capture: true, passive: true });
  function stance(was) { // another camera
    const walk = onFoot(); document.body.classList.toggle('walk', walk); document.body.classList.toggle('robot', state.camera === 'robot'); orbit.enabled = !walk && !bot.holds();
    if (was === 'orbit') fromOrbit = [camera.position.clone(), orbit.target.clone()];
    if (bot.holds()) camera.fov = state.camera === 'robot' ? 65 : 50; else if (walk) { camera.fov = 65; stand(); } else {
      camera.fov = 50; if (state.camera === 'top') { orbit.target.copy(fromOrbit?.[1] ?? orbit.target).setX(0).setZ(0); camera.position.set(0, orbit.target.y + 215, .5); } else if (fromOrbit) { camera.position.copy(fromOrbit[0]); orbit.target.copy(fromOrbit[1]); } else home(); orbit.update();
    }
    if (walk && !(was === 'walk' || was === 'robot')) { measuring = state.measure; state.measure = 'off'; } else if (!walk && (was === 'walk' || was === 'robot')) state.measure = measuring;
    camera.updateProjectionMatrix(); ui.show();
  }
  let paved = false; const paving = () => { if (paved || state.detail !== 'high') return; paved = true; world.detail('objects').then(d => { land.surfaces(d.arrays.surface_kind); redraw(); }).catch(e => console.error(e)); }; // the city's map of what is paved
  let stood = 'orbit', measuring = 'on';
  // What one setting brings with it, if it is not set as well. Undo must know it, so it is added before the change.
  const also = c => ({ ...(c['robot.mode'] === 'off' && state.camera === 'chase' ? { camera: 'orbit' } : {}), ...(c.season && !c.date ? { date: c.season === 'winter' ? '01-15' : '06-21' } : {}), ...(c.winterCase && c.saltedSidewalks === undefined ? { saltedSidewalks: winter.salted[['low', 'normal', 'high'].indexOf(c.winterCase)] } : {}), ...c });
  const notes = () => { const w = world.weather ?? {}, told = !snowy() && w.snow > .05 ? 'Snow in summer is a picture only: it does not lie, and grip stays that of dry pavement.' : snowy() && w.rain > .05 ? 'Rain in winter is a picture only: the snow stays as deep and as slippery as the settings say.' : ''; ui.note.hidden = !told; if (ui.note.textContent !== told) ui.note.textContent = told; };
  // Where the camera is, for a link: six numbers from above, four on foot
  const seen = () => onFoot() ? [person.x, person.z, person.turn, person.tilt] : [...camera.position, ...orbit.target], atStart = {}, rounded = () => seen().map(v => v.toFixed(1)).join();
  function view(v) {
    if (!v || (v.length === 4) !== onFoot()) return !v; if (!onFoot()) { camera.position.set(v[0], Math.max(v[1], 1), v[2]); orbit.target.set(v[3], v[4], v[5]); orbit.update(); redraw(); return true; }
    if (!inside(v) || !free(v[0], v[1])) return false; Object.assign(person, { x: v[0], z: v[1], turn: v[2], tilt: Math.max(-1.3, Math.min(1.3, v[3])) }); stand(); return true;
  }
  const refusal = list => `The link had settings this page does not know or cannot use: ${list.join(', ')}. The rest is as it asked.`;
  change = keys => {
    const any = (...list) => list.some(k => keys.includes(k));
    if (any('camera') && state.camera !== stood) { const was = stood; stood = state.camera; if (bot.holds()) { land_(); stance(was); } else glide(() => stance(was)); } else if (any('robot.mode') && state.camera === 'robot') stance(stood);
    paving();
    if (any('overlay', 'measure', 'camera')) { first = null; unpin(); ui.say.textContent = hint(); }
    if (any('season') || snowy() && any('saltedSidewalks', 'saltedRoads', 'snowDepth', 'seed', 'winterCase')) { weather(); mark(); }
    else {
      if (any('buildings', 'detail', 'quality')) { for (const p of parts) p.dress(); show(); }
      if (any('overlay') || state.overlay === 'network' && any('robot.climb', 'robot.crossing')) show();
      if (any('robot.climb', 'robot.crossing')) later();
    }
    if (keys.some(k => k.startsWith('placed.'))) { mark(); trip2(); } notes(); bot.change(keys);
    if (any('hour', 'date', 'clockSpeed', 'season', 'weather', 'changingWeather', 'seed')) tick();
    ui.show(); desk.sync(); redraw();
  };
  { // stand on the sidewalk of the largest part, near the corner of Warren and Ward, looking up the hill
    let best = Infinity; const label = networkFile; for (let k = 0; k < n * n; k += 7) if (label[k] === 1 && S[k] === SIDEWALK) { const x = x0 + (k % n) * cell, z = z0 + (k / n | 0) * cell, d = Math.hypot(x - 176.5, z - 108); if (d < best) { best = d; person.x = x; person.z = z; } }
    person.turn = .12;
  }

  // The panel
  ui.commit = (...a) => desk.commit(...a); // set up below
  ui.choose('measure', 'Measure with two clicks', [['on', 'On'], ['off', 'Off']]);
  ui.choose('overlay', 'Show', [['none', 'Plain'], ['source', 'Measured?'], ['network', 'Robot network'], ['curbs', 'Curbs'], ['grip', 'Grip']]);
  ui.choose('robot.climb', 'Curb the robot climbs', [[.08, '8 cm'], [.1, '10 cm']]);
  ui.choose('robot.crossing', 'Where it crosses streets', [['mapped', 'Corners with a ramp'], ['any', 'Any corner']]);
  ui.choose('robot.wheels', 'Grip of six wheels', [['mean', 'Shared'], ['worst', 'Worst wheel']]);
  ui.choose('robot.payload', 'Load of the robot you drive', [[0, 'None'], [3.5, '3.5 kg'], [10, '10 kg']]); ui.choose('robot.sees', 'How far the robot sees, mostly guesses', [['off', 'Hide'], ['low', 'Low'], ['normal', 'Middle'], ['high', 'High']]);
  ui.choose('buildings', 'Buildings', [['illustrative', 'Illustrative'], ['measured', 'Measured only']]).append(make('small', { textContent: 'Windows, doors, colours and wall materials are illustrative, not measured.' }));
  ui.choose('detail', 'Detail', [['low', 'Low'], ['high', 'High']]); ui.choose('quality', 'Quality', [['low', 'Low'], ['high', 'High'], ['auto', 'Auto']]);
  controls = [ui.choose('winterCase', 'Winter case', [['low', 'Low grip'], ['normal', 'Normal'], ['high', 'High grip']]), ui.slide('saltedSidewalks', 'Sidewalks salted', { show: v => `${percent(v)}, ${Math.floor(v * luck().order.length + .5)} of ${luck().order.length} fronts` }), ui.slide('saltedRoads', 'Roads salted', { show: v => { const { streets, real } = streetsFor(v); return `${percent(real)}, ${streets.length} of ${winter.streets.length} streets`; } }), ui.slide('seed', 'Luck: who salts first, where ice lies', { max: winter.draws.length - 1, step: 1, show: v => `draw ${v}${v === winter.seed && winter.usual[state.winterCase] ? ', a usual one' : ''}` })];

  ui.choose('people', 'People', [['off', 'Off'], ['low', 'Low'], ['normal', 'Normal'], ['busy', 'Busy']], { coming: true });
  ui.choose('cars', 'Cars', [['off', 'Off'], ['normal', 'Normal']], { coming: true });
  // What the robot can climb
  const entry = (cells, tag = 'td') => make('tr', {}, ...cells.map(c => make(tag, { textContent: c }))), climbing = make('div', { id: 'climbing' }); ui.more.append(make('details', { open: !phone }, make('summary', { textContent: 'What the robot has the grip to climb' }), climbing));
  const fresh = (w, c) => w.cases[c].surfaces['fresh snow']; // the mixes are named by their numbers in fresh snow
  const mixes = winter.winter.map(w => make('div', {}, make('b', { textContent: `${w.depth * 100} cm of snow` }), make('table', { className: 'mixes' }, entry(['Grip, fresh snow', 'Drag, fresh snow', 'Climbs in it', ...winter.salted.map(v => `Within, ${percent(v)} salted`)], 'th'), ...['low', 'normal', 'high'].flatMap(grip => ['low', 'normal', 'high'].map(drag => {
    const q = ['low', 'normal', 'high'].map(c => w.table.find(r => r.grip === grip && r.drag === drag && r.salted === c)), e = entry([fresh(w, grip).grip, fresh(w, drag).drag, climbs(q[0].climb), ...q.map(r => percent(r.within))]); q.forEach((r, k) => { if (r.normal) e.children[3 + k].className = 'normal'; }); return e;
  })))));
  function dragging() { let under = 0; for (const k of walks) if (!packed[zone[k]] && snowAt(k) * winter.sink > winter.belly) under++; return under ? `On ${percent(under / walks.length)} of it the belly drags in the snow, which is not in these numbers yet.` : 'The belly clears the snow on all of it.'; }
  const shallow = () => { const c = caseOf(); return winter.drag['packed snow'][c] / winter.drag['fresh snow'][c] * winter.drag_depth; }; // up to here fresh snow drags like packed snow, by our rule
  const same = () => snowy() && deep() && deep() <= shallow() + 1e-9 ? `In this case any depth up to ${cm(shallow())} gives the same result: we never let fresh snow drag less than packed snow. ` : '';
  ui.shallow = shallow;
  const spread = ([low, middle, high]) => `${percent(middle)} (${(low * 100).toFixed(0)} to ${percent(high)})`, piece = make('p', { id: 'piece' });
  function tellReach() { piece.textContent = `Now in one piece: ${percent(reached().share)} of the sidewalk, ${reached().area.toFixed(0)} m2, there and back.`; }
  function tell() { // follows the settings
    const surfaces = snowy() ? [WET, FRESH, PACKED, ICE, HIDDEN] : soaked ? [WET, DRY] : [DRY], whole = winter.winter.map(w => ({ ...w, at: w.cases[state.winterCase] }));
    climbing.replaceChildren(make('table', {}, entry(['On', 'Grip', 'Drag', 'Climbs', 'Sidewalk within'], 'th'), ...surfaces.map(k => [k === WET ? about[WET] : winter.names[k], limit(k)]).map(([name, q]) => entry([name, q.grip, q.drag, climbs(q.climb), percent(q.share)]))),
      make('p', { textContent: snowy() ? `With ${fronts} of ${luck().order.length} fronts salted, ${percent(saltedArea)} of the sidewalk area, ${percent(within())} of the sidewalk is no steeper than the robot can climb on what lies there. ${same()}${dragging()}` : soaked ? `In the rain the pavement has the grip of wet concrete: ${percent(within())} of the sidewalk is no steeper than the robot can climb on it.` : `In summer grip is no limit here: ${percent(within())} of the sidewalk is within it. In winter it is.` }), piece,
      ...(snowy() ? [make('table', { id: 'depths' }, entry([`This case, ${percent(winter.salted[caseOf()])} of fronts salted: the middle of ${winter.draws.length} draws, and 9 in 10 of them`, ...whole.map(w => `${w.depth * 100} cm`)], 'th'), entry(['Climbs in fresh snow', ...whole.map(w => climbs(w.at.surfaces['fresh snow'].climb))]), entry(['Sidewalk salted, by area', ...whole.map(w => spread(w.at.spread.salted))]), entry(['Sidewalk within', ...whole.map(w => spread(w.at.spread.within))]), entry([`In one piece (summer ${percent(winter.summer.connected)})`, ...whole.map(w => spread(w.at.spread.connected))]), entry([`Draw ${winter.seed}: in one piece`, ...whole.map(w => percent(w.at.connected))]), entry([`The same with a run-up over spots up to ${winter.reach.short} m`, ...whole.map(w => percent(w.at.run_up))]), entry([`The same if fresh snow had ${winter.grip_guess} less or more grip, which is a guess`, ...whole.map(w => `${percent(w.at.grip_guess[0])} or ${percent(w.at.grip_guess[1])}`)]), entry(['The same without ice', ...whole.map(w => percent(w.at.no_ice))]), entry(['If the worst wheel sets the grip, with ice and without', ...whole.map(w => `${percent(w.at.worst)} and ${percent(w.at.worst_no_ice)}`)]))] : []),
      make('small', { textContent: (snowy() ? 'The 9 in 10 are about luck only, not about how sure the grip is. That ice matters little comes from taking the mean grip of six wheels, an assumption: it is no sign that ice is harmless. ' : '') + 'Climbs is grip minus drag: the steepest slope that grip alone can push it up. Sidewalk within is the share of all sidewalk no steeper than that, if all of it were in this state. The low case has the least grip and the most drag. In one piece is what it can go all over and come back from. With a run-up it may also enter a steep spot of up to 2 m at 1.5 m/s and coast through on that speed. ' + rules }));
    if (snowy()) climbing.append(make('details', {}, make('summary', { textContent: 'Every mix of grip, drag and salt' }), ...mixes));
  }
  const line = (title, text) => make('li', {}, make('b', { textContent: title }), text);
  const unreal = ui.list(`What is not real here (${limits.length})`, limits.map(i => { const e = line(i.title, i.text); i.links.forEach((q, k) => e.append(k ? ', ' : ' Sources: ', make('a', { href: q.url, target: '_blank', rel: 'noopener', textContent: q.name }))); return e; }), !phone);
  ui.list('Credits and data', [...meta.credits.map(c => { const i = line('', `${c.what}. ${c.licence}. ${c.date}.`); i.firstChild.append(make('a', { href: c.url, target: '_blank', rel: 'noopener', textContent: c.name })); return i; }), line('Not affiliated', 'None of these made or approved this page.')], false);
  ui.main.append(make('button', { id: 'notreal', textContent: `Not real here: ${limits.length} things`, onclick() { ui.open(true); unreal.open = true; unreal.scrollIntoView({ block: 'start' }); } }));
  const picture = new ImageData(160, 160), shades = [[72, 74, 78], [150, 148, 142], [214, 208, 196], [226, 190, 110], [122, 140, 88], [112, 134, 78], [158, 128, 110]]; for (let i = 0; i < 160; i++) for (let j = 0; j < 160; j++) picture.data.set([...shades[S[Math.min(n - 1, Math.round((i + .5) * n / 160)) * n + Math.min(n - 1, Math.round((j + .5) * n / 160))]], 255], (i * 160 + j) * 4);
  const photo = () => { renderer.render(scene, camera); ui.canvas.toBlob(b => { const a = make('a', { href: URL.createObjectURL(b), download: 'block.png' }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }); };
  const desk = bar({ ui, state, photo, robot: bot.row, apply: c => ui.apply(also(c)), map: { picture, left: x0, back: z0, wide: n * cell }, act: tool => { ui.say.textContent = tool ? { start: 'Click where the delivery starts.', goal: 'Click where it goes.', obstacle: 'Click where a box stands. Esc when done.', erase: 'Click a mark to take it away. Esc when done.' }[tool] : hint(); }, view: {
    first: initial, also, now: () => ({ ...(state.changingWeather ? { time: world.clock.seconds } : {}), ...(bot.holds() || rounded() === atStart[state.camera] ? {} : { view: seen() }) }),
    arrive(all, now, refused, go) { for (const k of ['placed.start', 'placed.goal', 'placed.obstacles']) if (all[k] && ![k === 'placed.obstacles' ? all[k] : [all[k]]].flat().every(inside)) { delete all[k]; refused.push(k); } world.clock.seconds = now.time ?? 0; go(); if (!view(now.view)) refused.push('view'); tick(); ui.say.textContent = refused.length ? refusal(refused) : hint(); },
    reset() { ui.apply({ camera: 'orbit' }); glide(() => { fromOrbit = null; home(); }); }, ghost(p) { ghost.visible = !!p; if (p) { ghost.position.copy(put(p[0], over(...p) + .06, p[1])); ghost.material.color.set(good(p) ? '#1fa35b' : '#d8433b'); } redraw(); },
    jump: (x, z) => glide(() => { if (onFoot()) { if (free(x, z)) { person.x = x; person.z = z; stand(); } } else { const to = put(x, up(x, z), z), by = to.clone().sub(orbit.target); orbit.target.copy(to); camera.position.add(by); orbit.update(); redraw(); } }),
    where: () => bot.holds() ? bot.where() : onFoot() ? { at: [person.x, person.z], turn: person.turn } : { at: [orbit.target.x + mid[0], orbit.target.z + mid[1]], turn: Math.atan2(camera.position.x - orbit.target.x, camera.position.z - orbit.target.z) } } });
  let hover = 0; ui.canvas.addEventListener('pointermove', e => { if (!desk.tool || down || hover) return; hover = requestAnimationFrame(() => { hover = 0; const p = hit(e.clientX, e.clientY); desk.tool && ghost && (Array.isArray(p) ? (ghost.position.copy(put(p[0], over(...p) + .06, p[1])), ghost.material.color.set(good(p) ? '#1fa35b' : '#d8433b'), ghost.visible = true) : ghost.visible = false); redraw(); }); });

  function fit() { const w = ui.main.clientWidth, h = ui.main.clientHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); redraw(); }
  addEventListener('resize', fit); fit(); home(); weather(); mark(); ui.show(); desk.sync(); if (state.camera !== 'orbit') { stood = state.camera; const m = state.measure; stance('orbit'); state.measure = m; }
  for (const c of ['orbit', 'walk', 'robot', 'top']) if (c === state.camera) atStart[c] = rounded(); if (!view(link.now.view)) link.refused.push('view'); bot.change(['camera', 'robot.mode']); tick(); notes(); trip2(); ui.show();
  function tick() {
    for (const p of parts) p.tick?.(); desk.tick(); redraw(); notes();
    const some = snowy() && state.changingWeather ? Math.ceil(snowfall(world.clock.seconds, state) * 10) / 10 : 1, wet = !snowy() && world.wet > .5; // in ten steps: the block is laid anew at each
    if (some !== fallen) { fallen = some; soaked = wet; if (snowy()) { weather(); mark(); } } else if (wet !== soaked) { soaked = wet; if (state.overlay === 'grip') show(); tell(); later(); }
  } // the hour moved: cheap changes only
  const draw = () => renderer.render(scene, camera); let last = performance.now();
  renderer.setAnimationLoop(now => {
    if (busy) return; const dt = Math.min(.1, (now - last) / 1000); last = now;
    bot.frame(dt); if (riding(dt) || bot.holds()) { /* on its way, or with the robot */ } else if (!onFoot()) orbit.update(); else { let a = 0, s = 0; for (const k of [...keys, ...held]) { a += moves[k][0]; s += moves[k][1]; } if (a || s) go(Math.sign(a), Math.sign(s), dt); }
    if (state.clockSpeed) { const s = dt * state.clockSpeed; world.clock.seconds += s; advance(state, s); tick(); }
    if (dirty > 0) { dirty--; look(); (light.render ?? draw)(); desk.chart(); } // a still picture costs nothing
  });
  ui.say.textContent = link.refused.length ? refusal(link.refused) : hint();

  window.lab = {
    state, measure, home, shallow, within, reached: () => { clearTimeout(soon); if (state.overlay === 'network') show(); tellReach(); return { share: reached().share, area: reached().area }; }, lies: p => { const what = lies(at(...p)); return { what: winter.names[what], ...limit(what) }; }, deep, salted: () => ({ fronts, area: saltedArea, streets: salty.map(k => winter.streets[k]) }), set: (k, v) => ui.apply(also({ [k]: v })), desk, seen, objects: things.group, bot, surface: p => inside(p) ? SURFACES[S[at(...p)]] : null,
    look(eye, target) { camera.position.copy(put(eye[0], eye[1], eye[2])); orbit.target.copy(put(target[0], up(target[0], target[2]) + target[1], target[2])); orbit.update(); redraw(); },
    pixel(p) { const v = put(p[0], up(...p), p[1]).project(camera), b = ui.canvas.getBoundingClientRect(); return [b.left + (v.x + 1) / 2 * b.width, b.top + (1 - v.y) / 2 * b.height]; },
    curbs: () => meta.curbs.map(c => c.line).filter(l => l.length > 1).map(l => { const i = (l.length - 1) >> 1, a = l[i], b = l[i + 1]; return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; }),
    // For the page test: what is drawn, read from the shapes and the picture themselves.
    drawn: under, world, tick,
    along(px, py) { const b = ui.canvas.getBoundingClientRect(); camera.updateMatrixWorld(); ray.setFromCamera(new THREE.Vector2((px - b.left) / b.width * 2 - 1, 1 - (py - b.top) / b.height * 2), camera); return ray.intersectObjects([...trees.crowns, ...yard.pickable.map(q => q[0])].filter(o => o.visible), false).map(s => { const q = s.object.userData.who?.(s.instanceId); return q ? { id: q.id ?? null, evergreen: !!q.evergreen, x: s.point.x + mid[0], z: s.point.z + mid[1] } : { id: null, evergreen: null }; }); }, // whose leaves a pixel's line meets
    fold: on => { document.body.classList.toggle('bare', on); },
    picked: (px, py) => hit(px, py),
    colours(points) { renderer.render(scene, camera); const gl = renderer.getContext(), r = renderer.getPixelRatio(), q = new Uint8Array(100); return points.map(([x, y]) => { gl.readPixels(Math.round(x * r) - 2, Math.round((ui.canvas.clientHeight - y) * r) - 2, 5, 5, gl.RGBA, gl.UNSIGNED_BYTE, q); return [0, 1, 2].map(k => { let s = 0; for (let i = k; i < 100; i += 4) s += q[i]; return s / 25; }); }); },
    solid() { look(); renderer.render(scene, camera); const gl = renderer.getContext(), w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, q = new Uint8Array(w * h * 4); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, q); let least = 255; for (let k = 3; k < q.length; k += 4) if (q[k] < least) least = q[k]; return least; }, // the lowest alpha anywhere
    dots(x, y, size) { look(); renderer.render(scene, camera); const gl = renderer.getContext(), r = renderer.getPixelRatio(), q = new Uint8Array(size * size * 4); gl.readPixels(Math.round(x * r), Math.round((ui.canvas.clientHeight - y) * r), size, size, gl.RGBA, gl.UNSIGNED_BYTE, q); return Array.from({ length: size * size }, (_, k) => (q[k * 4] + q[k * 4 + 1] + q[k * 4 + 2]) / 3); },
    camera(eye, target) { camera.position.set(...eye); orbit.target.set(...target); orbit.enableDamping = false; orbit.update(); orbit.enableDamping = true; redraw(); return camera.position.toArray(); },
    walk: (ahead, seconds) => go(ahead, 0, seconds), eye: () => ({ x: camera.position.x + mid[0], z: camera.position.z + mid[1], above: camera.position.y - up(person.x, person.z) }),
    gpu: (() => { const gl = renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; })(),
    // Draws every frame while the camera turns, and waits for the graphics card, so this is work done, not frames asked for.
    async fps(seconds) {
      busy = true; const gl = renderer.getContext(), dot = new Uint8Array(4), times = [], spin = new THREE.Vector3(0, 1, 0), from = camera.position.clone(), turned = person.turn, end = performance.now() + seconds * 1000;
      for (let t = performance.now(); t < end;) { if (!onFoot()) { camera.position.sub(orbit.target).applyAxisAngle(spin, .01).add(orbit.target); camera.lookAt(orbit.target); } else { person.turn += .01; stand(); } renderer.render(scene, camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, dot); const u = performance.now(); times.push(u - t); t = u; if (times.length % 10 === 0) { await new Promise(r => setTimeout(r)); t = performance.now(); } }
      camera.position.copy(from); person.turn = turned; busy = false; if (onFoot()) stand(); redraw(); times.sort((a, b) => a - b); const slow = times.slice(Math.floor(times.length * .95)); return { mean: 1000 * times.length / times.reduce((a, b) => a + b), slowest5: 1000 * slow.length / slow.reduce((a, b) => a + b), triangles: renderer.info.render.triangles };
    },
  };
  document.body.dataset.ready = '1';
}

start().catch(e => { console.error(e); document.body.append(make('div', { id: 'stop', textContent: `The block could not be shown: ${e.message}.` })); });
