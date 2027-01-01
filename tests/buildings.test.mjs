// The buildings without a page:  node --test tests/buildings.test.mjs
// Needs the files that `uv run python -m seattle.export` writes.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import * as THREE from '../web/vendor/three/three.module.js';
import { buildings, lamp, lit } from '../web/buildings.js';
import { defaults, random, unpack } from '../web/state.js';

const file = name => new Uint8Array(gunzipSync(readFileSync(new URL(`../web/data/${name}`, import.meta.url)))), meta = JSON.parse(readFileSync(new URL('../web/data/meta.json', import.meta.url)));
THREE.TextureLoader.prototype.load = () => new THREE.Texture(); // no pictures here

async function open(settings = {}) {
  const [left, back, right, front] = meta.block, state = { ...defaults(), ...settings }; let asked = 0;
  const world = { THREE, scene: new THREE.Scene(), meta, state, renderer: { shadowMap: {} }, redraw() {}, random, colour: c => new THREE.Color(c), snowy: () => state.season === 'winter', lowest: meta.grid.lowest, mid: [(left + right) / 2, (back + front) / 2],
    sun: { dark: 0 }, wet: 0, detail: async name => { asked++; return unpack(file(name + '.gz'), meta.version); } };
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
