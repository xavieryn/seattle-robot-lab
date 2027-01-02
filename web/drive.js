// The light simulator of one robot, its driver, its way through the block and what it sees. Sums only, no drawing, so that Node can test them.
// No result of ours comes from here: those are driven in the physics of seattle/robot.py. Partly adapted from Elm Street Lab (MIT, see NOTICE), robot/index.js.
const { min, max, abs, hypot, cos, sin, atan2, PI, sqrt, floor, round } = Math, clamp = (v, a, b) => max(a, min(b, v));
export const around = a => atan2(sin(a), cos(a)); // the same angle, within half a turn

// What it sees: the rule of seattle/sight.py on the same table. sky.js and the page read it once robot.gz is here.
export const SIGHT = { table: null }, DUSK = .15, NIGHT = .7;
const NAMES = { clear: 'clear day', overcast: 'overcast', rain: 'light rain', fog: 'fog', snowfall: 'falling snow' };
export function sight(table, { weather = 'clear', dark = 0, lowSun = false, lit = true, kind = 'normal' } = {}) {
  const names = [NAMES[weather]]; if (dark >= NIGHT) names.push(lit ? 'night, street lights' : 'night, dark'); else if (dark >= DUSK) names.push('dusk'); else if (lowSun && weather === 'clear') names.push('low sun');
  const k = ['low', 'normal', 'high'].indexOf(kind), rows = names.map(n => table.conditions[n]), far = key => min(table.ceiling_m, ...rows.map(r => r[key][k])), most = f => max(...rows.map(f));
  return { person: far('person_m'), car: far('car_m'), curb: far('curb_m'), noise: most(r => r.noise_cm[2 - k]) / 100, missed: most(r => r.missed), falseAlarms: most(r => r.false_per_minute), lidar: reach(table.laser_m, most(r => r.fade_per_m)), names };
}
// Metres a laser reaches that reaches `far` in clear air: z = far * exp(-fade * z)
export function reach(far, fade) { let z = far; for (let k = 0; k < 60; k++) { const e = far * Math.exp(-fade * z); z -= (z - e) / (1 + fade * e); } return z; }
// Changing weather, or the setting, as one of the five names of the table
export const weatherName = (state, air) => !state.changingWeather || !air ? state.weather : air.snow > .05 ? 'snowfall' : air.rain > .05 ? 'rain' : air.fog > .5 ? 'fog' : air.cloud > .5 ? 'overcast' : 'clear';

// A trained brain: three layers. flat holds weights then biases, layer by layer; sizes: senses, two hidden layers, commands.
export function brain(flat, sizes) {
  return senses => {
    let o = senses, at = 0;
    for (let l = 0; l < sizes.length - 1; l++) { const [a, b] = [sizes[l], sizes[l + 1]], y = new Float64Array(b), bias = at + a * b; for (let r = 0; r < b; r++) { let s = flat[bias + r]; for (let c = 0, w = at + r * a; c < a; c++) s += flat[w + c] * o[c]; y[r] = l < sizes.length - 2 ? Math.tanh(s) : clamp(s, -1, 1); } at = bias + b; o = y; }
    return o;
  };
}

