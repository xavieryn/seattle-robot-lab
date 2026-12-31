"""The ground of the block on a 0.05 m grid: elevation, surface, and which cells are measured.

Elevation comes from LiDAR. Curb steps are taken off the points, the points smoothed, and the
steps put back, so smoothing neither rounds a curb nor lets it tilt the ground beside it.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np
import shapely
from scipy.interpolate import LinearNDInterpolator, RegularGridInterpolator
from scipy.ndimage import distance_transform_edt, label, uniform_filter
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from seattle import curbs, fetch, frame

ROAD, CURB, SIDEWALK, RAMP, VERGE, YARD, BUILDING = range(7)
CELL = 0.05
NODE = 0.25  # metres between points where the smooth surface is fitted
SMOOTH = 0.7  # metres, sigma of the smoothing
NEIGHBOURS = 16
SUPPORT = 1.0  # measured: at least 3 ground points this near
INCH = 0.0254
USUAL_WIDTH = 72  # inches, every known sidewalk here
CURB_TOP = 0.15  # metres, 6 inch
CORNER_RADIUS = 3.0  # metres, assumed
FADE = 4.0, 8.0  # metres past the curb over which its step fades from the bookkeeping
RAMP_SLOPE, RAMP_LONGEST, FLARE_SLOPE = 0.083, 4.6, 0.10
RAMP_REACH = 3.0
RAMP_FIT = 2.5  # metres around a ramp whose points decide its direction
POINT_NOISE = 0.02  # metres, of the points around a fitted ramp
DECIDED = 4.0  # how much better the better direction must fit; at this density made-up ramps are then wrong 1 time in 50
RAMP_RUNS = 0.6, 2.0  # metres, lengths a ramp fitted to the points may have
NO_RAMP = 1.5  # misfit per point over which the points are no ramp
COMPASS = dict(N=(0, -1), S=(0, 1), E=(1, 0), W=(-1, 0))
RAMP_TOO_STEEP = 0.30  # the city's 8.3% on top of the steepest street here, 22%
TOO_STEEP = 0.40  # pavement over half a metre; Seattle's steepest streets are about 26%
DISAGREE = 0.15  # metres between the surface and the raw points near it
ROBOT = 0.67  # metres, width of the robot
ROLL_OFF = 0.6  # metres from the curb where a crossing starts and ends
CROSSING_SHORTEST, CROSSING_LONGEST = 5.0, 30.0
CROSSING_ANGLE = 60  # degrees, least angle between a crossing and the street
MAPPED_REACH = 5.0  # metres: a corner has a city ramp if one is this near (here all are under 4.2 or over 8)
ESTIMATED, MEASURED, MODELLED = range(3)  # Q: modelled is within curbs.MIXED of a curb, where no point was used
CURB_CASES = {  # what if the curb heights are wrong
    "as recorded": {}, "measured curbs only": dict(measured_only=True), "2 cm higher": dict(higher=0.02),
    "5 cm higher": dict(higher=0.05), "5 cm lower": dict(higher=-0.05)}
BUILD = Path(__file__).resolve().parent.parent / "build"


class Spec(NamedTuple):
    strip: float  # metres from curb face to sidewalk
    width: float
    source: str


class Walk(NamedTuple):
    street_id: int
    side: int
    spec: Spec
    filler: float | None  # inches, as the city gives it
    shape: shapely.Geometry


class Ramp(NamedTuple):
    id: str
    point: tuple  # on the curb face
    out: tuple  # unit vector, from road to sidewalk
    width: float
    height: float
    run: float
    slope: float  # as built, rise over run
    note: str
    landing: float = 0.0  # metres of pavement drawn through the verge, from the ramp to its sidewalk
    source: str = "estimated"  # of direction and slope: LiDAR, if the raw points decide
    faces: str = "curb"  # square to the curb, or the city's direction
    direction_note: str = ""
    lidar_slope: float = np.nan  # rise of the surface fitted to the raw points, and its standard error
    lidar_error: float = np.nan
    lidar_points: int = 0
    margin: float = 0.0  # how much better the better direction fits, over DECIDED if decided
    other: tuple = ()  # (point, out) if it faced as the city says
    city_off: float = 0.0  # degrees between that and square to the curb


class Part(NamedTuple):
    area: float  # m2 of sidewalk and ramp the robot can cover
    at: tuple  # a point in it
    ramps: list
    cells: np.ndarray  # row, column of every such cell
    why: str  # what cuts it off from the largest part


class Network(NamedTuple):
    parts: list  # largest first
    crossings: list  # pairs of ramp ids, or "corner x z" where a curb is climbed
    too_narrow: float  # m2 of sidewalk and ramp the robot cannot cover
    steps: dict  # each ramp or corner it may use: ("ramp slope", rise over run) or ("curb height", metres)


@dataclass
class Ground:
    H: np.ndarray
    S: np.ndarray
    Q: np.ndarray  # where the height comes from: ESTIMATED, MEASURED or MODELLED
    x: np.ndarray
    z: np.ndarray
    curbs: list
    walks: list
    ramps: list
    streets: dict
    manifest: dict

    @property
    def M(self):
        """Measured cells."""
        return self.Q == MEASURED


def sidewalk(surface, width=None, filler=None, curb="measured"):
    """City attributes (inches) to metres; None where the city says there is no sidewalk."""
    if surface == "UIMPRV":
        return None
    known = bool(width) and filler is not None and curb == "measured"
    return Spec((filler or 0) * INCH, (width or USUAL_WIDTH) * INCH, "measured" if known else "estimated")


def _band(line, side, near, far):
    """The strip between two distances to one side of a line."""
    a, b = (shapely.get_coordinates(line.offset_curve(side * d) if d else line) for d in (near, far))
    return shapely.make_valid(shapely.Polygon(np.vstack([a, b[::-1]])))


def _compass(line, side):
    """City letter of the side: N, S, E or W."""
    (x0, z0), (x1, z1) = line.coords[0], line.coords[-1]
    x, z = -(z1 - z0) * side, (x1 - x0) * side
    return ("E" if x > 0 else "W") if abs(x) > abs(z) else ("S" if z > 0 else "N")


def _shapes(streets, found, sidewalks):
    lines = {f["attributes"]["COMPKEY"]: f["geometry"] for f in streets}
    offset = {(c.street_id, c.side): c.line.interpolate(0.5, normalized=True).distance(lines[c.street_id]) for c in found}
    road = shapely.union_all([_band(lines[k], side, 0, e) for (k, side), e in offset.items()])
    road = road.buffer(CORNER_RADIUS).buffer(-CORNER_RADIUS)
    city = {(f["attributes"]["SEGKEY"], f["attributes"]["SIDE"]): f["attributes"] for f in sidewalks}
    walks, strips = [], []
    for c in found:
        a, e = city.get((c.street_id, _compass(lines[c.street_id], c.side))), offset[c.street_id, c.side]
        spec = a and sidewalk(a["SURFTYPE"], a["SW_WIDTH"], a["FILLERWID"], c.source)
        if spec:
            near = e + spec.strip
            shape = _band(lines[c.street_id], c.side, near, near + spec.width).difference(road)
            walks.append(Walk(c.street_id, c.side, spec, a["FILLERWID"], shape))
            if spec.strip:
                strips.append(_band(lines[c.street_id], c.side, e, near))
    return lines, road, walks, shapely.union_all(strips)


def _curb_height(found, xz):
    """Height of the nearest curb, blended where two are near (corners)."""
    d = np.array([shapely.distance(c.line, shapely.points(xz)) for c in found])
    w = 1 / np.maximum(d, 0.05) ** 4
    return (w * np.array([c.height for c in found])[:, None]).sum(0) / w.sum(0)


def _fade(d):
    return np.clip((FADE[1] - d) / (FADE[1] - FADE[0]), 0, 1)


def _place_ramps(city, road, walks, found):
    pavement = shapely.union_all([w.shape for w in walks])
    corners = shapely.MultiPoint(shapely.get_coordinates(pavement.simplify(0.2)))
    placed, listed = [], []
    for f in city:
        a, p = f["attributes"], f["geometry"]
        why = None
        if a["STYLE"] == "NORAMP":
            why = "the city says there is no ramp"
        elif not a["RAMP_WIDTH"]:
            why = "no width or style in the city data"
        elif p.distance(corners) > RAMP_REACH:
            why = f"{p.distance(corners):.1f} m from the nearest sidewalk corner"
        foot = road.boundary.interpolate(road.boundary.project(p))
        if not why and foot.distance(p) > RAMP_REACH:
            why = f"{foot.distance(p):.1f} m from the nearest curb"
        if why:
            listed.append(dict(id=a["UNITID"], why=why, x=round(p.x, 1), z=round(p.y, 1),
                               mapped=bool(a["RAMP_WIDTH"]) and a["STYLE"] != "NORAMP"))
            continue
        s = road.boundary.project(foot)
        q, r = (np.array(road.boundary.interpolate(s + e).coords[0]) for e in (-0.1, 0.1))
        out = np.array([-(r - q)[1], (r - q)[0]]) / np.linalg.norm(r - q)
        if road.contains(shapely.Point(np.array(foot.coords[0]) + 0.05 * out)):
            out = -out
        h = float(_curb_height(found, np.array(foot.coords))[0])
        # The way the city says it faces, and where a line that way through the city's point meets the curb.
        way = np.sum([COMPASS[c] for c in a["DIRECTION"].strip()], axis=0, dtype=float)
        way /= np.linalg.norm(way)
        at = np.array(p.coords[0])
        there = shapely.LineString([at - RAMP_REACH * way, at + RAMP_REACH * way]).intersection(road.boundary)
        there = min((q.coords[0] for q in shapely.get_parts(there) if not q.is_empty), key=lambda q: np.linalg.norm(q - at), default=foot.coords[0])
        placed.append(Ramp(a["UNITID"], foot.coords[0], tuple(out), a["RAMP_WIDTH"] * INCH, h, 0.0, 0.0, "", other=(there, tuple(-way)),
                           city_off=round(float(np.degrees(np.arccos(np.clip(-way @ out, -1, 1)))))))
    return placed, listed


def _spread(miss):
    return dict(points=len(miss), median=round(float(np.median(miss)), 3), p95=round(float(np.percentile(miss, 95)), 3),
                worst=round(float(miss.max()), 3))


def _held_out(points, z, paved, folds=10):
    """How far each point lies above a surface smoothed from the other points: the honest error of a height."""
    fold, miss = np.random.default_rng(0).integers(folds, size=len(points)), np.empty(len(points))
    for k in range(folds):
        for m in (paved, np.ones(len(points), bool)):  # as in build(): pavement from pavement points alone
            ask, know = (fold == k) & (paved if m is paved else ~paved), (fold != k) & m
            miss[ask] = z[ask] - _smooth(points[know], z[know], points[ask])
    return miss


def _smooth(points, z, nodes):
    """Weighted plane through the nearest points at every node, far-off points counting less.

    Where points are too far away, straight lines between the nearest good nodes.
    """
    tree = cKDTree(points)
    with ThreadPoolExecutor() as pool:  # every node is on its own
        fits = pool.map(lambda part: _planes(tree, points, z, part), np.array_split(nodes, len(nodes) // 50_000 + 1))
    height, distance = (np.concatenate(k) for k in zip(*fits))
    good = (distance[:, 7] < 1.5) & (distance[:, 2] <= SUPPORT)
    height[~good] = LinearNDInterpolator(nodes[good], height[good])(nodes[~good])
    lost = np.isnan(height)  # beyond the outermost good nodes
    height[lost] = height[~lost][cKDTree(nodes[~lost]).query(nodes[lost])[1]] if lost.any() else 0
    return height


def _planes(tree, points, z, nodes):
    """Height of the fitted plane at each node, and the distances to its points."""
    distance, i = tree.query(nodes, k=NEIGHBOURS)
    d = points[i] - nodes[:, None]
    a = np.concatenate([np.ones((*d.shape[:2], 1)), d], 2)
    w = np.exp(-0.5 * (distance / np.maximum(SMOOTH, distance[:, 7:8] / 2)) ** 2)
    keep = np.eye(3) * [0, 0.05, 0.05]  # leans to level where points cannot tell the slope
    near = w
    for _ in range(6):
        aw = a * w[..., None]
        fit = np.linalg.solve(np.einsum("nki,nkj->nij", aw, a) + keep, np.einsum("nki,nk->ni", aw, z[i])[..., None])[..., 0]
        # Far-off points fade out gradually: a hard limit would make neighbouring nodes jump.
        w = near / (1 + ((z[i] - np.einsum("nki,ni->nk", a, fit)) / 0.05) ** 2)
    return fit[:, 0], distance


def _fit_ramp(r, road_level, plain, surface):
    """Run and slope from the road to the ground that is there, or None and a reason.

    The run whose slope is nearest to the raw points', if they decided. Else the shortest within the city's
    8.3%; on a hill that no run can meet, the flattest one.
    """
    out, foot = np.array(r.out), np.array(r.point)
    low = road_level((foot - 2 * CELL * out)[::-1])[0]
    runs = np.arange(0.3, RAMP_LONGEST + 0.01, CELL)
    line = foot + np.arange(0.3, RAMP_LONGEST + 0.51, CELL)[:, None] * out
    walkable = np.isin(surface((line)[:, ::-1]), [SIDEWALK, VERGE, CURB])
    height = plain(line[:, ::-1])
    room = walkable.argmin() if not walkable.all() else len(walkable)
    half = round(0.5 / CELL)  # to stand on at the top
    slopes = (height[: len(runs)] - low) / runs
    landing = np.array([np.abs(np.diff(height[i : i + half : 2])).max() / (2 * CELL) if i + half <= room else np.inf
                        for i in range(len(runs))])
    ok = landing <= RAMP_TOO_STEEP
    if not ok.any():
        return None, "no room for half a metre of landing on pavement that is not too steep"
    good = np.flatnonzero(ok & (np.abs(slopes) <= RAMP_SLOPE))
    if r.source == "LiDAR":  # as long as the points say
        short = np.flatnonzero(ok & (runs <= RAMP_RUNS[1] + 1e-9))
        good = short[[np.abs(slopes[short] - r.lidar_slope).argmin()]] if len(short) else good
    i = good[0] if len(good) else np.flatnonzero(ok)[np.abs(slopes[ok]).argmin()]
    if abs(slopes[i]) > RAMP_TOO_STEEP:
        return None, f"the ground rises {slopes[i]:.0%} there"
    note = "" if len(good) else f"steeper than the city's 8.3%: the hill leaves nothing flatter within {RAMP_LONGEST} m"
    return r._replace(run=float(runs[i]), slope=float(slopes[i]), note=note), ""


def _face(r, points, kind):
    """The ramp turned square to the curb or as the city says, whichever the raw points fit better.

    Road, sidewalk and ramp are fitted together, once for each direction. The ramp is estimated, and stays
    square to the curb, if the points cannot tell the two apart or look like no ramp.
    """
    ours = (r.point, r.out)
    near = np.isin(kind, [ROAD, CURB, SIDEWALK, RAMP, VERGE]) & (np.linalg.norm(points[:, :2] - r.point, axis=1) < RAMP_FIT)
    points, on_road = points[near, :3], kind[near] == ROAD
    if min(on_road.sum(), (~on_road).sum()) < 8:
        return r._replace(source="estimated", direction_note="too few points", lidar_points=len(points))
    fits = [_ramp_shape(points, on_road, *way, r.width) for way in (ours, r.other or ours)]
    best = int(fits[1][2] < fits[0][2])
    spread = max(1.0, fits[best][2] / len(points))
    margin = abs(fits[0][2] - fits[1][2]) / spread
    if spread > NO_RAMP:
        best, note = 0, "the points behind it do not look like a ramp and a flat sidewalk"
    elif margin < DECIDED:
        best, note = 0, "the points cannot tell the city's direction from square to the curb"
    else:
        note = "the points fit " + ("the city's direction" if best else "square to the curb") + " better"
    decided = spread <= NO_RAMP and margin >= DECIDED
    (point, out), (slope, error, _) = (ours, r.other)[best], fits[best]
    return r._replace(point=tuple(point), out=tuple(out), source="LiDAR" if decided else "estimated", faces="city" if best else "curb",
                      direction_note=note, lidar_slope=slope, lidar_error=error, lidar_points=len(points), margin=margin)


def _ramp_shape(points, on_road, foot, out, width):
    """(slope, its standard error, misfit) of road, sidewalk and ramp fitted together to the points around a ramp.

    Two planes, and between them a ramp that rises along `out` from the road until it meets the sidewalk, with
    flares. The slope is the rise of that surface over the ramp's length. The misfit counts squares in units of POINT_NOISE.
    """
    d, out, z = points[:, :2] - foot, np.array(out), points[:, 2]
    across = np.array([-out[1], out[0]])

    def surface(q, d, on_road):
        t = np.maximum(d @ out, 0)
        ramp = q[0] + (d - t[:, None] * out) @ q[1:3] + q[6] * t + FLARE_SLOPE * np.maximum(np.abs(d @ across) - width / 2, 0)
        return np.where(on_road, q[0] + d @ q[1:3], np.minimum(q[3] + d @ q[4:6], ramp))

    def rise(q):
        height, gain = q[3] - q[0], q[6] - out @ q[4:6]
        run = np.clip(height / gain if height > 0 and gain > 1e-3 else 0, *RAMP_RUNS)
        return (surface(q, run * out[None], np.zeros(1, bool))[0] - q[0]) / run

    def miss(q):  # and a weak pull to the city's usual slope, for ramps that hardly show
        return np.append((surface(q, d, on_road) - z) / POINT_NOISE, (q[6] - RAMP_SLOPE) / 0.15)

    plane = lambda m: np.linalg.lstsq(np.column_stack([np.ones(m.sum()), d[m]]), z[m], rcond=None)[0]
    road, walk = plane(on_road), plane(~on_road)
    best = min((least_squares(miss, [*road, walk[0] + up, *walk[1:], slope], loss="soft_l1")
                for slope in (0.0, 0.1, 0.25) for up in (0, 0.08)), key=lambda f: f.cost)
    slope_by = np.array([(rise(best.x + e) - rise(best.x - e)) / 2e-4 for e in np.eye(7) * 1e-4])
    spread = max(1.0, 2 * best.cost / len(z))
    error = np.sqrt(slope_by @ np.linalg.pinv(best.jac.T @ best.jac) @ slope_by * spread)
    return float(rise(best.x)), float(error), float(2 * best.cost)


def _landing(S, x, z, r):
    """Cells from the ramp's top to where a robot fits on the sidewalk, and the distance; verge only."""
    out, reach = np.array(r.out), RAMP_REACH + r.width
    end = np.array(r.point) + r.run * out
    i, j = (slice(max(int((e - v[0] - reach) / CELL), 0), max(int((e - v[0] + reach) / CELL), 0)) for v, e in ((z, end[1]), (x, end[0])))
    X, Z = np.meshgrid(x[j], z[i])
    walk = S[i, j] == SIDEWALK
    fits = distance_transform_edt(np.pad(walk, 1))[1:-1, 1:-1] * CELL >= ROBOT / 2
    far = np.where(fits, np.hypot(X - end[0], Z - end[1]), np.inf)
    if not far.size or far.min() > RAMP_REACH:
        return None, 0.0
    goal = np.array([X.flat[far.argmin()], Z.flat[far.argmin()]])
    path = shapely.LineString([end, goal]).buffer(r.width / 2)
    new = _cells(path, X, Z) & (S[i, j] == VERGE)
    row, column = np.nonzero(new)
    return (row + i.start, column + j.start), float(far.min()) if len(row) else 0.0


