// Trees: our height, crown and trunk; the shape inside that size is made up.
// A tree is lobes of leaf sprays, each on a branch. A spray is one small bent card with a twig full of leaves.

// Tiles of the leaf picture
const [BROAD, SERRATED, MAPLE, CHESTNUT, FEATHER, NEEDLE, GLOSSY, BARE] = [0, 1, 2, 3, 4, 5, 6, 7];
// What a genus looks like: tile, colour of the leaves, lobes sit low (-) or high (+), smooth bark. Illustrative.
const LOOKS = {
  Prunus: [SERRATED, [.105, .205, .045], .1, 1], Malus: [SERRATED, [.135, .225, .075], 0, 1], Crataegus: [SERRATED, [.085, .185, .045], 0, 1], Acer: [MAPLE, [.13, .25, .045], 0, 0],
  Aesculus: [CHESTNUT, [.10, .215, .04], -.05, 0], Robinia: [FEATHER, [.165, .285, .06], .1, 0], Parrotia: [BROAD, [.125, .23, .05], .05, 1], Magnolia: [GLOSSY, [.07, .155, .04], 0, 1],
  Ligustrum: [GLOSSY, [.08, .17, .04], 0, 1], Arbutus: [GLOSSY, [.09, .18, .05], 0, 1], Pinus: [NEEDLE, [.065, .125, .05], 0, 0], Thuja: [NEEDLE, [.07, .15, .045], 0, 0], Juniperus: [NEEDLE, [.075, .135, .075], 0, 0], Taxus: [NEEDLE, [.04, .095, .035], 0, 0],
};
export const look = t => t.looks ?? LOOKS[t.genus] ?? (t.conifer ? [NEEDLE, [.06, .125, .045], 0, 0] : t.evergreen ? [GLOSSY, [.08, .17, .045], 0, 1] : [BROAD, [.12, .225, .05], 0, 0]);
export const BREAST = 1.37; // metres: where a trunk is measured

export const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const unit = a => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const ball = r => { const a = r() * 6.2832, y = r() * 2 - 1, q = Math.sqrt(1 - y * y); return [q * Math.cos(a), y, q * Math.sin(a)]; };

// A spray: its foot, the way it grows, its size, the way its light comes from, how far outside it is (0 to 1), its rank (high ones go first when far), its tile
export const spray = (at, out, size, light, open, rank, tile, r) => { const y = unit(out), x = unit(cross(y, ball(r))); return { at, x, y, z: cross(x, y), size, light: unit(light), open, rank, tile }; };
// The corners of the bent card: x across, y along, sides bent down
export const CARD = [[-.5, 0, -.1], [0, 0, 0], [.5, 0, -.1], [-.5, 1, -.28], [0, 1, -.08], [.5, 1, -.28]];
export const corners = s => CARD.map(c => [0, 1, 2].map(k => s.at[k] + s.size * (c[0] * s.x[k] + c[1] * s.y[k] + c[2] * s.z[k])));

// A branch: points and the radius at each
const sides = r => r > .09 ? 10 : r > .03 ? 6 : r > .012 ? 4 : 3;
export function tube(wood, points, radii, tint, rough = 1, shade = 1) { // shade: how much light gets there through the leaves
  const n = sides(radii[0]), first = wood.position.length / 3; let side = null, long = 0; const around = Math.max(1, Math.round(6.28 * radii[0] / .6));
  points.forEach((p, k) => {
    const y = unit(add(points[Math.min(k + 1, points.length - 1)], points[Math.max(k - 1, 0)], -1)); side = unit(add(side ?? (Math.abs(y[1]) > .9 ? [1, 0, 0] : [0, 1, 0]), y, -dot(side ?? (Math.abs(y[1]) > .9 ? [1, 0, 0] : [0, 1, 0]), y))); const over = cross(y, side);
    if (k) long += Math.hypot(...add(p, points[k - 1], -1));
    for (let i = 0; i <= n; i++) { const a = i / n * 6.2832, q = add(side.map(v => v * Math.cos(a)), over, Math.sin(a)); wood.position.push(...add(p, q, radii[k])); wood.normal.push(...q); wood.uv.push(i / n * around, long); wood.color.push(...tint); wood.shade.push(shade); }
  });
  const index = rough ? wood.rough : wood.smooth; for (let k = 0; k + 1 < points.length; k++) for (let i = 0; i < n; i++) { const a = first + k * (n + 1) + i, b = a + n + 1; index.push(a, b, a + 1, b, b + 1, a + 1); }
}
export const timber = () => ({ position: [], normal: [], uv: [], color: [], shade: [], rough: [], smooth: [] });
const bow = (a, b, up, r) => { const l = Math.hypot(...add(b, a, -1)), m = add(add(a, add(b, a, -1), .5), [(r() - .5) * .2, up * 1.6, (r() - .5) * .2], l), n = l > 1.2 ? 4 : l > .7 ? 2 : 1; return Array.from({ length: n + 1 }, (_, k) => { const f = k / n, g = 1 - f; return [0, 1, 2].map(i => g * g * a[i] + 2 * f * g * m[i] + f * f * b[i]); }); }; // a limb that is not straight