// The way through the block: the map and the search of seattle/drive.py
export const NEVER = 0;
// where: squares of `cell` metres from the corner `edge`, as in robot.gz; crossings: of meta.seasons.reach; boxes: [x, z] of what the visitor put there
export function chart({ where, n, cell, edge, share, wall, crossings = [], climb = .08, any = false, boxes = [] }) {
  const cost = new Float32Array(n * n), lanes = crossings.filter(c => c.curb <= climb && (c.mapped || any)).map(c => c.path), legal = lanes; for (let k = 0; k < cost.length; k++) { const v = where[k]; cost[k] = v === wall || !v ? NEVER : 1 + (v - 1) / share; }
  const near = (x, z, far, f) => { const r = Math.ceil(far / cell), j = floor((x - edge[0]) / cell), i = floor((z - edge[1]) / cell); for (let a = max(0, i - r); a <= min(n - 1, i + r); a++) for (let b = max(0, j - r); b <= min(n - 1, j + r); b++) if (hypot(edge[0] + (b + .5) * cell - x, edge[1] + (a + .5) * cell - z) <= far) f(a * n + b); };
  for (const line of lanes) for (let q = 0; q + 1 < line.length; q++) { const [a, b] = [line[q], line[q + 1]], parts = Math.ceil(hypot(b[0] - a[0], b[1] - a[1]) / (cell / 2)) || 1; for (let t = 0; t <= parts; t++) near(a[0] + (b[0] - a[0]) * t / parts, a[1] + (b[1] - a[1]) * t / parts, 2 * cell, k => { if (where[k] !== wall) cost[k] = cost[k] ? min(cost[k], 1.5) : 1.5; }); }
  for (const [x, z] of boxes) near(x, z, .25 * Math.SQRT2 + .335, k => { cost[k] = NEVER; });
  const at = (x, z) => { const j = floor((x - edge[0]) / cell), i = floor((z - edge[1]) / cell); return i < 0 || j < 0 || i >= n || j >= n ? -1 : i * n + j; }, middle = k => [edge[0] + (k % n + .5) * cell, edge[1] + (floor(k / n) + .5) * cell];
  // The nearest square where the robot can stand
  function square(x, z, reach = 1) { let best = -1, far = reach; near(x, z, reach, k => { if (!cost[k]) return; const [a, b] = middle(k), d = hypot(a - x, b - z); if (d < far) { far = d; best = k; } }); return best; }
  return { cost, n, cell, edge, at, middle, square, legal, open: (x, z) => { const k = at(x, z); return k < 0 ? 0 : cost[k]; } };
}
// Shortest way from start to goal as points, smoothed as in drive.py, or null
export function route(map, start, goal, reach = 1) {
  const { cost, n, cell } = map, a = map.square(...start, reach), b = map.square(...goal, reach); if (a < 0 || b < 0) return null;
  const best = new Float64Array(n * n).fill(Infinity), came = new Int32Array(n * n).fill(-1), heap = [], far = k => hypot(k % n - b % n, floor(k / n) - floor(b / n));
  const push = (d, k) => { let i = heap.length; heap.push([d, k]); while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= d) break; heap[i] = heap[p]; i = p; } heap[i] = [d, k]; };
  const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[c][0] >= last[0]) break; heap[i] = heap[c]; i = c; } heap[i] = last; } return top; };
  best[a] = 0; push(far(a), a);
  while (heap.length) {
    const [d, k] = pop(); if (k === b) break; if (d > best[k] + far(k) + 1e-9) continue; const i = floor(k / n), j = k % n;
    for (let p = -1; p <= 1; p++) for (let q = -1; q <= 1; q++) { if (!p && !q || i + p < 0 || j + q < 0 || i + p >= n || j + q >= n) continue; const m = k + p * n + q; if (!cost[m]) continue; const to = best[k] + (p && q ? Math.SQRT2 : 1) * cost[m]; if (to < best[m]) { best[m] = to; came[m] = k; push(to + far(m), m); } }
  }
  if (a !== b && came[b] < 0) return null; const line = []; for (let k = b; k >= 0; k = came[k]) line.push(map.middle(k)); line.reverse();
  const w = Array.from({ length: 25 }, (_, k) => Math.exp(-((k - 12) ** 2) / 18)), all = w.reduce((p, q) => p + q), even = line.length > 3 ? line.map((_, k) => [0, 1].map(c => w.reduce((s, v, q) => s + v * line[clamp(k + q - 12, 0, line.length - 1)][c], 0) / all)) : line;
  return [...even.filter((_, k) => k % 3 === 0), [...goal]];
}
export const long = line => line.reduce((s, p, k) => k ? s + hypot(p[0] - line[k - 1][0], p[1] - line[k - 1][1]) : 0, 0);
export const beside = (lines, x, z) => min(...lines.flatMap(line => line.slice(1).map((q, k) => { const p = line[k], l = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2, t = l ? clamp(((x - p[0]) * (q[0] - p[0]) + (z - p[1]) * (q[1] - p[1])) / l, 0, 1) : 0; return hypot(p[0] + t * (q[0] - p[0]) - x, p[1] + t * (q[1] - p[1]) - z); })), Infinity); // metres to the nearest of these lines

