"""The light simulator that robots learn in, and what they sense. Adapted from Elm Street Lab (MIT, see NOTICE), robot/src/env.py.

Many robots at once, compiled with numba, far faster than MuJoCo. Every result we report is driven in MuJoCo instead (drive.py).
Lengths are metres from the corner of the season's grids, x to the east and z to the south; angles go from east to south.

One move (`move`, 0.2 s in 4 equal parts; web/drive.js does the same, and tests/fixtures/light_moves.json holds them together):
  1. the command changes no faster than in drive.py;
  2. grip, drag and slope are the mean under the six wheels; the slope pulls;
  3. each wheel carries a sixth of the weight and rubs against its own slip, so all together never push more than grip * 9.81:
     a robot that turns on a hill slips down it, as in MuJoCo, because its wheels have no grip left to hold it;
  4. a step higher than it can climb stops it; what is blocked is a hit.
Left out: the load, tipping over (practice ends where the ground leans too much, see TIPS), the snow under the belly (only where wheels sink more than 6 cm), and the weight that moves from wheel to wheel.
"""
from typing import NamedTuple

import numpy as np
from numba import njit
from scipy.ndimage import distance_transform_edt

from seattle import robot, seasons, sight
from seattle.drive import CREEP, FASTER, GOAL, LOOK, OFF, SLOWER, SPEEDS, SPIN, TURNING, WAITS
from seattle.ground import CELL, ROAD

G = 9.81
SUB, ROUNDS = 4, 12  # parts of a move, and rounds in which the wheels' rubbing is solved
AHEAD = np.repeat(robot.AXLES, 2)  # of each wheel, metres ahead of the middle and to its right
RIGHT = np.tile([-robot.TRACK, robot.TRACK], 3)
TWIST = 0.053  # m2, how hard it is to turn, for each kg of the robot
GIVE = robot.WHEEL**2 / robot.GAIN * robot.EMPTY  # m/s that a wheel turns slower for each m/s2 it pushes, if the others push nothing
ROCKS = 0.42  # the robot rocks as it skids round, which costs this times the grip squared of its turning; fitted to MuJoCo, without a theory
SLIP = 0.005  # metres a second; slower than this a wheel holds
STEPS = 0.03, 0.2, 0.14  # metres of step it climbs: the first, plus the second times the grip, at most the third; measured in MuJoCo
LEAN = 1.3  # a step met at more than 40 degrees from straight on counts as this times the cosine of it
REACH = robot.WHEEL + CELL / 2  # metres ahead of its axle that a wheel meets a step
HALF = robot.AXLES[0] + robot.WHEEL, robot.WIDTH / 2  # metres, of the body with its wheels
TOUCH = 0.04  # metres from the middle of a blocked cell

RAYS, FAR = 36, sight.TABLE["laser_m"]  # laser rays all around, and metres they reach in clear air
RINGS, SPOKES = np.array([0.5, 0.8, 1.2, 1.7, 2.4]), np.radians(np.arange(-90, 91, 22.5))  # where it looks at the ground
RAY_NOISE = 0.02  # metres, one sigma
LEAD = 3.0  # metres ahead on the route that it aims for
SENSES = RAYS + 45 + 15
ENDS = "", "arrived", "hit", "stuck", "late", "left_path", "tipped"
TIPS = np.radians(30), np.radians(19)  # of the plane under its wheels, ahead and sideways, that end a practice delivery: in MuJoCo a robot with one side over a ledge went on to fall from 19 degrees
X, Z, TURN, EAST, SOUTH, SPUN, ASKED, ASKED_TURN, ROLLED, PITCH, ROLL, SLID = range(12)  # a robot: place, speed, command, and how it stands


class Ground(NamedTuple):
    """One season, small enough to keep many. Height of what one sees: base + snow * unit; of what wheels rest on: base + snow * unit * table[code, 2]."""
    base: np.ndarray
    snow: np.ndarray
    unit: float
    code: np.ndarray
    table: np.ndarray  # by code: grip, drag, share of the snow left under a wheel
    clear: np.ndarray  # metres to the middle of the nearest blocked cell
    zone: np.ndarray  # 1 road, 2 sidewalk, ramp or a crossing it may use, 0 elsewhere


