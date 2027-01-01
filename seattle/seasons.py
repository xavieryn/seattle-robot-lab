"""Summer, and a winter day with a little fresh snow (2 cm unless told otherwise) and salt on about half the pavement.

A season is four grids on the ground: the surface sensors see, the one wheels rest on, grip and drag.
Every number here is listed in docs/ASSUMPTIONS.md with its source or the word "guess"; tests compare the two.
"""
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NamedTuple

import numpy as np
import shapely
from scipy.ndimage import distance_transform_edt, gaussian_filter, label, uniform_filter

from seattle import things
from seattle.ground import CELL, CURB, RAMP, ROAD, SIDEWALK

CASES = "low", "normal", "high"  # low has the least grip, the most drag and the fewest fronts salted
SURFACES = DRY, WET, FRESH, PACKED, ICE, HIDDEN = range(6)
NAMES = "dry concrete", "salted, wet", "fresh snow", "packed snow", "ice", "ice under snow"
GRIP = {  # by case
    "dry concrete": (0.8, 0.8, 0.8), "salted, wet": (0.4, 0.6, 0.7), "fresh snow": (0.2, 0.25, 0.5),
    "packed snow": (0.2, 0.3, 0.45), "ice": (0.05, 0.1, 0.2)}
DRAG = {  # share of the wheel's load, on every wheel; for fresh snow at DRAG_DEPTH, see drag()
    "dry concrete": (0.0, 0.0, 0.0), "salted, wet": (0.0, 0.0, 0.0), "fresh snow": (0.3, 0.2, 0.1),
    "packed snow": (0.1, 0.1, 0.1), "ice": (0.0, 0.0, 0.0)}
GRIP["ice under snow"], DRAG["ice under snow"] = GRIP["ice"], DRAG["fresh snow"]  # the wheel still pushes the snow
DRAG_DEPTH = 0.05  # metres of snow
SALTED = 0.3, 0.5, 0.75  # share of fronts, by case
ROADS = 0.5  # share of the road area that is salted, whole streets at a time
FIRST_STREET = "1ST AVE N"  # salted before the others, after arterials; the city marks none here
DEPTH, DEEPEST = 0.02, 0.10  # metres of fresh snow
GRIP_GUESS = 0.05  # the grip of fresh snow is a guess: results are also given for this much less and more
BELLY = 0.06  # metres from the wheels' ground to the robot's belly
SINK = 0.8  # of the depth, 1 - 100 / 500 kg/m3; what wheels leave behind is also how deep packed snow lies
UNDER_EVERGREEN = 0.5  # of the snow is missing there
ICE_SHARE = 0.02  # of the pavement where water froze again: salted sidewalk and ramps, and gutters
ICE_TILE = 512  # cells of 0.1 m; the pattern repeats after that, and a draw moves it
ICE_SIZE = 0.3  # metres, sigma of the pattern: patches are about half a metre wide
GUTTER = 0.4  # metres from the curb
PARKED = 2.4  # metres from the curb that cars do not drive on
DRAPE = 0.15  # metres, sigma: snow rounds off steps
STEEP_ROOF = 45  # degrees; steeper holds no snow

DRAPE_STEP, COVER_STEP = 0.001, 0.005  # of the two grids that depths come from
SLOPE_STEP = 0.0025  # slopes are rounded up to this
SEED = 83  # the draw on show: in the normal case it is in the middle half of 100, see reach.draws() and reach.usual()
WHEELBASE = 0.7  # metres, square over which a slope is taken: about the robot
ASSUMPTIONS = Path(__file__).resolve().parent.parent / "docs" / "ASSUMPTIONS.md"


class Limit(NamedTuple):
    grip: float
    drag: float
    climb: float  # steepest slope, rise over run, that this grip can push the robot up; below 0 it is stuck on the flat
    share: float  # of all sidewalk and ramps, no steeper than that


