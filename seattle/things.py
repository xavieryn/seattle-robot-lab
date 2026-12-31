"""Buildings and street trees: outlines and tree list from the city, heights from LiDAR.

Heights are above `base`, the lowest ground along a building's wall. Nothing here adds windows,
doors or roof detail: a roof is flat or has an eave and a ridge.
"""
import json
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import numpy as np
import shapely
from scipy.interpolate import RegularGridInterpolator
from scipy.spatial import cKDTree

from seattle import fetch, frame, ground

EQUATIONS = json.loads(Path(__file__).with_name("tree_equations.json").read_text())
INCH = 0.0254
EDGE = 0.5  # metres left out along the walls, where pulses hit both roof and ground
LOWEST_ROOF = 2.0
ROOF_POINTS, ROOF_DENSITY = 30, 1.0  # at least this many, and per square metre
FLAT = 8.0  # degrees; a 2 in 12 roof is 9.5
SURVEY = 1622851200000  # 2021-06-05, the LiDAR's date, in the city's milliseconds
SLENDER = 100  # a tree taller than this many trunk widths is really a neighbour's crown
EVERGREEN_GENERA = {"Abies", "Arbutus", "Calocedrus", "Cedrus", "Chamaecyparis", "Cryptomeria", "Cupressus", "Ilex",
                    "Juniperus", "Picea", "Pinus", "Pseudotsuga", "Sequoia", "Sequoiadendron", "Taxus", "Thuja", "Tsuga"}
EVERGREEN_SPECIES = {"Prunus laurocerasus", "Prunus lusitanica", "Magnolia grandiflora", "Ligustrum lucidum"}


class Building(NamedTuple):
    id: int
    outline: shapely.Geometry
    base: float  # elevation of the lowest ground along the wall
    eave: float  # above base
    ridge: float  # above base; equal to eave on a flat roof
    roof: str  # flat or pitched
    source: str  # of the heights
    spread: float  # metres between low and high roof points: large on a flat roof means several levels


class Tree(NamedTuple):
    id: str
    x: float
    z: float
    trunk_m: float
    height: float
    crown_m: float  # width
    genus: str
    evergreen: bool
    source: str  # position, species and trunk: measured by the city, or estimated
    height_from: str  # LiDAR, equation, genus equation (estimated), block fit or assumed
    crown_from: str


def _reader(g):
    x, z = np.asarray(g.x), np.asarray(g.z)
    read = RegularGridInterpolator((z, x), g.H, method="nearest")
    return lambda xz: read(np.column_stack([np.clip(xz[:, 1], z[0], z[-1]), np.clip(xz[:, 0], x[0], x[-1])]))


def _on_grid(g, xz):
    return (xz[:, 0] >= g.x[0]) & (xz[:, 0] <= g.x[-1]) & (xz[:, 1] >= g.z[0]) & (xz[:, 1] <= g.z[-1])


def _roof(points, outline):
    """Eave, ridge, kind and spread, as elevations, from points inside one outline; None if too few are roof.

    The eave is a low percentile of the sloping points near the walls: decks, porches and garage tops
    are level or lower still.
    """
    if len(points) < ROOF_POINTS:
        return None
    near = points[cKDTree(points[:, :3]).query(points[:, :3], k=8)[1]][:, :, :3]
    near = near - near.mean(1, keepdims=True)
    spread, axes = np.linalg.eigh(np.einsum("nki,nkj->nij", near, near) / 8)
    level = np.abs(axes[:, 2, 0])  # 1 where the surface is level
    flat = (spread[:, 0] < 0.06**2) & (level > 0.6)  # smooth: tree crowns are not
    if flat.sum() < ROOF_POINTS:
        return None
    y, tilt = points[flat, 2], np.degrees(np.arccos(np.clip(level[flat], 0, 1)))
    low, high = np.percentile(y, [5, 95])
    if np.median(tilt) < FLAT:
        middle = float(np.median(y))
        return middle, middle, "flat", float(high - low), int(flat.sum())
    by_wall = shapely.distance(outline.boundary, shapely.points(points[flat, :2])) < EDGE + 1
    by_wall &= tilt >= FLAT
    eave = min(np.percentile(y[by_wall], 20) if by_wall.any() else low, high)
    return float(eave), float(high), "pitched", float(high - low), int(flat.sum())