@njit(cache=True)
def _spot(shape, x, z):
    u, v = min(max(x / CELL - 0.5, 0.0), shape[1] - 1.001), min(max(z / CELL - 0.5, 0.0), shape[0] - 1.001)
    return int(v), int(u), v - int(v), u - int(u)


@njit(cache=True)
def _between(a, x, z):
    i, j, p, q = _spot(a.shape, x, z)
    return (a[i, j] * (1 - q) + a[i, j + 1] * q) * (1 - p) + (a[i + 1, j] * (1 - q) + a[i + 1, j + 1] * q) * p


@njit(cache=True)
def _height(g, x, z, seen):
    i, j, p, q = _spot(g.base.shape, x, z)
    out = 0.0
    for a, b, share in ((i, j, (1 - p) * (1 - q)), (i, j + 1, (1 - p) * q), (i + 1, j, p * (1 - q)), (i + 1, j + 1, p * q)):
        left = 1.0 if seen else g.table[g.code[a, b], 2]
        out += share * (g.base[a, b] + g.snow[a, b] * g.unit * left)
    return out


@njit(cache=True)
def _cell(shape, x, z):
    return min(max(int(z / CELL), 0), shape[0] - 1), min(max(int(x / CELL), 0), shape[1] - 1)


@njit(cache=True)
def under(g, x, z, turn):
    """Slope ahead and to the right (rise over run), grip, drag and height: the mean under the six wheels."""
    c, s = np.cos(turn), np.sin(turn)
    ahead = right = grip = drag = high = 0.0
    for k in range(6):
        a, b = AHEAD[k], RIGHT[k]
        px, pz = x + a * c - b * s, z + a * s + b * c
        h = _height(g, px, pz, False)
        i, j = _cell(g.code.shape, px, pz)
        ahead += a * h
        right += b * h
        high += h / 6
        grip += g.table[g.code[i, j], 0] / 6
        drag += g.table[g.code[i, j], 1] / 6
    return ahead / (4 * robot.AXLES[0]**2), right / (6 * robot.TRACK**2), grip, drag, high


@njit(cache=True)
def push(ahead, aside, spun, v, w, up, over, grip, drag, dt):
    """Speed ahead, to the right and round after `dt` seconds, and what the wheels roll. `v`, `w`: the command; `up`, `over`: slope ahead and to the right.

    Solves for the speed at the end of `dt` with each wheel rubbing against its slip, by weighing the wheels again in each round."""
    level = 1 / np.sqrt(1 + up * up + over * over)
    load = G * level / 6
    f0, r0, w0 = ahead - G * up * level * dt, aside - G * over * level * dt, spun
    f, r, t = ahead, aside, spun
    rub = np.full(6, grip * load / SLIP)
    w *= 1 - ROCKS * grip * grip
    rolled = 0.0
    for _ in range(ROUNDS):
        ff, rr, tt, ft, rt = 1 / dt, 1 / dt, TWIST / dt, 0.0, 0.0
        F, R, T = f0 / dt, r0 / dt, TWIST * w0 / dt
        rolled = 0.0
        for k in range(6):
            a, b = AHEAD[k], RIGHT[k]
            wheel = v - w * robot.TRACK * robot.SKID * (1.0 if b > 0 else -1.0)
            soft = 1 / (1 + rub[k] * GIVE)
            slip, side = (f - t * b - wheel) * soft, r + t * a
            rub[k] = grip * load / max(np.hypot(slip, side), SLIP)
            hold = drag * load / max(np.hypot(f - t * b, side), robot.STILL)
            along = rub[k] / (1 + rub[k] * GIVE)
            m, n = along + hold, rub[k] + hold
            ff += m
            rr += n
            tt += m * b * b + n * a * a
            ft -= m * b
            rt += n * a
            F += along * wheel
            T -= along * wheel * b
            rolled += (wheel + GIVE * along * (f - t * b - wheel)) / 6
        t = (T - ft * F / ff - rt * R / rr) / (tt - ft * ft / ff - rt * rt / rr)
        f, r = (F - ft * t) / ff, (R - rt * t) / rr
    return f, r, t, rolled


