// One block of Queen Anne: draws it, measures it, and says what is measured and what is not.
import * as THREE from 'three';
import { OrbitControls } from './vendor/three/addons/OrbitControls.js';
import { Sky } from './vendor/three/addons/Sky.js';
import { shell, make, VIRIDIS, blend } from './shell.js';
import { ways } from './reach.js';

// Every setting is here. Later parts add keys, and a branch in change().
const state = { view: 'orbit', measure: 'on', overlay: 'none', climb: .08, corners: 'mapped', season: 'summer', snow: 'normal', salted: .5, roads: .5, depth: .02, seed: 0, sky: 'sun', people: 'off', cars: 'off' };
const ROAD = 0, CURB = 1, SIDEWALK = 2, RAMP = 3, BUILDING = 6, MEASURED = 1, MODELLED = 2;
const SURFACES = ['road', 'curb', 'sidewalk', 'ramp', 'verge', 'yard', 'building'];
const EYE = 1.6, SPEED = 1.6; // metres, metres per second
const COLOURS = { measured: '#2f7fd1', modelled: '#8a6fd0', estimated: '#f08c1a', reach: '#1fa35b', cut: '#d8433b', ice: '#b13be0' };
const DRY = 0, WET = 1, FRESH = 2, PACKED = 3, ICE = 4, HIDDEN = 5; // what lies on the ground, in the order of meta.seasons.names

