"""Everything the page shows, written to web/data.

Heights travel twice: a 0.05 m grid for measuring, and triangles that follow it closely for drawing.
All that is drawn must say where it comes from, so limits.json is made here, from the manifests.
"""
import datetime
import gzip
import hashlib
import itertools
import json
import re
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import distance_transform_edt, maximum_filter

from seattle import beyond, crowns, curbs, fetch, frame, greenery, ground, looks, markings, objects, reach, replay, seasons, things

OUT = Path(__file__).resolve().parent.parent / "web" / "data"
STEP = 0.002  # metres, of the heights in the file
PARTS = {"looks": looks, "objects": objects, "greenery": greenery, "markings": markings, "beyond": beyond, "robot": replay}  # detail, loaded after the plain block
Block = namedtuple("Block", "g buildings trees points")
STAMP = 16  # letters of the stamp at the end of every file
ROOF, ROOF_FILLED, WALL = range(3)
SNOW = 4  # added to the kind of a roof triangle that holds snow
SHOWN = 0.02, 0.05  # metres of snow whose results are worked out in full
HOME = 7  # cells, farthest from a covered cell to where the robot is
CLIMBS = 0.08, 0.10  # metres, the robot's choices on the page
ANY_RAMP = 0.30  # steeper than every ramp here
FINE, COARSE = 0.01, 0.015  # metres the drawn ground may miss the grid: pavement, and the rest
TOP = 128  # cells along the largest squares of the mesh
CONIFERS = {"Abies", "Calocedrus", "Cedrus", "Chamaecyparis", "Cryptomeria", "Cupressus", "Juniperus", "Picea", "Pinus",
            "Pseudotsuga", "Sequoia", "Sequoiadendron", "Taxus", "Thuja", "Tsuga"}
SUMMER = datetime.datetime(2026, 7, 15, 22, 30, tzinfo=datetime.UTC)  # 15:30 in Seattle
WINTER = datetime.datetime(2026, 1, 15, 20, 20, tzinfo=datetime.UTC)  # 12:20 in Seattle, the sun at its highest


def sun(when):
    """Direction to the sun over the block: up, east, south. Low-precision formula, good to about 0.1 degree."""
    lon, lat = frame.to_lonlat(np.mean(frame.BLOCK[::2]), np.mean(frame.BLOCK[1::2]))
    d = (when - datetime.datetime(2000, 1, 1, 12, tzinfo=datetime.UTC)).total_seconds() / 86400
    g, q = np.radians(357.529 + 0.98560028 * d), 280.459 + 0.98564736 * d
    along, tilt = np.radians(q + 1.915 * np.sin(g) + 0.020 * np.sin(2 * g)), np.radians(23.439)
    right, up = np.arctan2(np.cos(tilt) * np.sin(along), np.cos(along)), np.arcsin(np.sin(tilt) * np.sin(along))
    hour = np.radians((280.46062 + 360.98564737 * d + lon) % 360) - right
    lat = np.radians(lat)
    return (float(np.sin(lat) * np.sin(up) + np.cos(lat) * np.cos(up) * np.cos(hour)), float(-np.cos(up) * np.sin(hour)),
            float(np.sin(lat) * np.cos(up) * np.cos(hour) - np.cos(lat) * np.sin(up)))


def _levels(top):
    """(size of the squares, their middles?) from coarse to fine: middles of squares, then middles of their sides."""
    s = top
    while s >= 2:
        yield s, True
        yield s, False
        s //= 2


