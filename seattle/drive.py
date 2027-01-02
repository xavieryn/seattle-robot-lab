"""Deliveries on the block, driven in MuJoCo until the robot arrives or fails. Adapted from Elm Street Lab (MIT, see NOTICE), robot/src/drive.py and planner.py.

How a delivery ends. If two are true in one look, the first of them counts:
  hit         its skin or a wheel touches a building or a trunk
  tipped      it leans more than 45 degrees: on its springs it falls from 36 to 40, so this is a robot already falling
  arrived     its middle is within 0.5 m of the goal
  left_path   all wheels are in the road, away from a crossing it may use; or its middle was off sidewalks, ramps and crossings for 2 seconds in a row
  stuck       it has not moved 0.5 m in 15 seconds
  late        one minute, plus twice the time the usual route takes at 1 m/s, whatever route it follows
  no_route    the map has no way there: not a failure of the robot
Two things changed after a first test, whose results were thrown away: the 2 seconds (a robot drove 25 s through yards) and that a crash at the goal is no arrival. The rest was decided before any result was seen.
A slide is more than 0.5 m of motion that the wheels did not ask for. It does not end the delivery.

The test keeps one street for itself (HELD): each of its deliveries uses it, and no practice delivery comes onto it.
"""
import heapq
from dataclasses import dataclass, field, replace
from typing import NamedTuple

import numpy as np
import shapely
from numba import njit
from scipy.ndimage import distance_transform_edt, gaussian_filter1d, label, uniform_filter

from seattle import ground, robot, seasons
from seattle.ground import BUILDING, CELL, RAMP, ROAD, SIDEWALK

ENDS = "arrived", "hit", "stuck", "tipped", "late", "left_path", "no_route"
LENGTHS = 30, 200  # metres of route
GOAL = 0.5  # metres
OFF, TIPPED, WAITS = 2.0, 45, 15  # seconds off the path, degrees, and seconds on one spot, that end a delivery
HELD, USES = 13416, 15.0  # the street of the test, WARD ST from 1ST AVE N to WARREN AVE N, by the city's number; metres on it that count as using it
LOOK = 0.2  # seconds between two decisions
FASTER, SLOWER, TURNING = 1.5, 3.0, 6.0  # m/s2 and rad/s2, how fast the command may change
SPEEDS = -0.5, 1.5  # metres a second, backwards and the usual speed ahead
SPIN = 1.5  # radians a second
SLIDE, CREEP = 0.5, 0.1  # metres that make a slide; metres a second that do not count
FRONT = 15.0  # metres from a building to its sidewalk, at most
CLIMB = 0.08  # metres of curb the map allows
LEGAL = 1.5  # metres from the middle of a crossing that still count as on it
UNKNOWN = "CBR-30664", "CBR-39234"  # ramps whose slope the laser points do not settle
WIDE = 2  # cells in a square of the map
EDGE = 6.0  # metres of ground around a route that the physics knows
NEVER = 1e9
STEEP = 20.0  # metres of detour that one metre is worth, for each 1% of slope out of reach


class Delivery(NamedTuple):
    start: tuple  # x, z
    goal: tuple
    turn: float  # the way it faces first, from east to south
    route: tuple  # points x, z: the directions it gets, the same in every season
    length: float
    seed: int


class Result(NamedTuple):
    end: str
    path: np.ndarray  # five rows a second: x, z, height, and how it is turned (MuJoCo's quaternion)
    slides: int
    seconds: float
    lean: float  # degrees, the most
    slid: float  # metres in all


@njit(cache=True)
def _search(cost, a, b):
    rows, cols = cost.shape
    best, came = np.full(rows * cols, np.inf), np.full(rows * cols, -1, np.int64)
    best[a] = 0.0
    queue = [(0.0, a)]
    while queue:
        d, k = heapq.heappop(queue)
        if k == b:
            break
        if d > best[k]:
            continue
        i, j = k // cols, k % cols
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                u, v = i + di, j + dj
                if (di or dj) and 0 <= u < rows and 0 <= v < cols and cost[u, v] < NEVER:
                    far, n = d + np.hypot(di, dj) * cost[u, v], u * cols + v
                    if far < best[n]:
                        best[n], came[n] = far, k
                        heapq.heappush(queue, (far, n))
    path = [b]
    while came[path[-1]] >= 0:
        path.append(came[path[-1]])
    return np.array(path[::-1])