// The driver that does not learn: drive.Follower
export function follower(line, { speed = 1.5, spin = 1.5 } = {}) {
  let k = 0;
  return s => {
    while (k < line.length - 1 && hypot(line[k][0] - s.x, line[k][1] - s.z) < .7) k++;
    const off = around(atan2(line[k][1] - s.z, line[k][0] - s.x) - s.turn), end = line[line.length - 1], left = hypot(end[0] - s.x, end[1] - s.z);
    return [abs(off) < 1.2 ? min(speed, .4 + left) * max(0, cos(off)) ** 3 : 0, clamp(2.5 * off, -spin, spin)];
  };
}

// A recorded path, rows of 7 as in robot.gz, at a moment: place, height and MuJoCo's quaternion
export function pose(path, seconds, rate = 5) {
  const rows = path.length / 7, u = clamp(seconds * rate, 0, rows - 1), i = min(max(0, rows - 2), floor(u)), f = rows < 2 ? 0 : u - i, a = i * 7, b = min(rows - 1, i + 1) * 7, mix = k => path[a + k] + (path[b + k] - path[a + k]) * f;
  let same = 0; for (let k = 3; k < 7; k++) same += path[a + k] * path[b + k]; const q = [3, 4, 5, 6].map(k => path[a + k] * (1 - f) + path[b + k] * f * (same < 0 ? -1 : 1)), l = hypot(...q) || 1;
  return { x: mix(0), z: mix(1), y: mix(2), q: q.map(v => v / l), v: rows < 2 ? 0 : hypot(path[b] - path[a], path[b + 1] - path[a + 1]) * rate };
}
// MuJoCo turns about x east, y north, z up; the page about x east, y up, z south
export const turned = ([w, x, y, z]) => [x, z, -y, w];
export const heading = ([w, x, y, z]) => -atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z));

// The light simulator: seattle/env.py line by line. tests/fixtures/light_moves.json holds the two together.
// land: ride(x, z) and top(x, z), heights of what wheels rest on and of what one sees; grip, drag; clear(x, z), metres to the nearest thing that blocks. In metres of the block.
export const G = 9.81, PART = .05, WHEELS = 6;
const ROUNDS = 12, TWIST = .053, ROCKS = .42, SLIP = .005, STILL = .03, STEPS = [.03, .2, .14], LEAN = 1.3, TOUCH = .04, GAIN = 30, SKID = 2.1, CREEP = .1; // named and explained in env.py and robot.py
export const climbs = grip => min(STEPS[0] + STEPS[1] * grip, STEPS[2]); // metres of step it gets up, met straight on
export const fresh = (x, z, turn) => ({ x, z, turn, east: 0, south: 0, spun: 0, asked: 0, askedTurn: 0, rolled: 0, pitch: 0, roll: 0, slid: 0, hit: false, step: false, slips: 0, up: 0, over: 0, grip: 0, drag: 0 });
const places = size => size.axles.flatMap(a => [[a, -size.track], [a, size.track]]); // of the wheels: ahead of the middle and to its right

