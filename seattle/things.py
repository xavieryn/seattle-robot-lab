"""Buildings and street trees: outlines and tree list from the city, heights from LiDAR.

Heights are above `base`, the lowest ground along a building's wall. Nothing here adds windows,
doors or roof detail: a roof is what LiDAR shows in 1 m cells, summed up as flat or eave and ridge.
"""
import datetime
import json
from collections import Counter
from typing import NamedTuple

import numpy as np
import shapely
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

from seattle import crowns, fetch, frame, ground

INCH = 0.0254
EDGE = 0.5  # metres left out along the walls, where pulses hit both roof and ground
LOWEST_ROOF = 2.0
ROOF_POINTS, ROOF_DENSITY = 30, 1.0  # at least this many, and per square metre
FLAT = 8.0  # degrees; a 2 in 12 roof is 9.5
ROOF_CELL, WALL_DROP = 1.0, 1.0  # metres
LEVEL = 0.5  # metres between neighbours that still count as one open surface
CROWN_LIMIT = 9.5  # metres from the trunk; a crown still going there has no measured width
GAP, FEW = 2.0, 1 / 3  # a gap this tall with fewer returns above it than this share of those below ends a tree
SECTORS = 8  # a crown covers a ring if returns lie in half of these
SLENDER = 100  # a tree taller than this many trunk widths is really a neighbour's crown
EVERGREEN_GENERA = {"Abies", "Arbutus", "Calocedrus", "Cedrus", "Chamaecyparis", "Cryptomeria", "Cupressus", "Ilex",
                    "Juniperus", "Picea", "Pinus", "Pseudotsuga", "Sequoia", "Sequoiadendron", "Taxus", "Thuja", "Tsuga"}
EVERGREEN_SPECIES = {"Prunus laurocerasus", "Prunus lusitanica", "Magnolia grandiflora", "Ligustrum lucidum"}


class Levels(NamedTuple):
    """The roof in square cells; height[row along z, column along x] above the building's base, NaN outside."""
    x0: float
    z0: float
    cell: float
    height: np.ndarray
    filled: np.ndarray  # True where no roof point fell in the cell: the nearest cell's height
    walls: np.ndarray  # x0, z0, x1, z1 of every cell side with a drop of over WALL_DROP
    open: np.ndarray  # True for open ground: level with the ground outside and reached from it without a step


class Building(NamedTuple):
    id: int
    outline: shapely.Geometry
    base: float  # elevation of the lowest ground along the wall
    eave: float  # above base; eave and ridge are for the record, `levels` is the roof to draw
    ridge: float  # equal to eave on a flat roof
    roof: str  # flat or pitched
    source: str  # of the heights
    spread: float  # metres between low and high roof points: large on a flat roof means several levels
    levels: Levels


class Tree(NamedTuple):
    id: str
    x: float
    z: float
    trunk_m: float
    height: float
    crown_m: float  # width
    genus: str
    evergreen: bool
    trunk_from: str  # city or estimated; position and species are the city's
    height_from: str  # LiDAR, or an estimate: block fit, assumed, or (crown) trunk and height, or at least what LiDAR saw
    crown_from: str
    crown_note: str  # why LiDAR gave no width
    doubtful: bool  # the city's point is on our road, curb, ramp or sidewalk; it is not moved
    off_by: float  # metres from there to the nearest verge or yard


def _reader(g):
    x, z = np.asarray(g.x), np.asarray(g.z)
    read = RegularGridInterpolator((z, x), g.H, method="nearest")
    return lambda xz: read(np.column_stack([np.clip(xz[:, 1], z[0], z[-1]), np.clip(xz[:, 0], x[0], x[-1])]))


def _on_grid(g, xz):
    return (xz[:, 0] >= g.x[0]) & (xz[:, 0] <= g.x[-1]) & (xz[:, 1] >= g.z[0]) & (xz[:, 1] <= g.z[-1])


