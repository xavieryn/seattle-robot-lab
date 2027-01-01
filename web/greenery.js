// Hedges, bushes and yard trees seen by the laser: the shape is measured, the kind is guessed. See seattle/greenery.py.
import { add, cross, unit, apart, closest, corners, foliage, limbs, share, spray, timber, tint, trunk } from './trees.js';
// Low plants are round bushes of four made-up forms, or clipped hedges. Each one stays in the cells where the laser saw a plant and under the height it saw there.

const BROAD = 0, SERRATED = 1, NEEDLE = 5, GLOSSY = 6;
const KINDS = [[GLOSSY, [.060, .140, .034], 0, 1], [BROAD, [.100, .195, .044], 0, 1], [SERRATED, [.125, .200, .060], 0, 1], [GLOSSY, [.085, .160, .050], 0, 1], [BROAD, [.085, .150, .070], 0, 1], [NEEDLE, [.050, .110, .045], 0, 1]]; // looks of low plants, made up
const TIGHT = [[GLOSSY, [.055, .130, .032], 0, 1], [NEEDLE, [.050, .115, .040], 0, 1], [SERRATED, [.090, .165, .045], 0, 1]]; // of clipped hedges: laurel, yew, privet
const CORE = .78; // the solid inside of a bush is smaller than the bush: leaves fill the rest
const OVER = .04, PAST = .1, SUNK = .1; // metres a bush may pass the measured height and its cells, and how deep its foot is in the ground
const guessed = t => t.evergreen ? t.conifer ? [NEEDLE, [.045, .105, .048], 0, 0] : [GLOSSY, [.075, .16, .04], 0, 1] : [BROAD, [.125, .235, .05], 0, 0];

// Sprays that fill a column of cell width between its lowest and highest return, and do not pass the highest
export function column([x, z, low, high], middle, size, count, tile, r) {
  const out = [], away = [x - middle[0], 0, z - middle[1]], l = Math.hypot(...away) || 1, big = Math.min(size, (high - low) * .9 + .12);
  for (let k = 0; k < count; k++) {
    const f = k ? Math.sqrt(r()) : 1, a = r() * 6.2832, fir = tile === NEEDLE, way = [away[0] / l * (fir ? 1.1 : .6) + Math.cos(a) * (fir ? .45 : .8), fir ? -.25 + .5 * r() + (k ? 0 : .5) : .25 + .5 * f * r() + (k ? 0 : .3), away[2] / l * (fir ? 1.1 : .6) + Math.sin(a) * (fir ? .45 : .8)], n = Math.hypot(...way), one = big * (.8 + .3 * r());
    const s = spray([x + (r() - .5) * .3 - way[0] / n * one * .7, low + (high - low) * f - way[1] / n * one, z + (r() - .5) * .3 - way[2] / n * one * .7], way, one, [away[0] / l * .7 + way[0] * .4, .25 + .8 * f, away[2] / l * .7 + way[2] * .4], .35 + .65 * f, r(), tile, r);
    const ends = corners(s).map(c => c[1]), least = Math.min(...ends); s.at[1] += Math.max(0, low - least); s.at[1] -= Math.max(0, Math.max(...ends) + Math.max(0, low - least) - high); out.push(s);
  }
  return out;
}