def _cells(shape, X, Z):
    shapely.prepare(shape)
    return shapely.contains_xy(shape, X, Z)


def slopes_percent(g):
    """(ground, LiDAR) slope along every street with over 30 m between corners on the block."""
    return [(r["ground"], r["lidar"]) for r in g.manifest["street_slope"]["segments"]]


def _slopes(H, x, z, streets, points):
    x0, z0, x1, z1 = frame.BLOCK
    rows = []
    read = RegularGridInterpolator((z, x), H)
    for f in streets:
        a, line = f["attributes"], f["geometry"]
        s = np.arange(curbs.CORNER, line.length - curbs.CORNER, 0.5)
        p = shapely.get_coordinates(shapely.line_interpolate_point(line, s))
        ok = (p[:, 0] > x0 + 1) & (p[:, 0] < x1 - 1) & (p[:, 1] > z0 + 1) & (p[:, 1] < z1 - 1)
        if ok.sum() * 0.5 <= 30:
            continue
        s, p = s[ok], p[ok]
        ps, pd = curbs.along_across(line, points[:, :2])
        m = (ps >= s[0]) & (ps <= s[-1]) & (np.abs(pd) < 1)
        city = a["SLOPE_PCT"]
        row = dict(street_id=a["COMPKEY"], street=a["UNITDESC"], length=round(float(s[-1] - s[0]), 1),
                   ground=round(abs(float(np.polyfit(s, read(p[:, ::-1]), 1)[0])) * 100, 2),
                   lidar=round(abs(float(np.polyfit(ps[m], points[m, 2], 1)[0])) * 100, 2), city=city)
        row["note"] = "" if city is None or abs(row["ground"] - city) <= 4 else (
            f"City {city}% is over 4 points from the ground here. The LiDAR points themselves give {row['lidar']}% "
            f"over the {row['length']:.0f} m between corners inside the block; the city gives one whole number for "
            "the whole street and does not say how it was found.")
        rows.append(row)
    return rows