def _smooth(points):
    """Which points lie on a smooth surface, as tree crowns do not, and its tilt in degrees."""
    if len(points) < 8:
        return np.zeros(len(points), bool), np.zeros(len(points))
    near = points[cKDTree(points[:, :3]).query(points[:, :3], k=8)[1]][:, :, :3]
    near = near - near.mean(1, keepdims=True)
    spread, axes = np.linalg.eigh(np.einsum("nki,nkj->nij", near, near) / 8)
    level = np.abs(axes[:, 2, 0])  # 1 where the surface is level
    return (spread[:, 0] < 0.06**2) & (level > 0.6), np.degrees(np.arccos(np.clip(level, 0, 1)))


def _roof(points, outline):
    """Eave, ridge, kind and spread, as elevations, from points inside one outline; None if too few are roof.

    The eave is a low percentile of the sloping points near the walls: decks, porches and garage tops
    are level or lower still.
    """
    if len(points) < ROOF_POINTS:
        return None
    flat, tilt = _smooth(points)
    if flat.sum() < ROOF_POINTS:
        return None
    y, tilt = points[flat, 2], tilt[flat]
    low, high = np.percentile(y, [5, 95])
    if np.median(tilt) < FLAT:
        middle = float(np.median(y))
        return middle, middle, "flat", float(high - low), points[flat]
    by_wall = shapely.distance(outline.boundary, shapely.points(points[flat, :2])) < EDGE + 1
    by_wall &= tilt >= FLAT
    eave = min(np.percentile(y[by_wall], 20) if by_wall.any() else low, high)
    return float(eave), float(high), "pitched", float(high - low), points[flat]