const taper = (line, a, b) => line.map((_, k) => a + (b - a) * (k / (line.length - 1)) ** .8);

// Where a trunk of a known width at breast height is how wide: a flare at the root, thinner towards the top
export const girth = (y, half, height) => half * (1 + .32 * Math.max(0, 1 - Math.max(y, 0) / .55) ** 2) * (y <= BREAST ? 1 : Math.max(.16, 1 - .8 * (y - BREAST) / Math.max(height - BREAST, .1)));
export function trunk(wood, half, height, top, lean, tint, rough) {
  const levels = [-.3, 0, .12, .3, .55, .95, BREAST, BREAST + .05, ...[.3, .55, .8, 1].map(k => BREAST + k * (top - BREAST))].filter((y, k) => k < 1 || y <= top + 1e-6); if (levels.at(-1) < top - .01) levels.push(top);
  tube(wood, levels.map(y => lean(Math.max(y, 0)).map((v, k) => k === 1 ? y : v)), levels.map((y, k) => girth(y, half, height) * (k === levels.length - 1 ? .3 : 1)), tint, rough);
}

// A limb from the trunk to each group of sprays, branches to parts of the group, thin ones to the sprays; returns the bare twigs of winter
const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const near = (line, p) => { let best = line.at(-1), d = 1e9; for (let k = 1; k < line.length; k++) for (const f of [.5, 1]) { const q = line[k - 1].map((v, i) => v + (line[k][i] - v) * f), e = far(q, p); if (e < d) { d = e; best = q; } } return best; };
export const apart = (all, count, from) => { const leads = [all.reduce((a, b) => far(a.at, from) > far(b.at, from) ? a : b)]; while (leads.length < Math.min(count, all.length)) { let best = null, d = -1; for (const s of all) { const e = Math.min(...leads.map(q => far(q.at, s.at))); if (e > d) { d = e; best = s; } } leads.push(best); } return leads; };
export const closest = (leads, s) => { let best = 0, d = 1e9; leads.forEach((q, k) => { const e = far(q.at, s.at); if (e < d) { d = e; best = k; } }); return best; };
export function limbs(wood, groups, { conifer, evergreen, half, high, low, top, wide, lean, tint, smooth }, r) {
  const twigs = [], total = groups.reduce((n, g) => n + g.length, 0);
  for (const mine of groups) {
    if (!mine.length) continue;
    const heart = [0, 1, 2].map(k => mine.reduce((s, q) => s + q.at[k], 0) / mine.length), rise = Math.hypot(heart[0], heart[2]);
    const from = conifer ? Math.min(top * .97, heart[1] + wide * .06) : Math.min(top * .99, Math.max(low * .75, heart[1] - rise * (.7 + .3 * r()))), base = lean(from), thick = Math.max(.012, Math.min(girth(from, half, high) * .7, half * 1.05 * Math.sqrt(mine.length / total)));
    const limb = bow(base, heart, conifer ? .04 : .08, r); tube(wood, limb, taper(limb, thick, thick * .22), tint, !smooth, .55);
    // Each branch goes to the part of the group that is farthest from the others, and serves the sprays around it
    const leads = apart(mine, conifer ? 3 : Math.min(7, 4 + Math.floor(mine.length / 30)), base), parts = leads.map(() => []); for (const s of mine) if (!leads.includes(s)) parts[closest(leads, s)].push(s);
    leads.forEach((lead, k) => {
      const arm = bow(near(limb, lead.at), lead.at, .05, r), slim = Math.max(.007, thick * .42); tube(wood, arm, taper(arm, slim, .003), tint, !smooth, .4);
      const bare = (s, n) => { for (let c = 0; c < n; c++) twigs.push({ ...spray(s.at, add(s.y, ball(r), .45), s.size * .95, s.light, s.open, r(), BARE, r), tree: s.tree }); };
      if (!evergreen) bare(lead, 2); if (conifer) return;
      for (const s of parts[k].sort((a, b) => b.open - a.open).slice(0, 5)) { const e = bow(near(arm, s.at), s.at, .04, r); tube(wood, e, taper(e, Math.min(.009, slim * .7), .002), tint, !smooth, .35); if (!evergreen) bare(s, 1); }
    });
  }
  return twigs;
}