def _corners(g):
    """Where a robot without a ramp would step off: each sidewalk carried on in its own direction to the road.

    Name, where a crossing starts, a place on the sidewalk, curb height, whether that curb was measured,
    and whether the city maps a ramp at this corner.
    """
    ramps = [r.point for r in g.ramps] + [(r["x"], r["z"]) for r in g.manifest.get("ramps", {}).get("not_placed", ()) if r["mapped"]]
    found = []
    for k, a in enumerate(g.walks):
        for b in g.walks[k + 1:]:
            square = a.shape.intersection(b.shape)
            if a.street_id == b.street_id or square.is_empty:
                continue
            middle = np.array(square.centroid.coords[0])
            for w in (a, b):
                line = g.streets[w.street_id]
                s = line.project(shapely.Point(middle))
                p, q = (np.array(line.interpolate(v).coords[0]) for v in (max(s - 1, 0), min(s + 1, line.length)))
                for way in ((q - p) / np.linalg.norm(q - p), (p - q) / np.linalg.norm(q - p)):
                    steps = middle + np.arange(0, 8, CELL)[:, None] * way
                    kind = _look(g, steps)
                    if (kind == ROAD).any() and np.isin(kind[: (kind == ROAD).argmax()], [SIDEWALK, CURB, RAMP]).all():
                        foot = steps[(kind == ROAD).argmax()]
                        nearest = min(g.curbs, key=lambda c: c.line.distance(shapely.Point(foot)))
                        found.append((f"corner {foot[0]:.1f} {foot[1]:.1f}", foot + ROLL_OFF * way, middle,
                                      float(_curb_height(g.curbs, foot[None])[0]), nearest.source == "measured",
                                      bool(len(ramps)) and np.linalg.norm(np.array(ramps) - middle, axis=1).min() < MAPPED_REACH))
    return found


