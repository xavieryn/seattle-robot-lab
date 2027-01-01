// The buildings without a page:  node --test tests/buildings.test.mjs
// Needs the files that `uv run python -m seattle.export` writes.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import * as THREE from '../web/vendor/three/three.module.js';
import { buildings, lamp, lit } from '../web/buildings.js';
import { beyond, blocks, relief } from '../web/beyond.js';
import { defaults, random, unpack } from '../web/state.js';

const file = name => new Uint8Array(gunzipSync(readFileSync(new URL(`../web/data/${name}`, import.meta.url)))), meta = JSON.parse(readFileSync(new URL('../web/data/meta.json', import.meta.url)));
THREE.TextureLoader.prototype.load = () => new THREE.Texture(); // no pictures here

async function open(settings = {}, more = {}) {
  const [left, back, right, front] = meta.block, state = { ...defaults(), ...settings }; let asked = 0;
  const world = { THREE, scene: new THREE.Scene(), meta, state, renderer: { shadowMap: {} }, redraw() {}, random, colour: c => new THREE.Color(c), snowy: () => state.season === 'winter', lowest: meta.grid.lowest, mid: [(left + right) / 2, (back + front) / 2],
    sun: { dark: 0 }, wet: 0, detail: async name => { asked++; return unpack(file(name + '.gz'), meta.version); }, ...more };
  const part = buildings(world, file('buildings.bin.gz').subarray(0, -meta.version.length)), wait = () => new Promise(go => setTimeout(go, 20));
  part.dress(); await wait(); return { world, state, part, wait, asked: () => asked };
}
const shown = part => [part.mesh.material.visible, part.looks.visible];

test('most windows are dark by day and after one at night, and many are lit in the evening', () => {
  const r = random(5), all = Array.from({ length: 4000 }, () => lamp(r)), share = hour => all.filter(h => lit(h, hour)).length / all.length;
  assert.equal(share(13), 0); assert.ok(share(20.9) > .6 && share(20.9) < .85, `${share(20.9)}`); assert.ok(share(1.1) < .1 && share(1.1) > .01); assert.ok(share(4) < .1); assert.ok(share(7.3) > .1);
  assert.ok(new Set(all.map(h => h.join())).size > 2000);
});
test('the two settings draw different looks of one measured shape, and clicks hit that shape in both', async () => {
  const { state, part } = await open(), before = part.mesh.geometry.attributes.position.array.slice();
  assert.deepEqual(shown(part), [false, true]); assert.equal(part.mesh.visible, true);
  state.buildings = 'measured'; part.dress(); assert.deepEqual(shown(part), [true, false]); assert.equal(part.mesh.visible, true); assert.deepEqual(part.mesh.geometry.attributes.position.array, before);
  state.buildings = 'illustrative'; state.detail = 'low'; part.dress(); assert.deepEqual(shown(part), [true, false]);
});
test('the plain buildings ask for no detail', async () => { const { part, asked } = await open({ buildings: 'measured' }); assert.equal(asked(), 0); assert.deepEqual(shown(part), [true, false]); });
test('an overlay colours the measured shape, and the next dress puts the looks back', async () => {
  const { part } = await open(), red = new THREE.Color(1, 0, 0), q = part.mesh.geometry.attributes.color.array; part.tint([red, red, red]); assert.deepEqual(shown(part), [true, false]); assert.deepEqual([...q.subarray(0, 3)], [1, 0, 0]);
  part.dress(); assert.deepEqual(shown(part), [false, true]); assert.notDeepEqual([...q.subarray(0, 3)], [1, 0, 0]);
});
test('snow whitens the measured roofs that hold it, and only in winter', async () => {
  const { state, part } = await open({ buildings: 'measured' }), q = part.mesh.geometry.attributes.color.array, white = () => { let n = 0; for (let k = 0; k < q.length; k += 9) if (Math.abs(q[k] - .8) < 1e-3) n++; return n; }; assert.equal(white(), 0);
  state.season = 'winter'; part.dress(); const kinds = file('buildings.bin.gz').subarray(meta.solid.triangles * 18, meta.solid.triangles * 19); assert.equal(white(), kinds.filter(v => v & 4).length); assert.ok(white() > 1000);
});
test('the same building gets the same windows each time, in few shapes', async () => {
  const [a, b] = [await open(), await open()], list = p => p.looks.children.map(m => Object.values(m.geometry.attributes).map(q => [...q.array.subarray(0, 4000)]));
  assert.deepEqual(list(a.part), list(b.part)); assert.ok(a.part.looks.children.length <= 3);
});
test('the glass follows the sun, the hour and the clouds while the clock runs', async () => {
  const { world, state, part } = await open(), u = part.uniforms; world.weather = { cloud: .7 }; world.lamp = new THREE.Vector3(.6, .8, 0); world.sun.dark = .4; state.hour = 1; part.tick(); assert.equal(u.grey.value, .7); assert.equal(u.dark.value, .4); assert.equal(u.hour.value, 25); assert.deepEqual(u.toLamp.value.toArray(), [.6, .8, 0]);
});
test('walls know the height of the ground beside them', async () => {
  const n = 40, H = Uint16Array.from({ length: n * n }, (_, k) => 100 * (k % n) + 10 * (k / n | 0)), { part } = await open({}, { H, n, cell: .05, step: .002, x0: 70, z0: 3 }), t = part.uniforms.floorMap.value.image;
  assert.deepEqual([t.width, t.height], [10, 10]); assert.ok(Math.abs(THREE.DataUtils.fromHalfFloat(t.data[3 * 10 + 7]) - (100 * 30 + 10 * 14) * .002) < .01);
});