// A bush one wide (from the middle) and one high: a dome with lumps, steep below, drawn in a little at the foot
export function form(k, random, around = 12, rings = 6) {
  const r = random(k + 901), [steep, flat, rough] = [[.62, .80, .20], [.80, .95, .26], [.50, .62, .16], [.70, .75, .32]][k], lumps = Array.from({ length: 15 }, () => [unit([r() - .5, r() * .6, r() - .5]), r() * 1.3 - .35]), at = [];
  const swell = d => lumps.reduce((s, [q, v]) => s + v * Math.exp(-7 * (1 - (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]))), 0);
  for (let i = 0; i <= rings; i++) for (let j = 0; j < around; j++) { const up = i / rings * Math.PI / 2, a = (j + i % 2 / 2) / around * 6.2832, c = Math.cos(up), d = [c * Math.cos(a), Math.sin(up), c * Math.sin(a)], big = 1 + rough * swell(d), wide = (i === rings ? 0 : c ** steep) * big * (i ? 1 : .86); at.push([Math.cos(a) * wide, i ? Math.sin(up) ** flat * big : 0, Math.sin(a) * wide]); }
  const w = Math.max(...at.map(p => Math.hypot(p[0], p[2]))), h = Math.max(...at.map(p => p[1])), index = [];
  for (let i = 0; i < rings; i++) for (let j = 0; j < around; j++) { const a = i * around + j, b = i * around + (j + 1) % around, c = a + around, d = b + around, odd = i % 2; if (odd) { index.push(a, c, d); if (i < rings - 1) index.push(a, d, b); else index.push(a, d, b); } else index.push(a, c, b, b, c, d); }
  return { position: at.map(p => [p[0] / w, p[1] / h, p[2] / w]), index, around, rings };
}
// A place on a form: how far up (0 to 1) and how far around
export function skin({ position, around, rings }, up, turn) {
  const i = Math.min(rings - 1, Math.floor(up * rings)), f = up * rings - i, ring = k => { const at = turn * around - k % 2 / 2 + around, j = Math.floor(at), g = at - j, a = position[k * around + j % around], b = position[k * around + (j + 1) % around]; return a.map((v, q) => v + (b[q] - v) * g); }, low = ring(i), high = ring(i + 1);
  return low.map((v, q) => v + (high[q] - v) * f);
}

const corner = v => Math.floor(v * 2 - 4) / 2 + (v * 2 % 1 - .5) / 2; // where a grid of half metres starts that has v in the middle of a cell, 2 m in
const ROUND = [[1, 0], [-1, 0], [0, 1], [0, -1], [.7, .7], [.7, -.7], [-.7, .7], [-.7, -.7]];
// Measured cells as a map. cap(x, z): the height measured at a place, or at the lowest cell that is no farther than `past`; 0 where there is none.
// cap.top(x, z): how high a plant may reach there, over the lowest ground. Beside a wall or a step no higher than the highest cell around; outside the cells no higher than the cell beside it.
export function measured(rows, x0, z0, up, n = 330) {
  const high = new Float32Array(n * n), roof = new Float32Array(n * n).fill(-1e3), own = new Float32Array(n * n), cell = (x, z) => { const i = Math.floor((z - z0) * 2 + 1e-3), j = Math.floor((x - x0) * 2 + 1e-3); return i < 1 || j < 1 || i > n - 2 || j > n - 2 ? 0 : i * n + j; };
  for (const c of rows) { const k = cell(c[0], c[1]), t = Math.min(...[-.02, .02].flatMap(a => [-.02, .02].map(b => up(c[0] + a, c[1] + b)))) + c[2]; high[k] = c[2]; own[k] = t; for (const a of [-n, 0, n]) for (const b of [-1, 0, 1]) roof[k + a + b] = Math.max(roof[k + a + b], t); }
  const find = (x, z, past) => { const k = cell(x, z); if (high[k] || !past) return k; let best = 0; for (const [a, b] of ROUND) { const q = cell(x + a * past, z + b * past); if (high[q] && (!best || high[q] < high[best])) best = q; } return best; };
  const cap = (x, z, past = PAST) => high[find(x, z, past)]; cap.top = (x, z, past = PAST) => { const k = find(x, z, past); return high[k] ? Math.min(up(x, z) + high[k] + OVER, k === cell(x, z) ? roof[k] : own[k]) : -1e3; }; return cap;
}