def _look(g, xy, grid=None):
    """Surface (or another grid) at points, -1 outside."""
    grid = g.S if grid is None else grid
    j, i = (np.floor((xy[:, k] - v[0]) / CELL + 0.5).astype(int) for k, v in ((0, g.x), (1, g.z)))
    ok = (i >= 0) & (i < len(g.z)) & (j >= 0) & (j < len(g.x))
    return np.where(ok, grid[i.clip(0, len(g.z) - 1), j.clip(0, len(g.x) - 1)].astype(int), -1)


def usable_at(g, max_ramp_slope, max_curb=0.0, closed=None, any_corner=False, measured_only=False, higher=0.0):
    """The network for a robot with these limits. Ramps only: the slope of sidewalks and roads is not looked at.

    Streets are crossed only at corners where the city maps a ramp, as in the spec; `any_corner` also lets the
    robot climb down at corners without one. `measured_only` climbs no curb whose height is an estimate, and
    `higher` adds metres to every curb it climbs. Ramps stay as they are in both.
    """
    return _join(g, _pavement(g, closed, max_ramp_slope), max_curb, any_corner, measured_only, higher)


def usable_cases(g, max_ramp_slope, max_curb, closed=None, any_corner=False, pavement=None, why=True):
    """usable_at for each of CURB_CASES: how much of the answer rests on the curb heights.

    `pavement` is the slow part, _pavement() for these ramps, if it is there already.
    """
    pavement = pavement or _pavement(g, closed, max_ramp_slope)
    return {name: _join(g, pavement, max_curb, any_corner, why=why, **case) for name, case in CURB_CASES.items()}