def _levels(outline, base, roof_points, all_points, usual, outside=np.zeros((0, 5))):
    """Cell heights: the median of the smooth surfaces the laser saw there, or else of the roof points.

    The survey calls courtyards, decks and even low garage roofs ground, so both classes count. Which of
    those are open ground is judged from the raw ground points `outside` the walls: the ground grid under
    a building was made from the same courtyard points.
    """
    x0, z0, x1, z1 = outline.bounds
    nx, nz = (max(int(np.ceil((b - a) / ROOF_CELL - 1e-6)), 1) for a, b in ((x0, x1), (z0, z1)))
    X, Z = np.meshgrid(x0 + (np.arange(nx) + 0.5) * ROOF_CELL, z0 + (np.arange(nz) + 0.5) * ROOF_CELL)
    inside = shapely.contains_xy(outline, X, Z)
    if not inside.any():  # narrower than a cell
        inside[:] = True
    height, bare = np.full((nz, nx), np.nan), np.zeros((nz, nx), bool)
    for p in (all_points[_smooth(all_points)[0]], roof_points) if roof_points is not None else ():
        i, j = (((p[:, k] - v) // ROOF_CELL).astype(int).clip(0, n - 1) for k, v, n in ((1, z0, nz), (0, x0, nx)))
        order = np.argsort(i * nx + j, kind="stable")
        cells, start = np.unique((i * nx + j)[order], return_index=True)
        for c, q in zip(cells, np.split(p[order], start[1:])):
            if np.isnan(height.flat[c]):
                height.flat[c] = max(np.median(q[:, 2]) - base, 0.05)
                bare.flat[c] = (q[:, 3] == 2).mean() > 0.5
    empty = np.isnan(height)
    if empty.all():
        height[:] = usual
    elif empty.any():
        height = height[tuple(distance_transform_edt(empty, return_distances=False, return_indices=True))]
    height[~inside] = np.nan
    bare &= inside
    opened = np.zeros_like(bare)
    if len(outside) and bare.any():
        near = cKDTree(outside[:, :2])
        for i, j in np.argwhere(bare & (distance_transform_edt(np.pad(inside, 1))[1:-1, 1:-1] <= 1)):
            k = near.query_ball_point((X[i, j], Z[i, j]), 2)
            opened[i, j] = bool(k) and abs(np.median(outside[k, 2]) - base - height[i, j]) <= LEVEL
        todo = [tuple(c) for c in np.argwhere(opened)]
        while todo:
            i, j = todo.pop()
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= a < nz and 0 <= b < nx and bare[a, b] and not opened[a, b] and abs(height[a, b] - height[i, j]) <= LEVEL:
                    opened[a, b] = True
                    todo.append((a, b))
    walls = []
    for i, j in np.argwhere(np.abs(np.diff(height, axis=1)) > WALL_DROP):
        x = x0 + (j + 1) * ROOF_CELL
        walls.append((x, z0 + i * ROOF_CELL, x, z0 + (i + 1) * ROOF_CELL))
    for i, j in np.argwhere(np.abs(np.diff(height, axis=0)) > WALL_DROP):
        z = z0 + (i + 1) * ROOF_CELL
        walls.append((x0 + j * ROOF_CELL, z, x0 + (j + 1) * ROOF_CELL, z))
    return Levels(float(x0), float(z0), ROOF_CELL, height, empty & inside, np.array(walls).reshape(-1, 4), opened)


def buildings(layer, points, g):
    block = shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1])
    height, bare, loose = _reader(g), points[points[:, 3] == 2], points[points[:, 3] == 1]
    bare_tree = cKDTree(bare[:, :2]) if len(bare) else None
    loose_xy, bare_xy = (shapely.STRtree(shapely.points(q[:, :2])) for q in (loose, bare))

    def under(p):
        """Ground elevation below points: the grid, or the nearest raw ground point beyond it."""
        h, off = height(p[:, :2]).astype(float), ~_on_grid(g, p[:, :2])
        if off.any() and bare_tree:
            h[off] = bare[bare_tree.query(p[off, :2])[1], 2]
        return h

    found = []
    for f in layer:
        outline = f["geometry"]
        if not outline.intersects(block):
            continue
        wall = shapely.get_coordinates(shapely.segmentize(outline.boundary, 0.1))
        base = float(under(wall).min())
        inner = outline.buffer(-EDGE)
        p = loose[loose_xy.query(inner, predicate="contains")]
        roof = _roof(p[p[:, 2] > under(p) + LOWEST_ROOF], outline) if len(p) else None
        if roof and len(roof[4]) < ROOF_DENSITY * inner.area:
            roof = None
        seen = bare[bare_xy.query(inner, predicate="contains")]
        found.append((f["attributes"]["OBJECTID"], outline, base, roof, np.vstack([p, seen]),
                      bare[bare_xy.query(outline.buffer(3).difference(outline.buffer(0.3)), predicate="contains")]))
    known = [(r[0] - base, r[1] - base) for _, _, base, r, *_ in found if r]
    usual = float(np.median([e for e, _ in known])) if known else 6.0
    return [Building(i, o, base, r[0] - base, r[1] - base, r[2], "measured", r[3], _levels(o, base, r[4], q, usual, out)) if r
            else Building(i, o, base, usual, usual, "flat", "estimated", 0.0, _levels(o, base, None, q, usual))
            for i, o, base, r, q, out in found]


def is_evergreen(genus, name):
    return genus in EVERGREEN_GENERA or " ".join(name.split()[:2]) in EVERGREEN_SPECIES


def _top(heights):
    """Height of a tree from the returns around its trunk: wires and branches far above it do not count."""
    h = np.sort(heights)
    for k in np.flatnonzero(np.diff(h) > GAP) + 1:
        if len(h) - k < FEW * k:
            h = h[:k]
            break
    return float(np.percentile(h, 98))


def _crown(d, angle, y, height, reach):
    """Crown radius, and why it is no measured edge: then the crown is at least this wide. Outward ring by ring, until the ring is mostly without returns of this height.

    Returns near the ground say nothing: the laser sees the ground through a thin crown too.
    """
    sector = ((angle + np.pi) / (2 * np.pi) * SECTORS).astype(int) % SECTORS
    own = (y > min(2.0, height / 2)) & (y <= height + 1)
    radius = 0.0
    for r in np.arange(0.5, CROWN_LIMIT + 0.1, 0.5):
        ring = (d >= r - 0.5) & (d < r + 0.5)
        mine, taller = (len(np.unique(sector[ring & k])) >= SECTORS / 2 for k in (own, y > height + 1))
        if taller and (not mine or (ring & (y > height + 1)).sum() > (ring & own).sum()):
            return radius, "runs into a neighbour's crown"
        if not mine:
            return radius, "" if radius else "no crown around the city's point"
        if r > reach:
            return radius, "runs into a neighbour's crown"
        radius = float(r)
    return 0.0, "still going at the search limit"