// Slope ahead and to the right (rise over run), grip, drag and height: the mean under the six wheels
export function under(land, x, z, turn, size) {
  const c = cos(turn), s = sin(turn); let up = 0, over = 0, grip = 0, drag = 0, high = 0; const heights = [];
  for (const [a, b] of places(size)) { const px = x + a * c - b * s, pz = z + a * s + b * c, h = land.ride(px, pz); heights.push(h); up += a * h; over += b * h; high += h / 6; grip += land.grip(px, pz) / 6; drag += land.drag(px, pz) / 6; }
  up /= 4 * size.axles[0] ** 2; over /= 6 * size.track ** 2; return { up, over, grip, drag, high, off: places(size).map(([a, b], k) => heights[k] - high - up * a - over * b) }; // off: of each wheel's ground from the plane they share
}
// Speed ahead, to the right and round after dt seconds, and what the wheels roll: each wheel rubs against its own slip. load: kg on board, which env.py leaves out
function push(ahead, aside, spun, v, w, { up, over, grip, drag }, dt, size, load = 0) {
  const level = 1 / sqrt(1 + up * up + over * over), weight = G * level / 6, give = size.wheel ** 2 / GAIN * (size.empty + load), f0 = ahead - G * up * level * dt, r0 = aside - G * over * level * dt, rub = new Float64Array(6).fill(grip * weight / SLIP), at = places(size);
  let f = ahead, r = aside, t = spun, rolled = 0, slips = 0; w *= 1 - ROCKS * grip * grip;
  for (let n = 0; n < ROUNDS; n++) {
    let ff = 1 / dt, rr = 1 / dt, tt = TWIST / dt, ft = 0, rt = 0, F = f0 / dt, R = r0 / dt, T = TWIST * spun / dt; rolled = slips = 0;
    for (let k = 0; k < 6; k++) {
      const [a, b] = at[k], wheel = v - w * size.track * SKID * (b > 0 ? 1 : -1), soft = 1 / (1 + rub[k] * give), slip = (f - t * b - wheel) * soft, side = r + t * a; rub[k] = grip * weight / max(hypot(slip, side), SLIP); if (hypot(slip, side) > CREEP) slips++;
      const hold = drag * weight / max(hypot(f - t * b, side), STILL), along = rub[k] / (1 + rub[k] * give), m = along + hold, l = rub[k] + hold;
      ff += m; rr += l; tt += m * b * b + l * a * a; ft -= m * b; rt += l * a; F += along * wheel; T -= along * wheel * b; rolled += (wheel + give * along * (f - t * b - wheel)) / 6;
    }
    t = (T - ft * F / ff - rt * R / rr) / (tt - ft * ft / ff - rt * rt / rr); f = (F - ft * t) / ff; r = (R - rt * t) / rr;
  }
  return { f, r, t, rolled, slips };
}
// Whether a wheel meets a step that it cannot climb on its way
function tooHigh(land, x, z, c, s, { f: ahead, r: aside, t: spun }, { up, over, grip }, size) {
  const reach = size.wheel + .025;
  for (const [a, b] of places(size)) {
    let f = ahead - spun * b, r = aside + spun * a; const speed = hypot(f, r); if (speed < .001) continue; f /= speed; r /= speed; const px = x + a * c - b * s, pz = z + a * s + b * c, dx = f * c - r * s, dz = f * s + r * c, rise = land.ride(px + dx * reach, pz + dz * reach) - land.ride(px, pz) - max(up * f + over * r, 0) * reach; if (rise <= STEPS[0] * .5) continue;
    const qx = px + dx * reach / 2, qz = pz + dz * reach / 2, east = land.ride(qx + reach / 2, qz) - land.ride(qx - reach / 2, qz), south = land.ride(qx, qz + reach / 2) - land.ride(qx, qz - reach / 2), straight = (east * dx + south * dz) / max(hypot(east, south), 1e-9); if (rise > climbs(grip) * min(1, LEAN * max(straight, .3))) return true;
  }
  return false;
}
// Whether the body or a wheel touches what is blocked
export function hits(land, x, z, turn, size) {
  const long2 = size.axles[0] + size.wheel, wide = size.width / 2, near = land.clear(x, z); if (near > hypot(long2, wide) + TOUCH) return false; if (near < wide) return true; const c = cos(turn), s = sin(turn);
  for (let p = 0; p < 8; p++) for (let q = 0; q < 7; q++) { if (p > 0 && p < 7 && q > 0 && q < 6) continue; const a = (p / 3.5 - 1) * long2, b = (q / 3 - 1) * wide; if (land.clear(x + a * c - b * s, z + a * s + b * c) < TOUCH) return true; } return false;
}
const lean = (s, u) => { s.pitch = Math.atan(u.up); s.roll = Math.atan(u.over); };
// Metres a second of its motion that the wheels did not ask for, never more than it moves: as drive.py
export const unasked = (along, across, rolled) => { const extra = along - rolled; return hypot(across, extra * along > 0 ? min(abs(extra), abs(along)) : 0); };
// One robot for 0.05 s; v, w: metres and radians a second asked for
export function part(s, v, w, land, size, load = 0) {
  const dt = PART; s.asked += clamp(v - s.asked, -size.slower * dt, size.faster * dt); s.askedTurn += clamp(w - s.askedTurn, -size.turning * dt, size.turning * dt);
  const u = under(land, s.x, s.z, s.turn, size), c = cos(s.turn), q = sin(s.turn), go = push(s.east * c + s.south * q, s.south * c - s.east * q, s.spun, s.asked, s.askedTurn, u, dt, size, load), { f, r, t } = go;
  s.rolled = go.rolled; s.slips = go.slips; s.step = tooHigh(land, s.x, s.z, c, q, go, u, size); Object.assign(s, { up: u.up, over: u.over, grip: u.grip, drag: u.drag });
  if (s.step) { s.east = s.south = s.spun = 0; s.rolled = s.asked; } else { s.east = f * c - r * q; s.south = f * q + r * c; s.spun = t; s.x += s.east * dt; s.z += s.south * dt; s.turn += t * dt; const more = unasked(f, r, s.rolled); if (more > CREEP) s.slid += more * dt; }
  s.hit = hits(land, s.x, s.z, s.turn, size); return s;
}
// One decision, 0.2 s. True if it hit something
export function move(s, v, w, land, size, load = 0) { for (let k = 0; k < 4; k++) if (part(s, v, w, land, size, load).hit) break; lean(s, under(land, s.x, s.z, s.turn, size)); return s.hit; }