// One listed tree, its foot at [0, 0, 0]: sprays with leaves, sprays without, and the wood under them
export function grow(t, r, { most = 1100, wood = timber() } = {}) {
  const [tile, , lift, smooth] = look(t), wide = t.crown_m / 2, high = t.height, half = t.trunk_m / 2, low = high * (t.conifer ? .1 : Math.min(.3, 1.9 / high)), tall = high - low;
  const size = Math.min(.85, Math.max(.28, Math.min(wide, tall) * .36)), tint = smooth ? [1.05, 1.06, 1.06] : [1.35, 1.34, 1.32];
  const lobes = [], leaves = [], turn = r() * 6.2832;
  // Lobes in a crown one wide and one high: [x, y, z, radius], y from -1 to 1
  if (t.conifer) for (let k = 0, n = 9 + Math.round(Math.min(high, 14) * 1.3); k < n; k++) { const f = (k + .5) / n, a = turn + k * 2.4, q = (1 - f) ** .8; lobes.push([.62 * q * Math.cos(a), f * 1.9 - 1, .62 * q * Math.sin(a), Math.max(.12, .42 * q)]); }
  else {
    const n = Math.round(Math.min(13, Math.max(6, 4 + wide * 1.7))); lobes.push([.06 * r(), .5, .06 * r(), .5]);
    for (let k = 0; k < n; k++) { const a = turn + k * 2.4 + r() * .5, y = -.45 + .85 * (k / (n - 1)) + lift + (r() - .5) * .2, q = Math.sqrt(Math.max(.05, 1 - y * y)) * (.56 + .1 * r()), s = .36 + .12 * r(); lobes.push([q * Math.cos(a), Math.min(y, .5), q * Math.sin(a), s]); }
  }
  // Sprays on the outside of each lobe, a few within
  const area = lobes.reduce((s, l) => s + l[3] ** 2, 0), count = Math.round(Math.min(most, Math.max(most * .2, 19 * area * wide * (wide + tall) / 2 / size ** 2)));
  lobes.forEach((l, which) => {
    const mine = Math.round(count * l[3] ** 2 / area);
    for (let c = 0; c < mine; c++) {
      let d, s, at, tries = 0;
      do { d = ball(r); s = r() < .2 ? .45 + .4 * r() : .85 + .15 * r(); at = [0, 1, 2].map(k => l[k] + d[k] * l[3] * s); } while (++tries < 5 && lobes.some((o, i) => i !== which && Math.hypot(at[0] - o[0], at[1] - o[1], at[2] - o[2]) < o[3] * .72));
      const out = unit([at[0], at[1] * .8 + .1, at[2]]), way = t.conifer ? unit([at[0] + d[0] * .25, -.1 + d[1] * .35, at[2] + d[2] * .25]) : add(add(d, out, .5), ball(r), .55); if (!t.conifer) way[1] += .1;
      const open = Math.min(1, Math.max(0, (Math.hypot(...at) - .35) / .6)) * (.55 + .45 * (at[1] + 1) / 2), one = spray([at[0] * wide, low + (at[1] + 1) / 2 * tall, at[2] * wide], way, size * (.75 + .4 * r()), add(d.map(v => v * .55), out), open, r(), tile, r); one.lobe = which; leaves.push(one);
    }
  });
  fill(leaves, wide, high, low);
  // Wood: the trunk, a limb to each lobe, branches to the sprays, and in winter bare twigs on those
  const bend = turn * 3, lean = y => { const f = Math.max(0, y - BREAST) / high; return [Math.cos(bend) * f * f * wide * .25, y, Math.sin(bend) * f * f * wide * .25]; };
  const top = t.conifer ? high * .96 : low + tall * .55; trunk(wood, half, high, top, lean, tint, !smooth);
  const twigs = limbs(wood, lobes.map((l, k) => leaves.filter(q => q.lobe === k)), { conifer: t.conifer, evergreen: t.evergreen, half, high, low, top, wide, lean, tint, smooth }, r);
  if (twigs.length) fill(twigs, wide, high, low, true);
  return { leaves, twigs, wood };
}

// Moves the sprays so that the crown reaches the recorded width and height and never passes them
export function fill(sprays, wide, high, low, only = false) { // only: pull in what sticks out, for twigs that must stay on their branch
  for (let k = 0; k < 12 && !only; k++) { let out = 0, top = 0; for (const s of sprays) for (const [x, y, z] of corners(s)) { out = Math.max(out, Math.hypot(x, z)); top = Math.max(top, y); } const a = wide / out, b = (high - low) / (top - low); for (const s of sprays) s.at = [s.at[0] * a, low + (s.at[1] - low) * b, s.at[2] * a]; }
  for (const s of sprays) for (let k = 0; k < 12; k++) { let out = 0, top = 0; for (const [x, y, z] of corners(s)) { out = Math.max(out, Math.hypot(x, z)); top = Math.max(top, y); } if (out <= wide && top <= high) break; if (only) s.size *= .85; else { if (out > wide) { s.at[0] *= wide / out * .998; s.at[2] *= wide / out * .998; } if (top > high) s.at[1] -= top - high + .002; } }
  for (const s of sprays) s.at[1] = Math.max(s.at[1] + Math.max(0, .1 - Math.min(...corners(s).map(c => c[1]))), .15); // nothing grows into the ground
}