@dataclass
class Plan:
    """What does not change with the case or the depth: where snow can lie, who salts what and in which order, where ice can form.

    The orders and the place of the ice pattern are one draw, see draw()."""
    drape: np.ndarray  # metres the ground lies below its surroundings: that much more snow, or less, within limits
    cover: np.ndarray  # share of the snow that reaches the ground: 0 under roofs, less under evergreens
    zone: np.ndarray  # 0: nobody salts; then `needs`, from 1; then two for each street: beside the curb, and packed by cars
    needs: list  # by zone, the fronts that must all be salted
    fronts: list  # building ids
    order: list  # fronts, as numbers in `fronts`, in the order they are salted as the share grows
    streets: list  # names
    rank: list  # of each street: salted before those of a higher one
    road_order: list  # streets in the order they are salted
    road_cells: list  # cells of each street
    freezes: np.ndarray  # where ice can lie: sidewalk, ramps and gutters
    pattern: np.ndarray  # ICE_TILE square of 0.1 m cells: ice there or not
    slope: np.ndarray  # of road, sidewalk and ramp in SLOPE_STEP, straight up
    uphill: np.ndarray  # the way that is, 256 to a full turn, from east by south
    shift: tuple = (0, 0)  # of the pattern, in cells of 0.1 m
    seed: int = 0

    def ice(self):
        """Where water has frozen, if it was salted or is a gutter."""
        at = [(np.arange(m // 2) + d) % ICE_TILE for m, d in zip(self.freezes.shape, self.shift)]
        return _blocks(self.pattern[np.ix_(*at)]) & self.freezes

    def snow(self, depth):
        """Metres of fresh snow everywhere, before cars and salt, when `depth` lies on open flat ground."""
        return (depth + np.clip(self.drape, -0.7 * depth, depth)) * self.cover

    def packed(self):
        """Whether cars pack the snow, by zone."""
        z = np.arange(256) - len(self.needs) - 1
        return (z >= 0) & (z < 2 * len(self.streets)) & (z % 2 == 1)


@dataclass
class Season:
    name: str
    case: str
    top: np.ndarray  # surface the sensors see
    ride: np.ndarray  # surface the wheels rest on
    grip: np.ndarray
    drag: np.ndarray
    salted: np.ndarray
    ice: np.ndarray
    surface: np.ndarray  # one of SURFACES
    fronts: list  # ids of the buildings whose front is salted
    area: float  # share of sidewalk and ramps that is salted
    streets: list  # names of the salted ones
    belly: np.ndarray  # where the snow left beside the wheels reaches the belly
    climb: dict  # surface name: Limit
    within: float  # share of sidewalk and ramps no steeper than the robot can climb on what lies there


def _blocks(a):
    """A grid of 2 x 2 cells back at full size."""
    return np.repeat(np.repeat(a, 2, 0), 2, 1)


def _any(a):
    return a.reshape(len(a) // 2, 2, -1, 2).max((1, 3))


def _steepness(H, on):
    """The best plane through the cells of `on` within WHEELBASE, by 2 x 2 cells: slope in SLOPE_STEP rounded up, 0 elsewhere, and the way up."""
    m = len(H) // 2
    four = lambda a: a.reshape(m, 2, m, 2).sum((1, 3))
    w = four(on.astype(float))
    h = four(np.where(on, H - H.mean(), 0.0)) / np.maximum(w, 1)
    w = (w > 0).astype(float)
    x = (np.arange(m) - m / 2)[None] * 2 * CELL
    z = x.T
    size = int(WHEELBASE / (2 * CELL)) | 1
    mean = lambda a: uniform_filter(a * w, size, mode="constant")
    n = np.maximum(mean(np.ones_like(h)), 1e-9)
    mx, mz, mh = mean(x) / n, mean(z) / n, mean(h) / n
    xx, zz, xz = mean(x * x) / n - mx**2, mean(z * z) / n - mz**2, mean(x * z) / n - mx * mz
    xh, zh = mean(x * h) / n - mx * mh, mean(z * h) / n - mz * mh
    det = xx * zz - xz**2
    ok = (w > 0) & (det > 1e-7)  # a strip one cell wide has no slope across
    safe = np.where(ok, det, 1)
    east, south = (xh * zz - zh * xz) / safe, (zh * xx - xh * xz) / safe
    slope = np.hypot(east, south)
    code = np.ceil(np.round(np.where(ok, slope, 0) / SLOPE_STEP, 2)).clip(0, 255).astype(np.uint8)
    return code, np.round(np.arctan2(south, east) / (2 * np.pi) * 256).astype(int).astype(np.uint8)  # 256 is 0 again


def _zones(g, buildings):
    """Who salts each cell of sidewalk and ramp. A front is the sidewalk nearest one building, however far that is."""
    zone, needs, ids = np.zeros(g.S.shape, np.uint8), [], []
    i, j = np.nonzero(g.S == SIDEWALK)
    if not buildings or not len(i):
        return zone, needs, ids
    nearest = shapely.STRtree([b.outline for b in buildings]).nearest(shapely.points(g.x[j], g.z[i]))
    known, front = np.unique(nearest, return_inverse=True)
    ids, needs = [buildings[k].id for k in known], [[k] for k in range(len(known))]
    zone[i, j] = front + 1
    # A ramp belongs to the two fronts nearest to it along the same sidewalk
    pavement = np.isin(g.S, [SIDEWALK, RAMP])
    piece = label(pavement, np.ones((3, 3)))[0]
    a, c = np.nonzero(g.S == RAMP)
    if len(a):
        spots = np.array([r.point for r in g.ramps]) + np.array([np.multiply(r.out, r.run / 2) for r in g.ramps])
        ramp = ((g.x[c][:, None] - spots[:, 0])**2 + (g.z[a][:, None] - spots[:, 1])**2).argmin(1)
        for r in np.unique(ramp):
            own = a[ramp == r], c[ramp == r]
            far = np.hypot(g.x[j] - spots[r, 0], g.z[i] - spots[r, 1])
            far[~np.isin(piece[i, j], np.unique(piece[own]))] = np.inf
            by = np.full(len(known), np.inf)
            np.minimum.at(by, front, far)
            needs.append([int(k) for k in np.argsort(by)[:2] if np.isfinite(by[k])])
            zone[own] = len(needs) if needs[-1] else 0
    return zone, needs, ids


def _roads(g, zone, first):
    """Add the streets to `zone`, from `first` on: (names, order but for chance, cells of each). A road cell belongs to the nearest street line."""
    i, j = np.nonzero(g.S == ROAD)
    known = g.manifest.get("street_names", {})
    lines = [(known.get(str(k), (str(k), 0)), line) for k, line in g.streets.items()] or [(("", 0), shapely.Point(0, 0))]
    if not len(i):
        return [], [], []
    names = sorted({name for (name, _), _ in lines})
    of = np.array([names.index(name) for (name, _), _ in lines])[shapely.STRtree([q for _, q in lines]).nearest(shapely.points(g.x[j], g.z[i]))]
    driven = distance_transform_edt(np.pad(g.S == ROAD, 1, mode="edge"))[1:-1, 1:-1] * CELL > PARKED
    zone[i, j] = first + 2 * of + driven[i, j]
    assert first + 2 * len(names) <= 256
    arterial = {name: max(c for (other, c), _ in lines if other == name) for name in names}
    rank = [(not arterial[name]) * 2 + (name != FIRST_STREET) for name in names]
    return names, rank, np.bincount(of, minlength=len(names)).tolist()


def lay(g, buildings, trees, seed=SEED):
    """The Plan for this ground. It is the slow part, so it can be given to make()."""
    road, pavement = g.S == ROAD, np.isin(g.S, [SIDEWALK, RAMP])
    # Snow rounds off steps: less on an edge, more at its foot
    H = g.H.astype(float)
    drape = (np.clip(gaussian_filter(H, DRAPE / CELL) - H, -0.7 * DEEPEST, DEEPEST) / DRAPE_STEP).round() * DRAPE_STEP
    cover = np.ones(g.S.shape)
    for t in trees:
        if t.evergreen:
            i, j = (slice(*np.searchsorted(v, (c - t.crown_m / 2, c + t.crown_m / 2))) for v, c in ((g.z, t.z), (g.x, t.x)))
            inner = t.crown_m / 2 - np.hypot(g.x[None, j] - t.x, g.z[i, None] - t.z)
            cover[i, j] = np.minimum(cover[i, j], 1 - UNDER_EVERGREEN * np.clip(inner / 0.5, 0, 1))
    cover[things.blocked(g, buildings, [])] = 0
    cover = (cover / COVER_STEP).round() * COVER_STEP
    zone, needs, ids = _zones(g, buildings)

    curb = distance_transform_edt(g.S != CURB) * CELL if (g.S == CURB).any() else np.full(g.S.shape, np.inf)
    freezes = (pavement | road) & _blocks(_any(pavement | (road & (curb <= GUTTER))))  # by 2 x 2 cells, like the slope
    wave = gaussian_filter(np.random.default_rng(0).standard_normal((ICE_TILE, ICE_TILE)), ICE_SIZE / (2 * CELL), mode="wrap")
    (walk, up), (drive, over) = _steepness(H, pavement), _steepness(H, road)
    walk, drive = walk * _any(pavement), drive * _any(road)
    slope, uphill = (_blocks(a) * (pavement | road) for a in (np.maximum(walk, drive), np.where(walk >= drive, up, over)))
    streets, rank, road_cells = _roads(g, zone, len(needs) + 1)
    return draw(Plan(drape=drape.astype(np.float32), cover=cover.astype(np.float32), zone=zone, needs=needs, fronts=ids, order=[],
                     streets=streets, rank=rank, road_order=[], road_cells=road_cells, freezes=freezes,
                     pattern=wave > np.quantile(wave, 1 - ICE_SHARE), slope=slope, uphill=uphill), seed)


def draw(plan, seed):
    """The same plan with other luck: who salts first, and where the ice pattern lies."""
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(plan.fronts)).tolist()
    chance = rng.permutation(len(plan.streets))
    return replace(plan, order=order, road_order=sorted(range(len(plan.streets)), key=lambda k: (plan.rank[k], chance[k])),
                   shift=tuple(rng.integers(0, ICE_TILE, 2).tolist()), seed=seed)


def _salting(plan, share, roads):
    """(fronts that are salted, streets that are, whether each zone is)."""
    done = plan.order[: int(share * len(plan.order) + 0.5)]  # halves up, as on the page
    # As many whole streets as come closest to the share of road area
    total = np.cumsum([0] + [plan.road_cells[k] for k in plan.road_order])
    streets = plan.road_order[: int(np.abs(total - roads * total[-1]).argmin())]
    zones = [False] + [set(n) <= set(done) for n in plan.needs] + [k in streets for k in range(len(plan.streets)) for _ in range(2)]
    return done, streets, np.array(zones + [False] * (256 - len(zones)))


def drag(name, case, depth):
    """Share of the wheel's load, for the number of a case. In fresh snow it grows with how deep the wheels sink, which is with
    the depth, but it is never less than on packed snow, where they hardly sink."""
    base = DRAG[name][case]
    if name in ("fresh snow", "ice under snow"):
        return max(round(base * depth / DRAG_DEPTH, 6), DRAG["packed snow"][case])
    return base


def _limits(steepness, cases, depth, more=0.0):
    """What each surface allows. steepness[v]: cells of sidewalk and ramp with slope v; cases: numbers of the grip and the drag case; more: added to the grip of fresh snow."""
    out = {}
    for name in NAMES:
        grip, pull = GRIP[name][cases[0]] + more * (name == "fresh snow"), drag(name, cases[1], depth)
        # Pushing uphill by grip alone: grip * load across the slope >= weight along it + drag * the same load
        climb = round(grip - pull, 6)
        out[name] = Limit(grip, pull, climb, _share(steepness, climb))
    return out


def _share(steepness, climb):
    most = int(np.floor(climb / SLOPE_STEP + 1e-6))
    return float(steepness[: most + 1].sum() / max(steepness.sum(), 1)) if most >= 0 else 0.0


def _steps(climb):
    """The steepest slope code on each of SURFACES, -1 if the robot is stuck there."""
    return np.array([max(int(np.floor(climb[n].climb / SLOPE_STEP + 1e-6)), -1) for n in NAMES])


def make(g, buildings, trees, name, case="normal", seed=SEED, plan=None, salted=None, roads=ROADS, depth=DEPTH, ice=True, more_grip=0.0):
    """The season on this ground. `salted` is a share of fronts, if not the one of the case; `roads` of road area; `depth` in metres.

    Without `ice` there is none, to see how much rests on it. `more_grip` is added to the grip of fresh snow, for the same reason. `plan` is lay() for the same ground, buildings, trees and seed, if it is there already.
    """
    if (name not in ("summer", "winter") or case not in CASES or (salted is not None and not 0 <= salted <= 1)
            or not 0 <= roads <= 1 or not 0 <= depth <= DEEPEST):
        raise ValueError(f"no season {name!r}, case {case!r}, salted {salted!r}, roads {roads!r}, depth {depth!r}")
    k = CASES.index(case)
    H, no = g.H.astype(np.float32), np.zeros(g.S.shape, bool)
    plan = plan or lay(g, buildings, trees, seed)
    walk = np.isin(g.S, [SIDEWALK, RAMP])
    steepness = np.bincount(plan.slope[walk], minlength=256)
    limits = _limits(steepness, (k, k), depth, more_grip)
    if name == "summer":
        only = {NAMES[DRY]: limits[NAMES[DRY]]}
        return Season(name, case, H.copy(), H.copy(), np.full_like(H, GRIP["dry concrete"][k]), np.zeros_like(H), no, no.copy(),
                      np.zeros(g.S.shape, np.uint8), [], 0.0, [], no.copy(), only, only[NAMES[DRY]].share)
    done, streets, zones = _salting(plan, SALTED[k] if salted is None else salted, roads)
    clear = zones[plan.zone]
    ice = plan.ice() & (clear | (g.S == ROAD)) if ice else no
    packed = plan.packed()[plan.zone]
    surface = np.full(g.S.shape, FRESH, np.uint8)
    surface[packed] = PACKED
    surface[ice] = HIDDEN
    bare = clear | (depth == 0)
    surface[bare] = WET
    surface[bare & ice] = ICE
    snow = np.where(bare, 0, plan.snow(depth) * np.where(packed, 1 - SINK, 1)).astype(np.float32)
    sunk = np.where(packed, 0, SINK * snow).astype(np.float32)
    grip, pull = (np.array([getattr(limits[n], q) for n in NAMES], np.float32)[surface] for q in ("grip", "drag"))
    can = plan.slope[walk] <= _steps(limits)[surface[walk]]
    return Season(name, case, H + snow, H + (snow - sunk), grip, pull, clear, ice, surface, [plan.fronts[f] for f in sorted(done)], float(clear[walk].mean()) if walk.any() else 0.0,
                  [plan.streets[q] for q in sorted(streets)], sunk > BELLY, {n: limits[n] for n in NAMES[WET:]},
                  float(can.mean()) if can.size else 0.0)


def table(g, plan, depth=DEPTH):
    """Every mix of grip, drag and share salted at one depth: climb on fresh snow, and share of the sidewalk within the robot's reach."""
    walk = np.isin(g.S, [SIDEWALK, RAMP])
    slope, zone, ice, rows = plan.slope[walk], plan.zone[walk], plan.ice()[walk], []
    steepness = np.bincount(slope, minlength=256)
    for c, share in enumerate(SALTED):
        clear = _salting(plan, share, ROADS)[2][zone]
        surface = np.where(clear, np.where(ice, ICE, WET), FRESH)
        for a in range(3):
            for b in range(3):
                limits = _limits(steepness, (a, b), depth)
                rows.append(dict(grip=CASES[a], drag=CASES[b], salted=CASES[c], climb=limits["fresh snow"].climb,
                                 within=float((slope <= _steps(limits)[surface]).mean()), normal=a == b == c == 1))
    return rows


def holds_snow(height):
    """Which cells of a roof grid (1 m, NaN outside) are flat enough for snow.

    A cell is steep if the roof keeps rising or falling through it. A step on one side only is a wall, not a slope.
    """
    rise = []
    for axis in (0, 1):
        d = np.nan_to_num(np.diff(height, axis=axis))
        before, after = np.insert(d, 0, 0, axis), np.insert(d, d.shape[axis], 0, axis)
        rise.append(np.where(before * after > 0, np.minimum(np.abs(before), np.abs(after)), 0))
    return np.hypot(*rise) <= np.tan(np.radians(STEEP_ROOF)) * things.ROOF_CELL + 1e-9


def assumptions(path=ASSUMPTIONS):
    """The winter part of docs/ASSUMPTIONS.md: groups with a title, an id, a text and rows of what, low, normal, high, basis."""
    groups = []
    part = re.search(r"^## Winter\n(.*?)(?=^## |\Z)", Path(path).read_text(), re.S | re.M).group(1)
    for block in re.split(r"^### ", part, flags=re.M)[1:]:
        title, _, rest = block.partition("\n")
        lines = [q.strip() for q in rest.splitlines() if q.strip()]
        rows = [[c.strip() for c in q.strip("|").split("|")] for q in lines if q.startswith("|")][2:]
        groups.append(dict(id="winter_" + re.sub(r"\W+", "_", title.lower()).strip("_"), title=title,
                           text=" ".join(q for q in lines if not q.startswith("|")),
                           rows=[dict(zip(("what", "low", "normal", "high", "basis"), r, strict=True)) for r in rows]))
    return groups