// A grid seen between the middles of its cells, as env.py does. f(i, j): the number of a cell; x0, z0: the middle of the first
export const between = (f, n, x0, z0, cell) => (x, z) => { const u = clamp((x - x0) / cell, 0, n - 1.001), v = clamp((z - z0) / cell, 0, n - 1.001), i = floor(v), j = floor(u), p = v - i, q = u - j; return (f(i, j) * (1 - q) + f(i, j + 1) * q) * (1 - p) + (f(i + 1, j) * (1 - q) + f(i + 1, j + 1) * q) * p; };
// Metres from a cell to the nearest blocked one, never more than FAR2. Worked out in tiles, when first asked for.
const TILE = 128, FAR2 = 2.5;
export function clearance(blocked, n, cell) {
  const R = round(FAR2 / cell), tiles = new Map(), root = Float32Array.from({ length: 2 * R * R + 1 }, (_, k) => min(FAR2, sqrt(k) * cell));
  function tile(a, b) {
    const wide = TILE + 2 * R, up = new Int16Array(TILE * wide).fill(R + 1), out = new Float32Array(TILE * TILE).fill(FAR2); let some = false;
    for (let j = 0; j < wide; j++) { const x = b * TILE + j - R; if (x < 0 || x >= n) continue; let d = R + 1; for (let i = -R; i < TILE; i++) { const z = a * TILE + i; d = z >= 0 && z < n && blocked(z, x) ? 0 : min(d + 1, R + 1); if (i >= 0) up[i * wide + j] = d; } d = R + 1; for (let i = TILE + R - 1; i >= 0; i--) { const z = a * TILE + i; d = z >= 0 && z < n && blocked(z, x) ? 0 : min(d + 1, R + 1); if (i < TILE) { up[i * wide + j] = min(up[i * wide + j], d); if (up[i * wide + j] <= R) some = true; } } }
    if (some) for (let i = 0; i < TILE; i++) for (let j = 0; j < TILE; j++) { let best = 2 * R * R; for (let k = -R; k <= R; k++) { const d = up[i * wide + j + R + k]; if (d <= R) best = min(best, d * d + k * k); } out[i * TILE + j] = root[best]; } return out;
  }
  return (i, j) => { const key = (i >> 7) * 4096 + (j >> 7); let t = tiles.get(key); if (!t) tiles.set(key, t = tile(i >> 7, j >> 7)); return t[(i & 127) * TILE + (j & 127)]; };
}

