// Hedges, bushes and yard trees seen by the laser: the shape is measured, the kind is guessed. See seattle/greenery.py.
import { add, unit, apart, closest, corners, foliage, limbs, share, spray, timber, tint, trunk } from './trees.js';

const BROAD = 0, SERRATED = 1, NEEDLE = 5, GLOSSY = 6;
const KINDS = [[GLOSSY, [.065, .15, .035], 0, 1], [BROAD, [.10, .20, .045], 0, 1], [SERRATED, [.125, .205, .06], 0, 1], [GLOSSY, [.085, .165, .05], 0, 1]]; // looks of low plants, made up
const guessed = t => t.evergreen ? t.height > 1.6 * t.crown_m ? [NEEDLE, [.055, .12, .045], 0, 0] : [GLOSSY, [.075, .16, .04], 0, 1] : [BROAD, [.125, .235, .05], 0, 0];

// Sprays that fill a column of cell width between its lowest and highest return, and do not pass the highest
export function column([x, z, low, high], middle, size, count, tile, r) {
  const out = [], away = [x - middle[0], 0, z - middle[1]], l = Math.hypot(...away) || 1, big = Math.min(size, (high - low) * .9 + .12);
  for (let k = 0; k < count; k++) {
    const f = k ? Math.sqrt(r()) : 1, a = r() * 6.2832, way = [away[0] / l * .6 + Math.cos(a) * .8, .25 + .5 * f * r() + (k ? 0 : .3), away[2] / l * .6 + Math.sin(a) * .8], n = Math.hypot(...way), one = big * (.8 + .3 * r());
    const s = spray([x + (r() - .5) * .3 - way[0] / n * one * .7, low + (high - low) * f - way[1] / n * one, z + (r() - .5) * .3 - way[2] / n * one * .7], way, one, [away[0] / l * .7 + way[0] * .4, .25 + .8 * f, away[2] / l * .7 + way[2] * .4], .35 + .65 * f, r(), tile, r);
    const ends = corners(s).map(c => c[1]), least = Math.min(...ends); s.at[1] += Math.max(0, low - least); s.at[1] -= Math.max(0, Math.max(...ends) + Math.max(0, low - least) - high); out.push(s);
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
    const wide = t.crown_m / 2, high = t.height, half = t.trunk_m / 2, first = Math.min(...mine.map(c => c[2])), bottom = Math.min(first, high * .45), top = t.conifer ? high * .93 : bottom + (high - bottom) * .5, lean = y => [0, y, 0], paint = [1.4, 1.3, 1.22], begin = wood.position.length;
    if (own) trunk(wood, half, high, top, lean, paint, !looks[3]);
    const stem = wood.position.length, leads = apart(leaves, t.conifer ? 12 : Math.min(9, 3 + Math.round(mine.length / 14)), [0, bottom, 0]), groups = leads.map(() => []); for (const s of leaves) groups[closest(leads, s)].push(s);
    const twigs = limbs(wood, groups, { conifer: t.conifer, evergreen: t.evergreen, half: own ? half : Math.min(.07, half * .4), high, low: bottom, top, wide, lean, tint: paint, smooth: own && looks[3] }, r);
    for (let i = begin; i < wood.position.length; i += 3) { const p = wood.position; if (i >= stem && (!own || Math.hypot(p[i], p[i + 2]) > .45)) p[i + 1] = Math.max(p[i + 1], up(p[i] + foot[0], p[i + 2] + foot[2]) - foot[1] + 2.1); for (let q = 0; q < 3; q++) p[i + q] += foot[q]; } // no limb lower than the lowest leaves
    for (const s of [...leaves, ...twigs]) s.at = s.at.map((v, q) => v + foot[q]);
    (t.evergreen ? green : summer).push(...leaves); winter.push(...twigs);
  }
  // Low plants: a dark body a little inside the measured height, leaves over it. Lines of unknown kind: plain panels.
  const rows = [], panels = [], core = [], owners = [], at = new Map(), key = (x, z) => Math.floor(x * 2 + 1e-3) * 4096 + Math.floor(z * 2 + 1e-3), plants = new Map();
  for (let i = 0; i < arrays.low.length; i += 6) { const c = arrays.low.subarray(i, i + 6); if (c[4]) panels.push(c); else { rows.push(c); at.set(key(c[0], c[1]), c); } }
  const r = random(77), near = (x, z, reach) => { const all = []; for (let a = .25 - reach; a < reach; a += .5) for (let b = .25 - reach; b < reach; b += .5) { const c = at.get(key(x + a, z + b)); if (c) all.push(c[2] + up(c[0], c[1]) - up(x, z)); } return all; };
  const height = (x, z) => { const four = near(x, z, .5), wider = near(x, z, 1); return Math.min(Math.min(...four) * .9, wider.reduce((s, v) => s + v, 0) / wider.length * .72) * (four.length === 4 ? 1 : .7); }; // of the body at a corner of cells: smooth, and under the lowest cell there
  // The body keeps .17 m away from the edge of the plant, so that leaves hide it
  const pull = (x, z, k) => { let sum = 0; for (const a of [-.25, .25]) for (const b of [-.25, .25]) if (at.has(key(x + a, z + b))) sum += Math.sign(k ? b : a); return Math.sign(sum) * .17; };
  for (const c of rows) {
    const [x, z, h, k] = c; if (!plants.has(k)) plants.set(k, { kind: 'low plant', x, z, evergreen: true, looks: KINDS[(k * 7 + 3) % 4], height_from: 'LiDAR', crown_from: 'LiDAR' });
    const t = plants.get(k), y = up(x, z), sides = [[1, 0], [-1, 0], [0, 1], [0, -1]].filter(([a, b]) => !at.has(key(x + a * .5, z + b * .5))), body = Math.min(h * .72, height(x - .25, z - .25), height(x + .25, z + .25));
    // A spray stays under the measured height and at most .3 m past its cell
    const leaf = (from, way, size) => { const s = spray(from, way, size, add(way, [0, .35, 0]), .55 + .45 * Math.min(1, from[1] / h), r(), t.looks[0], r), ends = corners(s), top = Math.max(...ends.map(c => c[1])); s.at[1] -= Math.max(0, top - h); for (const [q, v] of [[0, x], [2, z]]) s.at[q] -= Math.max(0, Math.max(...ends.map(c => c[q])) - v - .55) + Math.min(0, Math.min(...ends.map(c => c[q])) - v + .55); if (s.at[1] < 0) return; s.at[1] += y; s.tree = t; s.cell = c; low.push(s); };
    const many = n => Math.max(1, Math.round(n * part + r() - .5)), size = () => Math.min(.5, .24 + h * .16) * (.8 + .4 * r());
    for (let n = many(5); n--;) { const a = r() * 6.2832; leaf([x + (r() - .5) * .42, body * (.8 + .25 * r()), z + (r() - .5) * .42], unit([Math.cos(a) * .8, .25 + .9 * r(), Math.sin(a) * .8]), size()); }
    for (const [a, b] of sides) for (let n = many(1.5 + 3.2 * h); n--;) { const c = (r() - .5) * .5, e = (r() - .5) * 1.1; leaf([x + a * .06 + b * c, body * (.02 + .95 * r()), z + b * .06 + a * c], unit([a + b * e, .1 + .5 * r(), b + a * e]), Math.min(.3, size())); }
    const colour = t.looks[1].map(v => v * 1.1), place = (a, b, top) => { // a corner of the body: where, which way it faces, its colour
      const u = x + a, w = z + b, [dx, dz] = [pull(u, w, 0), pull(u, w, 1)], l = Math.hypot(dx, .17, dz); core.push([u + dx * (top ? 1 : .6), top ? up(u, w) + height(u, w) : up(u + dx * .6, w + dz * .6) - .1, w + dz * (top ? 1 : .6)], [-dx / l, (top ? .17 : .05) / l, -dz / l], [(u + w * .35) / .8, (top ? h * .66 : 0) / .8 + w / .8], colour); owners.push(t);
    };
    const p = [[-.25, -.25], [.25, -.25], [.25, .25], [-.25, .25]], face = list => list.forEach(([k, top]) => place(...p[k], top)); face([[0, 1], [2, 1], [1, 1], [0, 1], [3, 1], [2, 1]]);
    for (const [a, b] of sides) { const [u, v] = a ? a > 0 ? [1, 2] : [3, 0] : b > 0 ? [2, 3] : [0, 1]; face([[u, 1], [v, 1], [u, 0], [v, 1], [v, 0], [u, 0]]); }
  }
  return { green, summer, winter, low, wood, core, owners, panels };
}