// Bushes that fill the cells: first the high ones, each as wide as its height asks and its cells allow
function bushes(rows, cap, up, forms, r, kinds, done) {
  const all = [], order = rows.map(c => [c[2] + r() * .6, c]).sort((a, b) => b[0] - a[0]);
  for (const [, c] of order) {
    if (done.has(c)) continue;
    const x = c[0] + (r() - .5) * .16, z = c[1] + (r() - .5) * .16, ask = Math.min(1.05, Math.max(.46, .40 + .27 * c[2])) * (.85 + .35 * r()), k = Math.floor(r() * forms.length), turn = r() * 6.2832, cos = Math.cos(turn), sin = Math.sin(turn), oval = .82 + .3 * r(), foot = up(x, z); let best = null;
    for (const f of [1, .8, .64, .5, .4, .32]) {
      const a = ask * f, b = ask * f * oval, d = Math.max(.25, a * .7), most = v => Math.min(1.2, Math.max(-1.2, v)), lean = [most((up(x + d, z) - up(x - d, z)) / (2 * d)), most((up(x, z + d) - up(x, z - d)) / (2 * d))]; let sunk = SUNK, high = c[2], ok = true;
      const spots = [1, CORE].flatMap(s => forms[k].position.map(([u, v, w]) => { const p = (u * a * cos - w * b * sin) * s, q = (u * a * sin + w * b * cos) * s; return [x + p, z + q, foot + lean[0] * p + lean[1] * q, v, s]; })); // the leaves outside and the solid part
      for (const [p, q, y, v] of spots) { if (!cap(p, q)) { ok = false; break; } if (!v) sunk = Math.max(sunk, y - up(p, q) + SUNK); } if (!ok || sunk > .9) continue;
      for (const [p, q, y, v, s] of spots) if (v) high = Math.min(high, ((cap.top(p, q) - y + sunk) / v - sunk) / s);
      const one = { k, x, z, foot, a, b, cos, sin, lean, sunk, high, turn }; if (high > .12 && (!best || high * f > best.worth)) { best = one; best.worth = high * f; } if (high > .8 * c[2]) break;
    }
    if (!best) continue;
    const patch = Math.sin(x * .9 + c[3]) + Math.sin(z * .8 + c[3] * 2.3) + Math.sin((x + z) * .37 + c[3]); best.tree = { kind: 'low plant', x: c[0], z: c[1], plant: c[3], evergreen: true, looks: kinds[Math.floor((patch * .8 + c[3] * 1.7 + 30 + r() * .7)) % kinds.length], height_from: 'LiDAR', crown_from: 'LiDAR', height: c[2] };
    all.push(best); best.cells = []; for (const o of rows.near(x, z)) { const p = o[0] - x, q = o[1] - z, u = (p * cos + q * sin) / best.a, w = (q * cos - p * sin) / best.b; if (Math.hypot(u, w) < .74) done.add(o); }
  }
  return all;
}
// Where the solid part of a bush stands: a matrix for its form, column by column, in metres of the block
export const stand = b => [...[b.a * b.cos, b.a * (b.lean[0] * b.cos + b.lean[1] * b.sin), b.a * b.sin, 0, 0, b.high + b.sunk / CORE, 0, 0, -b.b * b.sin, b.b * (b.lean[1] * b.cos - b.lean[0] * b.sin), b.b * b.cos, 0].map(v => v * CORE), b.x, b.foot - b.sunk, b.z, 1];
// Height of the top of the solid part of a bush over a place, roughly; far down outside it
const topOf = (b, x, z) => { const p = x - b.x, q = z - b.z, d = Math.hypot((p * b.cos + q * b.sin) / b.a, (q * b.cos - p * b.sin) / b.b) / CORE; return d < 1 ? b.foot + b.lean[0] * p + b.lean[1] * q + b.high * CORE * (1 - d ** 3.2) ** .6 : -1e3; };