@njit(cache=True)
def _climb(cost, up, left, drag, a, b, steep):
    """As _search, with slopes: a metre costs `steep` more for each 1% of slope that is out of reach.

    `up`: rise over run to the east and to the south; `left`: grip, and `drag`, square by square."""
    rows, cols = cost.shape
    best, came = np.full(rows * cols, np.inf), np.full(rows * cols, -1, np.int64)
    best[a] = 0.0
    queue = [(0.0, a)]
    while queue:
        d, k = heapq.heappop(queue)
        if k == b:
            break
        if d > best[k]:
            continue
        i, j = k // cols, k % cols
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                u, v = i + di, j + dj
                if (di or dj) and 0 <= u < rows and 0 <= v < cols and cost[u, v] < NEVER:
                    far = np.hypot(di, dj)
                    rise = (up[0, u, v] * dj + up[1, u, v] * di) / far
                    side = (up[1, u, v] * dj - up[0, u, v] * di) / far
                    lack = rise + drag[u, v] - np.sqrt(max(left[u, v]**2 - side**2, 0.0))
                    to, n = d + far * (cost[u, v] + steep * 100 * max(lack, 0.0)), u * cols + v
                    if to < best[n]:
                        best[n], came[n] = to, k
                        heapq.heappush(queue, (to, n))
    path = [b]
    while came[path[-1]] >= 0:
        path.append(came[path[-1]])
    return np.array(path[::-1])