// The leaf picture: eight sprays, each with its foot in the middle of the edge v = 0. Drawn here, no photo.
export function picture(THREE, random, tile, full = false) { // full: many more leaves on each spray, for bushes
  const w = tile * 4, h = tile * 2, canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h; const c = canvas.getContext('2d', { willReadFrequently: true }), r = random(7); c.lineCap = 'round';
  const leaf = (x, y, a, long, broad, shape) => {
    const v = 168 + 74 * r(), g = c.createLinearGradient(0, -broad, 0, broad), warm = r() * 16; g.addColorStop(0, `rgb(${v * .78},${v * .8},${v * .74})`); g.addColorStop(.49, `rgb(${v},${v},${v * .94})`); g.addColorStop(.51, `rgb(${Math.min(255, v * 1.1 + warm)},${Math.min(255, v * 1.08)},${v * .9})`); g.addColorStop(1, `rgb(${v * .92 + warm},${v * .94},${v * .84})`);
    c.save(); c.translate(x, y); c.rotate(a); c.fillStyle = g; c.beginPath();
    if (shape === MAPLE) { const p = [[0, 0], [.16, .30], [.02, .62], [.30, .48], [.40, .98], [.56, .52], [.74, .55], [.72, .28], [1, 0]]; p.forEach(([u, s], k) => c[k ? 'lineTo' : 'moveTo'](u * long, s * broad)); p.slice(0, -1).reverse().forEach(([u, s]) => c.lineTo(u * long, -s * broad)); }
    else { c.moveTo(0, 0); c.bezierCurveTo(long * .25, -broad * 1.25, long * .7, -broad * .95, long, 0); c.bezierCurveTo(long * .7, broad * .95, long * .25, broad * 1.25, 0, 0); }
    c.fill(); c.strokeStyle = `rgba(235,240,200,.55)`; c.lineWidth = Math.max(.7, broad * .07); c.beginPath(); c.moveTo(0, 0); c.lineTo(long * .9, 0); c.stroke(); c.restore();
  };
  const s = tile / 384;
  const stick = (x, y, u, v, thick, tone = 120, kind = 0) => { c.strokeStyle = kind === BARE ? `rgb(${tone},${tone * .93},${tone * .86})` : `rgb(${tone},${tone * .84},${tone * .66})`; c.lineWidth = Math.max(thick, (kind === BARE ? 3.4 : 1.9) * s); c.beginPath(); c.moveTo(x, y); c.lineTo(u, v); c.stroke(); };
  const one = (kind, x0, y0) => {
    c.save(); c.beginPath(); c.rect(x0 + 2, y0, tile - 4, tile - 2); c.clip(); c.translate(x0 + tile / 2, y0); const ends = [];
    const fork = (x, y, a, long, thick, depth) => { const u = x + Math.cos(a) * long, v = y + Math.sin(a) * long; stick(x, y, u, v, thick, 215 + 30 * r(), BARE); ends.push([x, y, u, v, a, depth]); if (depth) { fork(u, v, a + (r() - .5) * .35, long * .8, thick * .72, depth - 1); for (const d of [-1, 1]) fork(x + (u - x) * (.5 + .4 * r()), y + (v - y) * (.5 + .4 * r()), a + d * (.5 + .35 * r()), long * (.62 + .15 * r()), thick * .6, depth - 1); } };
    if (full) { c.globalAlpha = 1; for (let k = 0; k < 26; k++) { const f = .12 + .72 * r(), side = (r() - .5) * .8 * (1 - f * .55); ends.push([side * tile * .55, f * tile * .8, side * tile, f * tile + tile * .05, Math.atan2(f, side * 2), 1]); } } // short twigs in between
    if (kind === BARE) fork(0, 0, Math.PI / 2, tile * .27, 8 * s, 4);
    else { // a stem with side twigs on both sides, shorter towards the tip
      const sway = (r() - .5) * .3, at = f => [Math.sin(f * 3) * sway * tile * .3, f * tile * .84]; for (let k = 0; k < 8; k++) { const [x, y] = at(k / 8), [u, v] = at((k + 1) / 8); stick(x, y, u, v, (4.5 - .4 * k) * s); ends.push([x, y, u, v, Math.atan2(v - y, u - x), k > 1 ? 1 : 3]); }
      for (let k = 0; k < 9; k++) { const f = .1 + .083 * k, [x, y] = at(f), a = Math.PI / 2 + (k % 2 ? 1 : -1) * (.75 + .3 * r()), long = tile * (.47 - .3 * f) * (.85 + .25 * r()), mid = [x + Math.cos(a) * long * .5, y + Math.sin(a) * long * .5], b = a - (k % 2 ? 1 : -1) * .3, tip = [mid[0] + Math.cos(b) * long * .5, mid[1] + Math.sin(b) * long * .5]; stick(x, y, ...mid, 2.4 * s); stick(...mid, ...tip, 1.7 * s); ends.push([x, y, ...mid, a, 2], [...mid, ...tip, b, 1]); }
    }
    if (kind === NEEDLE) for (const [x, y, u, v, a] of ends) for (let k = 0, n = full ? 46 : 20; k < n; k++) { const f = k / n, px = x + (u - x) * f, py = y + (v - y) * f, d = k % 2 ? 1 : -1, b = a + d * (.5 + .5 * r()), l = (12 + 9 * r()) * s, tone = 140 + 90 * r(); c.strokeStyle = `rgb(${tone * .9},${tone},${tone * .84})`; c.lineWidth = (full ? 3.6 : 2.4) * s; c.beginPath(); c.moveTo(px, py); c.lineTo(px + Math.cos(b) * l, py + Math.sin(b) * l); c.stroke(); }
    else if (kind !== BARE) for (const [x, y, u, v, a, depth] of ends) for (let k = 0, n = kind === CHESTNUT || kind === FEATHER ? 1 : full ? 6 : 3; k < n; k++) {
      const f = (k + .6 + .4 * r()) / n, px = x + (u - x) * f, py = y + (v - y) * f, d = k % 2 ? 1 : -1, b = a + d * (.45 + .75 * r()); if (depth === 3) continue;
      if (kind === CHESTNUT) for (let q = -3; q <= 3; q++) leaf(px, py, b + q * .42, (56 - 7 * Math.abs(q)) * s, 9 * s, BROAD);
      else if (kind === FEATHER) { const l = 74 * s, ex = Math.cos(b), ey = Math.sin(b); stick(px, py, px + ex * l, py + ey * l, 1.6 * s, 150); for (let q = 1; q <= 7; q++) for (const e of [-1, 1]) leaf(px + ex * l * q / 7, py + ey * l * q / 7, b + e * 1.15, 19 * s, 6 * s, BROAD); }
      else { const long = ({ [BROAD]: 44, [SERRATED]: 40, [MAPLE]: 47, [GLOSSY]: 50 })[kind] * (.75 + .45 * r()) * s; leaf(px, py, b, long, long * ({ [BROAD]: .33, [SERRATED]: .25, [MAPLE]: .5, [GLOSSY]: .22 })[kind], kind); }
    }
    c.restore();
  };
  for (let k = 0; k < 8; k++) one(k, k % 4 * tile, Math.floor(k / 4) * tile);
  // Smaller copies for far away: ever more of each tile is covered, or crowns would thin out and flicker
  let data = new Uint8Array(c.getImageData(0, 0, w, h).data.buffer), now = tile; const mipmaps = [], covered = (a, k, size, scale) => { let n = 0; for (let i = 0; i < size; i++) for (let j = 0, q = ((Math.floor(k / 4) * size + i) * size * 4 + k % 4 * size) * 4 + 3; j < size; j++, q += 4) if (a[q] * scale > 115) n++; return n / size ** 2; }, want = [...Array(8).keys()].map(k => covered(data, k, tile, 1) * (k === BARE ? 1.5 : 1));
  for (let q = 0; q < data.length; q += 4) if (data[q + 3] < 100) { const v = q / 4 % (w) / tile >= 3 && q / 4 / w >= tile ? 225 : 150; // the colour under thin edges is not to be trusted, and light edges would sparkle
    data[q] = v; data[q + 1] = v; data[q + 2] = v * .9; }
  for (;;) {
    mipmaps.push({ data, width: now * 4, height: now * 2 }); if (now <= 12) break;
    const next = now / 2, W = next * 4, small = new Uint8Array(W * next * 2 * 4);
    for (let i = 0; i < next * 2; i++) for (let j = 0; j < W; j++) { const a = (i * 2 * now * 4 + j * 2) * 4, four = [a, a + 4, a + now * 16, a + now * 16 + 4], sum = four.reduce((s, q) => s + data[q + 3], 0), o = (i * W + j) * 4; for (let k = 0; k < 3; k++) small[o + k] = sum ? four.reduce((s, q) => s + data[q + k] * data[q + 3], 0) / sum : data[a + k]; small[o + 3] = sum / 4; }
    for (let k = 0; k < 8; k++) { let a = .5, b = 6; for (let n = 0; n < 9; n++) { const m = (a + b) / 2; covered(small, k, next, m) < (k === BARE ? want[k] : Math.min(.92, want[k] * (1 + .1 * mipmaps.length))) ? a = m : b = m; } for (let i = 0; i < next; i++) for (let j = 0, q = ((Math.floor(k / 4) * next + i) * W + k % 4 * next) * 4 + 3; j < next; j++, q += 4) small[q] = Math.min(255, small[q] * b); }
    data = small; now = next;
  }
  const map = new THREE.DataTexture(mipmaps[0].data, w, h); map.mipmaps = mipmaps; map.generateMipmaps = false; map.minFilter = THREE.LinearMipmapLinearFilter; map.magFilter = THREE.LinearFilter; map.anisotropy = 4; map.colorSpace = THREE.SRGBColorSpace; map.needsUpdate = true; map.userData.canvas = canvas; return map;
}