// A clipped hedge along a measured strip: an even top, never over the lowest cell across it, and only where the cells are
const SIDE = [[-.97, 0], [-1, .3], [-.99, .62], [-.96, .86], [-.82, .97], [-.4, 1], [.4, 1], [.82, .97], [.96, .86], [.99, .62], [1, .3], [.97, 0]];
function hedge([mx, mz, t, long, wide], cap, up, r, rows, done) {
  const way = [Math.cos(t), Math.sin(t)], n = Math.round(long / .25), steps = [], out = [], across = [-1, -.5, 0, .5, 1];
  for (let k = 0; k <= n; k++) { const s = (k / n - .5) * long; let best = null; for (const w of [wide, wide * .8, .6]) for (const o of [0, -.25, .25]) { const spots = across.map(a => [mx + way[0] * s - way[1] * (o + a * w / 2), mz + way[1] * s + way[0] * (o + a * w / 2)]), tops = spots.map(p => cap.top(...p)), top = Math.min(...tops); if (top > -1e2 && (!best || top * 1 + w * .8 > best.top + best.w * .8)) best = { s, o, w, top }; } steps.push(best); }
  for (let from = 0; from <= n;) {
    if (!steps[from]) { from++; continue; } let to = from; while (steps[to + 1]) to++; const run = steps.slice(from, to + 1); from = to + 1; if (run.length < 5) continue;
    const worn = (v, q) => run.map((_, k) => q(...run.slice(Math.max(0, k - 2), k + 3).map(v))), mean = (...a) => a.reduce((x, y) => x + y) / a.length, smooth = (v, q) => { const a = worn(v, q); return a.map((_, k) => mean(...a.slice(Math.max(0, k - 2), Math.min(a.length, k + 3)))); };
    const top = smooth(q => q.top, Math.min), w = smooth(q => q.w, Math.min), o = smooth(q => q.o, mean), point = (k, a, less = 0) => { const s = run[k].s, c = o[k] + a * (w[k] / 2 - less); return [mx + way[0] * s - way[1] * c, mz + way[1] * s + way[0] * c]; };
    const rings = [[0, .86, .93], ...run.map((_, k) => [k, 1, 1]), [run.length - 1, .86, .93]].map(([k, a, b], i, all) => { const end = i === 0 ? -1 : i === all.length - 1 ? 1 : 0; return SIDE.map(([u, v]) => {
      let c = u * a * (1 + (r() - .5) * .05), p; for (let n = 0; n < 12; n++, c *= .85) { p = point(k, c, .05).map((q, i) => q + way[i] * end * .06); if (cap(...p, .28)) break; } // no farther out than its cells
      const g = up(...p), y = v ? g + (top[k] - .07 - g) * v * b * (1 - .03 * r()) : g - SUNK; return [p[0], Math.max(Math.min(y, cap.top(...p, .28)), g - SUNK), p[1]];
    }); });
    const made = { rings, way, tree: { kind: 'low plant, clipped', x: mx, z: mz, evergreen: true, height_from: 'LiDAR', crown_from: 'LiDAR', looks: TIGHT[Math.floor(r() * TIGHT.length)] } }; out.push(made);
    for (let k = 0; k < run.length; k++) for (const a of across) for (const c of rows.near(...point(k, a * .9), .36)) done.add(c);
  }
  return out;
}