export function greenery(world) {
  const { THREE, scene, mid, state, meta, phone, random, up, snowy, redraw, renderer } = world, { bark, body, empty, put, stems } = foliage(world);
  const tiles = [...Array(9).keys()].map(k => `low${k}`), names = ['green', 'summer', 'winter', ...tiles], parts = Object.fromEntries(names.map(k => [k, empty()])), sprays = Object.fromEntries(names.map(k => [k, []]));
  // Low plants lie in nine squares: one out of view is not drawn, and a far one draws only the sprays that the shader keeps
  const size = (meta.block[2] - meta.block[0]) / 3, square = (x, z) => Math.min(2, Math.max(0, Math.floor((x - meta.block[0]) / size))) + 3 * Math.min(2, Math.max(0, Math.floor((z - meta.block[1]) / size))), all = k => { parts[k].count = sprays[k].length; };
  for (const k of tiles) { const mesh = parts[k]; mesh.frustumCulled = true; mesh.onBeforeRender = (_, __, camera) => { const b = mesh.boundingSphere; if (b) mesh.count = Math.ceil(sprays[k].length * Math.min(1, share(Math.max(0, camera.position.distanceTo(b.center) - b.radius)) + .01)); }; mesh.onAfterRender = mesh.onBeforeShadow = () => all(k); }
  const solid = (material, g = new THREE.BufferGeometry()) => { const m = new THREE.Mesh(g, material); m.castShadow = m.receiveShadow = true; m.visible = false; scene.add(m); return m; };
  const wood = solid(bark), core = solid(body), lines = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, .5, 0), new THREE.MeshStandardMaterial({ roughness: .9 }), 1); lines.count = 0; lines.castShadow = lines.receiveShadow = true; lines.frustumCulled = false; scene.add(lines);
  const unknown = { kind: 'low thing of unknown kind', height_from: 'LiDAR', crown_from: 'LiDAR' }, ready = () => wood.geometry.attributes.position;
  const natural = (c, t, i, s) => s ? tint(c, t, s, i, snowy()) : c.set('#8f887c').multiplyScalar(.85 + .3 * ((i * 7919 % 97) / 97));
  let by = natural, asked = false, body0 = [], owners = []; // the body's own colours, and whose they are
  const paint = how => { by = how; if (!ready()) return; const c = new THREE.Color(); for (const k in parts) { sprays[k].forEach((s, i) => { c.set('#ffffff'); by(c, s.tree, i, s); parts[k].setColorAt(i, c); }); parts[k].instanceColor.needsUpdate = true; } const paints = core.geometry.attributes.color; owners.forEach((t, i) => { if (by === natural) c.fromArray(body0[i]); else by(c.set('#ffffff'), t, i); paints.setXYZ(i, c.r, c.g, c.b); }); paints.needsUpdate = true;
    for (let i = 0; i < lines.count; i++) { by(c.set('#ffffff'), unknown, i); lines.setColorAt(i, c); } if (lines.count) lines.instanceColor.needsUpdate = true; };
  const show = () => { const on = state.detail === 'high' && !!ready(); for (const k of tiles) parts[k].visible = on; parts.green.visible = wood.visible = core.visible = lines.visible = on; parts.summer.visible = on && !snowy(); parts.winter.visible = on && snowy(); };
  function build(file) {
    const made = grown(file, meta.trees, up, random, phone ? .4 : 1), shift = [-mid[0], 0, -mid[1]];
    for (const k of tiles) made[k] = []; for (const s of made.low) made[`low${square(s.at[0], s.at[2])}`].push(s); for (const k of tiles) made[k].sort((a, b) => a.rank - b.rank);
    for (const k of names) { sprays[k] = made[k]; for (const s of made[k]) s.at = s.at.map((v, q) => v + shift[q]); put(parts[k], made[k]); if (tiles.includes(k)) parts[k].computeBoundingSphere(); }
    const g = new THREE.BufferGeometry(); ['position', 'normal', 'uv', 'color'].forEach((name, k) => g.setAttribute(name, new THREE.Float32BufferAttribute(made.core.filter((_, i) => i % 4 === k).flat(), k === 2 ? 2 : 3)));
    body0 = made.core.filter((_, i) => i % 4 === 3); owners = made.owners; wood.geometry = stems(made.wood).translate(...shift); core.geometry = g.translate(...shift);
    const o = new THREE.Object3D(), n = made.panels.length; lines.instanceMatrix = new THREE.InstancedBufferAttribute(new Float32Array(n * 16), 16); lines.instanceColor = null; lines.count = n;
    made.panels.forEach(([x, z, h, , , turn], i) => { const y = up(x, z); o.position.set(x - mid[0], y - .1, z - mid[1]); o.rotation.set(0, -turn, 0); o.scale.set(.62, h + .1, .07); o.updateMatrix(); lines.setMatrixAt(i, o.matrix); });
    paint(by); show(); renderer.shadowMap.needsUpdate = true; redraw();
  }
  const dress = () => { if (!asked && state.detail === 'high') { asked = true; world.detail('greenery').then(build, () => { asked = false; }); } show(); if (by === natural) paint(natural); };
  return { dress, paint, natural, pickable: [...Object.values(parts), wood, core, lines].map(m => [m, 'tree']) };
}