def network(g, closed=None):
    """The network with ramps only, every ramp open."""
    return usable_at(g, np.inf, closed=closed)


def _pavement(g, closed, max_ramp_slope):
    """Islands of sidewalk and ramp where a robot ROBOT wide fits, before any street is crossed.

    Ramps steeper than `max_ramp_slope` are closed. `closed` marks cells taken by trees or other things.
    """
    closed = np.zeros(g.S.shape, bool) if closed is None else closed
    pavement, ramps = np.isin(g.S, [SIDEWALK, RAMP]), []
    for r in g.ramps:
        if abs(r.slope) <= max_ramp_slope:
            ramps.append(r)
            continue
        i, j = np.nonzero(g.S == RAMP)
        dx, dz = g.x[j] - r.point[0], g.z[i] - r.point[1]
        t, side = dx * r.out[0] + dz * r.out[1], np.abs(dz * r.out[0] - dx * r.out[1])
        own = (t > -r.width) & (t <= r.run + CELL) & (side <= r.width / 2 + CELL)
        closed = closed.copy()
        closed[i[own], j[own]] = True
    room = distance_transform_edt(pavement & ~closed) * CELL - CELL / 2
    islands, n = label(room >= ROBOT / 2, np.ones((3, 3)))
    if not n:
        return SimpleNamespace(closed=closed, ramps=ramps, n=0, area=float(pavement.sum()) * CELL**2)
    # A cell belongs to the island of the nearest place the robot's centre can be, if the robot reaches it.
    far, nearest = distance_transform_edt(islands == 0, return_indices=True)
    every = np.argwhere(pavement & ~closed & (far * CELL <= ROBOT / 2 + CELL))
    of = islands[tuple(nearest[:, every[:, 0], every[:, 1]])]
    order = np.argsort(of, kind="stable")
    cells = np.split(every[order], np.searchsorted(of[order], np.arange(1, n + 1)))  # by island, 0 is empty
    centres = np.nonzero(islands)
    tree = cKDTree(np.column_stack([g.x[centres[1]], g.z[centres[0]]]))
    return SimpleNamespace(closed=closed, ramps=ramps, tree=tree, of=islands[centres], n=n, cells=cells, area=float(pavement.sum()) * CELL**2,
                           islands=islands, every=every, home=nearest[:, every[:, 0], every[:, 1]].T)


class End(NamedTuple):
    """Where a crossing can start: at the foot of a ramp, or off the curb at a corner."""
    name: str
    foot: np.ndarray  # in the road
    inner: np.ndarray  # on the sidewalk
    island: int  # 0 if the robot's centre cannot be near `inner`
    curb: float  # metres to climb, 0 at a ramp
    measured: bool
    mapped: bool  # the city has a ramp at this corner


def _ends(g, on, corners=True):
    def island(xy, reach):
        far, k = on.tree.query(xy, distance_upper_bound=reach)
        return int(on.of[k]) if np.isfinite(far) else 0

    ends = []
    for r in on.ramps:
        inner = np.array(r.point) + r.run / 2 * np.array(r.out)
        ends.append(End(r.id, np.array(r.point) - ROLL_OFF * np.array(r.out), inner, island(inner, ROBOT), 0.0, True, True))
    for name, foot, inner, h, measured, mapped in _corners(g) if corners else ():
        ends.append(End(name, foot, inner, island(inner, 1.0), h, measured, mapped))
    return ends


def _join(g, on, climb, any_corner=False, measured_only=False, higher=0.0, why=True):
    """Join the islands by road crossings.

    A robot rolls straight off a ramp until it is ROLL_OFF into the road, then crosses one street in a
    straight line to the same place before another ramp; with `climb` also from corners whose curb is no
    higher than that. Width only: the slope of pavement, cross slope and traffic are not looked at.
    Without `why`, parts come without reasons, which takes a tenth of the time.
    """
    steps = {r.id: ("ramp slope", abs(r.slope)) for r in on.ramps}
    if not on.n:
        return Network([], [], on.area, steps)

    ends = []
    for e in _ends(g, on, corners=bool(climb)):
        if e.name not in steps:
            h = max(e.curb + higher, 0.0)
            if h > climb or (measured_only and not e.measured) or not (e.mapped or any_corner):
                continue
            steps[e.name] = "curb height", h
        ends.append((e.name, e.foot, e.island))
    ramp_of = {name: k for name, _, k in ends if steps[name][0] == "ramp slope"}

    links, crossings = list(range(on.n + 1)), []

    def root(k):
        while links[k] != k:
            k = links[k]
        return k

    for k, (a, p, on_a) in enumerate(ends):
        for b, q, on_b in ends[k + 1:]:
            if on_a and on_b and _may_cross(g, p, q, on.closed):
                crossings.append((a, b))
                links[root(on_a)] = root(on_b)

    joined = {i for pair in crossings for i in pair}
    groups = {}
    for k in range(1, on.n + 1):
        groups.setdefault(root(k), []).append(on.cells[k])
    parts = []
    for k, cells in groups.items():
        cells = np.concatenate(cells)
        middle = cells[np.abs(cells - cells.mean(0)).sum(1).argmin()]
        ramps = [name for name, i in ramp_of.items() if i and root(i) == k]
        parts.append(Part(len(cells) * CELL**2, (float(g.x[middle[1]]), float(g.z[middle[0]])), ramps, cells, ""))
    parts.sort(key=lambda p: -p.area)
    parts = parts[:1] + [p._replace(why=_cut_off(g, p, joined)) for p in parts[1:]] if why else parts
    return Network(parts, crossings, on.area - sum(p.area for p in parts), steps)