// What lies beyond the block
const flat = { low: [-500, -500], step: 5, n: 233, outer: 580, around: 100 }, square = [0, 0, 160, 160];
const areaOf = ({ spots, index }) => { let up = 0, all = 0; for (let k = 0; k < index.length; k += 3) { const [a, b, c] = [0, 1, 2].map(q => index[k + q] * 3), s = ((spots[b + 2] - spots[a + 2]) * (spots[c] - spots[a]) - (spots[b] - spots[a]) * (spots[c + 2] - spots[a + 2])) / 2; up += s; all += Math.abs(s); } return [up, all]; };
test('the ground around meets the edge of the block, leaves no hole and covers none of it', () => {
  const heights = new Float32Array(233 * 233).fill(70), edge = (x, z) => [8 + .01 * x + .02 * z, [1, 0, 0]], all = { ...flat, outer: 9999 }, made = relief(all, heights, { block: square, lowest: 64, edge }), { spots, tints } = made; let onEdge = 0;
  for (let k = 0; k < spots.length; k += 3) {
    const x = spots[k] + 80, z = spots[k + 2] + 80, off = Math.hypot(x - Math.min(160, Math.max(0, x)), z - Math.min(160, Math.max(0, z))); assert.ok(!(x > 1e-3 && x < 159.999 && z > 1e-3 && z < 159.999), `inside the block at ${x}, ${z}`);
    if (off < 1e-3) { onEdge++; assert.ok(Math.abs(spots[k + 1] - 8 - .01 * x - .02 * z) < 1e-3); assert.ok(Math.abs(tints[k / 3 * 4] - 1) < 1e-6); } if (off > 20) { assert.ok(Math.abs(spots[k + 1] - 6) < 1e-3); assert.equal(tints[k / 3 * 4 + 3], 0); }
  }
  const [up, whole] = areaOf(made), want = 1160 ** 2 - 160 ** 2; assert.ok(onEdge > 3000); assert.ok(Math.abs(up - want) < 1, `${up} of ${want}`); assert.ok(Math.abs(whole - want) < 1); // each spot once, all facing up
});
test('a box has walls that face out and a roof that faces up, whichever way its outline runs', () => {
  for (const ring of [[0, 0, 500, 0, 500, 300, 0, 300], [0, 300, 500, 300, 500, 0, 0, 0]]) {
    const { spots } = blocks({ low: [0, 0], unit: .02 }, { corners: [4], outlines: ring, levels: [3500, 4000] }, { mid: [5, 3], lowest: 64, triangulate: () => [[0, 1, 2], [0, 2, 3]] }); let roof = 0, walls = 0;
    for (let k = 0; k < spots.length; k += 9) { const [a, b, c] = [0, 3, 6].map(q => new THREE.Vector3(...spots.slice(k + q, k + q + 3))), way = b.clone().sub(a).cross(c.clone().sub(a)).normalize(), m = a.clone().add(b).add(c).divideScalar(3); if (Math.abs(way.y) > .9) { assert.ok(way.y > 0); assert.ok(Math.abs(m.y - 16) < 1e-6); roof++; } else { assert.ok(way.dot(m.setY(0)) > 0); walls++; } }
    assert.deepEqual([roof, walls], [2, 8]);
  }
});
async function around(settings = {}) {
  const grid = file('grid.bin.gz'), { n, x0, z0, lowest, step } = meta.grid, H = new Uint16Array(n * n), S = grid.subarray(2 * n * n, 3 * n * n); for (let i = 0; i < n; i++) for (let j = 0, v = 0, k = i * n; j < n; j++, k++) H[k] = v += grid[k] * 256 + grid[n * n + k];
  const { world, state } = await open(settings); let asked = 0, snow = 0; const old = [new THREE.Object3D(), new THREE.Object3D()], detail = world.detail;
  Object.assign(world, { H, S, n, x0, z0, lowest, step, cell: meta.cell, open: new Uint8Array(256), deep: () => .1, snowAt: () => state.season === 'winter' ? .1 : 0, detail: name => { if (name === 'beyond') asked++; return detail(name); } });
  const part = beyond(world, { instead: old }); part.dress(); await part.ready(); return { world, state, part, old, H, asked: () => asked };
}
test('low detail keeps the old look and asks for nothing; high detail replaces it', async () => {
  const { state, part, old, asked } = await around({ detail: 'low' }); assert.equal(asked(), 0); assert.equal(part.group.visible, false); assert.ok(old.every(q => q.visible));
  state.detail = 'high'; part.dress(); await part.ready(); assert.equal(asked(), 1); assert.equal(part.group.visible, true); assert.ok(old.every(q => !q.visible)); state.detail = 'low'; part.dress(); assert.equal(part.group.visible, false); assert.ok(old.every(q => q.visible));
});
test('what lies beyond cannot be clicked, changes no height, and its ground follows the snow', async () => {
  const { state, part, H } = await around(), before = H.slice(), land = () => part.group.children.find(c => c.renderOrder === 2).geometry.attributes.position, summer = land().array.slice(), ray = new THREE.Raycaster(new THREE.Vector3(200, 400, 0), new THREE.Vector3(0, -1, 0)); part.group.updateMatrixWorld(true);
  assert.equal(ray.intersectObject(part.group, true).length, 0); assert.ok(part.group.children.length <= 6); state.season = 'winter'; part.dress(); const winter = land().array; let least = 9, most = 0; for (let k = 1; k < winter.length; k += 3) { const d = winter[k] - summer[k]; least = Math.min(least, d); most = Math.max(most, d); }
  assert.ok(Math.abs(least - .1) < 1e-4 && Math.abs(most - .1) < 1e-4, `${least} to ${most}`); assert.deepEqual(H, before);
});