// Everything in metres of the block, heights over the lowest ground: leaves, bare twigs and wood
export function grown({ facts, arrays }, listed, up, random, part = 1) {
  const green = [], summer = [], winter = [], low = [], wood = timber(), { crowns } = arrays, cells = new Map();
  for (let i = 0; i < crowns.length; i += 5) { const k = crowns[i + 4]; if (!cells.has(k)) cells.set(k, []); cells.get(k).push(crowns.subarray(i, i + 4)); }
  for (const [k, mine] of cells) {
    const r = random(k + 5003), own = k >= 0, from = own ? facts.trees[k] : listed[-1 - k], looks = own ? guessed(from) : undefined, t = own ? { ...from, looks, genus: '', conifer: looks[0] === NEEDLE, trunk_m: .024 * from.height, kind: 'yard tree', height_from: 'LiDAR', crown_from: 'LiDAR' } : { ...from, kind: 'crown beyond a listed tree', height_from: 'LiDAR', crown_from: 'LiDAR' };
    const foot = [t.x, up(t.x, t.z), t.z], there = new Set(mine.map(c => `${Math.round(c[0] * 2)} ${Math.round(c[1] * 2)}`)), leaves = [], tile = (looks ?? [t.conifer ? NEEDLE : t.evergreen ? GLOSSY : BROAD])[0];
    for (const c of mine) {
      const edge = [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => !there.has(`${Math.round(c[0] * 2) + a} ${Math.round(c[1] * 2) + b}`)), n = Math.max(1, Math.round(part * (edge ? 4 + Math.min(5, (c[3] - c[2]) * 1.3) : 4.2)));
      const lift = up(c[0], c[1]) - foot[1]; for (const s of column([c[0], c[1], Math.max(Math.min(c[2], c[3] - .9), 2.5), c[3]], [t.x, t.z], .68, n, tile, r)) { s.at = [s.at[0] - foot[0], s.at[1] + lift, s.at[2] - foot[2]]; s.tree = t; leaves.push(s); }
    }
    const wide = t.crown_m / 2, high = t.height, half = t.trunk_m / 2, first = Math.min(...mine.map(c => c[2])), bottom = Math.min(first, high * .45), top = t.conifer ? high * .93 : bottom + (high - bottom) * .5, lean = y => [0, y, 0], paint = [1.1, 1.12, 1.12], begin = wood.position.length;
    if (own) trunk(wood, half, high, top, lean, paint, !looks[3]);
    const stem = wood.position.length, leads = apart(leaves, t.conifer ? 12 : Math.min(9, 3 + Math.round(mine.length / 14)), [0, bottom, 0]), groups = leads.map(() => []); for (const s of leaves) groups[closest(leads, s)].push(s);
    const twigs = limbs(wood, groups, { conifer: t.conifer, evergreen: t.evergreen, half: own ? half : Math.min(.07, half * .4), high, low: bottom, top, wide, lean, tint: paint, smooth: own && looks[3] }, r);
    for (let i = begin; i < wood.position.length; i += 3) { const p = wood.position; if (i >= stem && (!own || Math.hypot(p[i], p[i + 2]) > .45)) p[i + 1] = Math.max(p[i + 1], up(p[i] + foot[0], p[i + 2] + foot[2]) - foot[1] + 2.1); for (let q = 0; q < 3; q++) p[i + q] += foot[q]; } // no limb lower than the lowest leaves
    for (const s of [...leaves, ...twigs]) s.at = s.at.map((v, q) => v + foot[q]);
    (t.evergreen ? green : summer).push(...leaves);
    // Bare twigs stay in the cells of their crown and under its height there
    const over = measured(mine.map(c => [c[0], c[1], c[3]]), corner(Math.min(...mine.map(c => c[0]))), corner(Math.min(...mine.map(c => c[1]))), up, 120), inside = s => corners(s).every(([x, y, z]) => y <= over.top(x, z, .28));
    for (const s of twigs) { for (let n = 0; n < 7 && !inside(s); n++) s.size *= .78; if (inside(s)) winter.push(s); }
  }
  // Low plants: solid bodies with leaves on them. Lines of unknown kind: plain panels.
  const rows = [], panels = [], bins = new Map(), bin = (x, z) => Math.floor(x) * 4096 + Math.floor(z), r = random(77), done = new Set();
  let west = Infinity, north = Infinity; for (let i = 0; i < arrays.low.length; i += 6) if (!arrays.low[i + 4]) { west = Math.min(west, arrays.low[i]); north = Math.min(north, arrays.low[i + 1]); } // plants lie on a grid, lines do not
  for (let i = 0; i < arrays.low.length; i += 6) { const c = arrays.low.subarray(i, i + 6); if (c[4]) { panels.push(c); continue; } rows.push(c); const k = bin(c[0], c[1]); if (!bins.has(k)) bins.set(k, []); bins.get(k).push(c); }
  rows.near = (x, z, reach = 1.5) => { const all = []; for (let a = Math.floor(x - reach); a <= x + reach; a++) for (let b = Math.floor(z - reach); b <= z + reach; b++) for (const c of bins.get(a * 4096 + b) ?? []) if (Math.abs(c[0] - x) <= reach && Math.abs(c[1] - z) <= reach) all.push(c); return all; };
  const cap = measured(rows, corner(west), corner(north), up), forms = [0, 1, 2, 3].map(k => form(k, random, ...(part < 1 ? [9, 5] : [12, 6])));
  const hedges = (facts.hedges ?? []).flatMap(h => hedge(h, cap, up, r, rows, done)), clumps = bushes(rows, cap, up, forms, r, KINDS, done);
  // A leaf card stays under the measured height and near its cells, or it gets smaller, or it goes
  const fits = (s, heart) => { for (let n = 0; n < 9; n++) { let over = 0, out = 0; for (const [x, y, z] of corners(s)) { const top = cap.top(x, z, .28); if (top < -1e2) out++; else over = Math.max(over, y - top); } if (!out && over <= 0) return true; if (out || over > .15) { s.size *= .9; s.at[0] += (heart[0] - s.at[0]) * .04; s.at[2] += (heart[1] - s.at[2]) * .04; if (n < 6) continue; } if (over > 0) { s.at[1] -= over + .005; if (n > 2) s.size *= .85; } } return false; };
  const leaf = (at, way, size, open, t, sun, heart) => { const s = spray(at, way, size, add(sun, [0, .45, 0]), open, r(), t.looks[0], r), side = unit(add(cross(s.y, sun), [r() - .5, r() - .5, r() - .5], .6)); s.x = unit(add(side, s.y, -(side[0] * s.y[0] + side[1] * s.y[1] + side[2] * s.y[2]))); s.z = cross(s.x, s.y); if (s.z[0] * sun[0] + s.z[1] * sun[1] + s.z[2] * sun[2] < 0) { s.x = s.x.map(v => -v); s.z = s.z.map(v => -v); } if (!fits(s, heart) || s.size < .1) return; s.tree = t; low.push(s); };
  const spots = new Map(); for (const b of clumps) { const k = bin(b.x, b.z); if (!spots.has(k)) spots.set(k, []); spots.get(k).push(b); }
  const many = n => Math.floor(n * part + r());
  for (const b of clumps) {
    const beside = []; for (let a = -2; a < 3; a++) for (let c = -2; c < 3; c++) for (const o of spots.get(bin(b.x + a, b.z + c)) ?? []) if (o !== b) beside.push(o);
    const area = 6.28 * Math.sqrt(b.a * b.b) * b.high * .75 + 3.14 * b.a * b.b, size = Math.min(.5, .15 + .48 * Math.min(b.a, b.high));
    for (let n = many(area * 11 + 8); n--;) {
      const v = r(), [u, t, w] = skin(forms[b.k], Math.asin(v) / Math.PI * 2, r()), q = CORE + .05 + .1 * r(), d = [u * b.a * b.cos - w * b.b * b.sin, u * b.a * b.sin + w * b.b * b.cos], far = q + .02 / (Math.hypot(...d) + .02);
      const x = b.x + d[0] * far, z = b.z + d[1] * far, y = b.foot + b.lean[0] * d[0] + b.lean[1] * d[1] + b.high * t * q + .02 * v; // just off the solid part
      if (beside.some(o => topOf(o, x, z) > y + .04)) continue;
      const out = unit([d[0] / b.a ** 2 * (1.1 - v), v * 1.1 / b.high, d[1] / b.b ** 2 * (1.1 - v)]), way = unit([out[0] * .55 + (r() - .5) * 1.1, out[1] * .4 + .5 + (r() - .5) * .9, out[2] * .55 + (r() - .5) * 1.1]), one = size * (.75 + .5 * r());
      const back = add(way, out, -(way[0] * out[0] + way[1] * out[1] + way[2] * out[2])); // its foot on the surface, its tip a little off it
      leaf(add([x, y, z], back, -one * .45), way, one, .45 + .55 * v, b.tree, out, [b.x, b.z]);
    }
  }
  for (const h of hedges) for (let k = 0; k + 1 < h.rings.length; k++) for (let q = 0; q + 1 < SIDE.length; q++) {
    const [a, b, c] = [h.rings[k][q], h.rings[k + 1][q], h.rings[k][q + 1]], u = add(b, a, -1), v = add(c, a, -1), face = unit(cross(u, v)), heart = add(h.rings[k][0], h.rings[k][SIDE.length - 1]).map(v => v / 2), from = add(a, heart, -1), out = face.map(v => v * Math.sign(face[0] * from[0] + face[1] * from[1] + face[2] * from[2] || 1));
    for (let n = many(Math.hypot(...u) * Math.hypot(...v) * 28); n--;) { const at = add(add(add(a, u, r()), v, r()), out, .045), way = unit([out[0] * .25 + (r() - .5) * 1.2, out[1] * .25 + .15 + (r() - .5) * .9, out[2] * .25 + (r() - .5) * 1.2]), one = .14 + .09 * r(); leaf(add(at, add(way, out, -(way[0] * out[0] + way[1] * out[1] + way[2] * out[2])), -one * .5), way, one, .5 + .5 * SIDE[q][1], h.tree, out, add(at, out, -.5).filter((_, k) => k !== 1)); }
  }
  return { green, summer, winter, low, wood, hedges, clumps, forms, panels };
}