def _may_cross(g, p, q, closed):
    """Whether a robot can go straight from p to q: over road only, one street, nearly square to it."""
    length = np.linalg.norm(q - p)
    if not CROSSING_SHORTEST < length <= CROSSING_LONGEST:
        return False
    way, path = (q - p) / length, shapely.LineString([p, q])
    over = [c for c in g.streets.values() if c.intersects(path)]
    if len(over) != 1:
        return False
    s = over[0].project(over[0].intersection(path).centroid)
    u, v = (np.array(over[0].interpolate(e).coords[0]) for e in (max(s - 1, 0), min(s + 1, over[0].length)))
    if abs(way @ (v - u)) / np.linalg.norm(v - u) > np.cos(np.radians(CROSSING_ANGLE)):
        return False
    t, w = np.meshgrid(np.arange(-ROBOT / 2, length + ROBOT / 2, CELL), np.arange(-ROBOT / 2, ROBOT / 2 + 0.01, CELL))
    spots = p + t.reshape(-1, 1) * way + w.reshape(-1, 1) * np.array([-way[1], way[0]])
    return bool((_look(g, spots) == ROAD).all() and not (_look(g, spots, closed) == 1).any())


def _cut_off(g, part, joined):
    xy = np.column_stack([g.x[part.cells[:, 1]], g.z[part.cells[:, 0]]])[::20]
    why = []
    if not part.ramps:
        near = [r["id"] for r in g.manifest.get("ramps", {}).get("not_placed", ())
                if np.linalg.norm(xy - (r["x"], r["z"]), axis=1).min() < 5]
        why.append("no ramp on it" + (f" (city points not placed near it: {', '.join(near)})" if near else ""))
    else:
        alone = [i for i in part.ramps if i not in joined]
        if len(alone) < len(part.ramps):
            why.append("its crossings do not lead to the largest part")
        if alone:
            why.append(f"no ramp straight across a street from {', '.join(alone)} inside the block")
    # Planned sidewalk that is no sidewalk on the grid, right beside this part.
    if g.walks:
        around = np.unique((xy[:, None] + 0.5 * np.array([[1, 0], [-1, 0], [0, 1], [0, -1]])).reshape(-1, 2).round(1), axis=0)
        around = around[shapely.contains_xy(shapely.union_all([w.shape for w in g.walks]), around)]
        kinds = _look(g, around)
        for code, what in ((YARD, "sidewalk beside it was refused: too steep or off the raw points"), (BUILDING, "a building stands on the sidewalk")):
            if (kinds == code).any():
                why.append(what)
    return "; ".join(why)