def _points(n, s, middle):
    """Row and column of the points a level adds, and the two ends of the line each one halves."""
    h = s // 2
    if middle:
        i, j = (k.ravel() for k in np.meshgrid(np.arange(h, n, s), np.arange(h, n, s), indexing="ij"))
        # The diagonal runs through the middle of the parent square, so that neighbours fit together.
        way = np.where((i // s + j // s) % 2 == 0, 1, -1)
        return i, j, (i - h, j - h * way), (i + h, j + h * way)
    i, j = np.meshgrid(np.arange(0, n, s), np.arange(h, n, s), indexing="ij")
    i, j = i.ravel(), j.ravel()
    one = np.zeros_like(i)
    return (np.concatenate([i, j]), np.concatenate([j, i]), (np.concatenate([i, j - h]), np.concatenate([j - h, i])),
            (np.concatenate([i + one, j + h]), np.concatenate([j + h, i])))


def mesh(z, allowed, top=TOP, must=None):
    """(vertices as row and column, triangles) that miss z by no more than `allowed` at any grid point.

    z may be several surfaces, one on another, each with its own `allowed`: the same triangles then fit all of them.
    Points of `must` are always vertices.

    Triangles are halved where they miss. A point is used only with every coarser point it hangs on,
    so neighbours always share whole edges and there are no cracks. z is a square of k * top + 1 points.
    """
    surfaces, allowed = (z[None], allowed[None]) if z.ndim == 2 else (z, allowed)
    n = surfaces.shape[1]
    assert surfaces.shape[1:] == (n, n) and (n - 1) % top == 0
    levels = [(s, middle, *_points(n, s, middle)) for s, middle in _levels(top)]
    used = np.zeros((n, n), bool) if must is None else must.copy()
    for z, most in zip(surfaces, allowed):
        for *_, i, j, a, b in levels:  # first the points that are off their own line by half of what is allowed
            used[i, j] |= np.abs((z[a] + z[b]) / 2 - z[i, j]) > most[i, j] / 2
    while True:
        # Whatever a used point hangs on is used too, from fine to coarse.
        for s, middle, i, j, *_ in reversed(levels):
            h, q = s // 2, s // 4
            wide = np.pad(used, h)
            i, j = i + h, j + h
            if middle:  # its four sides' middles
                need = wide[i - h, j] | wide[i + h, j] | wide[i, j - h] | wide[i, j + h]
            elif q:  # the middles of the four smaller squares around it
                need = wide[i - q, j - q] | wide[i - q, j + q] | wide[i + q, j - q] | wide[i + q, j + q]
            else:
                continue
            used[i - h, j - h] |= need
        # Surface the used points give: each other point lies halfway between the ends of its line.
        bad, lines = np.zeros((n, n), bool), []
        for *_, i, j, a, b in levels:
            unused = ~used[i, j]
            lines.append((i[unused], j[unused], tuple(k[unused] for k in a), tuple(k[unused] for k in b)))
        for z, most in zip(surfaces, allowed):
            flat = z.copy()
            for i, j, a, b in lines:
                flat[i, j] = (flat[a] + flat[b]) / 2
            bad |= np.abs(flat - z) > most
        if not bad.any():
            break
        used |= bad  # the few where small misses added up
    # Two triangles a square, then halve: (right angle, one end, other end).
    i, j, a, b = _points(n, top, True)
    corner = lambda p: p[0] * n + p[1]
    c, d = corner((a[0], b[1])), corner((b[0], a[1]))
    a, b = corner(a), corner(b)
    todo, done = np.concatenate([np.column_stack([c, a, b]), np.column_stack([d, b, a])]), []
    flat_used = used.ravel()
    while len(todo):
        r, p, q = todo.T
        rows, columns = p // n + q // n, p % n + q % n
        mid = (rows // 2) * n + columns // 2
        split = (rows % 2 == 0) & (columns % 2 == 0) & flat_used[mid]
        done.append(todo[~split])
        r, p, q, mid = r[split], p[split], q[split], mid[split]
        todo = np.concatenate([np.column_stack([mid, r, p]), np.column_stack([mid, q, r])])
    names, tris = np.unique(np.concatenate(done), return_inverse=True)
    return np.column_stack([names // n, names % n]), tris.reshape(-1, 3)


def tidy(r):
    """(heights, open, changed) of a roof grid for drawing; the grid itself is not touched.

    The city outline is a little off the real wall, so cells along it often read the street, or a tree, and
    would show as notches that no wall has. A cell at the outline that is a step away from every cell just
    inside takes the height of the closest one. So does a lone cell with a step on every side.
    """
    known = distance_transform_edt(np.isnan(r.height), return_distances=False, return_indices=True)
    inside = ~np.isnan(r.height)
    h, opened = r.height[tuple(known)].copy(), r.open.copy()
    deep = np.pad(inside, 1)
    deep = inside & deep[:-2, 1:-1] & deep[2:, 1:-1] & deep[1:-1, :-2] & deep[1:-1, 2:]
    nz, nx = h.shape
    new = h.copy()
    for i, j in np.argwhere(inside):
        a, c = slice(max(i - 1, 0), i + 2), slice(max(j - 1, 0), j + 2)
        beside = h[a, c][deep[a, c]] if not deep[i, j] else np.array([h[p, q] for p, q in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)) if 0 <= p < nz and 0 <= q < nx])
        if len(beside) and np.abs(beside - h[i, j]).min() > things.WALL_DROP:
            new[i, j] = beside[np.abs(beside - h[i, j]).argmin()]
    changed = inside & (new != h)
    opened &= ~changed
    return np.where(inside, new, np.nan), opened, changed


def building_mesh(b, g):
    """(triangles as x, elevation, z; kind of each) of one building inside the block.

    Neighbouring roof cells within WALL_DROP of each other join into one surface; larger steps are vertical
    walls. Outer walls stand on the city outline and go a little into the ground, so no gap shows.
    """
    r = b.levels
    nz, nx = r.height.shape
    clean, clean_open, changed = tidy(r)
    closed = ~np.isnan(clean) & ~clean_open
    shape = b.outline.intersection(shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1]))
    if shape.is_empty or not closed.any():
        return np.zeros((0, 3, 3)), np.zeros(0, int)
    known = distance_transform_edt(np.isnan(clean), return_distances=False, return_indices=True)
    h, opened, filled = clean[tuple(known)], clean_open[tuple(known)], (r.filled | changed)[tuple(known)]
    # Height of cell (i, j) at its corner (di, dj): the mean over the cells there that belong with it.
    big = np.pad(np.where(opened, np.nan, h), 1, constant_values=np.nan)
    corner = np.zeros((nz, nx, 2, 2))
    for di in (0, 1):
        for dj in (0, 1):
            around = np.stack([big[1 + a:1 + a + nz, 1 + c:1 + c + nx] for a in (di - 1, di) for c in (dj - 1, dj)])
            around = np.where(np.abs(around - h) <= things.WALL_DROP, around, np.nan)
            count = np.isfinite(around).sum(0)
            corner[:, :, di, dj] = np.where(count, np.nansum(around, 0) / np.maximum(count, 1), h)
    read = RegularGridInterpolator((g.z, g.x), g.H, method="nearest", bounds_error=False, fill_value=None)
    foot = lambda x, z: float(read((np.clip(z, g.z[0], g.z[-1]), np.clip(x, g.x[0], g.x[-1])))) - 0.3

    def cell(x, z):
        return min(max(int((z - r.z0) // r.cell), 0), nz - 1), min(max(int((x - r.x0) // r.cell), 0), nx - 1)

    def top(i, j, x, z):
        u, v = (x - r.x0) / r.cell - j, (z - r.z0) / r.cell - i
        k = corner[i, j]
        return b.base + (k[0, 0] * (1 - u) + k[0, 1] * u) * (1 - v) + (k[1, 0] * (1 - u) + k[1, 1] * u) * v

    out, kinds = [], []

    def wall(p, q, high, low):
        """From two heights at p and q down to two others."""
        if max(high[0] - low[0], high[1] - low[1]) < 1e-3:
            return
        a, c = (p[0], high[0], p[1]), (q[0], high[1], q[1])
        d, e = (p[0], low[0], p[1]), (q[0], low[1], q[1])
        out.extend([(a, d, c), (c, d, e)])
        kinds.extend([WALL, WALL])

    shapely.prepare(shape)
    for i in range(nz):
        for j in range(nx):
            x, z = r.x0 + j * r.cell, r.z0 + i * r.cell
            square = shapely.box(x, z, x + r.cell, z + r.cell)
            whole = shape.contains(square)
            if not whole and not shape.intersects(square):
                continue
            if not opened[i, j]:
                if whole:
                    p = [(x, z), (x + r.cell, z), (x + r.cell, z + r.cell), (x, z + r.cell)]
                    pieces = [(p[0], p[1], p[2]), (p[0], p[2], p[3])]
                else:
                    pieces = [t.exterior.coords[:3] for part in shapely.get_parts(shape.intersection(square))
                              if part.geom_type == "Polygon" and part.area > 1e-6
                              for t in shapely.get_parts(shapely.constrained_delaunay_triangles(part))]
                for t in pieces:
                    out.append([(px, top(i, j, px, pz), pz) for px, pz in t])
                    kinds.append(ROOF_FILLED if filled[i, j] else ROOF)
            for a, c, line in ((i, j + 1, ((x + r.cell, z), (x + r.cell, z + r.cell))),
                               (i + 1, j, ((x, z + r.cell), (x + r.cell, z + r.cell)))):
                if a >= nz or c >= nx or (opened[i, j] and opened[a, c]):
                    continue
                for part in shapely.get_parts(shape.intersection(shapely.LineString(line))):
                    if part.geom_type != "LineString" or part.is_empty:
                        continue
                    p, q = part.coords[0], part.coords[-1]
                    one, two = ((foot(*p), foot(*q)) if opened[k] else (top(*k, *p), top(*k, *q)) for k in ((i, j), (a, c)))
                    if sum(one) < sum(two):
                        one, two = two, one
                    wall(p, q, one, two)
    for ring in (ring for part in shapely.get_parts(shape) if part.geom_type == "Polygon"
                 for ring in (part.exterior, *part.interiors)):
        for p, q in zip(ring.coords, ring.coords[1:]):
            p, q = np.array(p[:2]), np.array(q[:2])
            # Cut where the wall passes from one cell to the next.
            cuts = {0.0, 1.0}
            for k, start in ((0, r.x0), (1, r.z0)):
                u, v = sorted(((p[k] - start) / r.cell, (q[k] - start) / r.cell))
                if v - u > 1e-9:
                    cuts |= {(start + m * r.cell - p[k]) / (q[k] - p[k]) for m in range(int(np.ceil(u)), int(np.floor(v)) + 1)}
            cuts = sorted(c for c in cuts if 0 <= c <= 1)
            for s, t in zip(cuts, cuts[1:]):
                if t - s < 1e-9:
                    continue
                k, a, c = cell(*(p + (q - p) * (s + t) / 2)), p + (q - p) * s, p + (q - p) * t
                if not opened[k]:
                    wall(a, c, (top(*k, *a), top(*k, *c)), (foot(*a), foot(*c)))
    out, kinds = np.array(out, float).reshape(-1, 3, 3), np.array(kinds, int)
    # Every triangle faces out: roofs up, walls to the lower side. Shadows depend on it.
    way = np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0])
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-12)[:, None]
    middle, wall_sides = out.mean(1), []
    for side in (0.05, -0.05):
        p = middle + side * way
        i, j = (np.floor((p[:, k] - v) / r.cell).astype(int).clip(0, m - 1) for k, v, m in ((2, r.z0, nz), (0, r.x0, nx)))
        wall_sides.append(np.where(shapely.contains_xy(shape, p[:, 0], p[:, 2]) & ~opened[i, j], h[i, j], -np.inf))
    turn = np.where(kinds == WALL, wall_sides[0] > wall_sides[1], way[:, 1] < 0)
    out[turn] = out[turn][:, [0, 2, 1]]
    return out, kinds


def with_snow(b, triangles, kinds):
    """The kinds of a building's triangles, with SNOW added for roofs that hold it.

    Read from the roof grid: in the drawing a roof steeper than 45 degrees is a stair of flat squares.
    """
    r = b.levels
    holds, middle = seasons.holds_snow(tidy(r)[0]), triangles.mean(1)
    i, j = (((middle[:, k] - v) // r.cell).astype(int).clip(0, m - 1) for k, v, m in ((2, r.z0, holds.shape[0]), (0, r.x0, holds.shape[1])))
    return kinds + SNOW * ((kinds != WALL) & holds[i, j])


def stamp(g, buildings, trees):
    """One name for this export. Every file ends with it, so the page notices files of two exports."""
    code = hashlib.sha256()
    for file in sorted(Path(__file__).parent.glob("*.py")):
        code.update(file.read_bytes())
    code.update(seasons.ASSUMPTIONS.read_bytes())
    code.update(reach.DRAWS.read_bytes())
    for a in (g.H, g.S, g.Q):
        code.update(a.tobytes())
    code.update(json.dumps([[b.id, b.base, b.eave, b.ridge, b.outline.wkt] for b in buildings] + [list(t) for t in trees], default=str).encode())
    code.update(json.dumps(g.manifest, default=str).encode())
    return code.hexdigest()[:STAMP]


def _pack(path, version, *arrays):
    path.write_bytes(gzip.compress(b"".join(np.ascontiguousarray(a).tobytes() for a in arrays) + version.encode(), 9, mtime=0))


def write_part(name, block, version, out=OUT):
    """One detail file: a line that says what is in it, the numbers, the stamp."""
    facts, arrays = PARTS[name].export(block)
    arrays = {k: np.ascontiguousarray(a) for k, a in arrays.items()}
    kinds = [dict(name=k, type=a.dtype.str[1:], shape=a.shape) for k, a in arrays.items()]
    if bad := [k["name"] for k in kinds if k["type"] not in ("u1", "u2", "u4", "i1", "i2", "i4", "f4")]:
        raise ValueError(f"{name}: the page cannot read the type of {bad}")
    head = json.dumps(dict(facts=facts, arrays=kinds), separators=(",", ":")).encode() + b"\n"
    (Path(out) / f"{name}.gz").write_bytes(gzip.compress(head + b"".join(a.tobytes() for a in arrays.values()) + version.encode(), 9, mtime=0))
    return facts


def read_part(name, folder=OUT):
    """(facts, arrays) as the page reads them."""
    body = gzip.decompress((Path(folder) / f"{name}.gz").read_bytes())
    end = body.index(b"\n")
    head, at, arrays = json.loads(body[:end]), end + 1, {}
    for k in head["arrays"]:
        count = int(np.prod(k["shape"]))
        arrays[k["name"]] = np.frombuffer(body, k["type"], count, at).reshape(k["shape"])
        at += arrays[k["name"]].nbytes
    return head["facts"], arrays


def _delta(a):
    """Differences along each row, high and low bytes apart: small once compressed."""
    d = np.diff(a.astype(np.int32), axis=1, prepend=0).astype(np.uint16)
    return (d >> 8).astype(np.uint8), (d & 255).astype(np.uint8)


def read_grid(folder):
    """(H, S, quality) as the page reads them."""
    meta = json.loads((Path(folder) / "meta.json").read_text())["grid"]
    n = meta["n"]
    high, low, surface, q = np.frombuffer(gzip.decompress((Path(folder) / "grid.bin.gz").read_bytes()), np.uint8)[:-STAMP].reshape(4, n, n)
    steps = np.cumsum(high.astype(np.uint16) * 256 + low, axis=1, dtype=np.uint16)
    return meta["lowest"] + steps * meta["step"], surface, q


def _planes(a, count):
    """Bytes of whole numbers, all the lowest bytes first: small once compressed."""
    return [((a >> (8 * k)) & 255).astype(np.uint8) for k in range(count)]


def _pack_mesh(path, version, verts, tris):
    """Neighbours in space next to each other, vertices numbered as they come up, so both change little.

    In the file: rows, then columns, as differences in 2 bytes; then for every corner how far its vertex is
    below the next new one, in 3 bytes. Returns the numbers of vertices and triangles.
    """
    i, j = verts[tris].sum(1).T
    code = np.zeros(len(tris), np.int64)
    for k in range(14):  # Morton order
        code |= ((i >> k) & 1) << (2 * k + 1) | ((j >> k) & 1) << (2 * k)
    flat = tris[np.argsort(code, kind="stable")].ravel()
    names, first, back = np.unique(flat, return_index=True, return_inverse=True)
    order = np.argsort(first)
    rank = np.empty(len(names), np.int64)
    rank[order] = np.arange(len(names))
    index, verts = rank[back], verts[names[order]]
    fresh = np.maximum.accumulate(index)
    below = np.concatenate([[0], fresh[:-1] + 1]) - index
    steps = np.diff(verts, axis=0, prepend=0).astype(np.int64)
    _pack(path, version, *_planes(steps[:, 0], 2), *_planes(steps[:, 1], 2), *_planes(below, 3))
    return len(verts), len(tris)


def read_ground(folder):
    """(vertices as row and column, triangles) as the page reads them."""
    meta = json.loads((Path(folder) / "meta.json").read_text())["ground"]
    raw = np.frombuffer(gzip.decompress((Path(folder) / "ground.bin.gz").read_bytes()), np.uint8)[:-STAMP].astype(np.int64)
    v, k = meta["vertices"], 3 * meta["triangles"]
    rows, columns = (np.cumsum(raw[o:o + v] + 256 * raw[o + v:o + 2 * v]) % 65536 for o in (0, 2 * v))
    below = raw[4 * v:].reshape(3, k)
    below = below[0] + 256 * below[1] + 65536 * below[2]
    index, fresh = np.empty(k, np.int64), 0
    for m, b in enumerate(below.tolist()):
        index[m] = fresh - b
        fresh += b == 0
    return np.column_stack([rows, columns]), index.reshape(-1, 3)


def read_snow(folder):
    """The Plan as the page reads it."""
    meta = json.loads((Path(folder) / "meta.json").read_text())
    n, meta = meta["grid"]["n"], meta["seasons"]
    raw = np.frombuffer(gzip.decompress((Path(folder) / "snow.bin.gz").read_bytes()), np.uint8)[:-STAMP]
    rows, at = [], 0
    for k in (n, n, n, n, n // 2, n // 2, n // 2, n // 2, seasons.ICE_TILE):
        rows.append(np.cumsum(raw[at:at + k * k].reshape(k, k), axis=1, dtype=np.uint8))
        at += k * k
    S = read_grid(folder)[1]
    paved = np.isin(S, [ground.ROAD, ground.SIDEWALK, ground.RAMP])
    slope, uphill, freezes = (seasons._blocks(a) * paved for a in rows[4:7])
    return seasons.Plan(drape=((rows[0].astype(int) - meta["drape_zero"]) * meta["drape_step"]).astype(np.float32),
                        cover=(rows[1] * meta["cover_step"]).astype(np.float32), zone=rows[2], freezes=freezes > 0, pattern=rows[8] > 0,
                        slope=slope, uphill=uphill, shift=tuple(meta["draws"][meta["seed"]]["shift"]),
                        **{k: meta["draws"][meta["seed"]][k] for k in ("order", "road_order")},
                        **{k: meta[k] for k in ("needs", "fronts", "streets", "rank", "road_cells", "seed")})


def _snow(g, buildings, trees, plan, routes):
    """(arrays of snow.bin.gz, their part of meta.json)."""
    # Slope and ice are kept by 2 x 2 cells; which of the cells they count for is in the surface grid.
    change = lambda a: np.diff(a.astype(np.uint8), axis=1, prepend=np.uint8(0))
    drawn = reach.draws()

    def get(s, **more):
        return round(reach.reach(g, routes, s, **more).share, 4)

    def row(name, case, depth):
        s = seasons.make(g, buildings, trees, name, case, plan=plan, depth=depth)
        out = dict(fronts=len(s.fronts), salted=round(s.area, 4), streets=s.streets, within=round(s.within, 4), connected=get(s),
                   surfaces={k: dict(grip=v.grip, drag=v.drag, climb=v.climb, share=round(v.share, 4)) for k, v in s.climb.items()})
        if name == "winter":
            bare = seasons.make(g, buildings, trees, name, case, plan=plan, depth=depth, ice=False)
            off = [seasons.make(g, buildings, trees, name, case, plan=plan, depth=depth, more_grip=v) for v in (-seasons.GRIP_GUESS, seasons.GRIP_GUESS)]
            out |= dict(no_ice=get(bare), run_up=get(s, run_up=True), worst=get(s, worst=True), worst_no_ice=get(bare, worst=True), grip_guess=[get(q) for q in off], spread={k: [round(float(v), 4) for v in np.percentile(
                [q[k] for q in drawn[case][str(depth)]], (5, 50, 95))] for k in ("within", "connected", "salted")})
        return out
    zero = round(0.7 * seasons.DEEPEST / seasons.DRAPE_STEP)
    winter = [dict(depth=d, cases={c: row("winter", c, d) for c in seasons.CASES},
                   table=[q | dict(climb=round(q["climb"], 4), within=round(q["within"], 4)) for q in seasons.table(g, plan, d)]) for d in SHOWN]
    luck = [seasons.draw(plan, k) for k in range(reach.SEEDS)]
    # Where the robot can be: islands by block, and for each cell of pavement the way to the nearest such place
    n, islands, home = len(g.S), np.zeros((len(g.S) // 2,) * 2, np.uint8), np.zeros(g.S.shape, np.uint8)
    islands[tuple((routes.cells // 2).T)] = routes.island
    far = routes.nearest - routes.walk
    assert np.abs(far).max() <= HOME and routes.island.max() < 256
    home[tuple(routes.walk.T)] = 1 + (far[:, 0] + HOME) * (2 * HOME + 1) + far[:, 1] + HOME
    way = dict(steps=reach.STEPS.tolist(), wheels=reach.WHEELS, home=HOME, total=round(routes.total, 4), speed=reach.SPEED, short=reach.SHORT,
               crossings=[dict(a=c.a, b=c.b, ends=[_end(g, c.a), _end(g, c.b)], curb=c.curb, mapped=bool(c.mapped), nodes=[int(k) for k in c.nodes], path=c.path)
                          for c in routes.crossings if c.curb <= max(CLIMBS)])
    meta = dict(drape_step=seasons.DRAPE_STEP, drape_zero=zero, cover_step=seasons.COVER_STEP, slope_step=seasons.SLOPE_STEP, names=seasons.NAMES,
                needs=plan.needs, fronts=plan.fronts, streets=plan.streets, rank=plan.rank, road_cells=plan.road_cells, seed=plan.seed,
                draws=[dict(order=p.order, road_order=p.road_order, shift=p.shift) for p in luck], tile=seasons.ICE_TILE,
                salted=seasons.SALTED, roads=seasons.ROADS, depth=seasons.DEPTH, deepest=seasons.DEEPEST,
                ice_share=seasons.ICE_SHARE, grip_guess=seasons.GRIP_GUESS, usual={c: reach.usual(c) for c in seasons.CASES}, sink=seasons.SINK, belly=seasons.BELLY, grip=seasons.GRIP, drag=seasons.DRAG,
                drag_depth=seasons.DRAG_DEPTH, summer=row("summer", "normal", 0), winter=winter, reach=way)
    return [change(((plan.drape / seasons.DRAPE_STEP).round() + zero)), change((plan.cover / seasons.COVER_STEP).round()),
            change(plan.zone), change(home), *(change(seasons._any(a)) for a in (plan.slope, plan.uphill, plan.freezes)), change(islands),
            change(plan.pattern)], meta


def edge_error(g, streets):
    """How far LiDAR curbs lie from half the city's street width (the usual one where the city gives none), which places the other curbs."""
    half = dict(zip((f["attributes"]["COMPKEY"] for f in streets), curbs.half_widths(streets)))
    off = [abs(c.line.interpolate(0.5, normalized=True).distance(g.streets[c.street_id]) - half[c.street_id])
           for c in g.curbs if c.placed == "LiDAR"]
    return dict(median=round(float(np.median(off)), 2), worst=round(max(off), 2), curbs=len(off))


def _told(group):
    """A group of assumptions as one text, and the links in it."""
    link = r"\[([^]]+)\]\((\S+?)\)"
    rows, links = [], {}
    for r in group["rows"]:
        values = r["normal"] if r["low"] == r["normal"] == r["high"] else f"{r['normal']} (low case {r['low']}, high case {r['high']})"
        rows.append(f"{r['what']}: {values}. Basis: {re.sub(link, lambda m: m[1], r['basis'])}.")
        links |= {url: name for name, url in re.findall(link, r["basis"])}
    return " ".join([group["text"], *rows]), [dict(name=name, url=url) for url, name in links.items()]


def limits(g, houses, plants, stable):
    """What is not real, in plain words, with the numbers of this build."""
    m = g.manifest
    height, net, ramps = m["curb_height"], m["network"], m["ramps"]
    sides = height["measured"] + height["estimated"]
    again = [c for c in g.curbs if c.half_gap is not None and c.half_gap <= curbs.MAX_ERROR]
    unsteady = sum(c.source == "measured" and stable[c.street_id, c.side][0] < 1 for c in g.curbs)
    guessed = [c for c in g.curbs if c.placed == "city width"]
    steep = [r for r in ramps["placed"] if abs(r["slope"]) > ground.RAMP_SLOPE + 0.005]
    refused, cells = m["refused_pavement"]["area_m2"], m["elevation"]
    widths = [t for t in plants if t.crown_from != "LiDAR"]
    doubtful = [t for t in plants if t.doubtful]
    roofs = m["buildings"]["roof_cells"] if "buildings" in m else things.summary(houses, plants)["buildings"]["roof_cells"]
    rows = {(r["max_ramp_slope"], r["max_curb_m"], r["corners"]): {k: v["largest_m2"] for k, v in r["cases"].items()} for r in net["usable_at"]}
    legal, wide = rows[ANY_RAMP, 0.08, "with a mapped ramp"], rows[ANY_RAMP, 0.08, "any corner"]
    told = lambda c: ", ".join(f"{v:.0f} m2 with {k if 'curbs' in k else 'every curb ' + k if k[0].isdigit() else 'curbs ' + k}" for k, v in c.items())
    climbing = (f"A robot that climbs 8 cm curbs, but crosses only where the city has a ramp, gets {told(legal)}. "
                f"If it could cross at any corner, which our rules do not allow: {told(wide)}.")
    if len(set(legal.values())) == 1:
        climbing = (f"Climbing 8 cm curbs does not help a robot that crosses only at corners where the city has a ramp: still "
                    f"{legal['as recorded']:.0f} m2, whatever we assume about curb heights. If it could cross at any corner, which our "
                    f"rules do not allow: {told(wide)}.")
    item = lambda id, title, text, links=(), **more: dict(id=id, title=title, text=text, links=links, **more)
    return [
        item("curbs", "Most curb heights are estimates" if height["measured"] < sides / 2 else "Many curb heights are estimates",
             f"LiDAR shows a clear step on {height['measured']} of {sides} curb sides. The others have a weak fit or the usual height here.",
             count=height["estimated"]),
        item("curb_repeat", "Measured curbs do not always repeat",
             f"Only {len(again)} of {height['measured']} measured curbs come out within {curbs.MAX_ERROR:.2f} m when each half of the "
             f"street is measured alone; our goal was 80%. With a tenth of the points left out, {unsteady} of them "
             f"sometimes fail the test. On made-up streets blurred like this LiDAR, a 15.2 cm curb reads about 1.7 cm low and a "
             "20 cm curb about 2.2 cm low; we did not correct that. No curb was checked with a ruler."),
        item("road_edges", "Some road edges may be in the wrong place",
             f"{len(guessed)} of {sides} curb lines were not found in LiDAR and are drawn at half the city's street width, or at "
             "a usual width where the city gives none. Corners are drawn with one assumed radius of "
             f"{ground.CORNER_RADIUS:.0f} m.", count=len(guessed)),
        item("unreachable", "Part of the sidewalk cannot be reached",
             f"With ramps only, a robot {ground.ROBOT} m wide can reach {net['largest_m2']:.0f} of {net['all_m2']:.0f} m2 of sidewalk "
             f"and ramp in one piece; the rest is {net['parts'] - 1} separate pieces. {climbing} Planned pavement that was too steep or off the "
             f"laser points is drawn as yard: {refused['sidewalk']:.0f} m2 of sidewalk and {refused['road']:.0f} m2 of road."),
        item("ramps", "Most ramps are drawn, not measured",
             f"{len(ramps['placed'])} ramps stand at the city's points, with short landings we drew. For {ramps['measured']} the laser "
             "points show which way the ramp faces, square to the curb, and how steep it is; for the others they cannot, so those "
             "are estimates: square to the curb, though the city often says at an angle, and 8.3% steep or less where the hill allows. "
             f"{len(ramps['not_placed'])} could not be placed. Steeper than the city's 8.3%: "
             + (", ".join(f"{r['id']} ({abs(r['slope']):.0%})" for r in steep) or "none") + ". Those two are doubtful: a bank stands behind them, and the points there do not look like a ramp."),
        item("ground", "Not all ground was measured",
             f"{cells['measured'] / g.Q.size:.0%} of the ground cells are labelled measured: three laser points within {ground.SUPPORT:.0f} m, none that "
             f"disagrees by over {ground.DISAGREE:.2f} m, and not under a building, on a ramp or beside an estimated curb. Another "
             f"{cells['modelled'] / g.Q.size:.0%}, within {curbs.MIXED} m of a curb, are modelled from the curb height. Ground under buildings is filled in and not shown."),
        item("roofs", "Roof heights are 1 m squares",
             f"Roof heights come from LiDAR in 1 m squares; {roofs['filled_from_neighbours']} of "
             f"{roofs['measured'] + roofs['filled_from_neighbours']} had no points and copy a neighbour. In the drawing, "
             f"{sum(int(tidy(b.levels)[2].sum()) for b in houses)} cells more take the height of the roof beside them, most of them "
             "along walls where the city outline is a little off. Buildings end at the edge of the block."),
        item("crowns", "Tree crowns are mostly estimates",
             f"{len(widths)} of {len(plants)} crown widths are estimates: from trunk and height, by sizes of park trees in Portland, from a fit to trees here, or the least "
             "LiDAR saw. On the 11 crowns that were measured the first rule is 1 m off on average, at best a hint for the others. The survey was flown in mid-April, when leaves were thin. "
             "The shape of trunks, branches and leaves is ours."),
        item("trunks", "Some trees stand in an odd place",
             f"The city's position puts {len(doubtful)} trunks on our road or sidewalk. We did not move them.", count=len(doubtful)),
        item("missing", "Not here yet", "Parked cars, people and the robot itself."),
        *(item(q["id"], q["title"], *_told(q)) for q in seasons.assumptions()),
        item("weather", "Sky and weather are worked out or guessed",
             "Sun, moon and their hours are worked out for this place and date. Clouds, the places of single stars, how far one sees in fog, how bright the night is, "
             "how bright a snowy day is, how dark wet pavement gets, and how long rain takes to wet or dry the street and snow to build up are guesses. Rain falls through trees and roofs in the picture."),
        item("weather_robot", "Weather changes grip, not sight",
             "Rain gives pavement the grip of wet concrete, and snow that of the winter tables. What rain, fog, dark or a low sun do to the robot's "
             "cameras and laser is not modelled yet. The robot's eye view is an illustration of what a small camera adds: grain, glare and drops, by our taste."),
        item("wear", "Wear, joints and puddles are ours",
             "Cracks, patches, oil, leaves, sidewalk joints and blades of grass are illustrative, and go with Buildings: Measured only or low detail. "
             "Puddles stand where our measured ground has a dip that would hold water, which is an estimate, and some on level pavement, which are made up. "
             "Joints, ramps and yellow pads that show through thin snow and tyre tracks are illustrative: real snow of 2 cm may hide them. "
             "Borders between surfaces are smoothed by up to about 20 cm in the picture only."),
        item("not_a_test", "This is a practice block",
             "It was used to build the method, so nothing here is a test result or a safety claim about a real sidewalk."),
    ]


def _end(g, name):
    """Where a crossing starts on the curb, for drawing."""
    if name.startswith("corner"):
        return [float(v) for v in name.split()[1:]]
    return [round(float(v), 2) for v in next(r.point for r in g.ramps if r.id == name)]


def write(g, buildings, trees, out=OUT, plan=None, routes=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    n = len(g.x)
    lowest = float(np.floor(g.H.min()))
    steps = ((g.H.astype(float) - lowest) / STEP).round().astype(np.uint16)
    version = stamp(g, buildings, trees)
    pool = ThreadPoolExecutor()  # compressing is the slow part
    jobs = [pool.submit(_pack, out / "grid.bin.gz", version, *_delta(steps), g.S.astype(np.uint8), g.Q)]

    # Ground that is drawn: not the filled-in cells under buildings.
    z = np.pad(lowest + steps * STEP, ((0, 1), (0, 1)), mode="edge")
    allowed = np.pad(np.where(np.isin(g.S, [ground.VERGE, ground.YARD, ground.BUILDING]), COARSE, FINE), ((0, 1), (0, 1)), mode="edge")
    under = np.pad(things.blocked(g, buildings, []), ((0, 1), (0, 1)), mode="edge")
    plan = plan or seasons.lay(g, buildings, trees)
    snow, winter = _snow(g, buildings, trees, plan, routes or reach.ways(g, plan))
    jobs.append(pool.submit(_pack, out / "snow.bin.gz", version, *snow))
    # The same triangles carry the snow, within twice as much at 5 cm and four times at the deepest, and every edge where salt may start or stop.
    # Those edges are kept to 0.1 m, the size of the dots in the picture on the ground; finer ones cost half the frame rate.
    edge = np.pad((np.diff(plan.zone, axis=0, append=plan.zone[-1:]) != 0) | (np.diff(plan.zone, axis=1, append=plan.zone[:, -1:]) != 0), ((0, 1), (0, 1)))
    must = np.zeros_like(edge)
    must[::2, ::2] = maximum_filter(edge, 3)[::2, ::2]
    left = np.where(plan.packed()[plan.zone], 1 - seasons.SINK, 1)  # as on roads without salt, where cars leave a step
    some, most = (np.pad(plan.snow(d) * left, ((0, 1), (0, 1)), mode="edge") for d in (SHOWN[-1], seasons.DEEPEST))
    allowed = np.where(under, 1.0, allowed)
    verts, tris = mesh(np.stack([z, z + some, z + most]), np.stack([allowed, 2 * allowed, 4 * allowed]), must=must & ~under)
    p = verts[tris]
    spots = np.concatenate([p, (p + p[:, [1, 2, 0]]) // 2, p.mean(1, keepdims=True).astype(int)], 1)
    tris = tris[~under[spots[..., 0], spots[..., 1]].all(1)]
    drawn = pool.submit(_pack_mesh, out / "ground.bin.gz", version, verts, tris)

    made = [building_mesh(b, g) for b in buildings]
    corner = np.array([frame.BLOCK[0], lowest, frame.BLOCK[1]])
    solid = np.concatenate([t for t, _ in made])
    low = corner - [1, 10, 1]
    size = 0.003  # metres, step of the coordinates in the file
    jobs.append(pool.submit(_pack, out / "buildings.bin.gz", version, ((solid - low) / size).round().clip(0, 65535).astype(np.uint16).reshape(-1, 3),
                            np.concatenate([with_snow(b, *m) for b, m in zip(buildings, made)]).astype(np.uint8)))

    networks, labels = [], []
    pavement = ground._pavement(g, None, ANY_RAMP)
    for climb, any_corner in itertools.product(CLIMBS, (False, True)):
        cases = ground.usable_cases(g, ANY_RAMP, climb, any_corner=any_corner, pavement=pavement)
        u = cases["as recorded"]
        label = np.zeros((n, n), np.uint8)
        for k, part in enumerate(u.parts):
            label[part.cells[:, 0], part.cells[:, 1]] = min(k + 1, 255)
        labels.append(label)
        networks.append(dict(climb_m=climb, corners="any" if any_corner else "mapped", parts=[dict(area_m2=round(p.area, 1), why=p.why) for p in u.parts],
                             crossings=[[_end(g, a), _end(g, b)] for a, b in u.crossings],
                             cases_m2={name: round(n.parts[0].area, 1) for name, n in cases.items()}))
    jobs.append(pool.submit(_pack, out / "network.bin.gz", version, *labels))

    streets = fetch.layer("streets")
    names = {f["attributes"]["COMPKEY"]: " ".join(w.capitalize() for w in f["attributes"]["UNITDESC"].split()) for f in streets}
    stable = curbs.stability(streets, fetch.lidar(), ground.BUILD / "curb_stability.json")
    block, lines = shapely.box(*frame.BLOCK), []
    for c in g.curbs:
        share, least, most = stable[c.street_id, c.side]
        for part in shapely.get_parts(c.line.intersection(block)):
            if part.geom_type == "LineString" and part.length > 0.5:
                lines.append(dict(street=names[c.street_id], height_m=round(c.height, 3), source=c.source, placed=c.placed, why=c.why,
                                  half_gap_m=c.half_gap and round(c.half_gap, 3), runs_measured=round(share, 2), lowest_m=least,
                                  highest_m=most, line=np.round(shapely.get_coordinates(part), 2).tolist()))
    errors = g.manifest["elevation"]["error"]
    day = lambda name: fetch.source(name)["time"][:10]
    suns = {name: [east, up, south] for name, (up, east, south) in (("summer", sun(SUMMER)), ("winter", sun(WINTER)))}
    vertices, triangles = drawn.result()
    meta = dict(
        version=version, block=frame.BLOCK, cell=ground.CELL,
        grid=dict(n=n, x0=float(g.x[0]), z0=float(g.z[0]), lowest=lowest, step=STEP),
        ground=dict(vertices=vertices, triangles=triangles),
        solid=dict(triangles=len(solid), low=low.tolist(), size=size),
        buildings=[dict(id=b.id, base=round(b.base, 2), source=b.source) for b in buildings],
        trees=[dict(id=t.id, x=round(t.x, 2), z=round(t.z, 2), trunk_m=round(t.trunk_m, 3), height=round(t.height, 2),
                    crown_m=round(t.crown_m, 2), genus=t.genus, evergreen=t.evergreen, conifer=t.genus in CONIFERS,
                    height_from=t.height_from, crown_from=t.crown_from, crown_note=t.crown_note, doubtful=t.doubtful) for t in trees],
        ramps=[dict(id=r["id"], x=round(p.point[0], 2), z=round(p.point[1], 2), slope=r["slope"], source=r["source"], why=r["direction_note"],
                    lidar_slope=r["lidar_slope"], lidar_slope_error=r["lidar_slope_error"]) for r, p in zip(g.manifest["ramps"]["placed"], g.ramps)],
        curbs=lines, network=networks, sun=suns, seasons=winter, flown=fetch.flown_there()[:10], flown_utc=fetch.flown(),
        errors=dict(rise_m={k: v["held_out"]["p95"] for k, v in errors.items()},
                    edge_m=edge_error(g, streets), corner_radius_m=ground.CORNER_RADIUS),
        credits=[
            dict(name="City of Seattle", what="building outlines, sidewalks, curb ramps, streets, trees",
                 licence="City of Seattle open data; the city gives no warranty that it is accurate or complete", date=day("trees"),
                 url="https://data.seattle.gov"),
            dict(name="USGS 3DEP", what="LiDAR, King County 2021", licence="public domain", date="flown " + fetch.flown_there()[:10],
                 url="https://www.usgs.gov/3d-elevation-program"),
            dict(name="Elm Street Lab", what="page shell and controls, by John Pignato", licence="MIT", date="copied 2026-12-31",
                 url="https://github.com/jpig18/elm-street-lab"),
            dict(name="Poly Haven", what="asphalt, concrete and grass pictures: materials, not photos of this block", licence="CC0",
                 date="downloaded 2026-12-31", url="https://polyhaven.com/license"),
            dict(name="Poly Haven", what="bark, cracks and lawn pictures: materials, not photos of this block", licence="CC0", date="downloaded 2026-12-31", url="https://polyhaven.com/license"),
            dict(name="three.js", what="3D drawing, version 0.188.0", licence="MIT", date="copied 2026-12-31", url="https://threejs.org"),
            *crowns.CREDITS, *(c for part in PARTS.values() for c in part.CREDITS),
        ])
    (out / "meta.json").write_text(json.dumps(meta, separators=(",", ":")))
    block = Block(g, buildings, trees, fetch.lidar())
    told = [dict(id=i, title=title, text=text, links=[]) for name, part in PARTS.items() for i, title, text in part.limits(write_part(name, block, version, out))]
    (out / "limits.json").write_text(json.dumps(dict(version=version, items=limits(g, buildings, trees, stable) + told), indent=1))
    for job in jobs:
        job.result()


if __name__ == "__main__":
    g, points = ground.build(), fetch.lidar()
    houses = things.buildings(fetch.layer("buildings"), points, g)
    plants = things.trees(fetch.layer("trees"), points, g, fetch.flown())
    write(g, houses, plants)  # first: the stamp is of the ground as built, as in the tests
    g.manifest.update(things.summary(houses, plants))
    ground.save(g)
    for f in sorted(OUT.iterdir()):
        print(f"{f.stat().st_size:>10,} {f.name}")