// The inside of a hedge: many sprays over a dark ground, and it repeats
function thicket(THREE, random, tiles, tile) {
  const n = 512, canvas = document.createElement('canvas'), r = random(21); canvas.width = canvas.height = n; const c = canvas.getContext('2d'); c.fillStyle = '#3a3a34'; c.fillRect(0, 0, n, n);
  for (let k = 0; k < 90; k++) { const x = r() * n, y = r() * n, a = r() * 6.2832, size = 230, v = .35 + .65 * k / 90, kind = k % 2 ? GLOSSY : SERRATED; c.filter = `brightness(${v})`; for (const u of [-n, 0, n]) for (const w of [-n, 0, n]) { if (Math.abs(x + u - n / 2) > n / 2 + size || Math.abs(y + w - n / 2) > n / 2 + size) continue; c.save(); c.translate(x + u, y + w); c.rotate(a); c.drawImage(tiles, kind % 4 * tile, Math.floor(kind / 4) * tile, tile, tile, -size / 2, 0, size, size); c.restore(); } }
  const map = new THREE.CanvasTexture(canvas); map.wrapS = map.wrapT = THREE.RepeatWrapping; map.anisotropy = 4; map.colorSpace = THREE.SRGBColorSpace; return map;
}

// The share of sprays drawn this many metres away; the shader below says the same
export const share = d => { const f = Math.min(1, Math.max(0, (d - 14) / 76)); return 1 - .7 * f * f * (3 - 2 * f); };

