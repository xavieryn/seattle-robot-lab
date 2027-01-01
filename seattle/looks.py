"""How the buildings may look: windows, doors, walls and trim. Illustrative, never measured.

The shape stays measured: the city's outline, and the 1 m roof grid, which is drawn here as flat planes with straight
edges where the grid supports it. `roof` says how far that is from the grid. Nothing here changes a building's record.
"""
import re
from typing import NamedTuple

import numpy as np
import shapely
from scipy.ndimage import binary_dilation, distance_transform_edt, label
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from seattle import fetch, ground, seasons

CREDITS = [
    dict(name="Poly Haven", what="brick and roof pictures: materials, not photos of these buildings", licence="CC0",
         date="downloaded 2026-12-31", url="https://polyhaven.com/license"),
    dict(name="City of Seattle", what="house numbers", licence="City of Seattle open data; the city gives no warranty that it is accurate or complete",
         date="see data/pinned/sources.json", url="https://data.seattle.gov"),
]

# Roof planes
ON_PLANE = 0.14, 0.28  # metres a cell may miss the plane it belongs to: when planes are found, and then for what is left
FEWEST = 5, 3  # cells in a plane, in the same two rounds
ALONE = 0.6  # metres above or below every plane near it: such cells keep their own level
EDGE_COST = 0.7  # of two neighbouring cells on different planes: straightens noisy edges
STRAIGHT = 0.8  # metres; corners of smaller triangles than this go when edges are straightened
JOIN = 0.35  # metres between two roofs at a corner that still meet there
SLIDE = 2.0  # metres a corner may move to the line where two planes meet
PITCHED = 8.0  # degrees
STEEPEST = {"pitched": 1.5, "flat": 0.5}  # rise over run of a roof; steeper is a wall that the grid smears over two cells
SMALL = {"pitched": 6, "flat": 12}  # cells; fewer do not say which way a roof leans, so it is drawn level
# Chimneys, from the raw points
SPIKE, TALLEST, NARROW = 0.5, 3.5, 1.3  # metres above the roof, and across
SPIKE_POINTS = 4
PIPE = 0.65  # metres; on a flat roof what is thinner is drawn as a pipe
# Made up
STOREY = 3.0  # metres
EAVE, EAVE_THICK = 0.35, 0.18
DOOR = 1.0, 2.1
NEAR_DOOR = 2.0  # metres from an outline to an address point that may still be this building's
(SIDING, SHAKES, BRICK, STUCCO, PANEL, SHINGLES, MEMBRANE, CONCRETE, TRIM, METAL, ACCENT) = range(11)  # materials, as in web/buildings.js
HOUSE_WALLS = ["#9a9f9a", "#bdb8ab", "#838b8f", "#aba79b", "#8b9084", "#c6c1b3", "#948b82", "#777f83", "#b8ae9a", "#a1a7a8"]
BRICKS = ["#8f6656", "#9c7866", "#80605a", "#a8907c"]
STUCCOS = ["#c4bba8", "#b8b2a6", "#cdc6b6", "#aeb0aa"]
PANELS = ["#5f666b", "#8b8e8c", "#a39a8b", "#4f565a", "#b5aea1"]
SHINGLE_COLOURS = ["#605f5c", "#67625c", "#5a5c5e", "#6e6963"]
MEMBRANES = ["#8f8f8b", "#a09e98", "#7d7d7a"]
DOORS = ["#5b2f2a", "#2f4150", "#3d4a3c", "#4a3728", "#2c2f31", "#6b5a48"]


class Roof(NamedTuple):
    corners: np.ndarray  # x, height above base, z
    faces: list  # (numbers of the corners of each triangle, number of the plane)
    edges: list  # of each plane: (from, to, plane on the other side; -1 is open ground, None is the outline's outside)
    heights: dict  # (corner, plane): height above base
    planes: np.ndarray  # rise along x, rise along z, height at x = z = 0
    cells: np.ndarray  # the plane of each grid cell; -1 is open ground, -2 is outside


def _fit(x, z, h):
    """The plane through points, by least squares; level where they do not say which way it leans."""
    if len(x) < 3 or np.ptp(x) < 0.5 or np.ptp(z) < 0.5:
        return np.array([0, 0, np.median(h)])
    a = np.column_stack([x - x.mean(), z - z.mean(), np.ones(len(x))])
    p, _, rank, _ = np.linalg.lstsq(a, h, rcond=None)
    return np.array([0, 0, np.median(h)]) if rank < 3 else np.array([p[0], p[1], p[2] - p[0] * x.mean() - p[1] * z.mean()])


