// Links, undo and ready-made scenes, without a page:  node --test tests/session.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { defaults, get, put } from '../web/state.js';
import { ALLOWED, PRESETS, decode, encode, history, paths, season } from '../web/session.js';

const change = (s, changes) => { for (const [k, v] of Object.entries(changes)) put(s, k, v); return s; };

test('every setting has allowed values, and the first values are allowed', () => {
  const s = defaults(); assert.deepEqual(paths(s).sort(), Object.keys(ALLOWED).sort());
  for (const k of paths(s)) assert.ok(ALLOWED[k](get(s, k)), k);
});
test('a link brings every setting back', () => {
  assert.equal(encode(defaults()), '');
  const s = change(defaults(), { season: 'winter', date: '01-15', hour: 17.25, weather: 'fog', snowDepth: .05, 'robot.climb': .1, changingWeather: true, seed: 12, 'placed.start': [100.25, 50.5], 'placed.goal': [180, 120], 'placed.obstacles': [[101, 50], [140.55, 88.2]] });
  const back = change(defaults(), decode('#' + encode(s)).changes); assert.deepEqual(back, s);
});
test('a link with a wrong name or value changes nothing else', () => {
  const { changes, refused } = decode('#v=1&snowDepth=5&season=winter&hour=abc&__proto__=1&camera=fly&placed.start=1,x&robot.climb=0.1&seed=1.5&date=13-40');
  assert.deepEqual(changes, { season: 'winter', 'robot.climb': .1 }); assert.deepEqual(refused.sort(), ['__proto__', 'camera', 'date', 'hour', 'placed.start', 'seed', 'snowDepth'].sort());
  assert.deepEqual(decode('').changes, {}); assert.ok(decode('#v=2&season=winter').refused.includes('v'));
});
test('undo and redo take back one change at a time, and only what it changed', () => {
  const s = defaults(), h = history(), act = c => { h.push(Object.fromEntries(Object.keys(c).map(k => [k, get(s, k)])), c); change(s, c); };
  act({ season: 'winter', date: '01-15' }); act({ snowDepth: .05 }); s.hour = 20; // the clock ran on
  change(s, h.undo()); assert.deepEqual([s.snowDepth, s.season, s.hour], [.02, 'winter', 20]);
  change(s, h.undo()); assert.equal(s.season, 'summer'); assert.equal(h.undo(), null);
  change(s, h.redo()); assert.equal(s.date, '01-15'); act({ seed: 4 }); assert.equal(h.redo(), null);
  act({ seed: 4 }); change(s, h.undo()); assert.equal(s.seed, 83); // a change to the same value is no change
});
test('undo brings back places, even after the list was changed', () => {
  const s = defaults(), h = history(), list = [[1, 2]]; h.push({ 'placed.obstacles': s.placed.obstacles }, { 'placed.obstacles': list }); s.placed.obstacles = list; list.push([3, 4]);
  change(s, h.undo()); assert.deepEqual(s.placed.obstacles, []); change(s, h.redo()); assert.deepEqual(s.placed.obstacles, [[1, 2]]);
});
test('ready-made scenes use allowed values only', () => {
  assert.ok(Object.keys(PRESETS).length >= 5); for (const [name, c] of Object.entries(PRESETS)) for (const [k, v] of Object.entries(c)) assert.ok(ALLOWED[k]?.(v), `${name}: ${k}`);
});
test('a season brings its own day', () => { assert.deepEqual(season('winter'), { season: 'winter', date: '01-15' }); assert.deepEqual(season('summer'), { season: 'summer', date: '06-21' }); });

test('what is not a setting travels with the link, and bad parts are refused', () => {
  const s = defaults(); s.changingWeather = true; const { changes, now, refused } = decode('#' + encode(s, { time: 28800, view: [1.234, 2, 3, 4] }));
  assert.deepEqual([changes, now, refused], [{ changingWeather: true }, { time: 28800, view: [1.23, 2, 3, 4] }, []]);
  for (const bad of ['a=%', 'hour=%E0%A4%A', 'view=1,2', 'view=1,2,3,x', 'view=1,2,3,99999', 'time=-1', 'time=']) assert.equal(decode('#' + bad).refused.length, 1, bad);
});