const load = async (f, how) => { const r = await fetch(f, how); if (!r.ok) throw Error(`${f} did not load`); return r; };
const unzip = async f => new Uint8Array(await new Response((await load(f)).body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
const metres = (v, k = 2) => `${v.toFixed(k)} m`, percent = v => `${Math.round(v * 100)}%`;
const random = seed => () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

let change = () => {};
const ui = shell({ title: 'One block of Queen Anne, Seattle', lead: 'Real scale, 160 by 160 m, from public data. Click two points to measure.', state, change: key => change(key) });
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
  const [drape, reaches, zone, home0, slopeCode, turnCode, freezes, islands, pattern] = layers, block = k => ((k / n | 0) >> 1) * half + ((k % n) >> 1), open = new Uint8Array(256); let fronts = 0, salty = [], saltedArea = 0; state.seed = winter.seed;
  const luck = () => winter.draws[state.seed], frozen = k => { const i = (k / n | 0) >> 1, j = (k % n) >> 1; if (!freezes[i * half + j]) return false; const [a, b] = luck().shift; return pattern[(i + a) % tile * tile + (j + b) % tile] === 1; };
  const packed = Uint8Array.from({ length: 256 }, (_, z) => { const k = z - winter.needs.length - 1; return k >= 0 && k < 2 * winter.streets.length && k % 2 ? 1 : 0; }); // zones of road that cars pack
  const walks = new Uint32Array(S.reduce((s, v) => s + (v === SIDEWALK || v === RAMP), 0));
  for (let k = 0, w = 0; k < n * n; k++) if (S[k] === SIDEWALK || S[k] === RAMP) walks[w++] = k;
  const snowy = () => state.season === 'winter', snowAt = k => { if (!snowy() || open[zone[k]]) return 0; const d = state.depth, more = (drape[k] - winter.drape_zero) * winter.drape_step; return (d + Math.max(-.7 * d, Math.min(d, more))) * reaches[k] * winter.cover_step * (packed[zone[k]] ? 1 - winter.sink : 1); };
  function streetsFor(share) { // whole streets, as many as come closest to the share of road area
    const all = winter.road_cells.reduce((a, b) => a + b, 0); let sum = 0, best = 0, count = 0; luck().road_order.forEach((k, i) => { sum += winter.road_cells[k]; if (Math.abs(sum - share * all) < Math.abs(best - share * all)) { best = sum; count = i + 1; } });
    return { streets: luck().road_order.slice(0, count), real: best / all };
  }
  function salt() { // the same rule as seasons.py: fronts in a fixed order, a ramp when both its fronts are done, whole streets
    fronts = Math.floor(state.salted * luck().order.length + .5); const done = new Set(luck().order.slice(0, fronts)); open.fill(0); winter.needs.forEach((q, k) => { open[k + 1] = q.every(f => done.has(f)) ? 1 : 0; });
    salty = streetsFor(state.roads).streets; for (const k of salty) open[winter.needs.length + 1 + 2 * k] = open[winter.needs.length + 2 + 2 * k] = 1;
    let some = 0; for (const k of walks) some += open[zone[k]]; saltedArea = some / walks.length;
  }
  function lies(k) { // what lies on a cell
    if (!snowy()) return DRY; const cleared = open[zone[k]], s = S[k], icy = (cleared || s === ROAD) && (s === ROAD || s === SIDEWALK || s === RAMP) && frozen(k);
    return cleared || !state.depth ? icy ? ICE : WET : icy ? HIDDEN : packed[zone[k]] ? PACKED : FRESH;
  }
  const caseOf = () => ['low', 'normal', 'high'].indexOf(state.snow), slopes = new Uint32Array(256); for (const k of walks) slopes[slopeCode[block(k)]]++;
  const upTo = climb => { const most = Math.floor(climb / winter.slope_step + 1e-6); let ok = 0; for (let v = 0; v <= Math.min(most, 255); v++) ok += slopes[v]; return ok / walks.length; };
  function limit(what) { // grip, drag, steepest climb and the share of sidewalk no steeper, as in seasons.py
    if (!snowy() && what !== DRY) return undefined; const name = winter.names[what], c = snowy() ? caseOf() : 1, grip = winter.grip[name][c], base = winter.drag[name][c];
    const drag = what === FRESH || what === HIDDEN ? Math.max(Math.round(base * state.depth / winter.drag_depth * 1e6) / 1e6, winter.drag['packed snow'][c]) : base, climb = Math.round((grip - drag) * 1e6) / 1e6; return { grip, drag, climb, share: upTo(climb) };
  }
  const steepest = () => winter.names.map((_, v) => Math.floor((limit(v)?.climb ?? -1) / winter.slope_step + 1e-6)); // in steps of the slopes, below 0 where it is stuck
  function within() { const most = steepest(); let ok = 0; for (const k of walks) if (slopeCode[block(k)] <= most[lies(k)]) ok++; return ok / walks.length; }
  // The network: where it gets there and back. Worked out once for each set of settings; the picture and the number are the same.
  const travel = ways({ n, cell, edge: [x0 - cell / 2, z0 - cell / 2], islands, slope: slopeCode, turn: turnCode, home: home0, slopeStep: winter.slope_step, reach: winter.reach }); let trip = null, tripFor = '';
  function reached() {
    const now = JSON.stringify(['season', 'climb', 'corners', ...(snowy() ? ['snow', 'salted', 'roads', 'depth', 'seed'] : [])].map(k => state[k])); if (now === tripFor) return trip; tripFor = now;
    const what = winter.names.map((_, k) => limit(k) ?? { grip: 0, drag: 0 }); return trip = travel({ lies, grip: what.map(q => q.grip), drag: what.map(q => q.drag), climb: state.climb, any: state.corners === 'any' });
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
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, 1, .15, 6000), haze = new THREE.Color('#dbe4e6');
  scene.fog = new THREE.Fog(haze, 260, 1700);
  const toSun = new THREE.Vector3(), light = new THREE.DirectionalLight(), wide = 122, fill = new THREE.HemisphereLight();
  light.castShadow = true; light.shadow.mapSize.setScalar(phone ? 2048 : 4096);
  Object.assign(light.shadow.camera, { left: -wide, right: wide, top: wide, bottom: -wide, near: 100, far: 500 }); light.shadow.normalBias = .06; light.shadow.bias = -.0004;
  scene.add(light, light.target, fill);
  const dome = new Sky(); dome.scale.setScalar(5000); scene.add(dome);
  for (const [k, v] of Object.entries({ rayleigh: 1.1, mieCoefficient: .004, mieDirectionalG: .8, cloudCoverage: .25, cloudDensity: .3 })) if (dome.material.uniforms[k]) dome.material.uniforms[k].value = v;
  const airs = {}, prefilter = new THREE.PMREMGenerator(renderer);
  function air() { // sun and sky for the season: half past three in July, or midday in January; or clouds, with no sun and no shadows
    const cloudy = state.sky === 'cloud', name = cloudy ? 'cloud' : state.season, cold = snowy(); toSun.set(...meta.sun[state.season]);
    light.position.copy(toSun).multiplyScalar(300); light.color.set(cold ? '#ffe6c8' : '#ffedd2'); light.intensity = cloudy ? 0 : cold ? 4.6 : 5.2; light.castShadow = !cloudy; light.shadow.normalBias = cold ? .2 : .06; // a low sun needs more
    fill.color.set(cloudy ? '#e8ecef' : cold ? '#d3e0f0' : '#dfe6ea'); fill.groundColor.set(cold ? '#a9adb3' : '#7d7768'); fill.intensity = cloudy ? 2.6 : cold ? 1.25 : 1.5;
    haze.set(cloudy ? '#cfd4d8' : cold ? '#e2e7ea' : '#dbe4e6'); scene.background = haze; dome.visible = !cloudy; dome.material.uniforms.sunPosition.value.copy(toSun);
    if (!airs[name]) { // light from the sky, once for each, without the sun's disc: the lamp above is the sun
      const only = new THREE.Scene(), disc = dome.material.uniforms.showSunDisc, floor = new THREE.Mesh(new THREE.CircleGeometry(4000, 32).rotateX(-Math.PI / 2).translate(0, -40, 0), new THREE.MeshBasicMaterial({ color: '#5d6358' }));
      if (disc) disc.value = 0; only.background = new THREE.Color('#c4cace'); if (!cloudy) only.add(dome); only.add(floor); airs[name] = prefilter.fromScene(only, 0, 1, 10000).texture; scene.add(dome); if (disc) disc.value = 1;
    }
    scene.environment = airs[name]; scene.environmentIntensity = .3; renderer.shadowMap.needsUpdate = true;
  }

  // Textures over the whole block, one dot for 2 x 2 cells
  const m = half, soft = (data, format, type) => { const t = new THREE.DataTexture(data, m, m, format, type); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 8; t.needsUpdate = true; return t; };
  const four = k => [k, k + 1, k + n, k + n + 1], each = f => { for (let i = 0; i < m; i++) for (let j = 0; j < m; j++) f(i * m + j, 2 * i * n + 2 * j, i, j); };
  const kinds = new Uint8Array(m * m * 4), lean = new Uint16Array(m * m * 2), half16 = THREE.DataUtils.toHalfFloat;
  each((o, k, i, j) => {
    for (const c of four(k)) { const s = S[c]; if (s === ROAD) kinds[o * 4] += 63; else if (s === SIDEWALK || s === CURB) kinds[o * 4 + 1] += 63; else if (s === RAMP) kinds[o * 4 + 2] += 63; else if (!Q[c]) kinds[o * 4 + 3] += 63; }
    const r = 2 * i, c = 2 * j, slope = (w, across) => { const a = Math.max(0, (across ? c : r) - w), b = Math.min(n - 1, (across ? c : r) + w); return (across ? H[r * n + b] - H[r * n + a] : H[b * n + c] - H[a * n + c]) * step / ((b - a) * cell); };
    for (const across of [1, 0]) { const wide = slope(6, across), near = slope(2, across); lean[o * 2 + (across ? 0 : 1)] = half16(Math.abs(wide - near) > .1 ? near : wide); }
  });
  const kindsMap = soft(kinds, THREE.RGBAFormat, THREE.UnsignedByteType), leanMap = soft(lean, THREE.RGFormat, THREE.HalfFloatType);
  const paint = new Uint8Array(m * m * 4), paintMap = soft(paint, THREE.RGBAFormat, THREE.UnsignedByteType);
  const snow = new Uint8Array(m * m * 4), snowMap = soft(snow, THREE.RGBAFormat, THREE.UnsignedByteType); // depth, 255 for the deepest there can be; packed by cars; salted and wet
  const loader = new THREE.TextureLoader(), picture = (f, colour) => { const t = loader.load(`assets/${f}.jpg`, () => redraw()); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; if (colour) t.colorSpace = THREE.SRGBColorSpace; return t; };

  // Ground: one material that looks up what lies where
  const uniforms = { kindsMap: { value: kindsMap }, leanMap: { value: leanMap }, paintMap: { value: paintMap }, snowMap: { value: snowMap }, snowStep: { value: 2 * winter.deepest }, painted: { value: 0 }, corner: { value: new THREE.Vector4(left - mid[0], back - mid[1], right - left, front - back) } };
  for (const f of ['asphalt', 'concrete', 'grass']) { uniforms[f] = { value: picture(f, true) }; uniforms[f + 'N'] = { value: picture(f + '_normal') }; }
  const groundMaterial = new THREE.MeshStandardMaterial({ roughness: 1 });
  groundMaterial.onBeforeCompile = s => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSpot;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vSpot; uniform float snowStep; uniform sampler2D kindsMap, leanMap, paintMap, snowMap, asphalt, concrete, grass, asphaltN, concreteN, grassN; uniform float painted; uniform vec4 corner;
      // A picture as light and dark around its own mean, at two sizes and angles so that its repeat does not show
      vec3 grain(sampler2D t, vec2 p, float size, vec3 mean) { vec3 a = texture2D(t, p / size).rgb, b = texture2D(t, mat2(.8, -.6, .6, .8) * p / (size * 3.7)).rgb; return mix(a, b, .45) / mean; }`)
      .replace('#include <map_fragment>', `
      vec2 spot = (vSpot.xz - corner.xy) / corner.zw; vec4 w = texture2D(kindsMap, spot) * 1.012; float green = max(0., 1. - w.r - w.g - w.b);
      vec3 lawn = vec3(.115, .135, .055), base = vec3(.105, .107, .11) * grain(asphalt, vSpot.xz, 4.04, vec3(.237, .222, .21)) * w.r + vec3(.40, .385, .355) * grain(concrete, vSpot.xz, 2.5, vec3(.145, .125, .098)) * w.g + vec3(.44, .40, .32) * grain(concrete, vSpot.xz, 2.5, vec3(.145, .125, .098)) * w.b;
      // Ground without laser points stays plain: no blades of grass where nothing was seen
      base += green * lawn * mix(grain(grass, vSpot.xz, 2.51, vec3(.156, .118, .048)), vec3(1.), clamp(w.a / max(green, .01), 0., 1.));
      vec4 lying = texture2D(snowMap, spot); float white = smoothstep(.0005, .003, lying.r * snowStep);
      base *= mix(1., .58, lying.b); // wet concrete is darker
      vec3 fresh = vec3(.80, .83, .87) * mix(1., grain(concrete, vSpot.xz, 5., vec3(.145, .125, .098)).r, .06), packed = vec3(.50, .51, .53) * mix(vec3(1.), grain(asphalt, vSpot.xz, 4.04, vec3(.237, .222, .21)), .35);
      base = mix(base, mix(fresh, packed, lying.g), white);
      diffuseColor.rgb = base; vec4 over = texture2D(paintMap, spot); diffuseColor.rgb = mix(diffuseColor.rgb, over.rgb / max(over.a, .01), over.a * painted);`)
      .replace('#include <normal_fragment_begin>', `
      vec2 tilt = texture2D(leanMap, spot).rg, one = vec2(1. / ${m}., 0.);
      tilt += vec2(texture2D(snowMap, spot + one.xy).r - texture2D(snowMap, spot - one.xy).r, texture2D(snowMap, spot + one.yx).r - texture2D(snowMap, spot - one.yx).r) * snowStep / ${(4 * cell).toFixed(3)};
      vec2 bump = (texture2D(asphaltN, vSpot.xz / 4.04).xy * w.r + texture2D(concreteN, vSpot.xz / 2.5).xy * (w.g + w.b) * .6 + texture2D(grassN, vSpot.xz / 2.51).xy * max(green - w.a, 0.) - .5 * (w.r + .6 * (w.g + w.b) + max(green - w.a, 0.))) * 1.1 * (1. - .85 * white);
      vec3 normal = normalize((viewMatrix * vec4(normalize(vec3(-tilt.x + bump.x, 1., -tilt.y - bump.y)), 0.)).xyz), nonPerturbedNormal = normal; float faceDirection = 1.;`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(1., .5, lying.b);');
  };
  const { vertices, triangles } = meta.ground, spots = new Float32Array(vertices * 3), cellOf = new Uint32Array(vertices), index = new Uint32Array(triangles * 3);
  for (let k = 0, i = 0, j = 0; k < vertices; k++) {
    i = (i + groundFile[k] + 256 * groundFile[vertices + k]) & 65535; j = (j + groundFile[2 * vertices + k] + 256 * groundFile[3 * vertices + k]) & 65535;
    cellOf[k] = Math.min(i, n - 1) * n + Math.min(j, n - 1); spots[k * 3] = x0 + j * cell - mid[0]; spots[k * 3 + 1] = H[cellOf[k]] * step; spots[k * 3 + 2] = z0 + i * cell - mid[1];
  }
  for (let k = 0, fresh = 0, o = 4 * vertices, c = triangles * 3; k < c; k++) { const below = groundFile[o + k] + 256 * groundFile[o + c + k] + 65536 * groundFile[o + 2 * c + k]; index[k] = fresh - below; if (!below) fresh++; }
  const land = new THREE.BufferGeometry(); land.setAttribute('position', new THREE.BufferAttribute(spots, 3)); land.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(vertices * 3).map((_, k) => k % 3 === 1 ? 127 : 0), 3, true)); land.setIndex(new THREE.BufferAttribute(index, 1));
  groundMaterial.side = THREE.DoubleSide; const groundMesh = new THREE.Mesh(land, groundMaterial); groundMesh.receiveShadow = groundMesh.castShadow = true; scene.add(groundMesh);
  let sides, far; const rim = []; { // rim: number and cell of every upper corner of the sides
     // The cut sides of the block, and plain country beyond it where we have no data
    const p = [], side = (a, b, f) => { for (let k = 0; k < n - 8; k += 8) { const u = f(k), v = f(k + 8), y1 = H[u[0] * n + u[1]] * step, y2 = H[v[0] * n + v[1]] * step, q = ([i, j], y) => [x0 + j * cell - mid[0], y, z0 + i * cell - mid[1]], at = p.length / 3; for (const [c, [i, j]] of [[0, u], [2, v], [3, v]]) rim.push([at + c, i * n + j]); p.push(...q(u, y1), ...q(u, -3), ...q(v, y2), ...q(v, y2), ...q(u, -3), ...q(v, -3)); } };
    side(0, 0, k => [0, k]); side(0, 0, k => [n - 1, k]); side(0, 0, k => [k, 0]); side(0, 0, k => [k, n - 1]);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.computeVertexNormals();
    scene.add(sides = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: '#6b6257', roughness: 1, side: THREE.DoubleSide })));
    far = new THREE.Mesh(new THREE.CircleGeometry(5500, 48).rotateX(-Math.PI / 2).translate(0, -3, 0), new THREE.MeshStandardMaterial({ color: '#a3aa9c', roughness: 1 })); scene.add(far);
  }

  // Buildings
  const solid = (() => {
    const c = meta.solid.triangles * 3, raw = new Uint16Array(solidFile.buffer, 0, c * 3), kind = solidFile.subarray(c * 6), p = new Float32Array(c * 3), [lx, ly, lz] = meta.solid.low;
    for (let k = 0; k < c; k++) { p[k * 3] = raw[k * 3] * meta.solid.size + lx - mid[0]; p[k * 3 + 1] = raw[k * 3 + 1] * meta.solid.size + ly - lowest; p[k * 3 + 2] = raw[k * 3 + 2] * meta.solid.size + lz - mid[1]; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(c * 3), 3)); g.computeVertexNormals();
    const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .92, side: THREE.DoubleSide })); mesh.castShadow = mesh.receiveShadow = true; scene.add(mesh);
    const colour = (by, white) => { const q = g.attributes.color; for (let k = 0; k < c; k++) { const v = kind[k / 3 | 0], t = white && v & 4 ? white : by[v & 3]; q.setXYZ(k, t.r, t.g, t.b); } q.needsUpdate = true; };
    return { mesh, colour };
  })();
  const colour = c => new THREE.Color(c), plain = [colour('#77736e'), colour('#77736e'), colour('#ddd5c8')], roofSnow = new THREE.Color(.80, .83, .87);
  solid.colour(plain);

  // Trees: our height, crown and trunk; the shape is made up
  const trees = (() => {
    const leaf = document.createElement('canvas'); leaf.width = leaf.height = 256; const d = leaf.getContext('2d'), r0 = random(7);
    for (let k = 0; k < 330; k++) { const a = r0() * 6.283, r = 116 * Math.sqrt(r0()), s = 6 + 6 * r0(), v = 175 + 80 * r0(); d.save(); d.translate(128 + r * Math.cos(a), 128 + r * Math.sin(a)); d.rotate(r0() * 6.283); d.fillStyle = `rgb(${v},${v},${v})`; d.beginPath(); d.ellipse(0, 0, s, s * .48, 0, 0, 6.283); d.fill(); d.restore(); }
    const map = new THREE.CanvasTexture(leaf); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;
    const sheet = new THREE.MeshStandardMaterial({ map, alphaTest: .45, side: THREE.DoubleSide, roughness: .85 });
    // Leaves catch light as one round crown, not as flat cards
    sheet.onBeforeCompile = s => { s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec3 round;').replace('#include <defaultnormal_vertex>', 'vec3 transformedNormal = normalMatrix * round;'); s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal), nonPerturbedNormal = normal; float faceDirection = 1.;'); };
    const twig = document.createElement('canvas'); twig.width = twig.height = 256; const e = twig.getContext('2d'), r1 = random(9); e.strokeStyle = '#fff'; e.lineCap = 'round';
    const grow = (x, y, a, long, thick) => { const u = x + Math.cos(a) * long, v = y + Math.sin(a) * long; e.lineWidth = thick; e.beginPath(); e.moveTo(x, y); e.lineTo(u, v); e.stroke(); if (long > 11) for (const d of [-.42, .42]) grow(u, v, a + d + (r1() - .5) * .6, long * (.68 + .18 * r1()), Math.max(2, thick * .7)); };
    for (let k = 0; k < 3; k++) grow(128, 128, k * 2.09 + r1(), 46, 5);
    const twigMap = new THREE.CanvasTexture(twig); twigMap.anisotropy = 4; const bare = new THREE.MeshStandardMaterial({ map: twigMap, alphaTest: .3, side: THREE.DoubleSide, roughness: 1, color: '#6a5a4c' });
    const cards = [], round = [], owner = [], wood = [], o = new THREE.Object3D(), y = new THREE.Vector3(0, 1, 0);
    const limb = (a, b, r1, r2) => { const v = b.clone().sub(a), g = new THREE.CylinderGeometry(r2, r1, v.length(), 7, 1, true).translate(0, v.length() / 2, 0).applyQuaternion(new THREE.Quaternion().setFromUnitVectors(y, v.clone().normalize())).translate(a.x, a.y, a.z).toNonIndexed(); wood.push(g); };
    meta.trees.forEach((t, k) => {
      const r = random(k + 11), foot = put(t.x, up(t.x, t.z), t.z), low = t.height * (t.conifer ? .12 : .28), tall = t.height - low, wide = t.crown_m / 2, size = Math.min(.95, Math.max(.35, wide * .42)), trunk = t.trunk_m / 2;
      const top = foot.clone().add(new THREE.Vector3(0, low + tall * (t.conifer ? .95 : .55), 0)); limb(foot.clone().setY(foot.y - .2), top, trunk, trunk * .35);
      const count = Math.round(Math.min(phone ? 320 : 800, Math.max(90, 12 * (wide * wide + wide * tall) / (size * size))));
      for (let c = 0; c < count; c++) {
        const a = r() * 6.283, v = r() * 2 - 1, s = Math.cbrt(.25 + .75 * r()); let dx, dy, dz;
        if (t.conifer) { const f = 1 - Math.sqrt(r()); dy = f; const q = (1 - f) * Math.sqrt(.3 + .7 * r()); dx = q * Math.cos(a); dz = q * Math.sin(a); } else { const q = Math.sqrt(1 - v * v) * s; dx = q * Math.cos(a); dz = q * Math.sin(a); dy = (v * s + 1) / 2; }
        const reach = Math.max(wide - size * .5, .05), high = Math.max(tall - size, .1); // whole cards stay inside the recorded size
        o.position.set(foot.x + dx * reach, foot.y + low + size / 2 + dy * high, foot.z + dz * reach); o.rotation.set(r() * 6.283, r() * 6.283, r() * 6.283); o.scale.setScalar(size * (.75 + .25 * r())); o.updateMatrix();
        cards.push(o.matrix.clone()); const q = new THREE.Vector3(dx, (t.conifer ? .35 : (dy * 2 - 1)) + .25, dz).normalize(); round.push([q.x, q.y, q.z]); owner.push(k);
      }
      if (!t.conifer) for (let c = 0; c < 7; c++) { const a = c * 2.4 + r(), from = foot.clone().lerp(top, .5 + .06 * c); limb(from, new THREE.Vector3(foot.x + Math.cos(a) * wide * .62, foot.y + low + tall * (.35 + .5 * r()), foot.z + Math.sin(a) * wide * .62), trunk * .4, trunk * .1); }
    });
    const crown = (which, material, thin = 1) => { // the leaf cards of some trees as one thing to draw
      const mine = owner.map((k, i) => i).filter(i => i % thin === 0 && which(meta.trees[owner[i]])), g = new THREE.PlaneGeometry(1, 1); g.setAttribute('round', new THREE.InstancedBufferAttribute(new Float32Array(mine.flatMap(i => round[i])), 3));
      const mesh = new THREE.InstancedMesh(g, material, mine.length); mine.forEach((i, c) => mesh.setMatrixAt(c, cards[i])); mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; scene.add(mesh); return { mesh, mine };
    };
    const green = crown(t => t.evergreen, sheet), leaves = crown(t => !t.evergreen, sheet), twigs = crown(t => !t.evergreen, bare, 2); // in winter most trees are bare
    const parts = { position: [], normal: [] }; for (const w of wood) for (const k in parts) parts[k].push(w.attributes[k].array);
    const stems = new THREE.BufferGeometry(); for (const k in parts) { const all = new Float32Array(parts[k].reduce((s, a) => s + a.length, 0)); let f = 0; for (const a of parts[k]) { all.set(a, f); f += a.length; } stems.setAttribute(k, new THREE.BufferAttribute(all, 3)); }
    const trunks = new THREE.Mesh(stems, new THREE.MeshStandardMaterial({ color: '#5b4a3c', roughness: 1 })); trunks.castShadow = trunks.receiveShadow = true; scene.add(trunks);
    const paintTrees = by => { const c = new THREE.Color(); for (const { mesh, mine } of [green, leaves, twigs]) { mine.forEach((i, k) => { c.set('#ffffff'); if (mesh !== twigs.mesh || by !== natural) by(c, meta.trees[owner[i]], i); mesh.setColorAt(k, c); }); mesh.instanceColor.needsUpdate = true; } };
    const cold = new THREE.Color(.80, .83, .87), natural = (c, t, i) => { const v = (i * 7919 % 97) / 97; t.evergreen ? c.setRGB(.045 + .02 * v, .10 + .035 * v, .04) : c.setRGB(.12 + .07 * v, .22 + .07 * v, .05 + .02 * v); if (snowy() && t.evergreen) c.lerp(cold, .8 * Math.max(0, Math.min(1, (round[i][1] - (t.conifer ? .55 : .3)) * 2.2))); }; // snow on what faces up
    const dress = () => { leaves.mesh.visible = !snowy(); twigs.mesh.visible = snowy(); };
    dress(); return { crowns: [green.mesh, leaves.mesh, twigs.mesh], trunks, paint: paintTrees, natural, dress };
  })();

  const over = (x, z) => up(x, z) + snowAt(at(x, z)); // what is drawn: the ground, or the snow on it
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
  const network = () => meta.network.findIndex(q => q.climb_m === state.climb && q.corners === state.corners);
  const overlays = {
    none() { ui.dots([]); },
    source() {
      cover(k => S[k] === BUILDING ? null : Q[k] === MEASURED ? COLOURS.measured : Q[k] === MODELLED ? COLOURS.modelled : COLOURS.estimated);
      solid.colour([colour(COLOURS.measured), colour(COLOURS.estimated), plain[2]]);
      const seen = t => t.height_from === 'LiDAR' && t.crown_from === 'LiDAR'; trees.paint((c, t) => c.set(seen(t) ? COLOURS.measured : COLOURS.estimated));
      for (const c of meta.curbs) extra.add(band(c.line, .3, COLOURS[c.source], { dashed: c.placed !== 'LiDAR' }));
      ui.dots([[COLOURS.measured, 'measured'], [COLOURS.modelled, 'modelled beside a curb'], [COLOURS.estimated, 'estimated']], `Trees are blue only if height and crown are both measured: ${count(meta.trees, seen)} of ${meta.trees.length}. A dashed curb line was not found by laser. Walls have no colour: their place is the city's, their look is ours.`);
    },
    network() {
      const k = network(), { parts, cases_m2 } = meta.network[k], all = parts.reduce((s, p) => s + p.area_m2, 0), sizes = Object.values(cases_m2), least = Math.min(...sizes).toFixed(0), most = Math.max(...sizes).toFixed(0);
      const { area, share, inside, walk, crossings } = reached(), on = new Uint8Array(n * n); walk.forEach((c, q) => { on[c] = inside(q) ? 1 : 2; });
      cover(c => on[c] === 1 ? COLOURS.reach : on[c] ? COLOURS.cut : null);
      for (const c of crossings) extra.add(band(c.ends, .67, COLOURS.reach, { lift: .06, dashed: true }));
      const where = state.corners === 'any' ? 'Crossing where the city has no ramp is not allowed by our rules. ' : 'It crosses only at corners where the city has a ramp. ';
      if (snowy()) return ui.dots([[COLOURS.reach, 'it gets there and back'], [COLOURS.cut, 'it does not']], `${area.toFixed(0)} of ${winter.reach.total.toFixed(0)} m2 (${percent(share)}) in one piece for a 0.67 m wide robot that climbs ${state.climb * 100} cm curbs, with this snow, salt and ice; ${cases_m2['as recorded'].toFixed(0)} in summer. ${crossings.length} crossings (dashed). ${where}${rules} Click a red part to see why.`);
      ui.dots([[COLOURS.reach, 'largest connected part'], [COLOURS.cut, 'cut off from it']], `${least === most ? most : `Between ${least} and ${most}`} of ${all.toFixed(0)} m2 connected for a 0.67 m wide robot that climbs ${state.climb * 100} cm, ${least === most ? 'whatever we assume about curb heights' : 'depending on the real curb heights'}: ${Object.entries(cases_m2).map(([k, v]) => `${v.toFixed(0)} ${k === 'as recorded' ? 'as recorded (drawn here)' : k === 'measured curbs only' ? 'with measured curbs only' : `if curbs are ${k}`}`).join(', ')}. ${parts.length} parts, ${crossings.length} crossings to the largest (dashed). ${where}Every ramp counts, steep ones too. Click a red part to see why it is cut off.`);
    },
    curbs() {
      for (const c of meta.curbs) extra.add(band(c.line, .8, new THREE.Color().setRGB(...blend(VIRIDIS, c.height_m / .2), THREE.SRGBColorSpace), { lift: .08, dashed: c.source !== 'measured' }));
      ui.bar(VIRIDIS, '0 cm', '20 cm or more', 'Whole lines are measured, dashed ones estimated. Click a line for its height and how steady it is.');
    },
  };
  const about = { [WET]: 'salted, wet', [FRESH]: 'fresh snow', [PACKED]: 'snow packed by cars', [ICE]: 'ice on salted pavement', [HIDDEN]: 'ice under fresh snow', [DRY]: 'dry' }, cm = v => `${(v * 100).toFixed(1)} cm`, climbs = v => v < 0 ? 'none, stuck on the flat' : v === 0 ? 'flat only' : percent(v);
  overlays.grip = () => {
    const most = steepest(); cover(k => { const what = lies(k); return what === ICE || what === HIDDEN ? COLOURS.ice : S[k] !== SIDEWALK && S[k] !== RAMP ? null : slopeCode[block(k)] <= most[what] ? COLOURS.reach : COLOURS.cut; });
    ui.dots([[COLOURS.reach, 'sidewalk it has the grip to climb'], [COLOURS.cut, 'too steep for the grip there'], ...(snowy() ? [[COLOURS.ice, 'ice']] : [])], `${percent(within())} of the sidewalk is no steeper than the robot can climb on what lies there. By grip alone: motors, balance and run-up are not looked at. ${snowy() ? 'The robot cannot see the ice, so other views do not show it. Where it lies is a guess.' : ''}`);
  };
  let soon = 0; function later() { clearTimeout(soon); soon = setTimeout(() => { if (state.overlay === 'network') show(); tellReach(); redraw(); }, 150); }
  function show() { uniforms.painted.value = 0; clear(extra); solid.colour(plain, snowy() ? roofSnow : null); trees.paint(trees.natural); overlays[state.overlay](); }

  // Points and clicks
  const pins = new THREE.Group(); scene.add(pins); let first = null;
  function pin(p, q) { const s = new THREE.Mesh(new THREE.SphereGeometry(.14, 16, 12), new THREE.MeshBasicMaterial({ color: '#ff2d6f', toneMapped: false })); s.position.copy(put(p[0], over(...p) + .1, p[1])); pins.add(s); if (q && Math.hypot(p[0] - q[0], p[1] - q[1])) pins.add(band([p, q], .1, '#ff2d6f', { lift: .1 })); }
  const ray = new THREE.Raycaster();
  const patches = []; // the ground in 750 pieces, neighbours together, so that a click does not try every triangle
  for (let k = 0; k < index.length; k += 3072) {
    const g = new THREE.BufferGeometry(), box = new THREE.Box3(), v = new THREE.Vector3(), end = Math.min(index.length, k + 3072); g.setAttribute('position', land.attributes.position); g.setIndex(land.index); g.setDrawRange(k, end - k);
    for (let c = k; c < end; c++) box.expandByPoint(v.fromBufferAttribute(land.attributes.position, index[c])); g.boundingSphere = box.expandByScalar(.2).getBoundingSphere(new THREE.Sphere()); /* room for snow */ patches.push(new THREE.Mesh(g, groundMaterial));
  }
  const kindOf = new Map([[solid.mesh, 'building'], [sides, 'side'], [far, 'beyond'], ...trees.crowns.map(q => [q, 'tree']), [trees.trunks, 'tree'], ...patches.map(p => [p, 'ground'])]);
  function under(px, py, leaves = false) { // the first thing drawn under a pixel
    const b = ui.canvas.getBoundingClientRect(); camera.updateMatrixWorld(); ray.setFromCamera(new THREE.Vector2((px - b.left) / b.width * 2 - 1, 1 - (py - b.top) / b.height * 2), camera);
    const s = ray.intersectObjects([...kindOf.keys()].filter(o => o.visible && (leaves || kindOf.get(o) !== 'tree')), false)[0]; return s ? { what: kindOf.get(s.object), x: s.point.x, y: s.point.y, z: s.point.z } : null;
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
      if (label < 2) { ui.say.replaceChildren(make('b', { textContent: 'Out of reach in this winter' }), 'In summer the robot gets here. Now it has too little grip somewhere on the way here or back.'); return true; }
      const part = meta.network[k].parts[label - 1]; ui.say.replaceChildren(make('b', { textContent: `Cut off: ${part.area_m2} m2` }), part.why + '.'); return true;
    }
    return false;
  }
  function aboutRamp(p) {
    const r = meta.ramps.reduce((a, b) => Math.hypot(b.x - p[0], b.z - p[1]) < Math.hypot(a.x - p[0], a.z - p[1]) ? b : a), pc = v => `${(v * 100).toFixed(1)}%`;
    return `Ramp ${r.id}, drawn ${pc(r.slope)} steep, ${r.source === 'LiDAR' ? 'from laser points' : 'an estimate'}: ${r.why}. The points alone give ${pc(r.lidar_slope)}, give or take ${pc(r.lidar_slope_error)}. `;
  }
  function pick(px, py) {
    if (state.measure !== 'on' && !['curbs', 'network', 'grip'].includes(state.overlay)) return;
    const p = hit(px, py); if (p === 'building') { ui.say.textContent = 'That is a building. Click the ground to measure.'; return; } if (!p) { ui.say.textContent = 'There is no data outside the block.'; return; }
    if (!first && describe(p)) return;
    if (state.measure !== 'on') return;
    if (!first) { clear(pins); pin(p); first = p; const q = Q[at(...p)]; ui.say.replaceChildren(make('b', { textContent: `On the ${SURFACES[S[at(...p)]]}` }), `${q === MEASURED ? 'measured' : q === MODELLED ? 'modelled beside a curb' : 'estimated'}, ${metres(lowest + up(...p), 1)} above sea level. ${snowy() ? (d => d ? `Under ${cm(d)} of ${packed[zone[at(...p)]] ? 'packed ' : ''}snow. ` : open[zone[at(...p)]] ? 'Salted, wet. ' : '')(snowAt(at(...p))) : ''}${S[at(...p)] === RAMP ? aboutRamp(p) : ''}Click a second point.`); }
    else { pin(p, first); measure(first, p); first = null; }
    redraw();
  }

  // Looking around
  const orbit = new OrbitControls(camera, ui.canvas); Object.assign(orbit, { enableDamping: true, dampingFactor: .12, maxPolarAngle: 1.52, minDistance: 3, maxDistance: 420 });
  const person = { x: 0, z: 0, turn: 0, tilt: 0 }, keys = new Set(), held = new Set(); let dirty = 3;
  function redraw() { dirty = 3; }
  orbit.addEventListener('change', redraw);
  const home = () => { orbit.target.set(phone ? 0 : -14, phone ? -25 : 10, phone ? 30 : 8); camera.position.set(phone ? 105 : 74, phone ? 190 : 82, phone ? 235 : 132); orbit.update(); redraw(); };
  const free = (x, z) => x > left + .3 && x < right - .3 && z > back + .3 && z < front - .3 && [[0, 0], [.3, 0], [-.3, 0], [0, .3], [0, -.3]].every(([a, b]) => S[at(x + a, z + b)] !== BUILDING);
  function stand() { camera.position.copy(put(person.x, up(person.x, person.z) + EYE, person.z)); camera.rotation.set(person.tilt, person.turn, 0, 'YXZ'); redraw(); }
  function go(ahead, aside, seconds) { // in short steps, sliding along walls
    for (let t = seconds; t > 0; t -= .05) { const d = SPEED * Math.min(t, .05), x = person.x + (-Math.sin(person.turn) * ahead + Math.cos(person.turn) * aside) * d, z = person.z + (-Math.cos(person.turn) * ahead - Math.sin(person.turn) * aside) * d; if (free(x, person.z)) person.x = x; if (free(person.x, z)) person.z = z; }
    stand();
  }
  let down = null; const fingers = new Set();
  ui.canvas.addEventListener('pointerdown', e => { fingers.add(e.pointerId); down = fingers.size === 1 ? { x: e.clientX, y: e.clientY, moved: 0, lx: e.clientX, ly: e.clientY } : null; });
  addEventListener('pointermove', e => { if (!down) return; down.moved = Math.max(down.moved, Math.hypot(e.clientX - down.x, e.clientY - down.y)); if (state.view === 'walk' && down.moved > 5) { person.turn += (e.clientX - down.lx) * .004; person.tilt = Math.max(-1.3, Math.min(1.3, person.tilt + (e.clientY - down.ly) * .004)); stand(); } down.lx = e.clientX; down.ly = e.clientY; });
  addEventListener('pointerup', e => { fingers.delete(e.pointerId); if (down && down.moved < 6 && e.target === ui.canvas) pick(e.clientX, e.clientY); down = null; }); addEventListener('pointercancel', e => { fingers.delete(e.pointerId); down = null; });
  const moves = { KeyW: [1, 0], ArrowUp: [1, 0], KeyS: [-1, 0], ArrowDown: [-1, 0], KeyA: [0, -1], ArrowLeft: [0, -1], KeyD: [0, 1], ArrowRight: [0, 1] };
  addEventListener('keydown', e => { if (moves[e.code] && state.view === 'walk' && !(e.target.tagName === 'INPUT' && e.code.startsWith('Arrow'))) { keys.add(e.code); e.preventDefault(); } }); addEventListener('keyup', e => keys.delete(e.code)); addEventListener('blur', () => { keys.clear(); held.clear(); });
  const pad = make('div', { id: 'pad' }); for (const [text, name, code] of [['\u2191', 'Walk ahead', 'KeyW'], ['\u2193', 'Walk back', 'KeyS']]) { const b = make('button', { textContent: text }); b.setAttribute('aria-label', name); b.onpointerdown = () => held.add(code); b.onpointerup = b.onpointerleave = b.onpointercancel = () => held.delete(code); pad.append(b); }
  ui.main.append(pad);

  const hints = { none: 'Click two points on the ground to measure between them.', source: 'Blue was measured, purple is modelled from a curb height, orange was estimated. Click two points to measure.', network: 'Click a red part to see why a robot cannot get there.', curbs: 'Click a curb line for its height.', grip: 'Click the road or the sidewalk for its slope and grip.' };
  let fromOrbit = null, controls;
  function weather() { // snow as the settings say, on everything that is drawn
    salt(); const y = land.attributes.position, edge = sides.geometry.attributes.position;
    for (let k = 0; k < vertices; k++) spots[k * 3 + 1] = H[cellOf[k]] * step + snowAt(cellOf[k]); y.needsUpdate = true; for (const [c, k] of rim) edge.setY(c, H[k] * step + snowAt(k)); edge.needsUpdate = true;
    each((o, k) => { let d = 0, p = 0, w = 0; if (snowy()) for (const c of four(k)) if (open[zone[c]]) w++; else { d += snowAt(c); if (packed[zone[c]]) p++; } snow[o * 4] = Math.round(d / 4 / (2 * winter.deepest) * 255); snow[o * 4 + 1] = p * 63.75; snow[o * 4 + 2] = w * 63.75; }); snowMap.needsUpdate = true;
    far.material.color.set(snowy() ? '#dde2e6' : '#a3aa9c'); trees.dress(); first = null; clear(pins); air(); if (state.overlay !== 'network') show(); tell(); later(); for (const c of controls) c.hidden = !snowy();
  }
  change = key => {
    if (key === 'view') {
      const walk = state.view === 'walk'; document.body.classList.toggle('walk', walk); orbit.enabled = !walk;
      if (walk) { fromOrbit = [camera.position.clone(), orbit.target.clone()]; camera.fov = 65; stand(); } else { camera.fov = 50; if (fromOrbit) { camera.position.copy(fromOrbit[0]); orbit.target.copy(fromOrbit[1]); } else home(); orbit.update(); }
      camera.updateProjectionMatrix(); ui.set('measure', walk ? 'off' : 'on');
    }
    if (key === 'overlay' || key === 'measure') { first = null; clear(pins); ui.say.textContent = state.measure === 'on' || ['curbs', 'network', 'grip'].includes(state.overlay) ? hints[state.overlay] : state.view === 'walk' ? 'Walk with W A S D or the arrow keys, and drag to look around. Turn measuring on to click two points.' : 'Measuring is off.'; }
    if (key === 'snow') return ui.set('salted', winter.salted[caseOf()]);
    if (key === 'season' || (['salted', 'roads', 'depth', 'seed'].includes(key) && snowy())) weather();
    if (key === 'sky') air();
    if (key === 'overlay' || (['climb', 'corners'].includes(key) && state.overlay === 'network')) show(); if (['climb', 'corners'].includes(key)) later();
    redraw();
  };
  { // stand on the sidewalk of the largest part, near the corner of Warren and Ward, looking up the hill
    let best = Infinity; const label = networkFile; for (let k = 0; k < n * n; k += 7) if (label[k] === 1 && S[k] === SIDEWALK) { const x = x0 + (k % n) * cell, z = z0 + (k / n | 0) * cell, d = Math.hypot(x - 176.5, z - 108); if (d < best) { best = d; person.x = x; person.z = z; } }
    person.turn = .12;
  }

  // The panel
  ui.choose('view', 'View', [['orbit', 'From above'], ['walk', 'Walk, 1.6 m']]);
  ui.choose('measure', 'Measure with two clicks', [['on', 'On'], ['off', 'Off']]);
  ui.choose('overlay', 'Show', [['none', 'Plain'], ['source', 'Measured?'], ['network', 'Robot network'], ['curbs', 'Curbs'], ['grip', 'Grip']]);
  ui.choose('climb', 'Curb the robot climbs', [[.08, '8 cm'], [.1, '10 cm']]);
  ui.choose('corners', 'Where it crosses streets', [['mapped', 'Corners with a ramp'], ['any', 'Any corner']]);
  ui.choose('season', 'Season', [['summer', 'Summer'], ['winter', 'Winter']]);
  controls = [ui.choose('snow', 'Winter case', [['low', 'Low grip'], ['normal', 'Normal'], ['high', 'High grip']]), ui.slide('salted', 'Sidewalks salted', { show: v => `${percent(v)}, ${Math.floor(v * luck().order.length + .5)} of ${luck().order.length} fronts` }), ui.slide('roads', 'Roads salted', { show: v => { const { streets, real } = streetsFor(v); return `${percent(real)}, ${streets.length} of ${winter.streets.length} streets`; } }), ui.slide('depth', 'Snow depth', { max: winter.deepest, step: .005, show: v => `${(v * 100).toFixed(1)} cm` }), ui.slide('seed', 'Luck: who salts first, where ice lies', { max: winter.draws.length - 1, step: 1, show: v => `draw ${v}${v === winter.seed ? ', a usual one' : ''}` })];
  ui.choose('sky', 'Sky', [['sun', 'Sun'], ['cloud', 'Overcast']]);
  ui.choose('people', 'People', [['off', 'Off'], ['low', 'Low'], ['normal', 'Normal'], ['busy', 'Busy']], { coming: true });
  ui.choose('cars', 'Cars', [['off', 'Off'], ['normal', 'Normal']], { coming: true });
  // What the robot can climb
  const entry = (cells, tag = 'td') => make('tr', {}, ...cells.map(c => make(tag, { textContent: c }))), climbing = make('div', { id: 'climbing' }); ui.more.append(make('details', { open: !phone }, make('summary', { textContent: 'What the robot has the grip to climb' }), climbing));
  const fresh = (w, c) => w.cases[c].surfaces['fresh snow']; // the mixes are named by their numbers in fresh snow
  const mixes = winter.winter.map(w => make('div', {}, make('b', { textContent: `${w.depth * 100} cm of snow` }), make('table', { className: 'mixes' }, entry(['Grip, fresh snow', 'Drag, fresh snow', 'Climbs in it', ...winter.salted.map(v => `Within, ${percent(v)} salted`)], 'th'), ...['low', 'normal', 'high'].flatMap(grip => ['low', 'normal', 'high'].map(drag => {
    const q = ['low', 'normal', 'high'].map(c => w.table.find(r => r.grip === grip && r.drag === drag && r.salted === c)), e = entry([fresh(w, grip).grip, fresh(w, drag).drag, climbs(q[0].climb), ...q.map(r => percent(r.within))]); q.forEach((r, k) => { if (r.normal) e.children[3 + k].className = 'normal'; }); return e;
  })))));
  function dragging() { let under = 0; for (const k of walks) if (!packed[zone[k]] && snowAt(k) * winter.sink > winter.belly) under++; return under ? `On ${percent(under / walks.length)} of it the belly drags in the snow, which is not in these numbers yet.` : 'The belly clears the snow on all of it.'; }
  const spread = ([low, middle, high]) => `${percent(middle)} (${(low * 100).toFixed(0)} to ${percent(high)})`, piece = make('p', { id: 'piece' });
  function tellReach() { piece.textContent = `Now in one piece: ${percent(reached().share)} of the sidewalk, ${reached().area.toFixed(0)} m2, there and back.`; }
  function tell() { // follows the settings
    const surfaces = snowy() ? [WET, FRESH, PACKED, ICE, HIDDEN] : [DRY], whole = winter.winter.map(w => ({ ...w, at: w.cases[state.snow] }));
    climbing.replaceChildren(make('table', {}, entry(['On', 'Grip', 'Drag', 'Climbs', 'Sidewalk within'], 'th'), ...surfaces.map(k => [winter.names[k], limit(k)]).map(([name, q]) => entry([name, q.grip, q.drag, climbs(q.climb), percent(q.share)]))),
      make('p', { textContent: snowy() ? `With ${fronts} of ${luck().order.length} fronts salted, ${percent(saltedArea)} of the sidewalk area, ${percent(within())} of the sidewalk is no steeper than the robot can climb on what lies there. ${dragging()}` : `In summer grip is no limit here: ${percent(within())} of the sidewalk is within it. In winter it is.` }), piece,
      ...(snowy() ? [make('table', { id: 'depths' }, entry([`This case, ${percent(winter.salted[caseOf()])} of fronts salted: the middle of ${winter.draws.length} draws, and 9 in 10 of them`, ...whole.map(w => `${w.depth * 100} cm`)], 'th'), entry(['Climbs in fresh snow', ...whole.map(w => climbs(w.at.surfaces['fresh snow'].climb))]), entry(['Sidewalk salted, by area', ...whole.map(w => spread(w.at.spread.salted))]), entry(['Sidewalk within', ...whole.map(w => spread(w.at.spread.within))]), entry([`In one piece (summer ${percent(winter.summer.connected)})`, ...whole.map(w => spread(w.at.spread.connected))]), entry([`Draw ${winter.seed}: in one piece`, ...whole.map(w => percent(w.at.connected))]), entry([`The same with a run-up over spots up to ${winter.reach.short} m`, ...whole.map(w => percent(w.at.run_up))]), entry(['The same without ice', ...whole.map(w => percent(w.at.no_ice))]))] : []),
      make('small', { textContent: 'Climbs is grip minus drag: the steepest slope that grip alone can push it up. Sidewalk within is the share of all sidewalk no steeper than that, if all of it were in this state. The low case has the least grip and the most drag. In one piece is what it can go all over and come back from. With a run-up it may also enter a steep spot of up to 2 m at 1.5 m/s and coast through on that speed. ' + rules }));
    if (snowy()) climbing.append(make('details', {}, make('summary', { textContent: 'Every mix of grip, drag and salt' }), ...mixes));
  }
  const line = (title, text) => make('li', {}, make('b', { textContent: title }), text);
  const unreal = ui.list(`What is not real here (${limits.length})`, limits.map(i => { const e = line(i.title, i.text); i.links.forEach((q, k) => e.append(k ? ', ' : ' Sources: ', make('a', { href: q.url, target: '_blank', rel: 'noopener', textContent: q.name }))); return e; }), !phone);
  ui.list('Credits and data', [...meta.credits.map(c => { const i = line('', `${c.what}. ${c.licence}. ${c.date}.`); i.firstChild.append(make('a', { href: c.url, target: '_blank', rel: 'noopener', textContent: c.name })); return i; }), line('Not affiliated', 'None of these made or approved this page.')], false);
  ui.main.append(make('button', { id: 'notreal', textContent: `Not real here: ${limits.length} things`, onclick() { ui.aside.classList.remove('small'); ui.fold.textContent = 'Less'; unreal.open = true; unreal.scrollIntoView({ block: 'start' }); } }));
  if (phone) ui.fold.click();

  function fit() { const w = ui.main.clientWidth, h = ui.main.clientHeight; renderer.setPixelRatio(Math.min(devicePixelRatio, w <= 700 ? 1.5 : 2)); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); redraw(); }
  addEventListener('resize', fit); fit(); home(); weather();
  let last = performance.now(), busy = false;
  renderer.setAnimationLoop(now => {
    if (busy) return; const dt = Math.min(.1, (now - last) / 1000); last = now;
    if (state.view === 'orbit') orbit.update(); else { let a = 0, s = 0; for (const k of [...keys, ...held]) { a += moves[k][0]; s += moves[k][1]; } if (a || s) go(Math.sign(a), Math.sign(s), dt); }
    if (dirty > 0) { dirty--; renderer.render(scene, camera); } // a still picture costs nothing
  });
  ui.say.textContent = hints.none;

  window.lab = {
    state, measure, home, within, reached: () => { clearTimeout(soon); if (state.overlay === 'network') show(); tellReach(); return { share: reached().share, area: reached().area }; }, salted: () => ({ fronts, area: saltedArea, streets: salty.map(k => winter.streets[k]) }), set: ui.set, surface: p => inside(p) ? SURFACES[S[at(...p)]] : null,
    look(eye, target) { camera.position.copy(put(eye[0], eye[1], eye[2])); orbit.target.copy(put(target[0], up(target[0], target[2]) + target[1], target[2])); orbit.update(); redraw(); },
    pixel(p) { const v = put(p[0], up(...p), p[1]).project(camera), b = ui.canvas.getBoundingClientRect(); return [b.left + (v.x + 1) / 2 * b.width, b.top + (1 - v.y) / 2 * b.height]; },
    curbs: () => meta.curbs.map(c => c.line).filter(l => l.length > 1).map(l => { const i = (l.length - 1) >> 1, a = l[i], b = l[i + 1]; return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; }),
    // For the page test: what is drawn, read from the shapes and the picture themselves.
    drawn: under,
    fold: on => { ui.aside.style.visibility = on ? 'hidden' : ''; },
    picked: (px, py) => hit(px, py),
    colours(points) { renderer.render(scene, camera); const gl = renderer.getContext(), r = renderer.getPixelRatio(), q = new Uint8Array(100); return points.map(([x, y]) => { gl.readPixels(Math.round(x * r) - 2, Math.round((ui.canvas.clientHeight - y) * r) - 2, 5, 5, gl.RGBA, gl.UNSIGNED_BYTE, q); return [0, 1, 2].map(k => { let s = 0; for (let i = k; i < 100; i += 4) s += q[i]; return s / 25; }); }); },
    camera(eye, target) { camera.position.set(...eye); orbit.target.set(...target); orbit.enableDamping = false; orbit.update(); orbit.enableDamping = true; redraw(); return camera.position.toArray(); },
    walk: (ahead, seconds) => go(ahead, 0, seconds), eye: () => ({ x: camera.position.x + mid[0], z: camera.position.z + mid[1], above: camera.position.y - up(person.x, person.z) }),
    gpu: (() => { const gl = renderer.getContext(), e = gl.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; })(),
    // Draws every frame while the camera turns, and waits for the graphics card, so this is work done, not frames asked for.
    async fps(seconds) {
      busy = true; const gl = renderer.getContext(), dot = new Uint8Array(4), times = [], spin = new THREE.Vector3(0, 1, 0), from = camera.position.clone(), turned = person.turn, end = performance.now() + seconds * 1000;
      for (let t = performance.now(); t < end;) { if (state.view === 'orbit') { camera.position.sub(orbit.target).applyAxisAngle(spin, .01).add(orbit.target); camera.lookAt(orbit.target); } else { person.turn += .01; stand(); } renderer.render(scene, camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, dot); const u = performance.now(); times.push(u - t); t = u; if (times.length % 10 === 0) { await new Promise(r => setTimeout(r)); t = performance.now(); } }
      camera.position.copy(from); person.turn = turned; busy = false; if (state.view === 'walk') stand(); redraw(); times.sort((a, b) => a - b); const slow = times.slice(Math.floor(times.length * .95)); return { mean: 1000 * times.length / times.reduce((a, b) => a + b), slowest5: 1000 * slow.length / slow.reduce((a, b) => a + b), triangles: renderer.info.render.triangles };
    },
  };
  document.body.dataset.ready = '1';
}

start().catch(e => { console.error(e); document.body.append(make('div', { id: 'stop', textContent: `The block could not be shown: ${e.message}.` })); });