def build():
    streets, points = fetch.layer("streets"), fetch.lidar()
    ground = points[points[:, 3] == 2]
    found = curbs.find(streets, ground)
    lines, road, walks, strips = _shapes(streets, found, fetch.layer("sidewalks"))
    ramps, listed = _place_ramps(fetch.layer("ramps"), road, walks, found)

    x0, z0, x1, z1 = frame.BLOCK
    n = round((x1 - x0) / CELL)
    x, z = x0 + (np.arange(n) + 0.5) * CELL, z0 + (np.arange(n) + 0.5) * CELL
    X, Z = np.meshgrid(x, z)

    # Points with the curb steps taken off, without those that straddle a step.
    p = ground[(ground[:, 0] > x0 - 8) & (ground[:, 0] < x1 + 8) & (ground[:, 1] > z0 - 8) & (ground[:, 1] < z1 + 8)]
    xy = shapely.points(p[:, :2])
    past, on_road = shapely.distance(road.boundary, xy), _cells(road, p[:, 0], p[:, 1])
    use = past > curbs.MIXED
    level = p[:, 2] - np.where(on_road, 0, _curb_height(found, p[:, :2]) * _fade(past))
    nx, nz = (np.arange(a - NODE, b + 1.5 * NODE, NODE) for a, b in ((x0, x1), (z0, z1)))
    NX, NZ = np.meshgrid(nx, nz)
    nodes = np.column_stack([NX.ravel(), NZ.ravel()])
    # Pavement is smoothed from pavement points alone, or walls and high yards beside it leak in.
    paved = shapely.union_all([road, strips, *(w.shape for w in walks)]).buffer(CURB_TOP)
    on_paved = _cells(paved, p[:, 0], p[:, 1])
    with ThreadPoolExecutor() as pool:
        smooth, smooth_paved = pool.map(lambda m: _smooth(p[m, :2], level[m], nodes), (use, use & on_paved))
    near = cKDTree(p[:, :2]).query(nodes, k=3)[0][:, 2]

    def fine(values):
        return RegularGridInterpolator((nz, nx), values.reshape(NX.shape))((Z, X))

    # Surfaces, later ones on top.
    is_road = _cells(road, X, Z)
    S = np.full((n, n), YARD, np.uint8)
    S[_cells(strips, X, Z)] = VERGE
    S[_cells(shapely.union_all([w.shape for w in walks]), X, Z)] = SIDEWALK
    S[_cells(shapely.union_all([b["geometry"] for b in fetch.layer("buildings")]), X, Z)] = BUILDING
    past_road, nearest = distance_transform_edt(~is_road, return_indices=True)
    past_road = past_road * CELL - CELL / 2
    S[(past_road <= CURB_TOP) & ~is_road] = CURB
    S[is_road] = ROAD

    close = shapely.distance(road, shapely.points(nodes)) < FADE[1] + 2 * NODE  # farther out the step has faded
    step = np.zeros(len(nodes))
    step[close] = _curb_height(found, nodes[close])
    step = fine(step) * _fade(past_road)
    step[is_road] = 0
    base = np.where(np.isin(S, [YARD, BUILDING]), fine(smooth), fine(smooth_paved))
    plain = RegularGridInterpolator((z, x), base + step, bounds_error=False, fill_value=None)
    # The curb is level across its top and stands its height above the road beside it. Behind it, up to
    # where points were used, the surface goes back to the ground.
    back = np.clip((past_road - CURB_TOP) / (curbs.MIXED - CURB_TOP), 0, 1)
    beside_road = ~is_road & (back < 1)
    base[beside_road] = (back * base + (1 - back) * base[tuple(nearest)])[beside_road]

    # What cannot be walked or driven, whatever the plan says: walls and banks, and cells that
    # miss the raw points around them.
    clear = p[past > curbs.MIXED]
    top = RegularGridInterpolator((z, x), base + step, bounds_error=False)(clear[:, [1, 0]])
    clear, miss = clear[np.isfinite(top)], (clear[:, 2] - top)[np.isfinite(top)]
    around = [np.sort(np.abs(miss[i]))[::-1] for i in cKDTree(clear[:, :2]).query_ball_point(nodes, 0.5)]
    worst, second = (np.array([m[k] if len(m) > k else 0.0 for m in around]) for k in (0, 1))
    lean = base[::2, ::2]
    lean = np.hypot(*(uniform_filter(k, 5) for k in np.gradient(lean, 2 * CELL)))
    steep = np.kron(lean, np.ones((2, 2))) > TOO_STEEP
    wrong = fine(second) > DISAGREE  # two points, so that one shrub does not close a road
    is_pavement = np.isin(S, [ROAD, SIDEWALK, CURB])
    refused = is_pavement & (steep | wrong)
    planned = S.copy()
    S[refused] = YARD

    grid = dict(bounds_error=False, fill_value=None)
    road_level, plain = (RegularGridInterpolator((z, x), k, **grid) for k in (base, base + step))
    surface = RegularGridInterpolator((z, x), S, method="nearest", **grid)
    H, kept = base + step, []
    kinds = _look(SimpleNamespace(S=S, x=x, z=z), ground[:, :2])  # before any ramp is drawn
    for candidate in ramps:
        candidate = _face(candidate, ground, kinds)
        r, why = _fit_ramp(candidate, road_level, plain, surface)
        if r is None:
            listed.append(dict(id=candidate.id, why=why, x=round(candidate.point[0], 1), z=round(candidate.point[1], 1), mapped=True))
            continue
        kept.append(r)
        out, foot = np.array(r.out), np.array(r.point)
        dx, dz = X - foot[0], Z - foot[1]
        t, side = dx * out[0] + dz * out[1], np.abs(dz * out[0] - dx * out[1]) - r.width / 2
        here = np.isin(S, [CURB, SIDEWALK, VERGE]) & (np.hypot(dx, dz) < RAMP_LONGEST + r.width) & (t <= r.run)
        core, flare = here & (side <= 0), here & (side > 0)
        H[flare] = np.minimum(H, base + np.maximum(t, 0) * r.height / r.run + side * FLARE_SLOPE)[flare]
        # A built ramp is flat from the gutter to the sidewalk, whatever the ground did before.
        T, at = np.clip(t[core], 0, r.run), np.column_stack([X[core], Z[core]])
        low, high = (read((at + (goal - t[core][:, None]) * out)[:, ::-1]) for read, goal in ((road_level, 0), (plain, r.run)))
        H[core] = low + (high - low) * T / r.run
        S[core] = RAMP
    ramps = []
    for r in kept:  # the city's ramps lead to its sidewalks; a strip of verge between them is our drawing
        cells, length = _landing(S, x, z, r)
        if length:
            S[cells] = SIDEWALK
        ramps.append(r._replace(landing=length))
    H = H.astype(np.float32)

    guessed = shapely.union_all([c.line for c in found if c.source == "estimated"])
    M = (fine(near) <= SUPPORT) & ~np.isin(S, [BUILDING, RAMP]) & ~refused & (fine(worst) <= DISAGREE)
    beside = np.flatnonzero((past_road <= 1) & ~is_road & M)
    M.flat[beside[shapely.dwithin(guessed, shapely.points(X.flat[beside], Z.flat[beside]), 1.0)]] = False
    Q = np.where(M, MEASURED, ESTIMATED).astype(np.uint8)
    Q[M & (distance_transform_edt((past_road > CURB_TOP) | is_road) * CELL <= curbs.MIXED)] = MODELLED
    M = Q == MEASURED

    count = lambda items: dict(measured=sum(i == "measured" for i in items), estimated=sum(i == "estimated" for i in items))
    slopes = _slopes(H, x, z, streets, ground)
    residual = np.abs(RegularGridInterpolator((z, x), H, bounds_error=False)(clear[:, [1, 0]]) - clear[:, 2])
    cell = tuple(np.clip(((clear[:, k] - v[0]) / CELL).round().astype(int), 0, n - 1) for k, v in ((1, z), (0, x)))
    held = np.abs(_held_out(p[use, :2], level[use], on_paved[use]))
    held_in = (p[use, 0] > x0) & (p[use, 0] < x1) & (p[use, 1] > z0) & (p[use, 1] < z1)
    held_at = tuple(np.clip(((p[use, k] - v[0]) / CELL).round().astype(int), 0, n - 1) for k, v in ((1, z), (0, x)))
    errors = {}
    for name, code in (("road", ROAD), ("sidewalk", SIDEWALK), ("verge", VERGE)):
        planned_here, used = residual[planned[cell] == code], residual[(S[cell] == code) & M[cell]]
        errors[name] = dict(points=len(used), median=round(float(np.median(used)), 3),
                            p95=round(float(np.percentile(used, 95)), 3), worst=round(float(used.max()), 3),
                            held_out=_spread(held[held_in & (S[held_at] == code) & M[held_at]]),
                            worst_before_cells_were_refused=round(float(planned_here.max()), 3))
    measured = [c for c in found if c.source == "measured"]
    again = sum(c.half_gap is not None and c.half_gap <= 0.05 for c in measured)
    names = "ROAD CURB SIDEWALK RAMP VERGE YARD BUILDING".split()
    manifest = {
        "elevation": dict(source="USGS 3DEP LiDAR, King County 2021", unit="cells of 0.05 m", measured=int(M.sum()),
                          modelled=int((Q == MODELLED).sum()), estimated=int((Q == ESTIMATED).sum()),
                          error=errors, error_unit="metres between raw ground points and measured cells, over 0.5 m "
                          "from curbs; the surface was made from these same points, but in held_out each point was left out of the "
                          "surface it is compared with, a tenth at a time. The worst error is capped: cells that "
                          f"miss two points by over {DISAGREE} m are refused, and those that miss one are not called "
                          f"measured. Cells within {curbs.MIXED} m of a curb are modelled from the curb height and the "
                          "ground beside it, not measured, and no error here covers them"),
        "surface": dict(source="curbs from LiDAR, attributes from City of Seattle",
                        cells={k: dict(all=int((S == i).sum()), elevation_measured=int((M & (S == i)).sum()),
                                        elevation_modelled=int(((Q == MODELLED) & (S == i)).sum()))
                               for i, k in enumerate(names)}),
        "street_names": {str(f["attributes"]["COMPKEY"]): (f["attributes"]["STNAME_ORD"], f["attributes"]["ARTCLASS"] or 0) for f in streets},
        "curb_height": dict(source="LiDAR", **count([c.source for c in found]),
                            error=f"{again} of {len(measured)} measured curbs repeat within 0.05 m between halves, which "
                                  f"{'meets' if again >= 0.8 * len(measured) else 'misses'} the 80% target; true error unknown",
                            bias="on made-up streets with the step smeared over 1 m, as here, a curb of 15.2 cm reads about "
                                 "1.7 cm low and one of 20 cm about 2.2 cm low; not corrected (tests/curb_bias.py)"),
        "sidewalk": dict(source="City of Seattle widths, placed from the LiDAR curb", **count([w.spec.source for w in walks]),
                         not_a_sidewalk=len(found) - len(walks), error="unknown"),
        "ramps": dict(source="City of Seattle points and widths. Where the raw points show a ramp and decide its direction, direction and "
                      "slope are theirs (measured); else square to the curb, 8.3% where possible (estimated)",
                      measured=sum(r.source == "LiDAR" for r in ramps), estimated=sum(r.source != "LiDAR" for r in ramps),
                      error="lidar_slope_error, one standard error; on made-up ramps at this density slopes were off by 2.7 points (root mean square)", not_placed=listed,
                      placed=[dict(id=r.id, point=[float(v) for v in r.point], out=[float(v) for v in r.out], slope=round(r.slope, 3), run=round(r.run, 2), width=round(r.width, 2),
                                   landing_m=round(r.landing, 2), note=r.note, source=r.source, faces=r.faces, direction_note=r.direction_note,
                                   direction_margin=round(r.margin, 1), city_direction_off_deg=r.city_off,
                                   lidar_slope=round(r.lidar_slope, 3), lidar_slope_error=round(r.lidar_error, 3),
                                   lidar_points=r.lidar_points) for r in ramps]),
        "refused_pavement": dict(
            source=f"planned pavement steeper than {TOO_STEEP:.0%} or over {DISAGREE} m from two raw points; now YARD",
            area_m2={k: round(float((refused & (planned == c)).sum()) * CELL**2, 1)
                     for k, c in (("road", ROAD), ("sidewalk", SIDEWALK), ("curb", CURB))}),
        "corners": dict(source=f"assumed radius {CORNER_RADIUS} m"),
        "street_slope": dict(source="this ground, against LiDAR points and the city field (a check, not truth)", segments=slopes),
    }
    g = Ground(H, S, Q, x, z, found, walks, ramps, lines, manifest)
    n = network(g)
    manifest["network"] = dict(
        source=f"sidewalk, ramps and straight crossings between ramps, for a robot {ROBOT} m wide; slopes and trees not looked at",
        crossing_rule="only at corners where the city maps a ramp; there are no marked crosswalks in the block. 'any corner' is not the rule",
        parts=len(n.parts), largest_m2=round(n.parts[0].area, 1), all_m2=round(sum(p.area for p in n.parts), 1),
        too_narrow_m2=round(n.too_narrow, 1), crossings=n.crossings,
        unreachable=[dict(area_m2=round(p.area, 1), x=round(p.at[0], 1), z=round(p.at[1], 1), ramps=p.ramps, why=p.why)
                     for p in n.parts[1:]],
        ramp_slopes={k: round(v, 3) for k, (_, v) in n.steps.items()}, usable_at=[])
    limits = 0.30, 0.10  # every ramp; without the two near 24%
    with ThreadPoolExecutor() as pool:
        pavements = list(pool.map(lambda slope: _pavement(g, None, slope), limits))
    for slope, pavement in zip(limits, pavements):
        for curb, any_corner in ((0.0, False), (0.08, False), (0.10, False), (0.08, True), (0.10, True)):
            cases = usable_cases(g, slope, curb, any_corner=any_corner, pavement=pavement, why=False) if curb else {"as recorded": _join(g, pavement, 0, why=False)}
            manifest["network"]["usable_at"].append(dict(
                max_ramp_slope=slope, max_curb_m=curb, corners="any corner" if any_corner else "with a mapped ramp",
                cases={name: dict(parts=len(u.parts), largest_m2=round(u.parts[0].area, 1), crossings=len(u.crossings),
                                  corners_used=len({e for c in u.crossings for e in c if e.startswith("corner")}))
                       for name, u in cases.items()}))
    return g


def save(g, folder=BUILD):
    from PIL import Image

    folder.mkdir(exist_ok=True)
    np.savez_compressed(folder / "ground.npz", H=g.H, S=g.S, Q=g.Q, x=g.x, z=g.z)
    (folder / "manifest.json").write_text(json.dumps(g.manifest, indent=1))
    colours = np.array([[90, 90, 95], [230, 60, 40], [215, 210, 200], [250, 200, 40], [120, 170, 90], [175, 200, 150],
                        [130, 105, 150]], np.uint8)
    Image.fromarray(colours[g.S]).save(folder / "surface.png")
    dz, dx = np.gradient(g.H, CELL)
    shade = (0.7 - 0.5 * dx - 0.5 * dz) / np.sqrt(1 + dx**2 + dz**2)  # light from the north-west
    Image.fromarray((np.clip(shade, 0, 1) * 255).astype(np.uint8)).save(folder / "hillshade.png")


if __name__ == "__main__":
    made = build()
    save(made)
    print(json.dumps(made.manifest, indent=1))
