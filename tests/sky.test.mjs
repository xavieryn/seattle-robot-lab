// The sun, the moon, the weather and the puddles, without a page:  node --test tests/sky.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { aims, daylight, illuminance, moon, past2000, scatter, sun, zone } from '../web/sun.js';
import { BUILD, DRYING, FIXED, course, pools, snowfall, weatherAt } from '../web/weather.js';
import { senses } from '../web/sky.js';
import { defaults } from '../web/state.js';

const CITY = { lat: 47.61, lon: -122.33 }, RAD = Math.PI / 180;
// NASA JPL Horizons (ssd.jpl.nasa.gov/api/horizons.api, asked 2026-12-31): apparent azimuth and height without air,
// seen from the middle of Seattle; then the lit share of the moon in percent. Local date and hour first.
const HORIZONS = [
  ['01-15', 12 + 20 / 60, 180.292, 21.384, 212.113, 6.391, 8.70],
  ['01-31', 23, 323.835, -55.055, 153.188, 62.018, 99.45],
  ['03-19', 19, 266.739, 2.685, 263.836, 15.191, 1.26],
  ['04-10', 8, 93.640, 14.295, 183.249, 16.961, 46.21],
  ['06-21', 13 + 10 / 60, 179.321, 65.825, 92.474, -1.406, 50.12],
  ['06-29', 1, 356.890, -19.115, 184.294, 13.521, 99.38],
  ['07-15', 15.5, 237.686, 52.370, 201.232, 58.201, 3.42],
  ['08-27', 21.5, 303.207, -14.777, 122.995, 14.311, 100.00],
  ['10-31', 7.75, 109.102, -1.975, 228.751, 59.297, 64.22],
  ['12-21', 15, 219.407, 9.083, 63.086, 8.696, 93.53],
];
const toward = (azimuth, height) => [Math.sin(azimuth * RAD) * Math.cos(height * RAD), Math.sin(height * RAD), -Math.cos(azimuth * RAD) * Math.cos(height * RAD)];
const apart = (a, b) => Math.acos(Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2])) / RAD;

test('the sun stands where NASA says, within a tenth of a degree, in both halves of the year', () => {
  for (const [date, hour, azimuth, height] of HORIZONS) { const off = apart(sun(date, hour, CITY).direction, toward(azimuth, height)); assert.ok(off < .1, `${date} ${hour}: ${off.toFixed(3)} degrees off`); }
});
test('the moon stands within a degree of NASA, and is lit as much within two points', () => {
  for (const [date, hour, , , azimuth, height, lit] of HORIZONS) { const m = moon(date, hour, CITY), off = apart(m.direction, toward(azimuth, height)); assert.ok(off < 1, `${date} ${hour}: ${off.toFixed(2)} degrees off`); assert.ok(Math.abs(m.lit * 100 - lit) < 2, `${date}: lit ${m.lit}`); }
});
test('over the block it is the sun of the export: seattle/export.py, 15 July 15:30 and 15 January 12:20', () => {
  for (const [date, hour, was] of [['07-15', 15.5, [-.5156568, .7920426, .3267515]], ['01-15', 12 + 20 / 60, [-.0043113, .3643578, .931249]]]) assert.ok(apart(sun(date, hour).direction, was) < .05);
});
test('summer time runs from the second Sunday of March to the first Sunday of November', () => {
  assert.deepEqual([zone('03-08', 1.9), zone('03-08', 2), zone('11-01', 1.9), zone('11-01', 2), zone('07-04', 0), zone('12-31', 23)], [-8, -7, -7, -8, -7, -8]);
  assert.equal(past2000('01-01', 4), 9497); // 26 years with 7 leap days
});
test('sunrise and sunset are those of the almanac within two minutes', () => { // US Naval Observatory, aa.usno.navy.mil/api/rstt/oneday for the middle of Seattle, asked 2026-12-31
  const clock = (h, m) => h + m / 60;
  for (const [date, rise, set] of [['06-21', clock(5, 12), clock(21, 11)], ['01-15', clock(7, 53), clock(16, 45)], ['12-21', clock(7, 55), clock(16, 20)]]) { const d = daylight(date); assert.ok(Math.abs(d.rise - rise) < 2 / 60 && Math.abs(d.set - set) < 2 / 60, `${date}: ${d.rise} to ${d.set}`); }
});
test('the light of the sun fades smoothly to nothing as it sets, and reddens', () => {
  let last = illuminance(90); for (let h = 89.5; h > -3; h -= .5) { const now = illuminance(h); for (let c = 0; c < 3; c++) assert.ok(now[c] <= last[c] + 1e-9); last = now; }
  assert.deepEqual(illuminance(-2), [0, 0, 0]); const noon = illuminance(60), late = illuminance(3); assert.ok(late[0] / late[2] > 3 * noon[0] / noon[2]);
});
test('the sky is blue at noon, red where the sun went down, and black long after', () => {
  const noon = scatter([0, 1, 0], [.5, .866, 0]), dusk = scatter([.995, .0998, 0], [.9998, .0175, 0]), night = scatter([0, 1, 0], [.5, -.866, 0]);
  assert.ok(noon[2] > 1.5 * noon[0]); assert.ok(dusk[0] > 1.5 * dusk[2]); assert.ok(Math.max(...night) < 1e-6);
});
test('the shadow map covers the whole block whatever the height of the sun', () => {
  for (const height of [1, 5, 21, 45, 66, 89]) for (const azimuth of [90, 133, 180, 268]) {
    const d = toward(azimuth, height), box = aims(d, 86, -4, 60); // half width, lowest, highest
    for (const x of [-86, 86]) for (const z of [-86, 86]) for (const y of [-4, 60]) { const q = box.see([x, y, z]); assert.ok(q[0] >= box.left - 1e-6 && q[0] <= box.right + 1e-6 && q[1] >= box.bottom - 1e-6 && q[1] <= box.top + 1e-6 && q[2] >= box.near - 1e-6 && q[2] <= box.far + 1e-6); }
  }
});