def _from_lidar(xz, trunk, tops, tree, reach):
    """Height, crown width, and why that is only the least it can be; None where another crown or nothing is there.

    `reach` is half the way to the next listed tree.
    """
    if tree is None or not trunk:
        return None
    near = tops[tree.query_ball_point(xz, 2.0)]
    near = near[near[:, 2] > 1]
    if len(near) < 5:
        return None
    height = _top(near[:, 2])
    if height > SLENDER * trunk:
        return None
    wide = tops[tree.query_ball_point(xz, CROWN_LIMIT + 0.5)]
    dx, dz = (wide[:, :2] - xz).T
    radius, why = _crown(np.hypot(dx, dz), np.arctan2(dz, dx), wide[:, 2], height, reach)
    return height, 2 * radius, why


def _fit(trunks, values):
    """Power law through this block's measured trees."""
    if len(trunks) < 8:
        return None
    b, a = np.polyfit(np.log(trunks), np.log(values), 1)
    return lambda t: float(np.exp(a + b * np.log(t)))


def trees(layer, points, g, flown):
    """`flown` is the survey's time (ISO, fetch.flown()): trees planted later are not in it."""
    survey = datetime.datetime.fromisoformat(flown).timestamp() * 1000  # the city's milliseconds
    footprints = np.asarray(g.S) == ground.BUILDING
    height = _reader(g)
    p = points[_on_grid(g, points[:, :2])] if len(points) else points
    if len(p):
        i, j = (np.searchsorted(v, p[:, k]).clip(0, len(v) - 1) for v, k in ((g.z, 1), (g.x, 0)))
        p = p[~footprints[i, j]]
        p = np.column_stack([p[:, :2], p[:, 2] - height(p[:, :2])])
    index = cKDTree(p[:, :2]) if len(p) else None
    diameters = [f["attributes"]["DIAM"] for f in layer if f["attributes"]["DIAM"]]
    usual = float(np.median(diameters)) if diameters else 8
    stems = np.array([f["geometry"].coords[0][:2] for f in layer]).reshape(-1, 2)
    rows = []
    for f in layer:
        a, xz = f["attributes"], np.array(f["geometry"].coords[0][:2])
        if not _on_grid(g, xz[None])[0]:
            continue
        trunk = (a["DIAM"] or usual) * INCH
        later = (a.get("PLANTED_DATE") or 0) > survey
        gaps = np.hypot(*(stems - xz).T)
        reach = gaps[gaps > 0.1].min(initial=np.inf) / 2 + 0.5  # half a metre for the width of a ring
        seen = None if later or not a["DIAM"] else _from_lidar(xz, trunk, p, index, reach)
        rows.append((a, xz, trunk, seen))
    measured = [(t, *seen) for _, _, t, seen in rows if seen]
    fits = [_fit(*np.array([(m[0], m[k]) for m in measured if k == 1 or not m[3]]).reshape(-1, 2).T) for k in (1, 2)]
    off = distance_transform_edt(~np.isin(g.S, [ground.VERGE, ground.YARD])) * ground.CELL
    out = []
    for a, xz, trunk, seen in rows:
        at = np.abs(g.z - xz[1]).argmin(), np.abs(g.x - xz[0]).argmin()
        doubtful = g.S[at] in (ground.ROAD, ground.CURB, ground.SIDEWALK, ground.RAMP)
        name = a["SCIENTIFIC_NAME"] or "Unknown"
        sizes = []
        for k, assumed in enumerate((50 * trunk, 25 * trunk)):
            if seen and (k == 0 or not seen[2]):
                sizes.append((seen[k], "LiDAR"))
                continue
            guess = (fits[k](trunk), "block fit") if fits[k] else (assumed, "assumed")
            if k == 1 and seen:  # misses the measured crowns by less than the block fit does: crowns.compare
                guess = (crowns.seen(a["GENUS"] or "Unknown", trunk, seen[0]), "trunk and height")
            sizes.append(max(guess, (seen[k], "at least, LiDAR")) if seen else guess)
        (h, h_from), (c, c_from) = sizes
        out.append(Tree(a["UNITID"], float(xz[0]), float(xz[1]), trunk, h, c, a["GENUS"] or "Unknown",
                        is_evergreen(a["GENUS"], name), "city" if a["DIAM"] else "estimated", h_from, c_from,
                        seen[2] if seen else "no height from LiDAR",
                        bool(doubtful), float(off[at]) if doubtful else 0.0))
    return out