def find_planes(h, closed, X, Z, kind="pitched"):
    """(number of the plane of each cell, planes) of a roof grid: the largest plane first, then the next in what is left."""
    nz, nx = h.shape
    left, which, planes = closed.copy(), np.full(h.shape, -1), []
    at = lambda p: p[0] * X + p[1] * Z + p[2]
    seeds = []
    for i, j in np.argwhere(closed):
        a = np.zeros_like(closed)
        a[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2] = True
        a &= closed
        if a.sum() >= 6:
            p = _fit(X[a], Z[a], h[a])
            if np.abs(at(p)[a] - h[a]).max() < ON_PLANE[1] and np.hypot(p[0], p[1]) < STEEPEST[kind]:
                seeds.append((i, j, p))

    def grown(i, j, p, near):
        part = label(left & (np.abs(at(p) - h) < near))[0]
        return part == part[i, j] if part[i, j] else np.zeros_like(closed)

    turn = 0
    while True:
        near, fewest = ON_PLANE[turn], FEWEST[turn]
        seeds = [s for s in seeds if left[s[0], s[1]]]
        found = max(((grown(*s, near), s) for s in seeds), key=lambda q: q[0].sum(), default=None)
        if found is None or found[0].sum() < fewest:
            if turn:
                break
            turn = 1
            continue
        part, (i, j, p) = found
        for _ in range(3):
            p = _fit(X[part], Z[part], h[part])
            again = grown(i, j, p, near)
            if again.sum() < part.sum():
                break
            part = again
        which[part] = len(planes)
        planes.append(p)
        left &= ~part
    # What is left and far from every plane beside it: levels of their own, if more than a lone cell.
    far = left.copy()
    for i, j in np.argwhere(left):
        beside = set(which[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2].ravel()) - {-1}
        far[i, j] = all(abs(planes[k] @ (X[i, j], Z[i, j], 1) - h[i, j]) > ALONE for k in beside)
    steps = np.zeros((nz * 2 - 1, nx * 2 - 1), bool)  # cells, and links between cells of about the same height
    steps[::2, ::2] = far
    steps[1::2, ::2] = far[1:] & far[:-1] & (np.abs(np.diff(h, axis=0)) < ALONE)
    steps[::2, 1::2] = far[:, 1:] & far[:, :-1] & (np.abs(np.diff(h, axis=1)) < ALONE)
    parts, count = label(steps)
    for k in range(1, count + 1):
        part = parts[::2, ::2] == k
        rim = binary_dilation(part, np.ones((3, 3))) & closed & ~part
        on_top = not rim.any() or np.median(h[part]) > h[rim].max()  # a strip between a high and a low roof is the laser's mix of both
        if part.sum() >= (2 if on_top else FEWEST[0]) or not planes:
            which[part] = len(planes)
            planes.append(np.array([0, 0, np.median(h[part])]))
    if not planes:
        return np.where(closed, 0, -1), np.array([[0, 0, np.median(h[closed])]])
    # Each cell goes to the plane that fits it and its neighbours best.
    planes = np.array(planes)
    miss = np.minimum(np.abs(np.einsum("kp,pij->kij", planes, np.stack([X, Z, np.ones_like(X)])) - h), 1.5)
    for _ in range(8):
        new = which.copy()
        for i, j in np.argwhere(closed):
            around = which[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2].ravel()
            around = around[around >= 0]
            if len(around):
                options = np.unique(around)
                new[i, j] = options[np.argmin([miss[k, i, j] + EDGE_COST * (around != k).sum() / 4 for k in options])]
        if (new == which).all():
            break
        which = new
    if (lost := closed & (which < 0)).any():
        near = distance_transform_edt(which < 0, return_distances=False, return_indices=True)
        which[lost] = which[tuple(near)][lost]
    used = np.unique(which[closed])
    renumber = np.full(len(planes), -1)
    renumber[used] = np.arange(len(used))
    final = []
    for k in used:
        part = which == k
        p = _fit(X[part], Z[part], h[part])
        final.append(p if part.sum() >= SMALL[kind] and np.hypot(p[0], p[1]) < STEEPEST[kind] else np.array([0, 0, np.median(h[part])]))
    return np.where(closed, renumber[which], -1), np.array(final)