class Map:
    """Where a robot may go, and the shortest way there. It knows all that stands still, and nothing of snow."""

    def __init__(self, g, blocked, any_corner=False, closed=(), climb=CLIMB):
        self.g, self.edge = g, np.array([g.x[0], g.z[0]]) - CELL / 2
        shut = blocked | _ramps(g, closed)
        on = ground._pavement(g, shut, np.inf)
        self.room = distance_transform_edt(np.pad(np.isin(g.S, [SIDEWALK, RAMP]) & ~shut, 1))[1:-1, 1:-1] * CELL - CELL / 2
        cost = np.where(self.room >= ground.ROBOT / 2, 1 + 4 * np.clip(0.8 - self.room, 0, 1), NEVER)
        ends = [e for e in ground._ends(g, on) if e.island and e.curb <= climb and (e.mapped or any_corner) and e.name not in closed] if on.n else []
        self.crossings, self.legal = [], np.zeros(g.S.shape, bool)
        for k, a in enumerate(ends):
            for b in ends[k + 1:]:
                if ground._may_cross(g, a.foot, b.foot, shut):
                    line = np.array([a.inner, a.foot, b.foot, b.inner])
                    self.crossings.append((a.name, b.name, max(a.curb, b.curb, 0.0)))
                    near = self._along(line, LEGAL)
                    self.legal |= near
                    lane = self._along(line, 2 * WIDE * CELL) & ~shut
                    cost[lane] = np.minimum(cost[lane], 1.5)
        self.path = np.isin(g.S, [SIDEWALK, RAMP]) | self.legal
        m, n = (s // WIDE for s in cost.shape)
        self.cost = cost[:m * WIDE, :n * WIDE].reshape(m, WIDE, n, WIDE).max((1, 3))

    def _along(self, line, far):
        """Cells within `far` of a line."""
        out = np.zeros(self.g.S.shape, bool)
        for p, q in zip(line[:-1], line[1:]):
            lo, hi = np.minimum(p, q) - far, np.maximum(p, q) + far
            j, i = (slice(*np.searchsorted(v, (a, b))) for v, a, b in zip((self.g.x, self.g.z), lo, hi))
            X, Z = np.meshgrid(self.g.x[j] - p[0], self.g.z[i] - p[1])
            way, long = q - p, max((q - p) @ (q - p), 1e-9)
            t = np.clip((X * way[0] + Z * way[1]) / long, 0, 1)
            out[i, j] |= np.hypot(X - t * way[0], Z - t * way[1]) <= far
        return out

    def square(self, p, reach=1.0):
        """The nearest square where the robot can stand, or None."""
        j, i = ((np.asarray(p) - self.edge) / (WIDE * CELL)).astype(int)
        n = int(reach / (WIDE * CELL))
        i0, j0 = max(i - n, 0), max(j - n, 0)
        a, b = np.nonzero(self.cost[i0:max(i + n + 1, 0), j0:max(j + n + 1, 0)] < NEVER)
        if not len(a):
            return None
        k = np.argmin((a + i0 - i)**2 + (b + j0 - j)**2)
        return int((a[k] + i0) * self.cost.shape[1] + b[k] + j0)

    def slopes(self, grip, drag, H=None):
        """What route() needs to go round slopes: rise over run, grip and drag under the robot, square by square.

        Grip and drag are numbers, the same everywhere, or grids. H: what wheels stand on, if not the bare ground."""
        m, n = (s * WIDE for s in self.cost.shape)
        coarse = lambda a: uniform_filter(np.broadcast_to(a, self.g.H.shape).astype(float), 11)[:m, :n].reshape(m // WIDE, WIDE, n // WIDE, WIDE).mean((1, 3))
        down, east = np.gradient(coarse(self.g.H if H is None else H), WIDE * CELL)
        return np.array([east, down]), coarse(grip), coarse(drag)

    def route(self, start, goal, slopes=None, steep=STEEP):
        """Points x, z from start to goal, or None. With `slopes`, it goes round what is too steep if that is not too far."""
        a, b = self.square(start), self.square(goal)
        if a is None or b is None:
            return None
        path = _search(self.cost, a, b) if slopes is None else _climb(self.cost, *slopes, a, b, steep)
        if path[0] != a:
            return None
        cols = self.cost.shape[1]
        line = np.column_stack([path % cols, path // cols]) * WIDE * CELL + WIDE * CELL / 2 + self.edge
        line = gaussian_filter1d(line, 3, axis=0, mode="nearest") if len(line) > 3 else line
        return np.vstack([line[::3], goal])


def _ramps(g, ids):
    """Cells of these ramps."""
    out = np.zeros(g.S.shape, bool)
    i, j = np.nonzero(g.S == RAMP)
    for r in g.ramps:
        if r.id in ids:
            t, side = _on_ramp(g, r, i, j)
            own = (t > -r.width) & (t <= r.run + CELL) & (np.abs(side) <= r.width / 2 + CELL)
            out[i[own], j[own]] = True
    return out


def _on_ramp(g, r, i, j):
    dx, dz = g.x[j] - r.point[0], g.z[i] - r.point[1]
    return dx * r.out[0] + dz * r.out[1], dz * r.out[0] - dx * r.out[1]


def higher(g, by):
    """The same ground with every curb `by` metres higher: all but the road goes up. Ramps still start at the road."""
    up = np.where(g.S == ROAD, 0.0, by)
    i, j = np.nonzero(g.S == RAMP)
    for r in g.ramps:
        t, side = _on_ramp(g, r, i, j)
        own = (t > -r.width) & (t <= r.run + CELL) & (np.abs(side) <= r.width / 2 + CELL)
        up[i[own], j[own]] = by * np.clip(t[own] / r.run, 0, 1)
    return replace(g, H=(g.H + up).astype(g.H.dtype))


def length(line):
    return float(np.hypot(*np.diff(np.asarray(line), axis=0).T).sum())


def fronts(g, m):
    """A place on the sidewalk in front of each building that has one, x and z."""
    homes, n = label(g.S == BUILDING)
    far, near = distance_transform_edt(~((m.room >= ground.ROBOT / 2 + 0.1) & (g.S == SIDEWALK)), return_indices=True)
    out = []
    for k in range(1, n + 1):
        i, j = np.nonzero(homes == k)
        if len(i) * CELL**2 < 10:  # metres2
            continue
        q = far[i, j].argmin()
        if far[i[q], j[q]] * CELL <= FRONT:
            a, b = near[:, i[q], j[q]]
            out.append((round(float(g.x[b]), 3), round(float(g.z[a]), 3)))
    return sorted(set(out))


def along(g, line, street):
    """Metres of a route that are nearer to this street than to any other."""
    at = shapely.points(shapely.get_coordinates(shapely.segmentize(shapely.LineString(line), 0.5)))
    keys = list(g.streets)
    far = np.array([shapely.distance(g.streets[k], at) for k in keys])
    return float((far.argmin(0) == keys.index(street)).mean() * length(line))


def deliveries(g, blocked, n, seed, chart=None, street=None, on=True):
    """`n` deliveries from the front of one building to the front of another. They do not know the season.

    With a `street`, only those that use it, or if not `on`, only those that never come onto it. `n` None: all there are."""
    m, rng, out = chart or Map(g, blocked), np.random.default_rng(seed), []
    doors = fronts(g, m)
    pairs = [(a, b) for a in doors for b in doors if a != b]
    for k in rng.permutation(len(pairs)):
        if len(out) == n:
            break
        a, b = pairs[k]
        if np.hypot(a[0] - b[0], a[1] - b[1]) > LENGTHS[1]:
            continue
        line = m.route(a, b)
        if line is None or not LENGTHS[0] <= length(line) <= LENGTHS[1]:
            continue
        if street is not None and not (along(g, line, street) > USES if on else along(g, line, street) < 0.5):
            continue
        out.append(Delivery(a, b, float(rng.uniform(-np.pi, np.pi)), tuple((round(float(x), 2), round(float(z), 2)) for x, z in line), length(line), int(rng.integers(1 << 31))))
    if n and len(out) < n:
        raise ValueError(f"only {len(out)} deliveries fit here")
    return out


@dataclass
class World:
    """The block as the robot meets it. Seasons are made when first asked for, and kept."""
    g: object
    blocked: np.ndarray
    make: object  # (season, case, depth, seed) -> Season
    map: Map
    kept: dict = field(default_factory=dict)

    def season(self, name, case="normal", depth=seasons.DEPTH, seed=seasons.SEED):
        key = ("summer",) if name == "summer" else (name, case, depth, seed)
        if key not in self.kept:
            self.kept[key] = self.make(name, case, depth, seed)
        return self.kept[key]


def world(g, buildings, trees, plan, blocked, curbs=0.0, **how):
    """`curbs`: metres by which every curb is higher than we think. Other settings go to the Map."""
    raised = higher(g, curbs) if curbs else g

    def make(name, case, depth, seed):
        return seasons.make(raised, buildings, trees, name, case, plan=seasons.draw(plan, seed), depth=depth)
    return World(raised, blocked, make, Map(g, blocked, **how))


class Follower:
    """A robot that does not learn: it follows the map's route, aiming 0.7 m ahead, and stops to turn when it faces the wrong way."""

    def __init__(self, speed=SPEEDS[1]):
        self.speed, self.k = speed, 0

    def __call__(self, s):
        line = s.line
        while self.k < len(line) - 1 and np.hypot(*(line[self.k] - (s.x, s.z))) < 0.7:
            self.k += 1
        dx, dz = line[self.k] - (s.x, s.z)
        off = (np.arctan2(dz, dx) - s.turn + np.pi) % (2 * np.pi) - np.pi
        left = np.hypot(*(line[-1] - (s.x, s.z)))
        v = min(self.speed, 0.4 + left) * max(0, np.cos(off))**3 if abs(off) < 1.2 else 0.0
        return v, float(np.clip(2.5 * off, -SPIN, SPIN))


@dataclass
class State:
    """What a driver may look at. It must not read `season` unless it says so: a real robot does not know the grip."""
    x: float
    z: float
    turn: float
    v: float
    w: float
    asked: tuple  # the last command, metres and radians a second
    rolled: float  # metres a second, what the wheels say
    pitch: float  # radians, nose up, and right side up
    roll: float
    line: np.ndarray
    delivery: Delivery
    world: World
    season: object
    seconds: float = 0.0


def _ahead(m, d):
    """Velocity along and across the robot, turning to the south, and what the wheels say, all level."""
    R = d.xmat[1].reshape(3, 3)
    flat = R[:2, 0] / np.hypot(*R[:2, 0])
    wheels = d.qvel[robot._own(m)["dofs"]] * robot.WHEEL
    return d.qvel[:2] @ flat, d.qvel[:2] @ (flat[1], -flat[0]), -(R @ d.qvel[3:6])[2], wheels.mean(), R


def judge(far, hit, up, road, off, since):
    """How it ends at this look, or None. `up`: cosine of its lean; `off`: seconds its middle has been off the path."""
    if hit:
        return "hit"
    if up < np.cos(np.radians(TIPPED)):
        return "tipped"
    if far < GOAL:
        return "arrived"
    if road or off > OFF - LOOK / 2:
        return "left_path"
    return "stuck" if since > WAITS - LOOK / 2 else None


def run(delivery, season_name, case="normal", world=None, act=None, load=0.0, depth=seasons.DEPTH, seed=seasons.SEED, torque=robot.TORQUE, line=None):
    """One delivery. `act` takes a State and gives metres and radians a second. Without one, the Follower drives. `line`: another route than the usual one."""
    line = world.map.route(delivery.start, delivery.goal) if line is None else line
    if line is None:
        return Result("no_route", np.zeros((0, 7), np.float32), 0, 0.0, 0.0, 0.0)
    act, season, g = act or Follower(), world.season(season_name, case, depth, seed), world.g
    edge = world.map.edge
    every = np.vstack([line, delivery.route, [delivery.start]]) - edge
    lo, hi = (((every.min(0) - EDGE) / CELL).astype(int).clip(0), ((every.max(0) + EDGE) / CELL).astype(int))
    window = slice(lo[1], min(hi[1], g.S.shape[0])), slice(lo[0], min(hi[0], g.S.shape[1]))
    m = robot.build(season, world.blocked, load, torque, window)
    d = robot.place(m, season, *(np.array(delivery.start) - edge), delivery.turn)
    limit, steps = 60 + 2 * delivery.length, round(LOOK / robot.STEP)
    gv = gw = 0.0
    asked, path, end = (0.0, 0.0), [], "late"
    off, anchor, since, slides, slid, now, calm, lean, hit = 0.0, np.array(delivery.start), 0.0, 0, 0.0, 0.0, 0.0, 1.0, False
    for k in range(int(limit / LOOK)):
        x, z, turn, up = robot.pose(d)
        x, z = x + edge[0], z + edge[1]
        path.append((x, z, *d.qpos[2:7]))
        v, _, w, rolled, R = _ahead(m, d)
        lean = min(lean, up)
        off = 0.0 if _at(world.map.path, x - edge[0], z - edge[1]) else off + LOOK
        over = judge(np.hypot(x - delivery.goal[0], z - delivery.goal[1]), hit, up, _road(m, d, g, world.map.legal), off, since)
        if over:
            end = over
            break
        if np.hypot(x - anchor[0], z - anchor[1]) > 0.5:
            anchor, since = np.array([x, z]), 0.0
        since += LOOK
        asked = act(State(x, z, turn, v, w, asked, rolled, float(np.arcsin(R[2, 0])), float(-np.arcsin(R[2, 1])), line, delivery, world, season, k * LOOK))
        for i in range(steps):
            gv += np.clip(asked[0] - gv, -SLOWER * robot.STEP, FASTER * robot.STEP)
            gw += np.clip(asked[1] - gw, -TURNING * robot.STEP, TURNING * robot.STEP)
            robot.drive(m, d, gv, gw)
            robot.step(m, d, season)
            if i % 4 == 3:
                hit = hit or robot.touches(m, d, world.blocked)
                along, across, _, rolled, _ = _ahead(m, d)
                more = _unasked(along, across, rolled)
                if more > CREEP:
                    before, now, calm = now, now + more * 4 * robot.STEP, 0.0
                    slid += more * 4 * robot.STEP
                    slides += before <= SLIDE < now
                else:
                    calm += 4 * robot.STEP
                    now = now if calm < 0.5 else 0.0
    return Result(end, np.array(path, np.float32), slides, len(path) * LOOK, float(np.degrees(np.arccos(np.clip(lean, -1, 1)))), slid)


def _unasked(along, across, rolled):
    """Metres a second of its motion that the wheels did not ask for: sideways, or along beyond what they roll.

    Never more than it moves: wheels that spin in place are no slide, and if they turn against the way it goes, all of that way is."""
    extra = along - rolled
    return float(np.hypot(across, min(abs(extra), abs(along)) if extra * along > 0 else 0.0))


def _at(grid, x, z):
    i, j = int(z / CELL), int(x / CELL)
    return bool(0 <= i < grid.shape[0] and 0 <= j < grid.shape[1] and grid[i, j])


def _road(m, d, g, legal):
    """All wheels in the road, away from a crossing it may use."""
    at = d.geom_xpos[robot._own(m)["geoms"]]
    i, j = (-at[:, 1] / CELL).astype(int).clip(0, g.S.shape[0] - 1), (at[:, 0] / CELL).astype(int).clip(0, g.S.shape[1] - 1)
    return bool((g.S[i, j] == ROAD).all() and not legal[i, j].any())