def buildings(layer, points, g):
    block = shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1])
    height, bare, loose = _reader(g), points[points[:, 3] == 2], points[points[:, 3] == 1]
    bare_tree = cKDTree(bare[:, :2]) if len(bare) else None
    loose_xy = shapely.STRtree(shapely.points(loose[:, :2]))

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
        if roof and roof[4] < ROOF_DENSITY * inner.area:
            roof = None
        found.append((f["attributes"]["OBJECTID"], outline, base, roof))
    known = [(r[0] - base, r[1] - base) for *_, base, r in found if r]
    usual = float(np.median([e for e, _ in known])) if known else 6.0
    return [Building(i, o, base, r[0] - base, r[1] - base, r[2], "measured", r[3]) if r
            else Building(i, o, base, usual, usual, "flat", "estimated", 0.0) for i, o, base, r in found]


def is_evergreen(genus, name):
    return genus in EVERGREEN_GENERA or " ".join(name.split()[:2]) in EVERGREEN_SPECIES


def _from_equation(genus, name, what, trunk):
    """Size in metres and where it comes from: the species, else the median of its genus, else None."""
    known, own = EQUATIONS["species"], " ".join(name.split()[:2])
    names = [own] if own in known else [n for n in known if n.split()[0] == genus]
    sizes = [np.polyval(known[n][what]["polynomial"][::-1], trunk * 100) for n in names if what in known[n]]
    if not sizes:
        return None
    return float(np.median(sizes)), "equation" if names == [own] else "genus equation (estimated)"


def _from_lidar(xz, trunk, tops, tree):
    """Height and crown width from points around a trunk; None where another crown or nothing is there.

    The width alone is None where the crown does not surround the city's point.
    """
    if tree is None or not trunk:
        return None
    near = tops[tree.query_ball_point(xz, 2.0)]
    near = near[near[:, 2] > 1]
    if len(near) < 5:
        return None
    height = float(np.percentile(near[:, 2], 98))
    if height > SLENDER * trunk:
        return None
    wide = tops[tree.query_ball_point(xz, 10.0)]
    d = np.hypot(*(wide[:, :2] - xz).T)
    radius = 0.0
    for r in np.arange(0.5, 10, 0.5):  # outward until most of what the laser hits is no longer crown
        ring = wide[(d >= r - 0.5) & (d < r + 0.5), 2]
        if len(ring) >= 3 and (ring > 0.4 * height).mean() < 0.4:
            break
        radius = r
    return height, 2 * float(radius) or None


def _fit(trunks, values):
    """Power law through this block's measured trees."""
    if len(trunks) < 8:
        return None
    b, a = np.polyfit(np.log(trunks), np.log(values), 1)
    return lambda t: float(np.exp(a + b * np.log(t)))


def trees(layer, points, g):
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
    rows = []
    for f in layer:
        a, xz = f["attributes"], np.array(f["geometry"].coords[0][:2])
        if not _on_grid(g, xz[None])[0]:
            continue
        trunk = (a["DIAM"] or usual) * INCH
        later = (a.get("PLANTED_DATE") or 0) > SURVEY
        seen = None if later or not a["DIAM"] else _from_lidar(xz, trunk, p, index)
        rows.append((a, xz, trunk, seen))
    measured = [(t, *seen) for _, _, t, seen in rows if seen]
    fits = [_fit(*np.array([(m[0], m[k]) for m in measured if m[k]]).reshape(-1, 2).T) for k in (1, 2)]
    out = []
    for a, xz, trunk, seen in rows:
        name = a["SCIENTIFIC_NAME"] or "Unknown"
        sizes = []
        for k, (what, assumed) in enumerate((("height", 50 * trunk), ("crown", 25 * trunk))):
            entry = _from_equation(a["GENUS"], name, what, trunk)
            if seen and seen[k]:
                sizes.append((seen[k], "LiDAR"))
            elif entry:
                sizes.append(entry)
            elif fits[k]:
                sizes.append((fits[k](trunk), "block fit"))
            else:
                sizes.append((assumed, "assumed"))
        (h, h_from), (c, c_from) = sizes
        out.append(Tree(a["UNITID"], float(xz[0]), float(xz[1]), trunk, h, c, a["GENUS"] or "Unknown",
                        is_evergreen(a["GENUS"], name), "measured" if a["DIAM"] else "estimated", h_from, c_from))
    return out


