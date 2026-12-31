"""The ground of the block on a 0.05 m grid: elevation, surface, and which cells are measured.

Elevation comes from LiDAR. Curb steps are taken off the points, the points smoothed, and the
steps put back, so smoothing neither rounds a curb nor lets it tilt the ground beside it.
"""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import shapely
from scipy.interpolate import LinearNDInterpolator, RegularGridInterpolator
from scipy.ndimage import distance_transform_edt, uniform_filter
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
RAMP_TOO_STEEP = 0.30  # the city's 8.3% on top of the steepest street here, 22%
TOO_STEEP = 0.40  # pavement over half a metre; Seattle's steepest streets are about 26%
DISAGREE = 0.15  # metres between the surface and the raw points near it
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


@dataclass
class Ground:
    H: np.ndarray
    S: np.ndarray
    M: np.ndarray
    x: np.ndarray
    z: np.ndarray
    curbs: list
    walks: list
    ramps: list
    streets: dict
    manifest: dict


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
            listed.append(dict(id=a["UNITID"], why=why))
            continue
        s = road.boundary.project(foot)
        q, r = (np.array(road.boundary.interpolate(s + e).coords[0]) for e in (-0.1, 0.1))
        out = np.array([-(r - q)[1], (r - q)[0]]) / np.linalg.norm(r - q)
        if road.contains(shapely.Point(np.array(foot.coords[0]) + 0.05 * out)):
            out = -out
        h = float(_curb_height(found, np.array(foot.coords))[0])
        placed.append(Ramp(a["UNITID"], foot.coords[0], tuple(out), a["RAMP_WIDTH"] * INCH, h, 0.0, 0.0, ""))
    return placed, listed


def _smooth(points, z, nodes):
    """Weighted plane through the nearest points at every node, far-off points counting less.

    Where points are too far away, straight lines between the nearest good nodes.
    """
    distance, i = cKDTree(points).query(nodes, k=NEIGHBOURS)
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
    height, good = fit[:, 0], (distance[:, 7] < 1.5) & (distance[:, 2] <= SUPPORT)
    height[~good] = LinearNDInterpolator(nodes[good], height[good])(nodes[~good])
    lost = np.isnan(height)  # beyond the outermost good nodes
    height[lost] = height[~lost][cKDTree(nodes[~lost]).query(nodes[lost])[1]] if lost.any() else 0
    return height


def _fit_ramp(r, road_level, plain, surface):
    """Run and slope from the road to the ground that is there, or None and a reason.

    The shortest run within the city's 8.3%; on a hill that no run can meet, the flattest one.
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
    i = good[0] if len(good) else np.flatnonzero(ok)[np.abs(slopes[ok]).argmin()]
    if abs(slopes[i]) > RAMP_TOO_STEEP:
        return None, f"the ground rises {slopes[i]:.0%} there"
    note = "" if len(good) else f"steeper than the city's 8.3%: the hill leaves nothing flatter within {RAMP_LONGEST} m"
    return r._replace(run=float(runs[i]), slope=float(slopes[i]), note=note), ""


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
    smooth = _smooth(p[use, :2], level[use], nodes)
    smooth_paved = _smooth(p[use & on_paved, :2], level[use & on_paved], nodes)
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

    step = fine(_curb_height(found, nodes)) * _fade(past_road)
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
    for candidate in ramps:
        r, why = _fit_ramp(candidate, road_level, plain, surface)
        if r is None:
            listed.append(dict(id=candidate.id, why=why))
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
    ramps = kept
    H = H.astype(np.float32)

    guessed = shapely.union_all([c.line for c in found if c.source == "estimated"])
    M = (fine(near) <= SUPPORT) & ~np.isin(S, [BUILDING, RAMP]) & ~refused & (fine(worst) <= DISAGREE)
    beside = np.flatnonzero((past_road <= 1) & ~is_road & M)
    M.flat[beside[shapely.dwithin(guessed, shapely.points(X.flat[beside], Z.flat[beside]), 1.0)]] = False

    count = lambda items: dict(measured=sum(i == "measured" for i in items), estimated=sum(i == "estimated" for i in items))
    slopes = _slopes(H, x, z, streets, ground)
    residual = np.abs(RegularGridInterpolator((z, x), H, bounds_error=False)(clear[:, [1, 0]]) - clear[:, 2])
    cell = tuple(np.clip(((clear[:, k] - v[0]) / CELL).round().astype(int), 0, n - 1) for k, v in ((1, z), (0, x)))
    errors = {}
    for name, code in (("road", ROAD), ("sidewalk", SIDEWALK), ("verge", VERGE)):
        planned_here, used = residual[planned[cell] == code], residual[(S[cell] == code) & M[cell]]
        errors[name] = dict(points=len(used), median=round(float(np.median(used)), 3),
                            p95=round(float(np.percentile(used, 95)), 3), worst=round(float(used.max()), 3),
                            worst_before_cells_were_refused=round(float(planned_here.max()), 3))
    measured = [c for c in found if c.source == "measured"]
    names = "ROAD CURB SIDEWALK RAMP VERGE YARD BUILDING".split()
    manifest = {
        "elevation": dict(source="USGS 3DEP LiDAR, King County 2021", unit="cells of 0.05 m", measured=int(M.sum()),
                          estimated=int((~M).sum()),
                          error=errors, error_unit="metres between raw ground points and measured cells, over 0.5 m "
                          "from curbs; the surface was made from these same points"),
        "surface": dict(source="curbs from LiDAR, attributes from City of Seattle",
                        cells={k: dict(all=int((S == i).sum()), elevation_measured=int((M & (S == i)).sum()))
                               for i, k in enumerate(names)}),
        "curb_height": dict(source="LiDAR", **count([c.source for c in found]),
                            error=f"{sum(c.half_gap is not None and c.half_gap <= 0.05 for c in measured)} of {len(measured)} "
                                  "measured repeat within 0.05 m between halves; true error unknown"),
        "sidewalk": dict(source="City of Seattle widths, placed from the LiDAR curb", **count([w.spec.source for w in walks]),
                         not_a_sidewalk=len(found) - len(walks), error="unknown"),
        "ramps": dict(source="City of Seattle points and widths; fitted to the ground, 8.3% where possible", measured=0,
                      estimated=len(ramps), error="unknown", not_placed=listed,
                      placed=[dict(id=r.id, slope=round(r.slope, 3), run=round(r.run, 2), width=round(r.width, 2),
                                   note=r.note) for r in ramps]),
        "refused_pavement": dict(
            source=f"planned pavement steeper than {TOO_STEEP:.0%} or over {DISAGREE} m from two raw points; now YARD",
            area_m2={k: round(float((refused & (planned == c)).sum()) * CELL**2, 1)
                     for k, c in (("road", ROAD), ("sidewalk", SIDEWALK), ("curb", CURB))}),
        "corners": dict(source=f"assumed radius {CORNER_RADIUS} m"),
        "street_slope": dict(source="this ground, against LiDAR points and the city field (a check, not truth)", segments=slopes),
    }
    return Ground(H, S, M, x, z, found, walks, ramps, lines, manifest)


def save(g, folder=BUILD):
    from PIL import Image

    folder.mkdir(exist_ok=True)
    np.savez_compressed(folder / "ground.npz", H=g.H, S=g.S, M=g.M, x=g.x, z=g.z)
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