@njit(cache=True)
def _too_high(g, x, z, c, s, ahead, aside, spun, up, over, grip):
    """Whether a wheel meets a step that it cannot climb on its way."""
    for k in range(6):
        a, b = AHEAD[k], RIGHT[k]
        f, r = ahead - spun * b, aside + spun * a
        speed = np.hypot(f, r)
        if speed < 0.001:
            continue
        f, r = f / speed, r / speed
        px, pz, dx, dz = x + a * c - b * s, z + a * s + b * c, f * c - r * s, f * s + r * c
        here, there = _height(g, px, pz, False), _height(g, px + dx * REACH, pz + dz * REACH, False)
        rise = there - here - max(up * f + over * r, 0.0) * REACH
        if rise <= STEPS[0] * 0.5:
            continue
        qx, qz = px + dx * REACH / 2, pz + dz * REACH / 2
        east = _height(g, qx + REACH / 2, qz, False) - _height(g, qx - REACH / 2, qz, False)
        south = _height(g, qx, qz + REACH / 2, False) - _height(g, qx, qz - REACH / 2, False)
        straight = (east * dx + south * dz) / max(np.hypot(east, south), 1e-9)
        if rise > min(STEPS[0] + STEPS[1] * grip, STEPS[2]) * min(1.0, LEAN * max(straight, 0.3)):
            return True
    return False


@njit(cache=True)
def hits(clear, x, z, turn):
    """Whether the body or a wheel touches what is blocked."""
    near = _between(clear, x, z)
    if near > np.hypot(HALF[0], HALF[1]) + TOUCH:
        return False
    if near < HALF[1]:
        return True
    c, s = np.cos(turn), np.sin(turn)
    for p in range(8):
        for q in range(7):
            if 0 < p < 7 and 0 < q < 6:
                continue
            a, b = (p / 3.5 - 1) * HALF[0], (q / 3 - 1) * HALF[1]
            if _between(clear, x + a * c - b * s, z + a * s + b * c) < TOUCH:
                return True
    return False


@njit(cache=True)
def unasked(ahead, aside, rolled):
    """As drive._unasked; a test compares them."""
    extra = ahead - rolled
    return np.hypot(aside, min(abs(extra), abs(ahead)) if extra * ahead > 0 else 0.0)


@njit(cache=True)
def move(q, v, w, g):
    """One robot, 0.2 s. `q` is changed: see X to SLID. `v`, `w`: metres and radians a second asked for. Returns whether it hit something."""
    dt = LOOK / SUB
    for _ in range(SUB):
        q[ASKED] += min(max(v - q[ASKED], -SLOWER * dt), FASTER * dt)
        q[ASKED_TURN] += min(max(w - q[ASKED_TURN], -TURNING * dt), TURNING * dt)
        up, over, grip, drag, _ = under(g, q[X], q[Z], q[TURN])
        c, s = np.cos(q[TURN]), np.sin(q[TURN])
        f, r, t, q[ROLLED] = push(q[EAST] * c + q[SOUTH] * s, q[SOUTH] * c - q[EAST] * s, q[SPUN], q[ASKED], q[ASKED_TURN], up, over, grip, drag, dt)
        if _too_high(g, q[X], q[Z], c, s, f, r, t, up, over, grip):
            q[EAST] = q[SOUTH] = q[SPUN] = 0.0
            q[ROLLED] = q[ASKED]
        else:
            q[EAST], q[SOUTH], q[SPUN] = f * c - r * s, f * s + r * c, t
            q[X] += q[EAST] * dt
            q[Z] += q[SOUTH] * dt
            q[TURN] += t * dt
            more = unasked(f, r, q[ROLLED])
            if more > CREEP:
                q[SLID] += more * dt
        if hits(g.clear, q[X], q[Z], q[TURN]):
            _stand(q, g)
            return True
    _stand(q, g)
    return False


@njit(cache=True)
def _stand(q, g):
    """Pitch (nose up) and roll (right side up), as drive.State gives them."""
    up, over, _, _, _ = under(g, q[X], q[Z], q[TURN])
    q[PITCH], q[ROLL] = np.arctan(up), np.arctan(over)


def still(x, z, turn, g):
    """A robot standing there."""
    q = np.zeros(12)
    q[:3] = x, z, turn
    _stand(q, g)
    return q


# Grounds

def clear(blocked):
    """Metres from each cell to the nearest blocked one."""
    return (distance_transform_edt(~blocked) * CELL).astype(np.float32) if blocked.any() else np.full(blocked.shape, 99.0, np.float32)