const s = more => ({ ...defaults(), ...more });
test('a fixed weather is settled from the first second', () => {
  for (const weather of ['clear', 'overcast', 'rain', 'fog', 'snowfall']) { const a = weatherAt(s({ weather }), 0), b = weatherAt(s({ weather }), 5e4); assert.deepEqual(a, b); assert.deepEqual(a, FIXED[weather]); }
  assert.ok(FIXED.rain.wet === 1 && FIXED.clear.wet === 0 && FIXED.snowfall.snow > 0 && FIXED.snowfall.rain === 0);
});
test('changing weather replays the same from the same seed and start, in any order, and differs for another seed', () => {
  const a = s({ changingWeather: true, seed: 3 }), at = Array.from({ length: 300 }, (_, k) => k * 977), there = at.map(t => weatherAt(a, t)), back = [...at].reverse().map(t => weatherAt(a, t)).reverse();
  assert.deepEqual(there, back); assert.notDeepEqual(there, at.map(t => weatherAt(s({ changingWeather: true, seed: 4 }), t)));
});
test('changing weather goes clear, clouding, rain, clearing, without jumps', () => {
  const a = s({ changingWeather: true, seed: 1 }), names = []; let last = weatherAt(a, 0); assert.equal(last.name, 'clear');
  for (let t = 10; t < 3e5; t += 10) { const w = weatherAt(a, t); if (w.name !== last.name) names.push(w.name); for (const k of ['cloud', 'rain', 'snow', 'fog', 'wet', 'pool']) assert.ok(Math.abs(w[k] - last[k]) < .06 && w[k] >= 0 && w[k] <= 1, `${k} jumps at ${t}`); if (w.rain > .05) assert.ok(w.cloud > .9); last = w; }
  assert.ok(names.length > 8); names.forEach((n, k) => assert.equal(n, ['clouding', 'rain', 'clearing', 'clear'][k % 4]));
});
test('pavement gets wet in rain and is dry a while after it, puddles last longer', () => {
  const a = s({ changingWeather: true, seed: 1 }), c = course(a.seed, 0), stop = c.end[2]; assert.equal(weatherAt(a, stop).wet, 1);
  assert.ok(weatherAt(a, stop + DRYING.wet * .5).wet > .2); assert.equal(weatherAt(a, stop + DRYING.wet * 1.01).wet, 0); assert.ok(weatherAt(a, stop + DRYING.wet * 1.01).pool > 0);
});
test('in winter the same weather brings snow, which builds up and never shrinks here', () => {
  const a = s({ changingWeather: true, season: 'winter', seed: 1 }); let last = 0, most = 0, was = 0;
  for (let t = 0; t < 3e5; t += 60) { const w = weatherAt(a, t), lies = snowfall(t, a); assert.equal(w.rain + w.wet + w.pool, 0); assert.ok(lies >= last && lies <= 1); assert.ok(lies - last <= 60 / BUILD + 1e-9); if (lies > last) assert.ok(w.snow + was > 0); last = lies; was = w.snow; most = Math.max(most, w.snow); }
  assert.ok(most > .9 && last === 1); assert.equal(snowfall(0, a), 0); assert.equal(snowfall(0, s({ season: 'winter' })), 1, 'with fixed weather the depth setting lies there already');
});
test('water stands in hollows up to their rim, and nowhere on a slope', () => {
  const n = 64, bowl = new Uint16Array(n * n), hill = new Uint16Array(n * n); for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { hill[i * n + j] = 100 + 3 * i; bowl[i * n + j] = 200 - 20 * Math.max(0, 1 - Math.hypot(i - 30, j - 30) / 10) + (j > 34 && i === 30 ? -5 : 0); }
  const flat = pools(hill, n), deep = pools(bowl, n); assert.equal(Math.max(...flat), 0); // the gap in the rim lets water out at 195
  const at = (i, j) => deep[i * n + j]; assert.equal(at(30, 30), 195 - bowl[30 * n + 30]); assert.equal(at(5, 5), 0); assert.ok(deep.every((d, k) => d === 0 || bowl[k] + d <= 200));
});
test('what weather does to the robot is not modelled yet, and it says so', () => {
  const day = senses(s({})); assert.equal(day.modelled, false); for (const more of [{ weather: 'fog' }, { hour: 1 }, { weather: 'rain', hour: 22 }]) assert.deepEqual(senses(s(more)), day);
  for (const k of ['people_m', 'cars_m', 'curbs_m', 'height_noise_m', 'missed', 'false_alarms']) assert.ok(k in day);
});