def blocked(g, buildings, trees):
    """Cells a robot cannot enter: inside a building outline or a trunk."""
    m = np.zeros(g.H.shape, bool)
    shapes = [b.outline for b in buildings] + [shapely.Point(t.x, t.z).buffer(t.trunk_m / 2) for t in trees]
    for s in shapes:
        x0, z0, x1, z1 = s.bounds
        (i0, i1), (j0, j1) = (np.searchsorted(v, (a, b)) for v, a, b in ((g.z, z0, z1), (g.x, x0, x1)))
        shapely.prepare(s)
        X, Z = np.meshgrid(g.x[j0:j1], g.z[i0:i1])
        m[i0:i1, j0:j1] |= shapely.contains_xy(s, X, Z)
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
    """Plan view, north up: roofs by height (dark is low, yellow is high), trees as crowns."""
    from PIL import Image, ImageDraw

    n, scale = 1600, 1600 / (frame.BLOCK[2] - frame.BLOCK[0])
    surface = np.array([[95] * 3, [230, 60, 40], [215, 210, 200], [250, 200, 40], [185, 205, 165], [225, 230, 215],
                        [225, 230, 215]], np.uint8)
    image = Image.fromarray(surface[g.S]).resize((n, n))
    draw = ImageDraw.Draw(image, "RGBA")
    at = lambda xz: [tuple((np.array(c) - frame.BLOCK[:2]) * scale) for c in xz]
    for b in houses:
        k = min(b.ridge / 20, 1)
        colour = (int(50 + 205 * k), int(60 + 150 * k), int(120 - 70 * k), 255)
        for part in shapely.get_parts(b.outline):
            draw.polygon(at(part.exterior.coords), fill=colour, outline=(0, 0, 0) if b.source == "measured" else (255, 0, 0))
        c = b.outline.representative_point()
        words = f"{b.eave:.1f}" if b.roof == "flat" else f"{b.eave:.1f}/{b.ridge:.1f}"
        draw.text(at([(c.x, c.y)])[0], words + ("" if b.source == "measured" else " est"), fill="white", anchor="mm")
    for t in plants:
        (x, y), r = at([(t.x, t.z)])[0], t.crown_m / 2 * scale
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(20, 90, 60, 110) if t.evergreen else (90, 170, 60, 110),
                     outline=(0, 60, 0) if t.height_from == "LiDAR" else (200, 0, 0))
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(80, 40, 10))
    image.save(path)


def summary(houses, plants):
    miss = check_fit(plants)
    return {
        "buildings": dict(source="City of Seattle outlines 2023, heights from LiDAR", **{k: sum(b.source == k for b in houses)
                          for k in ("measured", "estimated")}, roofs=dict(Counter(b.roof for b in houses)),
                          flat_with_several_levels=sum(b.roof == "flat" and b.spread > 2 for b in houses), error="unknown"),
        "trees": dict(source="City of Seattle position, species and trunk; sizes not from the city",
                      **{k: sum(t.source == k for t in plants) for k in ("measured", "estimated")},
                      height_from=dict(Counter(t.height_from for t in plants)),
                      crown_from=dict(Counter(t.crown_from for t in plants)),
                      error=dict(what="block fit minus LiDAR height, each tree left out in turn", trees=len(miss),
                                 median=round(float(np.median(miss)), 2), median_size=round(float(np.median(np.abs(miss))), 2),
                                 worst=round(float(np.abs(miss).max()), 2)) if len(miss) else "unknown"),
    }


def main():
    g, points = ground.build(), fetch.lidar()
    houses, plants = buildings(fetch.layer("buildings"), points, g), trees(fetch.layer("trees"), points, g)
    g.manifest.update(summary(houses, plants))
    ground.save(g)
    _picture(g, houses, plants, ground.BUILD / "things.png")
    print(json.dumps({k: g.manifest[k] for k in ("buildings", "trees")}, indent=1))
    return houses, plants


if __name__ == "__main__":
    main()