def zones(world):
    return np.where(world.map.path, 2, world.g.S == ROAD).astype(np.uint8)


def whole(season, far=None, zone=None):
    """The Ground of any season, or of robot.patch()."""
    pairs, code = np.unique(season.grip + 1j * season.drag, return_inverse=True)
    table = np.column_stack([pairs.real, pairs.imag, np.zeros(len(pairs))]).astype(float)
    shape = season.ride.shape
    return Ground(season.ride, season.top - season.ride, 1.0, code.reshape(shape).astype(np.uint16), table,
                  clear(np.zeros(shape, bool)) if far is None else far, np.full(shape, 2, np.uint8) if zone is None else zone)


SNOW_UNIT = 0.0005  # metres


def small(season, base, far, zone):
    """The Ground of a season of seasons.make(), in 2 bytes a cell beside what all seasons share. Snow up to 12 cm."""
    snow = ((season.top - base) / SNOW_UNIT).round()
    assert 0 <= snow.min() and snow.max() <= 255
    k = seasons.CASES.index(season.case)
    table = np.ones((len(seasons.NAMES), 3))
    for n, name in enumerate(seasons.NAMES):
        limit = season.climb.get(name)
        table[n] = limit.grip if limit else seasons.GRIP[name][k], limit.drag if limit else 0, 1 if n == seasons.PACKED else 1 - seasons.SINK
    return Ground(base, snow.astype(np.uint8), SNOW_UNIT, season.surface, table, far, zone)


# Rows for the page's own copy of move()

BEFORE = "x", "z", "turn", "east", "south", "spun", "asked", "asked_turn"


def made_up(east=0.0, south=0.0, step=0.0, at=2.525, grip=0.8, drag=0.0, ice_from=99.0, ice=0.1, wall=99.0, n=81):
    """The ground that a row of move_cases() describes, n cells square.

    height(x, z) = east * x + south * z + step * clip((x - at) / 0.05, 0, 1); `at` is the middle of a cell.
    grip(x, z) = ice where x >= ice_from, else grip; drag is the same everywhere.
    clear(x, z) = max(wall - x, 0), `wall` being the middle of the first blocked column."""
    X0, Z0 = np.meshgrid(*[(np.arange(n) + 0.5) * CELL] * 2)
    return Ground(east * X0 + south * Z0 + step * np.clip((X0 - at) / CELL, 0, 1), np.zeros((n, n), np.uint8), 1.0, (X0 >= ice_from).astype(np.uint8),
                  np.array([[grip, drag, 1.0], [ice, drag, 1.0]]), np.maximum(wall - X0, 0.0), np.zeros((n, n), np.uint8))


def move_cases():
    """Inputs and outputs of move(), ready for JSON: `ground` as in made_up(), `before` by the names in BEFORE, `command`, and after it
    `after` (the same numbers), `rolled`, `pitch`, `roll`, `slid` and `hit`."""
    go, rows = dict(x=2.0, z=2.0, turn=0.0), []
    fast = dict(go, east=1.5, asked=1.5)
    for ground, before, command in [
        ({}, go, (1.5, 0)), ({}, go, (0, 1.5)), ({}, go, (1, -1)), ({}, fast, (0, 0)), ({}, fast, (1.5, 1.5)), ({}, dict(go, turn=2.3), (-.5, .4)),
        ({}, dict(fast, turn=.7, east=1.147, south=.966, spun=.5, asked_turn=.5), (1.5, .5)),
        (dict(grip=.25, drag=.1), go, (1.5, 0)), (dict(grip=.25, drag=.1), fast, (1.5, 1)), (dict(grip=.25, drag=.1), fast, (0, 0)),
        (dict(grip=.1), fast, (0, 0)), (dict(grip=.1), dict(fast, asked=0), (0, 0)), (dict(grip=.1), fast, (1.5, -1.5)),
        (dict(east=.1), fast, (1.5, 0)), (dict(east=.1, grip=.25), go, (0, 1.5)), (dict(east=-.15, grip=.1), go, (0, 0)), (dict(east=.15, grip=.1), fast, (1.5, 0)),
        (dict(south=.12, grip=.25, drag=.08), fast, (1, 0)), (dict(south=.12, grip=.1), fast, (1.5, 0)), (dict(east=.05, south=-.08, grip=.6), dict(go, turn=-2), (1.2, .6)),
        (dict(east=.22, grip=.3), go, (0, 0)), (dict(grip=.05, drag=.2), dict(go, asked=1), (1, 0)),
        (dict(step=.05), dict(fast, x=2.15), (1.5, 0)), (dict(step=.16), dict(fast, x=2.05), (1.5, 0)), (dict(step=.09, grip=.25), dict(fast, x=2.05), (1.5, 0)),
        (dict(step=.07, grip=.25), dict(fast, x=2.05), (1.5, 0)), (dict(step=.12), dict(go, x=2.2, turn=1.2, east=.5, south=1.3, asked=1.4), (1.4, 0)), (dict(step=-.15), dict(fast, x=2.3), (1.5, 0)),
        (dict(ice_from=2.1), dict(fast, asked_turn=1.0, spun=1.0), (1.5, 1.0)), (dict(ice_from=2.0), fast, (0, 0)),
        (dict(wall=2.525), fast, (1.5, 0)), (dict(wall=2.525), dict(go, turn=.3), (.5, 1)), (dict(wall=2.475), dict(go, turn=np.pi / 2, x=2.1, asked_turn=1.5, spun=1.5), (0, 1.5)),
    ]:
        g = made_up(**ground)
        q = np.zeros(12)
        q[:8] = [before.get(n, 0.0) for n in BEFORE]
        row = dict(ground=ground, before=q[:8].tolist(), command=list(map(float, command)))
        hit = bool(move(q, *map(float, command), g))
        rows.append(dict(row, after=q[:8].tolist(), rolled=q[ROLLED], pitch=q[PITCH], roll=q[ROLL], slid=q[SLID], hit=hit))
    return rows