export function greenery(world) {
  const { THREE, scene, mid, state, meta, phone, random, up, snowy, redraw, renderer } = world, { bark, body, low, empty, put, stems } = foliage(world);
  const tiles = [...Array(9).keys()].map(k => `low${k}`), names = ['green', 'summer', 'winter', ...tiles], parts = Object.fromEntries(names.map(k => [k, tiles.includes(k) ? empty(low) : empty()])), sprays = Object.fromEntries(names.map(k => [k, []]));
  // Low plants lie in nine squares: one out of view is not drawn, and a far one draws only the sprays that the shader keeps
  const size = (meta.block[2] - meta.block[0]) / 3, square = (x, z) => Math.min(2, Math.max(0, Math.floor((x - meta.block[0]) / size))) + 3 * Math.min(2, Math.max(0, Math.floor((z - meta.block[1]) / size))), all = k => { parts[k].count = sprays[k].length; };
  for (const k of tiles) { const mesh = parts[k]; mesh.frustumCulled = true; mesh.onBeforeRender = (_, __, camera) => { const b = mesh.boundingSphere; if (b) mesh.count = Math.ceil(sprays[k].length * Math.min(1, share(Math.max(0, camera.position.distanceTo(b.center) - b.radius)) + .01)); }; mesh.onAfterRender = mesh.onBeforeShadow = () => all(k); }
  const solid = (material, g = new THREE.BufferGeometry()) => { const m = new THREE.Mesh(g, material); m.castShadow = m.receiveShadow = true; m.visible = false; scene.add(m); return m; };
  const wood = solid(bark), core = solid(body), domes = [0, 1, 2, 3].map(() => { const m = new THREE.InstancedMesh(new THREE.BufferGeometry(), body, 1); m.count = 0; m.castShadow = m.receiveShadow = true; m.frustumCulled = m.visible = false; scene.add(m); return m; }), lines = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, .5, 0), new THREE.MeshStandardMaterial({ roughness: .9 }), 1); lines.count = 0; lines.castShadow = lines.receiveShadow = true; lines.frustumCulled = false; scene.add(lines);
  const unknown = { kind: 'low thing of unknown kind', height_from: 'LiDAR', crown_from: 'LiDAR' }, ready = () => wood.geometry.attributes.position;
  const natural = (c, t, i, s) => s ? tint(c, t, s, i) : c.set('#8f887c').multiplyScalar(.85 + .3 * ((i * 7919 % 97) / 97));
  let by = natural, asked = false, bodies = [[], [], [], []], owners = []; // whose the bushes and the corners of the hedges are
  const paint = how => { by = how; if (!ready()) return; const c = new THREE.Color(); for (const k in parts) { sprays[k].forEach((s, i) => { c.set('#ffffff'); by(c, s.tree, i, s); parts[k].setColorAt(i, c); }); parts[k].instanceColor.needsUpdate = true; } const own = (t, i) => { c.set('#ffffff'); if (by === natural) c.setRGB(...t.looks[1]).multiplyScalar(.8 * (.85 + .3 * ((i * 7919 % 97) / 97))); else by(c, t, i); return c; };
    domes.forEach((m, k) => { bodies[k].forEach((b, i) => m.setColorAt(i, own(b.tree, i))); if (m.instanceColor) m.instanceColor.needsUpdate = true; }); const paints = core.geometry.attributes.color; owners.forEach((t, i) => { own(t, 0); paints.setXYZ(i, c.r, c.g, c.b); }); paints.needsUpdate = true;
    for (let i = 0; i < lines.count; i++) { by(c.set('#ffffff'), unknown, i); lines.setColorAt(i, c); } if (lines.count) lines.instanceColor.needsUpdate = true; };
  const show = () => { const on = state.detail === 'high' && !!ready(); for (const k of tiles) parts[k].visible = on; parts.green.visible = wood.visible = core.visible = lines.visible = on; for (const m of domes) m.visible = on; parts.summer.visible = on && !snowy(); parts.winter.visible = on && snowy(); };
  function build(file) {
    const made = grown(file, meta.trees, up, random, phone ? .4 : 1), shift = [-mid[0], 0, -mid[1]];
    for (const k of tiles) made[k] = []; for (const s of made.low) made[`low${square(s.at[0], s.at[2])}`].push(s); for (const k of tiles) made[k].sort((a, b) => a.rank - b.rank);
    for (const k of names) { sprays[k] = made[k]; for (const s of made[k]) s.at = s.at.map((v, q) => v + shift[q]); put(parts[k], made[k]); parts[k].userData.who = i => sprays[k][i]?.tree; if (tiles.includes(k)) parts[k].computeBoundingSphere(); }
    // The bushes: one mesh for each form, pressed, turned and slanted with the ground
    made.forms.forEach((f, k) => {
      const g = new THREE.BufferGeometry(), m = domes[k], mine = bodies[k] = made.clumps.filter(b => b.k === k); g.setAttribute('position', new THREE.Float32BufferAttribute(f.position.flat(), 3)); g.setAttribute('deep', new THREE.Float32BufferAttribute(f.position.map(p => p[1]), 1)); g.setAttribute('color', new THREE.Float32BufferAttribute(f.position.flatMap(() => [1, 1, 1]), 3)); g.setIndex(f.index); g.computeVertexNormals(); m.geometry = g;
      const all = new Float32Array(mine.length * 16); mine.forEach((b, i) => { const at = stand(b); at[12] += shift[0]; at[14] += shift[2]; all.set(at, i * 16); });
      m.userData.who = i => mine[i]?.tree; m.instanceMatrix = new THREE.InstancedBufferAttribute(all, 16); m.instanceColor = null; m.count = mine.length;
    });
    const g = new THREE.BufferGeometry(), at = [], deep = [], index = []; owners = [];
    for (const h of made.hedges) {
      const from = at.length / 3, w = SIDE.length, last = h.rings.length - 1, all = h.rings.flat(); all.forEach((p, i) => { at.push(...p); deep.push(SIDE[i % w][1]); owners.push(h.tree); });
      const face = (a, b, c, heart) => { const u = add(all[b], all[a], -1), v = add(all[c], all[a], -1), n = cross(u, v), d = add(all[a], heart, -1); index.push(from + a, ...(n[0] * d[0] + n[1] * d[1] + n[2] * d[2] > 0 ? [from + b, from + c] : [from + c, from + b])); }, middle = k => h.rings[k].reduce((s, p) => add(s, p, 1 / w), [0, 0, 0]);
      for (let k = 1; k <= last; k++) { const m = middle(k); for (let q = 1; q < w; q++) { const a = k * w + q; face(a, a - 1, a - w, m); face(a - 1, a - w - 1, a - w, m); } }
      for (const k of [0, last]) { const m = middle(k ? k - 1 : 1); for (let q = 1; q + 1 < w; q++) face(k * w, k * w + q, k * w + q + 1, m); } // the ends
    }
    g.setAttribute('position', new THREE.Float32BufferAttribute(at, 3)); g.setAttribute('deep', new THREE.Float32BufferAttribute(deep, 1)); g.setAttribute('color', new THREE.Float32BufferAttribute(at.length, 3)); g.setIndex(index); g.computeVertexNormals();
    wood.geometry = stems(made.wood).translate(...shift); core.geometry = g.translate(...shift);
    const o = new THREE.Object3D(), n = made.panels.length; lines.instanceMatrix = new THREE.InstancedBufferAttribute(new Float32Array(n * 16), 16); lines.instanceColor = null; lines.count = n;
    made.panels.forEach(([x, z, h, , , turn], i) => { const y = up(x, z); o.position.set(x - mid[0], y - .1, z - mid[1]); o.rotation.set(0, -turn, 0); o.scale.set(.62, h + .1, .07); o.updateMatrix(); lines.setMatrixAt(i, o.matrix); });
    paint(by); show(); renderer.shadowMap.needsUpdate = true; redraw();
  }
  const dress = () => { if (!asked && state.detail === 'high') { asked = true; world.detail('greenery').then(build, () => { asked = false; }); } show(); if (by === natural) paint(natural); };
  return { dress, paint, natural, pickable: [...Object.values(parts), wood, core, ...domes, lines].map(m => [m, 'tree']) };
}
