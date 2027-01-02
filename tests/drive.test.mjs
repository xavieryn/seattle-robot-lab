// The light simulator of the page against seattle/env.py, its eyes against sight.py, its map against drive.py:  node --test tests/drive.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SIGHT, around, beside, between, brain, chart, clearance, climbs, follower, fresh, heading, hits, learned, long, move, pose, referee, route, sensing, sight, turned, under, weatherName, unasked } from '../web/drive.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..'), near = (a, b, far, what = '') => assert.ok(Math.abs(a - b) <= far, `${what} ${a} is not ${b}`);
const python = JSON.parse(execFileSync('uv', ['run', 'python', '-c', `
import json, sys
import numpy as np
sys.path.insert(0, "tests")
from test_replay import town
from seattle import drive, env, replay, robot, sight
see = [dict(weather=w, dark=d, lowSun=s, lit=l, kind=c, out=sight.sight(w, d, s, l, c)) for w in sight.WEATHER for d in (0, .1, .15, .5, .7, 1) for s in (False, True) for l in (False, True) for c in sight.CASES]
ground = dict(east=.05, south=-.08, step=.1, wall=3.525, grip=.5, drag=.05)
g, rows = env.made_up(**ground), []
env.RAY_NOISE = 0
for turn, way, eyes in [(0, [[2, 2], [2.5, 2.5], [2.5, 30]], [1, 5, 0, 0]), (2.5, [[2, 2], [.5, .5]], [.4, 1, 0, 0]), (-1.2, [[0, 2], [2, 2.1], [2, 3], [3, 3]], [1, 2, 0, 0])]:
    q = env.still(2.0, 2.0, turn, g)
    q[env.EAST], q[env.SPUN] = .4, .3
    line, o = env.route(way), np.zeros(env.SENSES, np.float32)
    at = env.advance(line, len(line), 0, 0.0, 2.0, 2.0)
    c, s = np.cos(turn), np.sin(turn)
    env.sense(g, 2.0, 2.0, turn, .4 * c, .3, .9, -.4, .2, q[env.PITCH], q[env.ROLL], line, len(line), *at, False, np.array(eyes, float), o)
    rows.append(dict(turn=turn, way=way, eyes=eyes, pitch=q[env.PITCH], roll=q[env.ROLL], out=o.tolist()))
t, blocked = town()
m = drive.Map(t, blocked)
way = m.route((1.0, 7.0), (18.0, 5.5))
size = dict(length=robot.LENGTH, width=robot.WIDTH, wheel=robot.WHEEL, axles=robot.AXLES, track=robot.TRACK, empty=robot.EMPTY, faster=drive.FASTER, slower=drive.SLOWER, turning=drive.TURNING, speeds=drive.SPEEDS, spin=drive.SPIN, goal=drive.GOAL, look=drive.LOOK, legal=drive.LEGAL, off=drive.OFF)
print(json.dumps(dict(see=see, size=size, ground=ground, rows=rows, where=replay.where(t, blocked).ravel().tolist(), edge=m.edge.tolist(), way=way.tolist(), length=drive.length(way), ends=drive.ENDS)))
`], { cwd: root, maxBuffer: 1e8 })), size = python.size;

// The grounds of env.made_up()
function madeUp({ east = 0, south = 0, step = 0, at = 2.525, grip = .8, drag = 0, ice_from = 99, ice = .1, wall = 99 }, n = 81) {
  const x = j => (j + .5) * .05, high = between((i, j) => east * x(j) + south * x(i) + step * Math.min(1, Math.max(0, (x(j) - at) / .05)), n, .025, .025, .05), cell = v => Math.min(n - 1, Math.max(0, Math.floor(v / .05)));
  return { ride: high, top: high, grip: q => x(cell(q)) >= ice_from ? ice : grip, drag: () => drag, clear: between((i, j) => Math.max(wall - x(j), 0), n, .025, .025, .05) };
}
const KEYS = ['x', 'z', 'turn', 'east', 'south', 'spun', 'asked', 'askedTurn'];