# Senses

@njit(cache=True)
def seed(n):
    """Of the noise, which numba draws itself."""
    np.random.seed(n)


@njit(cache=True)
def _point(line, seg, t):
    return line[seg, 0] + (line[seg + 1, 0] - line[seg, 0]) * t, line[seg, 1] + (line[seg + 1, 1] - line[seg, 1]) * t


@njit(cache=True)
def advance(line, n, seg, t, x, z):
    """Move the aim along the route while the robot is within LEAD of it: piece, share of it, and metres of route left after it.

    `line`: n rows of x, z and the metres left from there."""
    while True:
        px, pz = _point(line, seg, t)
        if np.hypot(px - x, pz - z) > LEAD or (seg == n - 2 and t >= 1):
            break
        t += 0.1 / max(line[seg, 2] - line[seg + 1, 2], 0.05)
        if t >= 1:
            if seg < n - 2:
                seg, t = seg + 1, 0.0
            else:
                t = 1.0
    return seg, t, line[seg, 2] + (line[seg + 1, 2] - line[seg, 2]) * t


def route(line):
    """Rows for advance(), from points x, z."""
    line = np.asarray(line, float)
    line = line[np.insert(np.hypot(*np.diff(line, axis=0).T) > 1e-6, 0, True)]
    if len(line) < 2:
        line = np.vstack([line, line[-1:] + 1e-3])
    far = np.hypot(*np.diff(line, axis=0).T)
    return np.column_stack([line, np.append(np.cumsum(far[::-1])[::-1], 0.0)])