def blocked(g, buildings, trees, doubtful=True):
    """Cells a robot cannot enter: inside a building outline, except its open ground, or inside a trunk.

    `doubtful` keeps trunks of doubtful position.
    """
    trees = [t for t in trees if doubtful or not t.doubtful]
    m = np.zeros(g.H.shape, bool)
    shapes = [(b.outline, b.levels) for b in buildings]
    for s, roof in shapes + [(shapely.Point(t.x, t.z).buffer(t.trunk_m / 2), None) for t in trees]:
        x0, z0, x1, z1 = s.bounds
        (i0, i1), (j0, j1) = (np.searchsorted(v, (a, b)) for v, a, b in ((g.z, z0, z1), (g.x, x0, x1)))
        shapely.prepare(s)
        X, Z = np.meshgrid(g.x[j0:j1], g.z[i0:i1])
        inside = shapely.contains_xy(s, X, Z)
        if roof and roof.open.any():
            i, j = (((v - v0) // roof.cell).astype(int).clip(0, k - 1)
                    for v, v0, k in zip((Z, X), (roof.z0, roof.x0), roof.open.shape))
            inside &= ~roof.open[i, j]
        m[i0:i1, j0:j1] |= inside
    for t in trees:  # a trunk thinner than a cell still blocks one
        m[np.abs(g.z - t.z).argmin(), np.abs(g.x - t.x).argmin()] = True
    return m


def check_fit(found):
    """How far the block fit misses each LiDAR-measured height when that tree is left out."""
    seen = [t for t in found if t.height_from == "LiDAR"]
    miss = []
    for t in seen:
        others = [o for o in seen if o is not t]
        fit = _fit([o.trunk_m for o in others], [o.height for o in others])
        if fit:
            miss.append(fit(t.trunk_m) - t.height)
    return np.array(miss)


def _picture(g, houses, plants, path):
    """Plan view, north up: roofs by height (dark is low, yellow is high) with their median, trees as crowns.

    Crown outlines: green is measured, orange has an estimated width, red an estimated height too.
    """
    from PIL import Image, ImageDraw

    n, scale = 1600, 1600 / (frame.BLOCK[2] - frame.BLOCK[0])
    surface = np.array([[95] * 3, [230, 60, 40], [215, 210, 200], [250, 200, 40], [185, 205, 165], [225, 230, 215],
                        [225, 230, 215]], np.uint8)
    image = Image.fromarray(surface[g.S]).resize((n, n))
    draw = ImageDraw.Draw(image, "RGBA")
    at = lambda xz: [tuple((np.array(c) - frame.BLOCK[:2]) * scale) for c in xz]
    for b in houses:
        r = b.levels
        for (i, j), h in np.ndenumerate(r.height):
            if not np.isnan(h):
                k, x, z = min(h / 30, 1), r.x0 + j * r.cell, r.z0 + i * r.cell
                if r.open[i, j]:
                    continue
                draw.rectangle([*at([(x, z)])[0], *at([(x + r.cell, z + r.cell)])[0]],
                               fill=(int(50 + 205 * k), int(60 + 150 * k), int(120 - 70 * k), 255))
        for x0, z0, x1, z1 in r.walls:
            draw.line(at([(x0, z0), (x1, z1)]), fill=(20, 20, 20), width=2)
        for part in shapely.get_parts(b.outline):
            draw.line(at(part.exterior.coords), fill=(0, 0, 0) if b.source == "measured" else (255, 0, 0), width=2)
        c = b.outline.representative_point()
        words = f"{np.nanmedian(r.height):.1f}"
        draw.text(at([(c.x, c.y)])[0], words + ("" if b.source == "measured" else " est"), fill="white", anchor="mm")
    for t in plants:
        (x, y), r = at([(t.x, t.z)])[0], t.crown_m / 2 * scale
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(20, 90, 60, 110) if t.evergreen else (90, 170, 60, 110),
                     outline=(0, 60, 0) if t.height_from == t.crown_from == "LiDAR" else
                     (230, 130, 0) if t.height_from == "LiDAR" else (200, 0, 0))
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 0, 255) if t.doubtful else (80, 40, 10))
    image.save(path)