// What a trained driver senses: 96 numbers, in the order of env.py. way: points x, z; eyes: what it sees in this weather; dice: numbers from 0 to 1, for the noise
export const RAYS = 36, FAR = 6, RINGS = [.5, .8, 1.2, 1.7, 2.4], LEAD = 3;
export function sensing(way, land, size, eyes, dice) {
  const line = way.filter((p, k) => !k || hypot(p[0] - way[k - 1][0], p[1] - way[k - 1][1]) > 1e-6); if (line.length < 2) line.push([line[0][0] + 1e-3, line[0][1] + 1e-3]); const n = line.length, left = new Float64Array(n); for (let k = n - 2; k >= 0; k--) left[k] = left[k + 1] + hypot(line[k + 1][0] - line[k][0], line[k + 1][1] - line[k][1]);
  const point = (i, t) => [line[i][0] + (line[i + 1][0] - line[i][0]) * t, line[i][1] + (line[i + 1][1] - line[i][1]) * t], noise = () => sqrt(-2 * Math.log(1 - dice())) * cos(2 * PI * dice()); let seg = 0, t = 0;
  return s => {
    for (;;) { const [a, b] = point(seg, t); if (hypot(a - s.x, b - s.z) > LEAD || seg === n - 2 && t >= 1) break; t += .1 / max(left[seg] - left[seg + 1], .05); if (t >= 1) { if (seg < n - 2) { seg++; t = 0; } else t = 1; } }
    const o = [], reach = eyes.lidar, u = under(land, s.x, s.z, s.turn, size), c0 = cos(s.turn), s0 = sin(s.turn);
    for (let k = 0; k < RAYS; k++) { const a = s.turn + 2 * PI * k / RAYS, c = cos(a), q = sin(a); let d = 0, met = false; for (let i = 0; i < 40; i++) { const f = land.clear(s.x + c * d, s.z + q * d); if (f < .05) { met = true; break; } d += max(f - .03, .03); if (d >= reach) break; } o.push(met && d < reach && dice() >= eyes.missed ? clamp(d + .02 * noise(), 0, FAR) / FAR : 1); }
    const up = Math.tan(s.pitch), over = Math.tan(s.roll); for (const r of RINGS) for (let p = -4; p <= 4; p++) { const a = p * PI / 8; o.push(r <= eyes.curb && dice() >= eyes.missed ? clamp((land.top(s.x + cos(s.turn + a) * r, s.z + sin(s.turn + a) * r) - u.high - r * (up * cos(a) + over * sin(a)) + eyes.noise * noise()) * 5, -1.5, 1.5) : 0); }
    for (const more of [0, 3]) { let i = seg, f = t, go = more; while (go > 0) { const l = left[i] - left[i + 1], r = (1 - f) * l; if (r > go || i === n - 2) { f = min(1, f + go / max(l, 1e-6)); go = 0; } else { go -= r; i++; f = 0; } } const [a, b] = point(i, f), dx = a - s.x, dz = b - s.z, off = atan2(dz, dx) - s.turn; o.push(min(hypot(dx, dz), 8) / 4, cos(off), sin(off)); }
    const v = s.east * c0 + s.south * s0; o.push(min(left[seg] + (left[seg + 1] - left[seg]) * t, 10) / 5, v / size.speeds[1], s.spun / size.spin, s.said[0] / size.speeds[1], s.said[1] / size.spin, s.pitch * 5, s.roll * 5, s.rolled - v, min(eyes.curb, RINGS[4]) / RINGS[4]); return o;
  };
}
// A trained brain as a driver. s.said: the last command it gave
export function learned(think, sense, size) { return s => { const [a, b] = think(sense(s)); return [size.speeds[0] + (a + 1) / 2 * (size.speeds[1] - size.speeds[0]), b * size.spin]; }; }

// Watches a delivery with the rules of drive.py: say once every 0.2 s what has become of it
export function referee(line, size) {
  const goal = line[line.length - 1], limit = 60 + 2 * long(line); let seconds = 0, since = 0, off = 0, anchor = null;
  return { get seconds() { return seconds; }, limit, look(s, onRoad, onPath = true) { off = onPath ? 0 : off + size.look;
    if (s.hit) return 'hit'; if (hypot(s.x - goal[0], s.z - goal[1]) < size.goal) return 'arrived'; if (onRoad || off > size.off - size.look / 2) return 'left_path'; if (since > 15 - size.look / 2) return 'stuck'; if (seconds >= limit) return 'late';
    if (!anchor || hypot(s.x - anchor[0], s.z - anchor[1]) > .5) { anchor = [s.x, s.z]; since = 0; } since += size.look; seconds += size.look; return null;
  } };
}