@njit(cache=True)
def sense(g, x, z, turn, v, w, asked, asked_turn, rolled, pitch, roll, line, n, seg, t, left, mirror, eyes, o):
    """What the robot senses, into `o`. It gets no grip and no season.

    36 distances to the nearest thing, 45 heights of the ground ahead against the plane it stands on (snow hides what is under it),
    then the route, its speed, its last command, its tilt, how much its wheels slip, and how far it can see the ground.
    `eyes`: metres the laser reaches, metres to which it sees the ground, noise in metres, share missed.
    With `mirror`, left and right change places."""
    m = -1.0 if mirror else 1.0
    reach = eyes[0]
    for k in range(RAYS):
        a = turn + m * 2 * np.pi * k / RAYS
        c, s, d, met = np.cos(a), np.sin(a), 0.0, False
        for _ in range(40):
            f = _between(g.clear, x + c * d, z + s * d)
            if f < 0.05:
                met = True
                break
            d += max(f - 0.03, 0.03)
            if d >= reach:
                break
        seen = met and d < reach and np.random.random() >= eyes[3]
        o[k] = min(max(d + RAY_NOISE * np.random.randn(), 0.0), FAR) / FAR if seen else 1.0
    _, _, _, _, here = under(g, x, z, turn)
    up, over, k = np.tan(pitch), np.tan(roll), RAYS
    for r in RINGS:
        for p in SPOKES:
            a = turn + m * p
            o[k] = 0.0
            if r <= eyes[1] and np.random.random() >= eyes[3]:
                plane = here + r * (up * np.cos(p) + over * m * np.sin(p))
                h = _height(g, x + np.cos(a) * r, z + np.sin(a) * r, True) - plane + eyes[2] * np.random.randn()
                o[k] = min(max(h * 5, -1.5), 1.5)
            k += 1
    for back in range(2):  # the aim, and the route 3 m past it
        i, u, go = seg, t, 3.0 * back
        while go > 0:
            r = (1 - u) * (line[i, 2] - line[i + 1, 2])
            if r > go or i == n - 2:
                u, go = min(1.0, u + go / max(line[i, 2] - line[i + 1, 2], 1e-6)), 0.0
            else:
                go, i, u = go - r, i + 1, 0.0
        px, pz = _point(line, i, u)
        px, pz = px - x, pz - z
        a = np.arctan2(pz, px) - turn
        o[k], o[k + 1], o[k + 2] = min(np.hypot(px, pz), 8.0) / 4, np.cos(a), m * np.sin(a)
        k += 3
    o[k], o[k + 1], o[k + 2] = min(left, 10.0) / 5, v / SPEEDS[1], m * w / SPIN
    o[k + 3], o[k + 4] = asked / SPEEDS[1], m * asked_turn / SPIN
    o[k + 5], o[k + 6], o[k + 7], o[k + 8] = pitch * 5, m * roll * 5, rolled - v, min(eyes[1], RINGS[-1]) / RINGS[-1]


def eyes(weather="clear", dark=0.0, low_sun=False, lit=True, case="normal"):
    """The four numbers of `sight` that sense() uses."""
    s = sight.sight(weather, dark, low_sun, lit, case)
    return np.array([s.lidar, s.curb, s.noise, s.missed])


def every_sight():
    """Each weather and light, once for each case: a robot in practice draws from these."""
    return np.array([eyes(w, d, low, lit, c) for w in sight.WEATHER for c in sight.CASES
                     for d, low, lit in ((0, False, True), (0, True, True), (.3, False, True), (1, False, True), (1, False, False))])


def command(a):
    """Metres and radians a second, from two numbers between -1 and 1."""
    return SPEEDS[0] + (a[0] + 1) / 2 * (SPEEDS[1] - SPEEDS[0]), a[1] * SPIN


class Brain:
    """A driver that learned: `act` for drive.run. File: data/brains/<practice>_<seed>.npz. Weather and light as in sight.sight()."""

    def __init__(self, file, weather="clear", dark=0.0, **how):
        with np.load(file) as f:
            self.layers = [(f[f"w{k}"], f[f"b{k}"]) for k in range(3)]
        self.eyes, self.kept, self.o = eyes(weather, dark, **how), {}, np.zeros(SENSES, np.float32)

    def think(self, o):
        for k, (w, b) in enumerate(self.layers):
            o = w @ o + b
            o = np.tanh(o) if k < 2 else o
        return np.clip(o, -1, 1)

    def ground(self, world, season):
        """It only measures heights there. Kept with what it was made from, so that no other object can take its id."""
        for name, of, make in (("far", world.blocked, lambda: clear(world.blocked)), ("season", season, None)):
            if name not in self.kept or self.kept[name][0] is not of:
                self.kept[name] = of, make() if make else whole(season, self.kept["far"][1])
        return self.kept["season"][1]

    def __call__(self, s):
        g, edge = self.ground(s.world, s.season), s.world.map.edge
        x, z = s.x - edge[0], s.z - edge[1]
        if s.seconds == 0:
            self.line, self.at = route(np.asarray(s.line) - edge), (0, 0.0)
            seed(s.delivery.seed % (1 << 31))
        n = len(self.line)
        *self.at, left = advance(self.line, n, *self.at, x, z)
        sense(g, x, z, s.turn, s.v, s.w, *map(float, s.asked), s.rolled, s.pitch, s.roll, self.line, n, *self.at, left, False, self.eyes, self.o)
        v, w = command(self.think(self.o))
        return float(v), float(w)