def _partition(shape, which, r):
    """Polygons that fill the outline without gaps, one or more for each plane, with straight edges between them."""
    nz, nx = which.shape
    lines = [shape.boundary]
    for i, j in np.argwhere(which[:, 1:] != which[:, :-1]):
        x = r.x0 + (j + 1) * r.cell
        lines.append(shapely.LineString([(x, r.z0 + i * r.cell), (x, r.z0 + (i + 1) * r.cell)]))
    for i, j in np.argwhere(which[1:] != which[:-1]):
        z = r.z0 + (i + 1) * r.cell
        lines.append(shapely.LineString([(r.x0 + j * r.cell, z), (r.x0 + (j + 1) * r.cell, z)]))
    faces = [f for f in shapely.get_parts(shapely.polygonize([shapely.unary_union(lines)])) if shape.contains(f.representative_point())]
    owner = []
    for f in faces:
        p = f.representative_point()
        owner.append(which[min(max(int((p.y - r.z0) // r.cell), 0), nz - 1), min(max(int((p.x - r.x0) // r.cell), 0), nx - 1)])
    # Slivers between the outline and the grid join the neighbour with the longest common edge.
    faces, owner = list(faces), list(owner)
    while len(faces) > 1:
        k = min(range(len(faces)), key=lambda q: faces[q].area)
        if faces[k].area >= 1.5:
            break
        shared = [shapely.length(shapely.intersection(faces[k], f)) if q != k else 0 for q, f in enumerate(faces)]
        if max(shared) < 1e-6:
            break
        m = int(np.argmax(shared))
        faces[m] = shapely.union(faces[m], faces[k])
        del faces[k], owner[k]
    return list(shapely.coverage_simplify(np.array(faces), STRAIGHT, simplify_boundary=False)), owner


def pieces(b, box):
    """The parts of a building inside the block, the largest first."""
    parts = [p for p in shapely.get_parts(b.outline.intersection(box)) if p.geom_type == "Polygon" and p.area >= 1]
    return sorted(parts, key=lambda p: -p.area)


def roof(b, shape=None):
    """The drawn roof of a building, or of one of its pieces; None if all of it is open ground."""
    from seattle.export import tidy  # export needs this module

    r = b.levels
    clean, opened, _ = tidy(r)
    shape = b.outline if shape is None else shape
    closed = ~np.isnan(clean) & ~opened
    if not closed.any():
        return None
    nz, nx = clean.shape
    X, Z = np.meshgrid(r.x0 + (np.arange(nx) + 0.5) * r.cell, r.z0 + (np.arange(nz) + 0.5) * r.cell)
    which, planes = find_planes(np.nan_to_num(clean), closed, X, Z, b.roof)
    near = distance_transform_edt(np.isnan(clean), return_distances=False, return_indices=True)
    faces, owner = _partition(shape, which[tuple(near)], r)
    # Corners have one number each, shared by all polygons that touch there.
    number, spots = {}, []

    def corner(p):
        key = round(p[0], 5), round(p[1], 5)
        if key not in number:
            number[key] = len(spots)
            spots.append(p[:2])
        return number[key]

    rings = []  # of each polygon: its ring and its holes as corner numbers, the inside on the left in (x, z)
    for f in faces:
        f = shapely.orient_polygons(f)
        rings.append([[corner(p) for p in ring.coords[:-1]] for ring in (f.exterior, *f.interiors)])
    spots = np.array(spots)
    touching = [[] for _ in spots]
    for k, rs in enumerate(rings):
        for v in {v for ring in rs for v in ring}:
            touching[v].append(k)
    reach = [(h.min() - m, h.max() + m) for h, m in ((clean[which == k], 0.4 + np.hypot(*planes[k][:2])) for k in range(len(planes)))]
    height = lambda k, p: float(np.clip(planes[k] @ (p[0], p[1], 1), *reach[k]))  # no plane goes on far beyond the cells it was found in
    outline, corners = shape.boundary, shapely.MultiPoint(shapely.get_coordinates(shape))
    shape_of = lambda k: shapely.Polygon(spots[rings[k][0]], [spots[h] for h in rings[k][1:]])
    # A corner where two planes meet moves to where they really meet: straight ridges, hips and valleys.
    for v, p in enumerate(spots.copy()):
        on_edge = outline.distance(shapely.Point(p)) < 1e-6
        mine = sorted({owner[k] for k in touching[v]} - {-1})
        pairs = [(planes[a], planes[c]) for n, a in enumerate(mine) for c in mine[n + 1:]
                 if abs(height(a, p) - height(c, p)) < 2 * ALONE and np.hypot(*(planes[a] - planes[c])[:2]) > 0.12]
        if not pairs or on_edge and corners.distance(shapely.Point(p)) < 1e-6:
            continue
        rows, want = [(0.03, 0), (0, 0.03)], [0, 0]
        for a, c in pairs:
            d = a - c
            size = np.hypot(d[0], d[1])
            rows.append((d[0] / size, d[1] / size))
            want.append(-(d @ (p[0], p[1], 1)) / size)
        rows = np.array(rows)
        if on_edge:  # along the wall only
            s = outline.project(shapely.Point(p))
            e, f = (shapely.get_coordinates(outline.interpolate(s + q))[0] for q in (0.02, -0.02))
            along = (e - f) / np.linalg.norm(e - f)
            move = along * np.linalg.lstsq((rows @ along)[:, None], np.array(want), rcond=None)[0][0]
        else:
            move = np.linalg.lstsq(rows, np.array(want), rcond=None)[0]
        for part in (1.0, 0.5):
            if np.linalg.norm(move) * part > SLIDE:
                continue
            spots[v] = p + part * move
            stays = not on_edge or outline.distance(shapely.Point(spots[v])) < 1e-6 and corners.distance(shapely.Point(spots[v])) > 0.05
            if stays and all((q := shape_of(k)).is_valid and q.area > 0.2 for k in touching[v]):
                break
            spots[v] = p
    # A hip or valley that ends on a wall close to the building's corner ends at the corner.
    for v in range(len(spots)):
        p = spots[v]
        if outline.distance(shapely.Point(p)) > 1e-6 or corners.distance(shapely.Point(p)) < 1e-6:
            continue
        for c in np.argsort(np.linalg.norm(spots - p, axis=1))[1:4]:
            mine = {owner[k] for k in touching[v]} - {-1}
            if (np.linalg.norm(spots[c] - p) > SLIDE or corners.distance(shapely.Point(spots[c])) > 1e-6 or len(mine) != 2 or len(touching[c]) != 1
                    or abs(np.subtract(*(height(k, spots[c]) for k in mine))) > JOIN):
                continue
            new = {k: [[q for q in ring if q != v] if c in ring else [c if q == v else q for q in ring] for ring in rings[k]] for k in touching[v]}
            old = {k: rings[k] for k in new}
            beside = all(abs(ring.index(c) - ring.index(v)) in (1, len(ring) - 1) for k in new for ring in old[k] if c in ring and v in ring)
            rings = [new.get(k, rs) for k, rs in enumerate(rings)]
            if beside and all(len(ring) > 2 for k in new for ring in new[k]) and all(shape_of(k).is_valid for k in new):
                touching[c], touching[v] = touching[v], []
                break
            rings = [old.get(k, rs) for k, rs in enumerate(rings)]
    # Roofs that nearly meet at a corner meet; the others make a wall there.
    heights = {}
    for v, ks in enumerate(touching):
        mine = sorted({owner[k] for k in ks} - {-1}, key=lambda k: height(k, spots[v]))
        group = []
        for k in [*mine, None]:
            if group and (k is None or height(k, spots[v]) - height(group[-1], spots[v]) > JOIN):
                mean = np.mean([height(q, spots[v]) for q in group])
                heights.update({(v, q): float(mean) for q in group})
                group = []
            group.append(k)
    other = {(a, c): k for k, rs in enumerate(rings) for ring in rs for a, c in zip(ring, ring[1:] + ring[:1])}
    triangles, edges = [], [[] for _ in planes]
    for k, rs in enumerate(rings):
        if owner[k] < 0:
            continue
        lookup = {tuple(spots[v]): v for ring in rs for v in ring}
        for t in shapely.get_parts(shapely.constrained_delaunay_triangles(shape_of(k))):
            triangles.append(([lookup[p] for p in t.exterior.coords[:3]], owner[k]))
        for ring in rs:
            for a, c in zip(ring, ring[1:] + ring[:1]):
                q = other.get((c, a))
                edges[owner[k]].append((a, c, None if q is None else owner[q]))
    return Roof(spots, triangles, edges, heights, planes, np.where(np.isnan(clean), -2, which))


def height_at(made, x, z):
    """Height of the drawn roof above the base at places (any shape), NaN where there is none."""
    drawn = np.full(np.shape(x), np.nan)
    for vs, k in made.faces:
        a, c, d = made.corners[vs]
        size = (c[0] - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (c[1] - a[1])
        if abs(size) < 1e-9:
            continue
        u = ((x - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (z - a[1])) / size
        v = ((c[0] - a[0]) * (z - a[1]) - (x - a[0]) * (c[1] - a[1])) / size
        here = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        h = [made.heights[q, k] for q in vs]
        drawn[here] = (h[0] + u * (h[1] - h[0]) + v * (h[2] - h[0]))[here]
    return drawn


def roof_error(b, made):
    """Drawn height minus the raw grid, in metres, at the middle of every cell that is roof."""
    r = b.levels
    nz, nx = r.height.shape
    X, Z = np.meshgrid(r.x0 + (np.arange(nx) + 0.5) * r.cell, r.z0 + (np.arange(nz) + 0.5) * r.cell)
    drawn = height_at(made, X, Z)
    return (drawn - r.height)[~np.isnan(drawn) & ~np.isnan(r.height) & ~r.open]


def chimneys(b, made, points):
    """(x, z, width, height above base) of narrow spikes that the raw points show on a roof.

    Everything close around a spike must be roof at its drawn height: a tree or a higher roof beside it is no chimney.
    """
    p = points[np.isin(points[:, 3], (1, 6)) & shapely.contains_xy(b.outline.buffer(-0.2), points[:, 0], points[:, 1])]
    over = p[:, 2] - b.base - height_at(made, p[:, 0], p[:, 1])
    p, over = p[~np.isnan(over)], over[~np.isnan(over)]
    high = np.flatnonzero(over > SPIKE)
    if len(high) < SPIKE_POINTS:
        return []
    links = cKDTree(p[high, :2]).sparse_distance_matrix(cKDTree(p[high, :2]), 0.6, output_type="coo_matrix")
    count, part = connected_components(links, directed=False)
    found = []
    for k in range(count):
        q = high[part == k]
        size = np.ptp(p[q, :2], axis=0)
        middle = (p[q, :2].max(0) + p[q, :2].min(0)) / 2
        away = np.linalg.norm(p[:, :2] - middle, axis=1)
        ring = (away > max(size) / 2 + 0.3) & (away < max(size) / 2 + 1.3)
        sides = np.unique((p[ring, :2] > middle) @ (1, 2))
        if (len(q) >= SPIKE_POINTS and size.max() <= NARROW and over[q].max() <= TALLEST and ring.sum() >= 8 and len(sides) == 4
                and (np.abs(over[ring]) < 0.3).mean() > 0.9):
            found.append((float(middle[0]), float(middle[1]), float(np.clip(size.max() + 0.1, 0.45, 1.0)), float(p[q, 2].max() - b.base)))
    return found


class Run(NamedTuple):
    """A straight piece of wall, seen from outside."""
    start: np.ndarray
    along: np.ndarray  # one metre along it, in (x, z)
    out: np.ndarray  # one metre away from it
    length: float
    tops: list  # (from, to, height there, height there), metres along it and above the base
    lows: list  # the same for a roof below it, or nothing where it stands on the ground

    def at(self, s, away=0.0):
        return self.start + self.along * s + self.out * away

    def _read(self, parts, s):
        for a, c, h, k in parts:
            if s <= c + 1e-9:
                return h + (k - h) * min(max((s - a) / (c - a), 0), 1)
        return parts[-1][3]

    def top(self, s):
        return self._read(self.tops, s)

    def low(self, s, under):
        return self._read(self.lows, s) if self.lows else under(self.at(s, 0.1))


def runs(made, box):
    """(walls on the ground, walls on a lower roof), each in straight pieces. The cut at the block's edge is not a wall."""
    rim = None if box is None else box.boundary
    chains = {}
    for k, es in enumerate(made.edges):
        for a, c, q in es:
            if q is None or q < 0:
                if rim is None or not all(rim.distance(shapely.Point(made.corners[v])) < 1e-6 for v in (a, c)) or rim.distance(shapely.Point(made.corners[[a, c]].mean(0))) > 1e-6:
                    chains.setdefault("ground", {})[a] = (c, k, None)
            elif made.heights[a, k] + made.heights[c, k] > made.heights[a, q] + made.heights[c, q] + 0.2:
                chains.setdefault((k, q), {})[a] = (c, k, q)
    ground_walls, upper = [], []
    for name, follow in chains.items():
        ends = {c for c, _, _ in follow.values()}
        turn = lambda a, c, d: (c - a) @ (d - c) / max(np.linalg.norm(c - a) * np.linalg.norm(d - c), 1e-9)
        before = {c: a for a, (c, _, _) in follow.items()}
        # Start at corners, so that no straight wall is cut in two.
        starts = [a for a in follow if a not in ends or turn(*made.corners[[before[a], a, follow[a][0]]]) < 0.999]
        done = set()
        for a in [*starts, *follow]:
            path = [a]
            while path[-1] in follow and path[-1] not in done:
                c = follow[path[-1]][0]
                p = made.corners[[*path, c]]
                d = p[-1] - p[0]
                size = np.linalg.norm(d)
                if size < 1e-9 or len(p) > 2 and (np.abs((p[1:-1] - p[0]) @ (-d[1], d[0])) / size > 0.04).any():
                    break
                done.add(path[-1])
                path.append(c)
            if len(path) < 2:
                continue
            p = made.corners[path]
            d = (p[-1] - p[0]) / np.linalg.norm(p[-1] - p[0])
            s = (p - p[0]) @ d
            tops, lows = [], []
            for n, (v, w) in enumerate(zip(path, path[1:])):
                _, k, q = follow[v]
                tops.append((s[n], s[n + 1], made.heights[v, k], made.heights[w, k]))
                if q is not None:
                    lows.append((s[n], s[n + 1], made.heights[v, q], made.heights[w, q]))
            (ground_walls if name == "ground" else upper).append(Run(p[0], d, np.array([d[1], -d[0]]), float(s[-1]), tops, lows))
    return ground_walls, upper


class Shape:
    """Triangles with a material, a building and whether snow lies on them."""

    def __init__(self):
        self.triangles, self.materials, self.houses, self.snow = [], [], [], []
        self.house = 0

    def add(self, points, material, facing=None, snow=False):
        """A flat polygon without a hollow, as x, height, z; `facing` is a direction on its outer side."""
        p = np.array(points, float)
        for k in range(1, len(p) - 1):
            t = p[[0, k, k + 1]]
            way = np.cross(t[1] - t[0], t[2] - t[0])
            if np.linalg.norm(way) < 1e-7:
                continue
            self.triangles.append(t[[0, 2, 1]] if facing is not None and way @ np.array(facing, float) < 0 else t)
            self.materials.append(material)
            self.houses.append(self.house)
            self.snow.append(snow)

    def box(self, run, s0, s1, low, high, near, far, material, top=None):
        """A box on a wall: metres along it, heights, metres away from it. No back and no bottom."""
        at = lambda s, y, d: (run.at(s, d)[0], y, run.at(s, d)[1])
        out, along = (run.out[0], 0, run.out[1]), (run.along[0], 0, run.along[1])
        self.add([at(s0, low, far), at(s1, low, far), at(s1, high, far), at(s0, high, far)], material, out)
        self.add([at(s0, high, near), at(s1, high, near), at(s1, high, far), at(s0, high, far)], material if top is None else top, (0, 1, 0))
        self.add([at(s0, low, near), at(s0, low, far), at(s0, high, far), at(s0, high, near)], material, np.negative(along))
        self.add([at(s1, low, near), at(s1, low, far), at(s1, high, far), at(s1, high, near)], material, along)


def _edging(shape, made, b, others, box, covers):
    """Eaves on sloping roofs and a thin coping on flat ones, along every wall they end on."""
    rim = None if box is None else box.boundary
    drop = lambda k, q, v: 9 if q is None or q < 0 else made.heights[v, k] - made.heights[v, q]
    edges = [(a, c, k) for k, es in enumerate(made.edges) for a, c, q in es if min(drop(k, q, a), drop(k, q, c)) > 0.4]
    starts, stops = {}, {}
    for e in edges:
        starts.setdefault(e[0], []).append(e)
        stops.setdefault(e[1], []).append(e)

    def width(e):
        p = made.corners[list(e[:2])]
        if rim is not None and rim.distance(shapely.Point(p.mean(0))) < 1e-6:
            return 0
        pitched = np.hypot(*made.planes[e[2]][:2]) > np.tan(np.radians(PITCHED))
        return 0.07 if not pitched or others.distance(shapely.LineString(p)) < 1 else EAVE

    def out(e):
        d = made.corners[e[1]] - made.corners[e[0]]
        return np.array([d[1], -d[0]]) / np.linalg.norm(d)

    def far(e, v, others_here):
        """The outer corner at one end, and whether the next edge goes on from there."""
        w, n, h = width(e), out(e), made.heights[v, e[2]]
        for beside in sorted(others_here, key=lambda q: q[2] != e[2]):
            m = out(beside)
            if width(beside) == w and abs(made.heights[v, beside[2]] - h) < 1e-6 and n @ m > -0.5:
                return made.corners[v] + (n + m) / (1 + n @ m) * w, True
        return made.corners[v] + n * w, False

    for e in edges:
        a, c, k = e
        w = width(e)
        if not w:
            continue
        slope, material = made.planes[k][:2], covers[k]
        thick = EAVE_THICK if w == EAVE else 0.24
        ends = []
        for v, beside in ((a, stops.get(a, [])), (c, starts.get(c, []))):
            f, joined = far(e, v, beside)
            h = made.heights[v, k]
            ends.append((made.corners[v], h, f, h + float(slope @ (f - made.corners[v])), joined))
        y = lambda p, h: (p[0], b.base + h, p[1])
        (p, hp, pf, hpf, pj), (q, hq, qf, hqf, qj) = ends
        n = out(e)
        snow = bool(np.hypot(*slope) <= np.tan(np.radians(seasons.STEEP_ROOF)))
        shape.add([y(p, hp), y(q, hq), y(qf, hqf), y(pf, hpf)], material, (0, 1, 0), snow)
        shape.add([y(pf, hpf), y(qf, hqf), y(qf, hqf - thick), y(pf, hpf - thick)], TRIM, (n[0], 0, n[1]))
        shape.add([y(p, hp - thick), y(q, hq - thick), y(qf, hqf - thick), y(pf, hpf - thick)], TRIM, (0, -1, 0))
        d = (q - p) / np.linalg.norm(q - p)
        for end, (v, h, f, hf, joined) in ((-d, ends[0]), (d, ends[1])):
            if not joined:
                shape.add([y(v, h), y(f, hf), y(f, hf - thick), y(v, h - thick)], TRIM, (end[0], 0, end[1]))


def _style(b):
    """What kind of building it may be, from its size, height and roof only."""
    if b.outline.area < 30:
        return "shed"
    if b.roof == "pitched":
        return "house"
    if b.outline.area < 300 and b.eave < 13.2:
        return "townhouse"
    return "apartments" if b.eave < 20 else "tower"


def storeys(b):
    """(how many, how high each, height of the highest ceiling): estimated from the eave."""
    top = max(b.eave - (0 if b.roof == "pitched" else 0.4), 2.4)
    count = max(1, round(top / STOREY))
    return count, top / count, top


# Of each kind of building: metres between windows, and width, height and sill of a wide and a narrow one; the sort of window.
WINDOWS = {
    "house": (2.3, (1.0, 1.5, 0.75), (0.7, 1.2, 1.05), 0),
    "townhouse": (2.7, (1.6, 1.75, 0.5), (0.7, 1.75, 0.5), 1),
    "apartments": (2.7, (1.5, 1.55, 0.75), (0.8, 1.2, 1.1), 0),
    "tower": (3.1, (2.1, 1.6, 0.7), (1.0, 1.6, 0.7), 2),
}


def _windows(b, run, rng, kind, under, blocked):
    """Windows of one straight wall in rows by storey: (metres along, sill above base, width, height, sort)."""
    if kind == "shed" or run.length < 1.3:
        return []
    between, wide, narrow, sort = WINDOWS[kind]
    _, high, ceiling = storeys(b)
    columns = max(1, round((run.length - 0.5) / between))
    small = rng.random(columns) < 0.3
    small |= small[::-1]  # the same from both sides
    gone = rng.random(columns) < (0.12 if kind == "house" else 0)
    found = []
    for c in range(columns):
        w, h, sill = narrow if small[c] else wide
        w = min(w, run.length / columns - 0.5)
        s = (c + 0.5) * run.length / columns
        if w < 0.45 or gone[c]:
            continue
        ends = np.linspace(s - w / 2 - 0.1, s + w / 2 + 0.1, 5)
        top, low = min(run.top(e) for e in ends), max(run.low(e, under) for e in ends)
        for k in range(-3, 40):  # 1 is the highest full storey, 0 and less are above the eave
            y, size = ceiling - k * high + sill, h
            if k < 1:
                y, size = y + 0.1, min(h, 1.2)
            if y < low + 0.45:
                break
            if y + size + 0.3 <= top and not blocked(run.at(s, 0.6), y):
                found.append((s, y, w, size, sort))
    return found


def _street_of(address):
    """'815A 2ND AVE N' -> ('815A', '2ND AVE N')"""
    m = re.fullmatch(r"\s*(\d+\s?[A-Z]?)\s+(.+?)\s*", address or "")
    return (m[1].replace(" ", ""), re.sub(r"\s+", " ", m[2])) if m else (None, None)


def numbers(buildings, addresses):
    """{building id: [(number, street, place)]}: addresses whose point belongs to one building clearly."""
    found = {}
    for f in addresses:
        number, street = _street_of(f["attributes"]["MAF_ADDRESS"])
        away = sorted((b.outline.distance(f["geometry"]), b.id) for b in buildings)[:2]
        if number and away[0][0] <= NEAR_DOOR and (len(away) < 2 or away[1][0] > max(3 * away[0][0], 0.5)):
            found.setdefault(away[0][1], []).append((number, street, shapely.get_coordinates(f["geometry"])[0]))
    return found


def _doors(b, walls, mine, streets, under, blocked):
    """Doors to the street: (run, metres along, sill above base, number or '').

    The street is the one in the address, else the nearest. Several addresses spread along one wall get a door each. A
    number is shown only if it is the only one at its door.
    """
    def fronts(name):
        """Walls that face the street, the best for a front door first."""
        lines = [q for n, q in streets if name is None or n == name]
        found = []
        for run in walls:
            p = run.at(run.length / 2)
            line = min(lines, key=lambda q: q.distance(shapely.Point(p)), default=None)
            if line is None or run.length < 1.8 or blocked(run.at(run.length / 2, 0.8), 1.0):
                continue
            to = shapely.get_coordinates(line.interpolate(line.project(shapely.Point(p))))[0] - p
            far = np.linalg.norm(to)
            if to @ run.out > 0.7 * far and run.top(run.length / 2) - under(run.at(run.length / 2, 0.5)) > 2.6:
                found.append((far - 0.5 * min(run.length, 12), len(found), run))
        return [q[2] for q in sorted(found)]

    doors = []
    for street in sorted({q[1] for q in mine}) or [None]:
        facing = fronts(street)
        if not facing:
            continue
        here = [(n, p) for n, q, p in mine if q == street]
        spread = []  # (run, metres along, numbers)
        for n, p in here:
            line = lambda r: shapely.LineString([r.at(0), r.at(r.length)])
            run = min(facing, key=lambda r: line(r).distance(shapely.Point(p)))
            s = float(np.clip((p - run.start) @ run.along, 0.9, run.length - 0.9))
            if line(run).distance(shapely.Point(p)) > 6:
                continue
            same = next((q for q in spread if np.linalg.norm(q[0].at(q[1]) - run.at(s)) < 2.5), None)
            if same:
                same[2].append(n)
            else:
                spread.append((run, s, [n]))
        if len(spread) < 2:  # one point says which building, not where its door is
            spread = [(facing[0], facing[0].length / 2, [n for n, _ in here])]
        for run, s, ns in spread:
            y = max(under(run.at(t, d)) for t in (s - 0.5, s, s + 0.5) for d in (0.15, 0.6, 1.0)) + 0.14
            if min(run.top(s - 0.6), run.top(s + 0.6)) > y + DOOR[1] + 0.3:
                doors.append((run, s, y, ns[0] if len(ns) == 1 else ""))
    return doors


def _pick(rng, colours, taken):
    """A colour that no building close by has."""
    order = [colours[k] for k in rng.permutation(len(colours))]
    return next((c for c in order if c not in taken), order[0])


def _looks(b, rng, near):
    """Materials and colours of one building."""
    kind = _style(b)
    if kind == "house":
        wall = int(rng.choice([SIDING, SIDING, SHAKES, STUCCO]))
    elif kind == "townhouse":
        wall = int(rng.choice([PANEL, SIDING, STUCCO]))
    elif kind == "apartments":
        wall = int(rng.choice([BRICK, BRICK, STUCCO]))
    else:
        wall = STUCCO if kind == "tower" else SIDING
    walls = {BRICK: BRICKS, STUCCO: STUCCOS, PANEL: PANELS}.get(wall, HOUSE_WALLS)
    taken = {c for q in near for c in q["colours"].values()}
    light = kind in ("house", "apartments", "shed")
    return dict(kind=kind, wall=wall, colours=dict(
        wall=_pick(rng, walls, taken), shingles=_pick(rng, SHINGLE_COLOURS, ()), membrane=_pick(rng, MEMBRANES, ()),
        trim=str(rng.choice(["#dcd8cd", "#d3d0c8", "#e0ddd4"] if light else ["#4b4c4d", "#5d5e5f", "#55524f"])),
        door=_pick(rng, DOORS, taken)))


def _foot(shape, run, base, under, boards):
    """A foundation in level pieces that step with the slope, and boards on the corners of a wooden house."""
    count = max(1, round(run.length / 1.8))
    for k in range(count):
        s0, s1 = k * run.length / count, (k + 1) * run.length / count
        levels = [under(run.at(t, 0.1)) for t in np.linspace(s0, s1, 5)]
        top = np.ceil((max(levels) + 0.2) / 0.2) * 0.2
        if top < min(run.top(s0), run.top(s1)) - 0.5:
            shape.box(run, s0, s1, base + min(levels) - 0.3, base + top, 0, 0.035, CONCRETE)
    if boards and run.length > 1.2:
        for s0, s1 in ((0, 0.12), (run.length - 0.12, run.length)):
            low, top = under(run.at(s0, 0.1)) - 0.2, min(run.top(s0), run.top(s1)) - 0.02
            if low < top:
                shape.box(run, s0, s1, base + low, base + top, 0, 0.03, TRIM)


def _stack(shape, b, made, x, z, w, top):
    """Up to the highest point seen: on a sloping roof a chimney, on a flat one a round pipe with a hood if it is thin, else a metal box with a lid."""
    side = np.array([-1, 1, 1, -1]) * w / 2, np.array([-1, -1, 1, 1]) * w / 2
    low = float(np.nanmin(height_at(made, x + side[0], z + side[1]))) - 0.1
    if b.roof != "pitched" and w < PIPE:
        turn = np.arange(9) * np.pi / 4
        ring = lambda r, h: [(x + r * np.cos(t), b.base + h, z + r * np.sin(t)) for t in turn]
        parts = [(w * 0.3, low, w * 0.3, top - 0.12), (w * 0.5, top - 0.2, w * 0.5, top - 0.06), (w * 0.5, top - 0.06, w * 0.12, top)]
        for r0, h0, r1, h1 in parts:
            p, q = ring(r0, h0), ring(r1, h1)
            for k in range(8):
                shape.add([p[k], p[k + 1], q[k + 1], q[k]], METAL, (np.cos(turn[k] + np.pi / 8), 0.01, np.sin(turn[k] + np.pi / 8)))
        shape.add(ring(w * 0.12, top)[:8], METAL, (0, 1, 0))
        return
    if b.roof != "pitched":  # the lid stands out a little over the box, and ends at the highest point seen
        for (along, out) in (((1, 0), (0, 1)), ((0, -1), (1, 0)), ((-1, 0), (0, -1)), ((0, 1), (-1, 0))):
            along, out = np.array(along, float), np.array(out, float)
            shape.box(Run(np.array([x, z]) + (out - along) * w / 2, along, out, w, [], []), -0.05, w + 0.05, b.base + top - 0.08, b.base + top, 0, 0.05, METAL)
    for along, out in (((1, 0), (0, 1)), ((0, -1), (1, 0)), ((-1, 0), (0, -1)), ((0, 1), (-1, 0))):
        along, out = np.array(along, float), np.array(out, float)
        face = Run(np.array([x, z]) + (out - along) * w / 2, along, out, w, [], [])
        shape.add([(*q[:1], h, *q[1:]) for q, h in ((face.at(0), b.base + low), (face.at(w), b.base + low), (face.at(w), b.base + top), (face.at(0), b.base + top))],
                  BRICK if b.roof == "pitched" else METAL, (out[0], 0, out[1]))
    shape.add([(x + i, b.base + top, z + j) for i, j in zip(*side)], CONCRETE, (0, 1, 0))


def export(block):
    """Facts for the page, and arrays of numbers by name."""
    g, pavement = block.g, [ground.ROAD, ground.CURB, ground.SIDEWALK, ground.RAMP]
    box = shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1])
    cell = lambda p: (int(np.abs(g.z - p[1]).argmin()), int(np.abs(g.x - p[0]).argmin()))
    streets = [(f["attributes"].get("STNAME_ORD"), f["geometry"]) for f in fetch.layer("streets")]
    known = numbers(block.buildings, fetch.layer("addresses"))
    shape, windows, doors, houses, misses = Shape(), [], [], [], []
    for n, b in enumerate(sorted(block.buildings, key=lambda q: q.id)):
        rng = np.random.default_rng(b.id)
        near = [h for h, o in houses if o.distance(b.outline) < 20]
        look = _looks(b, rng, near)
        count = storeys(b)[0]
        house = dict(id=b.id, base=b.base, eave=b.eave, ridge=b.ridge, storeys=count, **look, numbers=[], chimneys=0)
        houses.append((house, b.outline))
        shape.house, parts = n, pieces(b, box)
        others = shapely.union_all([q.outline for q in block.buildings if q.id != b.id])
        shapely.prepare(others)
        under = lambda p: float(g.H[cell(p)]) - b.base
        inside = lambda p: bool(shapely.contains_xy(b.outline, *p))

        for part in parts:
            made = roof(b, part)
            if made is None:
                continue
            misses.append(roof_error(b, made))

            def blocked(p, y):
                """Is there something in front of a window or a door?"""
                if others.distance(shapely.Point(p)) < 0.3 or not shapely.contains_xy(box, *p):
                    return True
                return inside(p) and float(height_at(made, np.array(p[0]), np.array(p[1]))) >= y - 0.3  # never over open ground

            y = lambda p, h: (p[0], b.base + h, p[1])
            steep = [np.degrees(np.arctan(np.hypot(*p[:2]))) for p in made.planes]
            covers = [SHINGLES if q > PITCHED else MEMBRANE for q in steep]
            for vs, k in made.faces:
                shape.add([y(made.corners[v], made.heights[v, k]) for v in vs], covers[k], (0, 1, 0), steep[k] <= seasons.STEEP_ROOF)
            # Walls stand on the outline and go a little into the ground.
            for k, es in enumerate(made.edges):
                for a, c, q in es:
                    p, e = made.corners[[a, c]]
                    d = e - p
                    out = (d[1], 0, -d[0])
                    ha, hc = made.heights[a, k], made.heights[c, k]
                    if q is None or q < 0:
                        steps = np.linspace(0, 1, max(2, int(np.linalg.norm(d) / 0.5) + 1))
                        la = lc = min(under(p + d * t) for t in steps) - 0.3
                    else:
                        la, lc = made.heights[a, q], made.heights[c, q]
                        if ha + hc <= la + lc:
                            continue
                    if max(ha - la, hc - lc) > 1e-3:
                        shape.add([y(p, la), y(e, lc), y(e, hc), y(p, ha)], look["wall"], out)
            _edging(shape, made, b, others, box, covers)
            walls, upper = runs(made, box)
            fronts = _doors(b, walls, known.get(b.id, []), streets, under, blocked) if part is parts[0] else []
            for run, s, sill, number in fronts:
                at = run.at(s)
                doors.append((*y(at, sill)[:3], *run.out, *DOOR, n))
                spots = [run.at(t, d) for t in (s - 0.8, s, s + 0.8) for d in (0.3, 0.7, 1.1)]
                if not any(g.S[cell(q)] in pavement for q in spots):
                    shape.box(run, s - 0.8, s + 0.8, b.base + min(map(under, spots)) - 0.2, b.base + sill, 0, 1.1, CONCRETE)
                shape.box(run, s - 0.8, s + 0.8, b.base + sill + DOOR[1] + 0.16, b.base + sill + DOOR[1] + 0.28, 0, 0.7, TRIM, covers[0])
                if number:
                    side = 0.85 if s + 1.1 < run.length else -0.85
                    house["numbers"].append([number, *(round(float(v), 3) for v in (*y(run.at(s + side), sill + 1.55), *run.out))])
            for run in walls + upper:
                for s, sill, w, h, sort in _windows(b, run, rng, look["kind"], under, blocked):
                    clear = all(run is not r or abs(s - t) > w / 2 + 1.3 or sill > q + DOOR[1] + 0.35 for r, t, q, _ in fronts)
                    if clear:
                        windows.append((*y(run.at(s), sill), *run.out, w, h, sort, n, rng.random()))
            for run in walls:
                _foot(shape, run, b.base, under, look["wall"] in (SIDING, SHAKES))
            stacks = [q for q in chimneys(b, made, block.points) if shapely.contains_xy(box, *q[:2])]
            for q in stacks:
                _stack(shape, b, made, *q)
            house["chimneys"] += len(stacks)
    t = np.array(shape.triangles)
    low = t.reshape(-1, 3).min(0)
    size = float(np.ptp(t.reshape(-1, 3), axis=0).max() / 65535)
    misses = np.abs(np.concatenate(misses))
    facts = dict(
        low=low.tolist(), size=size, buildings=[h for h, _ in houses],
        roof=dict(cells=len(misses), median=round(float(np.median(misses)), 3), p95=round(float(np.percentile(misses, 95)), 3),
                  within_half=round(float((misses < 0.5).mean()), 3)))
    return facts, dict(
        corners=((t - low) / size).round().astype("<u2"), material=np.array(shape.materials, np.uint8),
        house=np.array(shape.houses, np.uint8), snow=np.array(shape.snow, np.uint8),
        windows=np.array(windows, "<f4").reshape(-1, 10), doors=np.array(doors, "<f4").reshape(-1, 8))


def limits(facts):
    """What the page must say is not real about them: (id, title, text)."""
    r, houses = facts["roof"], facts["buildings"]
    shown = sum(len(h["numbers"]) for h in houses)
    return [
        ("looks", "Windows, doors, colours and wall materials are illustrative, not measured",
         "No facade was measured. Windows, doors, steps, hoods, trim, foundations, eaves, brick, siding and stucco are chosen by a rule from "
         "each building's size, height and roof, the same each time. So are sills, lintels, blinds and how deep the glass lies. Lights in windows are made up too. Outline and heights are measured. "
         "Set Buildings to Measured to see only those."),
        ("storeys", "Storeys are estimated from height",
         f"The number of storeys is the eave height divided by about {STOREY:.0f} m. Nobody counted them."),
        ("drawn_roofs", "Roofs are drawn with straight edges",
         f"Roofs follow the 1 m laser grid as flat planes. Half of the {r['cells']} cells are within {r['median']:.2f} m of it, "
         f"{r['within_half']:.0%} within 0.5 m, 95% within {r['p95']:.1f} m; the worst are at steps, where a wall moved by up to a cell or so. "
         "Chimneys and vents stand only where laser points show a narrow spike; whether it is a chimney, a pipe or a metal box is a guess."),
        ("house_numbers", "House numbers are real, their place by the door is not",
         f"{shown} numbers from the city's address points are shown, where a point belongs to one building clearly. Other doors have none."),
    ]