def summary(houses, plants):
    miss, tree_file = check_fit(plants), fetch.source("trees")
    return {
        "buildings": dict(source="City of Seattle outlines 2023, heights from LiDAR", **{k: sum(b.source == k for b in houses)
                          for k in ("measured", "estimated")}, roofs=dict(Counter(b.roof for b in houses)),
                          flat_with_several_levels=sum(b.roof == "flat" and b.spread > 2 for b in houses),
                          roof_cells=dict(size_m=ROOF_CELL, measured=sum(int((~np.isnan(b.levels.height) & ~b.levels.filled).sum()) for b in houses),
                                          filled_from_neighbours=sum(int(b.levels.filled.sum()) for b in houses),
                                          open_ground=sum(int(b.levels.open.sum()) for b in houses),
                                          note="this grid is the roof to draw; eave and ridge are single numbers for the record. "
                                               "Low cells with a step to the ground outside are decks or closed courtyards, and blocked"),
                          error="unknown"),
        "trees": dict(source="City of Seattle position, species and trunk; height and crown each have their own label",
                      trunk_from=dict(Counter(t.trunk_from for t in plants)),
                      lidar_flown_utc=fetch.flown(), lidar_flown_in_seattle=fetch.flown_there(),
                      season="mid-April: thin leaves, so measured crowns may be too small",
                      downloaded=tree_file.get("time"), records_downloaded=tree_file.get("count"),
                      pinned="the city changes this layer daily; this copy stays until a refresh is asked for",
                      estimates="trunk and height: the crown of a Portland park tree with this trunk, scaled by the height LiDAR saw here. block fit: a power law through this block's own LiDAR trees. The Urban Tree Database (CC0) "
                                "was not used: the Forest Service site refuses scripted downloads",
                      position_doubtful=[dict(id=t.id, x=round(t.x, 2), z=round(t.z, 2), trunk_m=round(t.trunk_m, 2),
                                              metres_to_verge_or_yard=round(t.off_by, 2)) for t in plants if t.doubtful],
                      height_from=dict(Counter(t.height_from for t in plants)),
                      crown_from=dict(Counter(t.crown_from for t in plants)),
                      crown_not_measured=dict(Counter(t.crown_note for t in plants if t.crown_note)),
                      crown_estimates="the fit rests on small trees that stand alone, so it is low for big ones; a crown "
                                      "that meets a neighbour's is drawn at least as wide as LiDAR saw it",
                      error="unknown: no height or crown here was checked on the ground",
                      block_fit_against_lidar=dict(what="metres, height from the block fit minus LiDAR height, each tree left "
                                 "out in turn: how good the estimates are, not how good LiDAR is", trees=len(miss),
                                 median=round(float(np.median(miss)), 2), median_size=round(float(np.median(np.abs(miss))), 2),
                                 worst=round(float(np.abs(miss).max()), 2)) if len(miss) else "unknown"),
    }


def main():
    g, points = ground.build(), fetch.lidar()
    houses, plants = buildings(fetch.layer("buildings"), points, g), trees(fetch.layer("trees"), points, g, fetch.flown())
    g.manifest.update(summary(houses, plants))
    ground.save(g)
    _picture(g, houses, plants, ground.BUILD / "things.png")
    print(json.dumps({k: g.manifest[k] for k in ("buildings", "trees")}, indent=1))
    return houses, plants


if __name__ == "__main__":
    main()