# Practice

@njit(cache=True)
def possible(g, line, n):
    """Whether any driver could follow this route on this ground: with a run-up at full speed, and at each place the best line within half a metre.

    A hill is out of reach if grip, less what holds the robot sideways, less drag is smaller than the slope for longer than its speed carries it."""
    speed, most = 0.0, SPEEDS[1]**2 / 2 / G  # as metres of height
    seg, done = 0, 0.0
    while seg < n - 1:
        long = line[seg, 2] - line[seg + 1, 2]
        if done >= long:
            seg, done = seg + 1, done - long
            continue
        x, z = _point(line, seg, done / long)
        a = np.arctan2(line[seg + 1, 1] - line[seg, 1], line[seg + 1, 0] - line[seg, 0])
        best = -9.0
        for k in range(-2, 3):
            up, over, grip, drag, _ = under(g, x - np.sin(a) * k / 4, z + np.cos(a) * k / 4, a)
            best = max(best, np.sqrt(max(grip * grip - over * over, 0.0)) - drag - up)
        speed = min(most, speed + 0.1 * best)
        if speed < -0.01:
            return False
        done += 0.1
    return True


@njit(cache=True)
def _left(q, line, seg, t, left):
    px, pz = _point(line, seg, t)
    return left + np.hypot(px - q[X], pz - q[Z])


@njit(cache=True)
def _off(g, q):
    """All wheels in the road, away from a crossing it may use."""
    c, s = np.cos(q[TURN]), np.sin(q[TURN])
    for k in range(6):
        i, j = _cell(g.zone.shape, q[X] + AHEAD[k] * c - RIGHT[k] * s, q[Z] + AHEAD[k] * s + RIGHT[k] * c)
        if g.zone[i, j] != 1:
            return False
    return True


@njit(cache=True)
def _act(g, q, aim, count, anchor, last, a, line, n, limit, mirror, see, pay, o):
    """One robot, one decision: (reward, number in ENDS)."""
    m = -1.0 if mirror else 1.0
    go, turn = min(max(a[0], -1.0), 1.0), m * min(max(a[1], -1.0), 1.0)
    v, w = SPEEDS[0] + (go + 1) / 2 * (SPEEDS[1] - SPEEDS[0]), turn * SPIN
    before, slid = _left(q, line, count[0], aim[0], aim[1]), q[SLID]
    hit = move(q, v, w, g)
    seg, aim[0], aim[1] = advance(line, n, count[0], aim[0], q[X], q[Z])
    count[0] = seg
    after = _left(q, line, seg, aim[0], aim[1])
    count[1] += 1
    count[2] += 1
    if np.hypot(q[X] - anchor[0], q[Z] - anchor[1]) > 0.5:
        anchor[0], anchor[1], count[2] = q[X], q[Z], 0
    i, j = _cell(g.zone.shape, q[X], q[Z])
    count[3] = 0 if g.zone[i, j] == 2 else count[3] + 1
    end = 0  # in the order of drive.judge
    if hit:
        end = 2
    elif abs(q[PITCH]) > TIPS[0] or abs(q[ROLL]) > TIPS[1]:
        end = 6
    elif np.hypot(line[n - 1, 0] - q[X], line[n - 1, 1] - q[Z]) < GOAL:
        end = 1
    elif _off(g, q) or count[3] * LOOK > OFF - LOOK / 2:
        end = 5
    elif count[2] * LOOK > WAITS - LOOK / 2:
        end = 3
    elif count[1] >= limit:
        end = 4
    reward = before - after - 0.05 * (abs(turn - last[1]) + 0.5 * abs(go - last[0])) - 0.02 - pay[0] * (q[SLID] - slid)
    reward += pay[1] if end == 1 else -pay[1] if end else 0.0
    last[0], last[1] = go, turn
    c, s = np.cos(q[TURN]), np.sin(q[TURN])
    sense(g, q[X], q[Z], q[TURN], q[EAST] * c + q[SOUTH] * s, q[SPUN], v, w, q[ROLLED], q[PITCH], q[ROLL], line, n, seg, aim[0], aim[1], mirror, see, o)
    return reward, end