test('a move ends where the one in Python does', () => {
  const rows = JSON.parse(readFileSync(join(root, 'tests/fixtures/light_moves.json'), 'utf8')); assert.ok(rows.length >= 30 && rows.some(r => r.hit) && rows.some(r => r.slid > .1));
  rows.forEach((r, k) => {
    const s = fresh(0, 0, 0); KEYS.forEach((n, i) => { s[n] = r.before[i]; }); const hit = move(s, ...r.command, madeUp(r.ground), size);
    assert.equal(hit, r.hit, `row ${k}`); KEYS.forEach((n, i) => near(s[n], r.after[i], 1e-5, `row ${k} ${n}`)); for (const n of ['rolled', 'pitch', 'roll', 'slid']) near(s[n], r[n], 1e-5, `row ${k} ${n}`);
  });
});
test('it climbs as steep as its grip less the drag, and no steeper', () => {
  for (const [grip, drag] of [[.25, .1], [.4, 0], [.1, 0]]) for (const [off, yes] of [[-.03, true], [.03, false]]) {
    const land = { ...madeUp({ grip, drag }), ride: x => (grip - drag + off) * x }, s = fresh(0, 2, 0); for (let k = 0; k < 40; k++) move(s, 1.5, 0, land, size); assert.equal(s.x > .5, yes, `grip ${grip}, drag ${drag}, ${off}: ${s.x}`);
  }
});
test('a load makes it slower to start and changes no grip', () => {
  const go = load => { const s = fresh(1, 2, 0); move(s, 1.5, 0, madeUp({}), size, load); return s.x; }; assert.ok(go(10) < go(0) && go(0) - go(10) < .01); near(climbs(.25), .08, 1e-9); near(climbs(.8), .14, 1e-9);
});
test('the distance to what blocks is that of every blocked cell tried in turn', () => {
  const n = 300, walls = [[40, 50], [127, 128], [200, 131], [299, 0], [210, 131]], is = new Set(walls.map(([i, j]) => i * n + j)), far = clearance((i, j) => is.has(i * n + j), n, .05);
  for (let k = 0; k < 4000; k++) { const i = k * 7919 % n, j = k * 104729 % n; near(far(i, j), Math.min(2.5, ...walls.map(([a, b]) => Math.hypot(a - i, b - j) * .05)), 1e-5, `${i} ${j}`); }
});
test('it sees as far as sight.py says, in every weather, light and case', () => {
  const table = JSON.parse(readFileSync(join(root, 'seattle/sight.json'), 'utf8')); assert.equal(python.see.length, 5 * 6 * 2 * 2 * 3); assert.equal(SIGHT.table, null);
  for (const { out, ...how } of python.see) { const s = sight(table, how); assert.deepEqual([s.person, s.car, s.curb, s.noise, s.missed, s.falseAlarms, s.lidar, s.names], out, JSON.stringify(how)); }
});
test('changing weather has one of the five names', () => {
  const name = (air, changingWeather = true) => weatherName({ weather: 'fog', changingWeather }, { rain: 0, snow: 0, fog: 0, cloud: 0, ...air });
  assert.deepEqual([name({}), name({ cloud: 1 }), name({ cloud: 1, rain: .5 }), name({ cloud: 1, snow: .5 }), name({ rain: 1 }, false)], ['clear', 'overcast', 'rain', 'snowfall', 'fog']);
});
test('it senses what a robot in Python senses', () => {
  for (const r of python.rows) {
    const s = Object.assign(fresh(2, 2, r.turn), { east: .4, spun: .3, rolled: .2, pitch: r.pitch, roll: r.roll, said: [.9, -.4] }), o = sensing(r.way, madeUp(python.ground), size, { lidar: r.eyes[0], curb: r.eyes[1], noise: r.eyes[2], missed: r.eyes[3] }, () => 0)(s);
    assert.equal(o.length, r.out.length); o.forEach((v, k) => near(v, r.out[k], 1e-4, `turn ${r.turn}, number ${k}`));
  }
});
test('a brain is three layers, and its command stays within what the robot may do', () => {
  const think = brain(Float32Array.from([1, 2, -1, .5, .1, -.2, /**/ 1, 0, 0, 1, 0, 0, /**/ 3, 0, 0, 9, .25, 0]), [2, 2, 2, 2]), a = Math.tanh(Math.tanh(1 * .3 + 2 * .2 + .1)), b = Math.tanh(Math.tanh(-1 * .3 + .5 * .2 - .2)), [v, w] = think([.3, .2]);
  near(v, Math.min(1, 3 * a + .25), 1e-6); near(w, Math.max(-1, 9 * b), 1e-6); assert.deepEqual(learned(() => [1, -1], () => [], size)({}), [1.5, -1.5]); assert.deepEqual(learned(() => [-1, 0], () => [], size)({}), [-.5, 0]);
});
const N = Math.sqrt(python.where.length), town = more => chart({ where: python.where, n: N, cell: .1, edge: python.edge, share: 50, wall: 255, ...more });
test('the way is as long as the one of drive.py and goes around the trunk', () => {
  const way = route(town(), [1, 7], [18, 5.5]); near(long(way), python.length, .15); assert.deepEqual(way.at(-1), [18, 5.5]); for (const [x, z] of way) assert.ok(Math.hypot(x - 10.025, z - 6.525) > .3, `${x} ${z}`);
  assert.ok(Math.max(...way.map(p => Math.min(...python.way.map(q => Math.hypot(p[0] - q[0], p[1] - q[1]))))) < .5);
});
test('a crossing opens the road, a curb that is too high does not, and a box closes the way', () => {
  const line = { curb: .05, mapped: true, path: [[10, 5.3], [10, 1]] }, to = [10, 1.2], way = more => route(town(more), [3, 6], to); assert.equal(way({}), null);
  assert.ok(way({ crossings: [line] })); assert.equal(way({ crossings: [{ ...line, curb: .09 }] }), null); assert.ok(way({ crossings: [{ ...line, curb: .09 }], climb: .1 })); assert.equal(way({ crossings: [{ ...line, mapped: false }] }), null); assert.ok(way({ crossings: [{ ...line, mapped: false }], any: true }));
  assert.equal(route(town({ boxes: [[8, 5.5], [8, 6.3], [8, 7.2]] }), [3, 6], [16, 6]), null);
});
test('the follower arrives, and the referee sees how a trip ends', () => {
  const way = route(town(), [1, 7], [18, 5.5]), ends = (land, act = follower(way), tilt = 2) => { const s = fresh(1, 7, tilt), judge = referee(way, size); for (;;) { const end = judge.look(s, false); if (end) return [end, judge.seconds]; move(s, ...act(s), land, size); } };
  const [end, seconds] = ends(madeUp({}, 9)); assert.equal(end, 'arrived'); assert.ok(seconds > long(way) / 1.5 && seconds < long(way) / 1.5 + 12, `${seconds}`);
  const [stuck, after] = ends(madeUp({}, 9), () => [0, 0]); assert.equal(stuck, 'stuck'); near(after, 15, .41); assert.equal(ends(madeUp({}, 9), () => [0, 1])[0], 'stuck'); assert.equal(ends({ ...madeUp({}, 9), clear: x => Math.max(0, 5 - x) })[0], 'hit');
  const judge = referee(way, size); assert.equal(judge.look(fresh(3, 7, 0), true), 'left_path'); near(judge.limit, 60 + 2 * long(way), 1e-9); let k = 0, last = null; while (!last) last = judge.look(fresh(k++ % 2 * 3, 7, 0), false); assert.equal(last, 'late'); near(judge.seconds, judge.limit, .21);
});
test('a yard ends it after two seconds in a row, and a crash at the door is no arrival', () => {
  const way = route(town(), [1, 7], [18, 5.5]), judge = referee(way, size), at = (k, path) => judge.look(fresh(1 + k, 7, 0), false, path);
  for (let k = 0; k < 9; k++) assert.equal(at(k, false), null); assert.equal(at(9, true), null); for (let k = 0; k < 9; k++) assert.equal(at(k, false), null); assert.equal(at(9, false), 'left_path');
  const goal = way[way.length - 1]; assert.equal(referee(way, size).look(Object.assign(fresh(...goal, 0), { hit: true }), false), 'hit'); assert.equal(referee(way, size).look(fresh(...goal, 0), false), 'arrived');
});
test('a slide is never more than it moved', () => {
  for (const [along, across, rolled, out] of [[-.01, 0, 1.5, .01], [-1, 0, .5, 1], [1.5, 0, 1, .5], [0, .3, 0, .3], [.5, 0, 1.5, 0], [1.5, 0, -.5, 1.5]]) near(unasked(along, across, rolled), out, 1e-12);
});
test('a recorded path gives places between its rows, and turns the right way round', () => {
  const half = Math.SQRT1_2, path = Float32Array.from([0, 0, 1, 1, 0, 0, 0, /**/ 1, 2, 2, half, 0, 0, -half]), p = pose(path, .1); near(p.x, .5, 1e-6); near(p.z, 1, 1e-6); near(p.y, 1.5, 1e-6); near(heading(p.q), Math.PI / 4, 1e-6, 'east to south'); near(pose(path, 9).x, 1, 1e-6); near(p.v, Math.hypot(1, 2) * 5, 1e-5);
  const [x, y, z, w] = turned([half, 0, -half, 0]); near(y, 0, 1e-9); near(z, half, 1e-9, 'nose up in MuJoCo is nose up on the page'); near(w, half, 1e-9); near(x, 0, 1e-9);
  const back = Float32Array.from([0, 0, 0, 1, 0, 0, 0, /**/ 0, 0, 0, -1, 0, 0, 0]); near(pose(back, .1).q[0], 1, 1e-6, 'the same pose with the other sign');
});
test('it stands on the plane of its six wheels', () => {
  const u = under({ ride: (x, z) => .1 * x - .2 * z, grip: () => .5, drag: () => .1 }, 1, 2, .7, size); near(u.up, .1 * Math.cos(.7) - .2 * Math.sin(.7), 1e-9); near(u.over, -.1 * Math.sin(.7) - .2 * Math.cos(.7), 1e-9); near(u.high, -.3, 1e-9); for (const v of u.off) near(v, 0, 1e-9); near(around(7), 7 - 2 * Math.PI, 1e-9); near(beside([[[0, 0], [4, 0]]], 2, 3), 3, 1e-9); assert.equal(hits({ clear: () => 1 }, 0, 0, 0, size), false);
});
