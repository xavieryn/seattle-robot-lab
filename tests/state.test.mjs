// The settings and the clock, without a page:  node --test tests/state.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { advance, defaults, get, put, unpack } from '../web/state.js';

test('the clock moves the hour, and the date at midnight and at the end of a month', () => {
  for (const [date, hour, seconds, then, at] of [['06-21', 15.5, 1800, '06-21', 16], ['06-30', 23, 7200, '07-01', 1], ['12-31', 23.5, 3600, '01-01', .5], ['01-01', 0, -3600, '12-31', 23], ['02-28', 12, 86400, '03-01', 12]]) {
    const s = { ...defaults(), date, hour }; advance(s, seconds); assert.equal(s.date, then); assert.ok(Math.abs(s.hour - at) < 1e-9);
  }
});
test('many small steps are the same as one large one', () => {
  const a = defaults(), b = defaults(); for (let k = 0; k < 20000; k++) advance(a, 7.2); advance(b, 144000);
  assert.equal(a.date, b.date); assert.ok(Math.abs(a.hour - b.hour) < 1e-6);
});
test('a setting is found by its path, and a wrong name is refused', () => {
  const s = defaults(); put(s, 'robot.climb', .1); assert.equal(get(s, 'robot.climb'), .1); assert.throws(() => put(s, 'snow', 1)); assert.equal(defaults().robot.climb, .08);
});
test('a detail file gives its numbers back, and one of another export is refused', () => {
  const head = JSON.stringify({ facts: { a: 1 }, arrays: [{ name: 'k', type: 'u1', shape: [3] }, { name: 'v', type: 'f4', shape: [1, 2] }] }) + '\n';
  const file = Buffer.concat([Buffer.from(head), Buffer.from([10, 2, 3]), Buffer.from(new Float32Array([.5, -2]).buffer), Buffer.from('abcd')]), got = unpack(new Uint8Array(file), 'abcd');
  assert.deepEqual([got.facts.a, [...got.arrays.k], [...got.arrays.v], got.arrays.v.shape], [1, [10, 2, 3], [.5, -2], [1, 2]]); assert.throws(() => unpack(new Uint8Array(file), 'abce'));
});