@njit(cache=True)
def _all(grounds, which, q, aim, count, anchor, last, act, lines, ns, errand, limit, mirror, see, pay, obs, reward, end):
    for k, g in enumerate(grounds):
        for e in np.nonzero(which == k)[0]:
            r = errand[e]
            reward[e], end[e] = _act(g, q[e], aim[e], count[e], anchor[e], last[e], act[e], lines[r], ns[r], limit[e], mirror[e], see[e], pay, obs[e])


class Practice:
    """Many robots on practice deliveries, each on one of `grounds` and in some weather and light.

    `grounds`: Grounds, all of the same kinds of array. `deliveries`: of drive.py. `edge`: of the map. `pay`: for each metre slid, and for the end.
    What no driver could do is left out, see possible()."""

    def __init__(self, grounds, deliveries, edge, n=512, seed=0, pay=(0.0, 10.0), sights=None):
        from numba.typed import List
        self.n, self.rng, self.edge, self.pay = n, np.random.default_rng(seed), np.asarray(edge), np.array(pay, float)
        self.grounds = List(grounds)
        self.sights = every_sight() if sights is None else sights
        made = [route(np.array(d.route) - edge) for d in deliveries]
        self.ns, self.long = np.array([len(r) for r in made]), np.array([r[0, 2] for r in made])
        self.lines = np.zeros((len(made), self.ns.max(), 3))
        for k, r in enumerate(made):
            self.lines[k, :len(r)] = r
        known = {}  # a ground may be there more than once
        can = [known[id(g.snow)] if id(g.snow) in known else known.setdefault(id(g.snow), [possible(g, r, n) for r, n in zip(self.lines, self.ns)]) for g in grounds]
        self.jobs = [np.flatnonzero(c) for c in can]
        self.open = np.flatnonzero([len(j) > 0 for j in self.jobs])
        if not len(self.open):
            raise ValueError("no delivery is possible on any of these grounds")
        self.which, self.errand, self.limit, self.mirror = (np.zeros(n, t) for t in (int, int, int, bool))
        self.q, self.aim, self.count, self.anchor, self.last = np.zeros((n, 12)), np.zeros((n, 2)), np.zeros((n, 4), int), np.zeros((n, 2)), np.zeros((n, 2))
        self.see, self.obs = np.ones((n, 4)), np.zeros((n, SENSES), np.float32)
        self.reward, self.end = np.zeros(n, np.float32), np.zeros(n, int)
        _seed(int(self.rng.integers(1 << 31)))
        self.reset(np.arange(n))

    def reset(self, ids):
        """New deliveries: half of them from the start, the others from somewhere on the way."""
        rng = self.rng
        for e in ids:
            while True:
                k = rng.choice(self.open)
                r = rng.choice(self.jobs[k])
                g, n = self.grounds[k], self.ns[r]
                line = self.lines[r]
                i, t = (0, 0.0) if rng.random() < .5 else (int(rng.integers(n - 1)), rng.random())
                x, z = np.array(_point(line, i, t)) + rng.uniform(-.2, .2, 2)
                q = still(x, z, rng.uniform(-np.pi, np.pi), g)
                if not hits(g.clear, x, z, q[TURN]) and not _off(g, q) and abs(q[PITCH]) < TIPS[0] and abs(q[ROLL]) < TIPS[1] and np.hypot(x - line[n - 1, 0], z - line[n - 1, 1]) > GOAL:
                    break
            self.which[e], self.errand[e], self.q[e], self.anchor[e], self.last[e] = k, r, q, (x, z), (-.5, 0)
            seg, t, left = advance(line, n, i, t, x, z)
            self.aim[e], self.count[e], self.limit[e], self.mirror[e] = (t, left), (seg, 0, 0, 0), int((60 + 2 * line[i, 2]) / LOOK), rng.random() < .5
            self.see[e] = self.sights[rng.integers(len(self.sights))]
            sense(g, x, z, q[TURN], 0., 0., 0., 0., 0., q[PITCH], q[ROLL], line, n, seg, t, left, self.mirror[e], self.see[e], self.obs[e])

    def step(self, act):
        _all(self.grounds, self.which, self.q, self.aim, self.count, self.anchor, self.last, act.astype(float), self.lines, self.ns, self.errand,
             self.limit, self.mirror, self.see, self.pay, self.obs, self.reward, self.end)
        return self.obs, self.reward, self.end


_seed = seed