const NOISE = `float pebble(vec3 p) { p = fract(p * .3183 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float lumpy(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(mix(pebble(i), pebble(i + vec3(1, 0, 0)), f.x), mix(pebble(i + vec3(0, 1, 0)), pebble(i + vec3(1, 1, 0)), f.x), f.y), mix(mix(pebble(i + vec3(0, 0, 1)), pebble(i + vec3(1, 0, 1)), f.x), mix(pebble(i + vec3(0, 1, 1)), pebble(i + vec3(1, 1, 1)), f.x), f.y), f.z); }`;

// What all plants are made of, made once
const made = new WeakMap();
export function foliage(world) {
  if (made.has(world)) return made.get(world);
  const { THREE, phone, random, scene, redraw } = world, map = picture(THREE, random, phone ? 192 : 384);
  // Far away fewer and larger cards do the work of many: cheap, and calm to the eye
  const place = s => s.replace('#include <common>', '#include <common>\nattribute vec3 light; attribute vec2 kind;').replace('#include <uv_vertex>', '#include <uv_vertex>\nvMapUv = (vMapUv + vec2(mod(kind.x, 4.), floor(kind.x / 4.))) / vec2(4., 2.);');
  const fewer = '#include <begin_vertex>\n{ vec3 spot = (modelMatrix * instanceMatrix * vec4(0., 0., 0., 1.)).xyz; float share = mix(1., .3, smoothstep(14., 90., distance(spot, cameraPosition))), big = pow(share, -.5) * clamp((share - kind.y) * 14. + step(.999, share), 0., 1.); transformed *= big; transformed.y -= max(big - 1., 0.); }';
  const dark = { value: 0 }, lying = { value: 0 }, leafed = (map, fewer) => {
  const sheet = new THREE.MeshStandardMaterial({ map, alphaTest: .45, alphaToCoverage: true, side: THREE.DoubleSide, roughness: .85, envMapIntensity: .55,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor }); // the alpha only chooses samples: written to the canvas, it would let the white page shine through the edges of leaves
  sheet.customProgramCacheKey = () => `leaves ${fewer.length}`;
  // light through leaves is for the sun: at night it would make them brighter than walls
  sheet.onBeforeCompile = s => {
    s.uniforms.dark = dark; s.uniforms.lying = lying;
    s.vertexShader = place(s.vertexShader).replace('#include <common>', '#include <common>\nvarying float leafy, vUp; varying vec3 vSpot;').replace('#include <begin_vertex>', fewer + '\nleafy = step(kind.x, 6.5); vUp = light.y; vSpot = (instanceMatrix * vec4(transformed, 1.)).xyz;').replace('#include <defaultnormal_vertex>', '#include <defaultnormal_vertex>\ntransformedNormal = normalize(mat3(viewMatrix) * light + .35 * (1. - smoothstep(25., 80., length((modelViewMatrix * instanceMatrix * vec4(0., 0., 0., 1.)).xyz))) * normalize(transformedNormal) * sign(dot(normalize(transformedNormal), mat3(viewMatrix) * light)));');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float leafy, vUp; varying vec3 vSpot; uniform float dark, lying;\n' + NOISE).replace('#include <alphatest_fragment>', 'diffuseColor.a = clamp((diffuseColor.a - .45) / max(fwidth(diffuseColor.a) * 1.3, 1e-4) + .5, 0., 1.); if (diffuseColor.a <= 0.) discard;').replace('#include <map_fragment>', `vec4 sampledDiffuseColor = texture2D(map, vMapUv, leafy * smoothstep(8., 50., length(vViewPosition))); // far away a softer copy than the sharpest, or edges flicker
  sampledDiffuseColor.rgb = mix(sampledDiffuseColor.rgb, vec3(.42, .44, .38), leafy * .4 * smoothstep(25., 80., length(vViewPosition))); diffuseColor *= sampledDiffuseColor;`).replace('#include <color_fragment>', `#include <color_fragment>
  if (lying > 0.) { float lies = vUp + .7 * (.6 * lumpy(vSpot * 3.1) + .4 * lumpy(vSpot * 14.) - .5) + .5 * (sampledDiffuseColor.g - .6);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.80, .83, .88) * (.55 + .5 * sampledDiffuseColor.g), .92 * lying * leafy * smoothstep(.84, 1., lies)); }`).replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal), nonPerturbedNormal = normal; float faceDirection = 1.;')
      // Light through a leaf: yellower, strongest when you look towards the sun
      .replace('#include <lights_physical_pars_fragment>', `#include <lights_physical_pars_fragment>
void throughLeaf(const in IncidentLight l, const in vec3 p, const in vec3 n, const in vec3 v, const in vec3 c, const in PhysicalMaterial m, inout ReflectedLight r) {
  RE_Direct_Physical(l, p, n, v, c, m, r);
  float back = .3 * saturate(.35 - dot(n, l.direction)) + .55 * pow(saturate(dot(v, -l.direction)), 4.);
  r.directDiffuse += (1. - dark) * leafy * l.color * back * m.diffuseColor * vec3(1.15, 1.25, .45) * RECIPROCAL_PI * 2.;
}
#undef RE_Direct
#define RE_Direct throughLeaf`);
  };
  const shade = new THREE.MeshDepthMaterial({ map, alphaTest: .45, side: THREE.DoubleSide }); shade.onBeforeCompile = s => { s.vertexShader = place(s.vertexShader); }; return { sheet, shade };
  };
  // Leaves of bushes never grow: the solid part behind them does the work of those left out
  const high = leafed(map, fewer), low = leafed(picture(THREE, random, phone ? 192 : 384, true), fewer.replace('transformed *= big; transformed.y -= max(big - 1., 0.);', 'transformed *= min(big, 1.);'));
  const card = new THREE.BufferGeometry(), p = CARD; card.setAttribute('position', new THREE.Float32BufferAttribute(p.flat(), 3)); card.setAttribute('uv', new THREE.Float32BufferAttribute(p.flatMap(c => [c[0] + .5, c[1]]), 2)); card.setIndex([0, 1, 4, 0, 4, 3, 1, 2, 5, 1, 5, 4]); card.computeVertexNormals();
  const load = (file, colour) => { const t = new THREE.TextureLoader().load(`assets/${file}.jpg`, redraw); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4; if (colour) t.colorSpace = THREE.SRGBColorSpace; return t; };
  const cold = { value: 0 }, snowed = (m, most) => { // snow lies on what faces up; the moss in the bark pictures is greyed, or bare trees look green
    m.onBeforeCompile = s => { s.uniforms.cold = cold; s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying float above, vShade; attribute float shade;').replace('#include <beginnormal_vertex>', '#include <beginnormal_vertex>\nabove = normal.y; vShade = shade;'); s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float above, vShade; uniform float cold;').replace('#include <color_fragment>', `#include <color_fragment>\ndiffuseColor.rgb = mix(diffuseColor.rgb, dot(diffuseColor.rgb, vec3(.3, .5, .2)) * vec3(1.08, 1., .9), .45) * mix(vShade, 1., cold); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.80, .83, .87), ${most} * cold * smoothstep(.5, .95, above));`); }; return m;
  };
  const bark = ['bark_rough', 'bark_smooth'].map(f => snowed(new THREE.MeshStandardMaterial({ map: load(f, true), normalMap: load(f + '_normal'), roughness: .95, vertexColors: true }), '.9'));
  // The inside of bushes and hedges: the same leaves from three sides, darker towards the ground; snow in patches on what faces up
  const body = new THREE.MeshStandardMaterial({ map: thicket(THREE, random, low.sheet.map.userData.canvas, map.image.width / 4), roughness: .95, envMapIntensity: .6, side: THREE.DoubleSide, vertexColors: true });
  body.onBeforeCompile = s => {
    s.uniforms.lying = lying; s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute float deep; varying float vDeep; varying vec3 vSpot, vWay;').replace('#include <defaultnormal_vertex>', `#include <defaultnormal_vertex>
#ifdef USE_INSTANCING
  vWay = normalize(transpose(inverse(mat3(instanceMatrix))) * objectNormal); transformedNormal = normalMatrix * vWay;
#else
  vWay = objectNormal;
#endif
  vDeep = deep;`).replace('#include <project_vertex>', `#include <project_vertex>
  vSpot = transformed;
#ifdef USE_INSTANCING
  vSpot = (instanceMatrix * vec4(transformed, 1.)).xyz;
#endif`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
varying float vDeep; varying vec3 vSpot, vWay; uniform float lying;
${NOISE}`)
      .replace('#include <map_fragment>', `vec3 part = pow(abs(normalize(vWay)), vec3(4.)); part /= part.x + part.y + part.z;
  vec4 sampledDiffuseColor = texture2D(map, vSpot.zy * 1.1) * part.x + texture2D(map, vSpot.xz * 1.1) * part.y + texture2D(map, vSpot.xy * 1.1) * part.z; diffuseColor.rgb *= sampledDiffuseColor.rgb;`)
      .replace('#include <color_fragment>', `#include <color_fragment>
  diffuseColor.rgb *= mix(.3, 1., smoothstep(0., .75, vDeep));
  if (lying > 0.) { float lies = normalize(vWay).y + .5 * (.65 * lumpy(vSpot * 3.1) + .35 * lumpy(vSpot * 8.3) - .5) + .35 * (sampledDiffuseColor.g - .2);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.80, .83, .87), .95 * lying * smoothstep(.56, .72, lies)); }`);
  };
  const empty = (from = high) => { const mesh = new THREE.InstancedMesh(card.clone(), from.sheet, 1); mesh.count = 0; mesh.customDepthMaterial = from.shade; mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; scene.add(mesh); return mesh; };
  const put = (mesh, sprays) => { // sprays in the scene's metres
    const n = sprays.length, m = new Float32Array(n * 16), light = new Float32Array(n * 3), kind = new Float32Array(n * 2);
    sprays.forEach((s, i) => { [s.x, s.y, s.z].forEach((a, k) => { for (let q = 0; q < 3; q++) m[i * 16 + k * 4 + q] = a[q] * s.size; }); m.set(s.at, i * 16 + 12); m[i * 16 + 15] = 1; light.set(s.light, i * 3); kind[i * 2] = s.tile; kind[i * 2 + 1] = s.rank; });
    mesh.instanceMatrix = new THREE.InstancedBufferAttribute(m, 16); mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(n * 3).fill(1), 3); mesh.geometry.setAttribute('light', new THREE.InstancedBufferAttribute(light, 3)); mesh.geometry.setAttribute('kind', new THREE.InstancedBufferAttribute(kind, 2)); mesh.count = n; mesh.boundingSphere = mesh.boundingBox = null; return mesh;
  };
  const stems = wood => { const g = new THREE.BufferGeometry(); for (const k of ['position', 'normal', 'color']) g.setAttribute(k, new THREE.Float32BufferAttribute(wood[k], 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(wood.uv, 2)); g.setAttribute('shade', new THREE.Float32BufferAttribute(wood.shade, 1)); g.setIndex(wood.rough.concat(wood.smooth)); g.addGroup(0, wood.rough.length, 0); g.addGroup(wood.rough.length, wood.smooth.length, 1); return g; };
  const all = { low, bark, body, cold, dark, lying, empty, put, stems }; made.set(world, all); return all;
}

// Colour of a spray: the genus, the tree, the spray, darker inside the crown
export function tint(c, t, s, i) {
  const v = (i * 7919 % 97) / 97, own = ((t.x * 13.7 + t.z * 7.3) % 1 + 1) % 1, dark = .42 + .58 * s.open, [, [a, b, d]] = look(t);
  if (s.tile === BARE) { const k = .15 + .07 * v; return c.setRGB(k * .9, k, k * 1.2); }
  c.setRGB(a * (.8 + .3 * own + .35 * v) * dark, b * (.88 + .16 * own + .2 * v) * dark, d * (.9 + .2 * v) * dark);
  return c;
}

export function plants(world) {
  const { THREE, scene, meta, phone, random, put, up, snowy } = world, { bark, cold, dark, lying, empty, put: lay, stems } = foliage(world);
  const green = [], summer = [], winter = [], wood = timber();
  meta.trees.forEach((t, k) => {
    const from = wood.position.length, { leaves, twigs } = grow(t, random(k + 11), { most: phone ? 380 : 1300, wood }), foot = put(t.x, up(t.x, t.z), t.z).toArray();
    for (let i = from; i < wood.position.length; i += 3) for (let q = 0; q < 3; q++) wood.position[i + q] += foot[q];
    for (const s of leaves) { s.at = add(s.at, foot); s.tree = t; (t.evergreen ? green : summer).push(s); } for (const s of twigs) { s.at = add(s.at, foot); s.tree = t; winter.push(s); }
  });
  const parts = [green, summer, winter].map(sprays => ({ mesh: lay(empty(), sprays), sprays })), trunks = new THREE.Mesh(stems(wood), bark); trunks.castShadow = trunks.receiveShadow = true; scene.add(trunks);
  let painted = false; const natural = (c, t, i, s) => tint(c, t, s, i);
  const paint = by => { painted = by !== natural; lying.value = snowy() && !painted ? 1 : 0; const c = new THREE.Color(); for (const { mesh, sprays } of parts) { sprays.forEach((s, i) => { c.set('#ffffff'); by(c, s.tree, i, s); mesh.setColorAt(i, c); }); mesh.instanceColor.needsUpdate = true; } };
  const dress = () => { parts[1].mesh.visible = !snowy(); parts[2].mesh.visible = snowy(); cold.value = snowy() ? 1 : 0; lying.value = painted ? 0 : cold.value; }; // on plants painted by where they come from there lies no snow
  for (const { mesh, sprays } of parts) mesh.userData.who = i => sprays[i]?.tree; // whose leaf it is, for clicks and tests
  const tick = () => { dark.value = world.sun.dark; };
  dress(); return { crowns: parts.map(p => p.mesh), trunks, paint, natural, dress, tick };
}
