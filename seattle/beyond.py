"""What lies around the block, to about 500 m: coarse ground, plain buildings, tree crowns. Context only, never measured on.

From the same laser survey, coarse levels only, and the city's outlines. `python -m seattle.beyond` downloads to
data/raw/beyond and works out the small file data/pinned/beyond.npz, which is all that an export needs.
"""
import io
import json
from concurrent.futures import ThreadPoolExecutor

import laspy
import numpy as np
import shapely
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from scipy.ndimage import binary_closing, binary_opening, distance_transform_edt, gaussian_filter, maximum_filter
from scipy.spatial import cKDTree

from seattle import fetch, frame, looks

PINNED = fetch.PINNED_DIR / "beyond.npz"
RAW = fetch.RAW / "beyond"
STEP = 5.0  # metres between heights of the ground; the block is a whole number of steps wide
AROUND = 100  # steps of ground on each side of the block
OUTER = 580  # metres from the middle of the block to where the drawn ground ends
BUILT = 560  # and to the last building and tree
DEEPEST = 9  # level of the laser's tree of files: with those above it about 46 MB, a point or so in each square metre
DOT = 2.0  # metres, of the picture of what covers the ground
UNIT = 0.02  # metres, of every stored length
LOWEST_ROOF = 2.0  # metres above the ground
FEWEST = 5  # roof points that give a height
SIMPLE = 0.4  # metres an outline may be simplified by
SMALLEST = 12.0  # square metres; smaller buildings are left out
PAVED = ("AC", "PCC", "AC/PCC")  # asphalt, concrete
TREE = 4.0, 45.0  # metres, lowest and highest crown drawn
CROWN = 1.5, 7.0  # metres, smallest and largest radius
CLEAR = 3.0  # metres from a tree of the block where no other is drawn
LOW = np.array(frame.BLOCK[:2]) - AROUND * STEP  # the corner all stored places count from
CORNERS = 2 * AROUND + round((frame.BLOCK[2] - frame.BLOCK[0]) / STEP) + 1  # of the grid of heights, along a side
DOTS = round((CORNERS - 1) * STEP / DOT)
MIDDLE = LOW + OUTER
CREDITS = [
    dict(name="USGS 3DEP", what="ground, roofs and trees around the block, from the coarse levels of the 2021 King County laser survey", licence="Public domain",
         date="downloaded 2027-01-01", url="https://registry.opendata.aws/usgs-lidar/"),
    dict(name="City of Seattle", what="building outlines around the block", licence="City of Seattle open data; the city gives no warranty that it is accurate or complete",
         date="downloaded 2027-01-01", url="https://data.seattle.gov"),
]


# Downloads

def laser(cache=RAW):
    """x, z, elevation, class, returns of its pulse, strength of the coarse laser points around the block."""
    file = cache / "laser.npz"
    if not file.exists():
        west, south, east, north = fetch._box_3857(fetch._block_box(OUTER - 80 + 2 * STEP))
        bounds = fetch._get(fetch.LIDAR + "ept.json", json.loads)["bounds"]

        def touches(key):
            d, i, j, _ = map(int, key.split("-"))
            s = (bounds[3] - bounds[0]) / 2**d
            x, y = bounds[0] + i * s, bounds[1] + j * s
            return d <= DEEPEST and x <= east and x + s >= west and y <= north and y + s >= south

        def read(key):
            las = laspy.read(io.BytesIO(fetch._get(f"{fetch.LIDAR}ept-data/{key}.laz")))
            if len(las) != nodes[key]:
                raise RuntimeError(f"LiDAR file {key}: {len(las)} points, the index says {nodes[key]}")
            x, y = np.asarray(las.x), np.asarray(las.y)
            m = (x >= west) & (x <= east) & (y >= south) & (y <= north)
            m &= ~np.isin(las.classification, fetch.NOISE) & (np.asarray(las.withheld) == 0)
            return np.column_stack([x, y, las.z, las.classification, las.number_of_returns, las.intensity])[m]

        nodes, pages = {}, ["0-0-0-0"]
        with ThreadPoolExecutor(12) as pool:
            while pages:  # as in fetch.py
                fetched = pool.map(lambda k: fetch._get(f"{fetch.LIDAR}ept-hierarchy/{k}.json", json.loads), pages)
                found = [(k, n, page) for page, h in zip(pages, fetched) for k, n in h.items() if touches(k)]
                nodes |= {k: n for k, n, _ in found if n > 0}
                pages = [k for k, n, page in found if n == -1 and k != page]
            points = np.vstack(list(pool.map(read, sorted(nodes))))
        x, z = frame.from_3857(points[:, 0], points[:, 1])
        data = io.BytesIO()
        np.savez_compressed(data, points=np.column_stack([x, z, points[:, 2:]]).astype(np.float32))
        cache.mkdir(parents=True, exist_ok=True)
        fetch._replace(file, data.getvalue())
        fetch._record(cache, "laser", url=fetch.LIDAR + "ept.json", count=len(points), deepest=DEEPEST)
    with np.load(file) as f:
        return f["points"]


def outlines(cache=RAW):
    """The city's outlines around the block, in a folder of their own: fetch.py keeps one box for each layer and folder."""
    return fetch.layer("buildings", cache, fetch._block_box(OUTER - 80))


def roads(features):
    """[(middle line, width in metres)] of paved streets. The city gives the width in feet; where it gives none, the usual one."""
    known = [f["attributes"]["SURFACEWIDTH"] for f in features if f["attributes"].get("SURFACEWIDTH")]
    usual = float(np.median(known)) if known else 25.0
    return [(f["geometry"], (f["attributes"].get("SURFACEWIDTH") or usual) * 0.3048) for f in features
            if f["attributes"].get("SURFACEWIDTH") or f["attributes"].get("SURFACETYPE_1") in PAVED]


def streets(cache=RAW):
    return roads(fetch.layer("streets", cache, fetch._block_box(OUTER - 80)))


# What is kept

def _mean(points, values, low, dot, n, blur=0.0):
    """Mean of the values in each square of a grid, NaN where there are none."""
    j, i = ((points[:, :2] - low) // dot).astype(int).T
    m = (i >= 0) & (j >= 0) & (i < n) & (j < n)
    total, count = (np.bincount((i * n + j)[m], v[m].astype(float), n * n).reshape(n, n) for v in (values, np.ones(len(points))))
    if blur:
        total, count = gaussian_filter(total, blur), gaussian_filter(count, blur)
    return np.where(count > 0.02, total / np.maximum(count, 1e-9), np.nan)


def _filled(a):
    """A grid with its holes given the value next to them."""
    return a[tuple(distance_transform_edt(np.isnan(a), return_distances=False, return_indices=True))]


def terrain(bare, low, n, step=STEP):
    """Ground elevation at the n x n corners of a grid, from the laser's ground points."""
    squares = np.floor((bare[:, :2] - low) / (step / 2)).astype(int)
    _, which = np.unique(squares, axis=0, return_inverse=True)
    count = np.bincount(which.ravel())
    x, z, y = (np.bincount(which.ravel(), bare[:, k].astype(float)) / count for k in range(3))
    X, Z = np.meshgrid(low[0] + np.arange(n) * step, low[1] + np.arange(n) * step)
    h = LinearNDInterpolator(np.column_stack([x, z]), y)(X, Z)
    if (lost := np.isnan(h)).any():
        h[lost] = NearestNDInterpolator(np.column_stack([x, z]), y)(X[lost], Z[lost])
    return h


def read(grid, low, step, x, z):
    """A grid of corners between its corners."""
    n = len(grid)
    u, v = (np.clip((np.asarray(p, float) - o) / step, 0, n - 1 - 1e-9) for p, o in ((x, low[0]), (z, low[1])))
    j, i = u.astype(int), v.astype(int)
    a, b = u - j, v - i
    return (grid[i, j] * (1 - a) + grid[i, j + 1] * a) * (1 - b) + (grid[i + 1, j] * (1 - a) + grid[i + 1, j + 1] * a) * b


def boxes(features, points, ground):
    """[(city number, ring, elevation of the lowest ground, elevation of the top, seen by the laser)], one for each part.

    The top is the middle roof point. Where the laser saw no roof, such as a building newer than the flight, it is the usual
    height of the others.
    """
    bare = ground(points[:, 0], points[:, 1])
    high = (points[:, 3] != 2) & (points[:, 4] == 1)  # a pulse with one return met something solid
    tree = shapely.STRtree(shapely.points(points[:, :2]))
    found = []
    for f in features:
        for part in shapely.get_parts(f["geometry"]):
            part = part.simplify(SIMPLE)
            if part.geom_type != "Polygon" or part.area < SMALLEST or np.hypot(*(shapely.get_coordinates(part.centroid)[0] - MIDDLE)) > BUILT:
                continue
            ring = shapely.get_coordinates(shapely.orient_polygons(shapely.Polygon(part.exterior)))[:-1]
            k = tree.query(part.buffer(-0.5), predicate="contains")
            roof = k[high[k] & (points[k, 2] > bare[k] + LOWEST_ROOF)]
            seen = len(roof) >= FEWEST and len(roof) > 0.3 * len(k)
            found.append((f["attributes"]["OBJECTID"], ring, float(ground(*ring.T).min()), float(np.median(points[roof, 2])) if seen else None, seen))
    usual = float(np.median([top - low for _, _, low, top, seen in found if seen])) if any(q[4] for q in found) else 6.0
    return [(i, ring, low, top if seen else low + usual, seen) for i, ring, low, top, seen in found]


def crowns(points, built, ground):
    """x, z, top elevation, radius of tree crowns: peaks of what stands high outside every outline and splits the pulses."""
    shapely.prepare(built)
    above = points[:, 2] - ground(points[:, 0], points[:, 1])
    k = (points[:, 3] != 2) & (above > TREE[0] / 2) & (above < TREE[1]) & ~shapely.contains_xy(built, points[:, 0], points[:, 1])
    p, above, dot, n = points[k], above[k], 1.5, int(2 * OUTER / 1.5)
    j, i = ((p[:, :2] - LOW) // dot).astype(int).T
    m = (i >= 0) & (j >= 0) & (i < n) & (j < n)
    at = (i * n + j)[m]
    top, count, split = np.zeros(n * n), np.bincount(at, minlength=n * n), np.bincount(at, p[m, 4] > 1, n * n)
    np.maximum.at(top, at, above[m])
    full = ((count >= 2) & (split >= 0.25 * count)).reshape(n, n)  # walls and cars send one return
    top = np.where(binary_opening(binary_closing(full, np.ones((2, 2))), np.ones((2, 2))), top.reshape(n, n), 0)  # wires and poles are thin
    smooth = gaussian_filter(top, 0.8)
    peaks = np.argwhere((smooth == maximum_filter(smooth, 3)) & (top > TREE[0]))
    found = np.zeros((0, 4))
    for i, j in peaks[np.argsort(-smooth[tuple(peaks.T)], kind="stable")]:
        h, (x, z) = top[i, j], LOW + (np.array([j, i]) + 0.5) * dot
        leaves = smooth[max(i - 5, 0):i + 6, max(j - 5, 0):j + 6] > 0.5 * h
        r = float(np.clip(min(np.sqrt(leaves.sum() / np.pi) * dot, 0.45 * h), *CROWN))
        if np.hypot(x - MIDDLE[0], z - MIDDLE[1]) < BUILT and (np.hypot(found[:, 0] - x, found[:, 1] - z) > 0.75 * np.maximum(found[:, 3], r)).all():
            found = np.vstack([found, (x, z, h, r)])
    found[:, 2] += ground(found[:, 0], found[:, 1])
    return found


def cover(bare, lines, built, trees):
    """Of each dot: how much of it is street, how strongly its ground sends the laser back, how much stands over and around it."""
    c = LOW[0] + (np.arange(2 * DOTS) + 0.5) * DOT / 2, LOW[1] + (np.arange(2 * DOTS) + 0.5) * DOT / 2
    X, Z = np.meshgrid(*c)
    inside = lambda shape: shapely.contains_xy(shape, X, Z).reshape(DOTS, 2, DOTS, 2).mean((1, 3))
    paved = shapely.union_all([line.buffer(w / 2, cap_style="round") for line, w in lines]) if lines else shapely.Point()
    leaves = shapely.union_all([shapely.Point(x, z).buffer(r, 4) for x, z, _, r in trees]) if len(trees) else shapely.Point()
    for shape in (paved, leaves, built):
        shapely.prepare(shape)
    strong = gaussian_filter(_filled(_mean(bare, bare[:, 5], LOW, DOT, DOTS, blur=0.8)), 0.6)
    low, high = np.percentile(strong, [3, 97])
    houses = inside(built)
    shade = 0.75 * np.maximum(gaussian_filter(houses, 1.2), 0.6 * gaussian_filter(houses, 3)) + 0.55 * gaussian_filter(inside(leaves), 0.9)
    layers = np.stack([inside(paved), np.clip((strong - low) / max(high - low, 1e-9), 0, 1), np.clip(shade, 0, 1)])
    return (np.round(layers * 31) * 8).astype(np.uint8)  # few steps, so that the file is small


def derive(points, features, lines):
    """The arrays of the pinned file."""
    bare = points[points[:, 3] == 2]
    grid = gaussian_filter(terrain(bare, LOW, CORNERS), 0.4)
    ground = lambda x, z: read(grid, LOW, STEP, x, z)
    houses = boxes(features, points, ground)
    built = shapely.union_all([f["geometry"] for f in features]).buffer(1)
    trees = crowns(points, built, ground)
    short = lambda a: np.round(np.asarray(a) / UNIT).astype("<u2")
    place = lambda a: short(np.asarray(a)[:, :2] - LOW)
    return dict(
        ground=short(grid), cover=cover(bare, lines, built, trees), ids=np.array([h[0] for h in houses], "<u4"),
        corners=np.array([len(h[1]) for h in houses], "<u2"), outlines=place(np.vstack([h[1] for h in houses])),
        levels=short([h[2:4] for h in houses]), seen=np.array([h[4] for h in houses], np.uint8),
        trees=np.column_stack([place(trees), short(trees[:, 2:])]))


def main():
    made = derive(laser(), outlines(), streets())
    data = io.BytesIO()
    np.savez_compressed(data, **made)
    fetch._replace(PINNED, data.getvalue())
    print({k: a.shape for k, a in made.items()}, f"{len(data.getvalue()) / 1e6:.2f} MB")


# For the page

def _cut(b, box):
    """The part of a building of the block that lies outside it, as triangles in x, elevation, z, and what each is: 0 wall, 1 sloping roof, 2 flat roof.

    Its roof is the one that looks.py draws inside, so that both meet.
    """
    found, roofs = [], []
    for part in shapely.get_parts(b.outline.difference(box)):
        made = looks.roof(b, part) if part.geom_type == "Polygon" and part.area > 1 else None
        if made is None:
            continue
        y = lambda p, h: (p[0], b.base + h, p[1])
        for vs, k in made.faces:
            t = np.array([y(made.corners[v], made.heights[v, k]) for v in vs])
            found.append(t if np.cross(t[1] - t[0], t[2] - t[0])[1] > 0 else t[::-1])
            roofs.append(1 if np.hypot(*made.planes[k][:2]) > np.tan(np.radians(looks.PITCHED)) else 2)
        for k, edges in enumerate(made.edges):
            for a, c, q in edges:
                p, e = made.corners[[a, c]]
                if q is None and box.boundary.distance(shapely.Point((p + e) / 2)) < 1e-6:
                    continue  # the cut is open, as inside the block
                down = [0, 0] if q is None or q < 0 else [made.heights[a, q], made.heights[c, q]]
                top = [made.heights[a, k], made.heights[c, k]]
                if sum(top) <= sum(down):
                    continue
                if q is None or q < 0:
                    down = [-4, -4]  # the coarse ground may lie lower than the base
                four = [y(p, down[0]), y(p, top[0]), y(e, top[1]), y(e, down[1])]
                found += [np.array([four[n] for n in t]) for t in ((0, 1, 2), (0, 2, 3))]
                roofs += [0, 0]
    return np.array(found).reshape(-1, 3, 3), np.array(roofs, np.uint8)


def export(block):
    """Facts for the page, and arrays of numbers by name. Nothing is drawn inside the block."""
    with np.load(PINNED) as f:
        a = dict(f)
    g, box = block.g, shapely.box(*frame.BLOCK)
    rim = shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1])
    # Buildings that reach into the block are drawn from the block's own record; of these the part outside goes here.
    own = {b.id for b in block.buildings if b.outline.intersects(box)}
    rings = np.split(a["outlines"], np.cumsum(a["corners"])[:-1])
    keep = [k for k, i in enumerate(a["ids"]) if int(i) not in own and not shapely.Polygon(rings[k] * UNIT + LOW).intersects(box)]
    cuts = [(n, *_cut(b, rim)) for n, b in enumerate(sorted(block.buildings, key=lambda q: q.id)) if b.id in own]
    house = np.concatenate([np.full(len(t), n, np.uint8) for n, t, _ in cuts] or [np.zeros(0, np.uint8)])
    parts = np.concatenate([t for _, t, _ in cuts] or [np.zeros((0, 3, 3))])
    # No crown reaches into the block, and no tree of the block stands twice.
    trees = a["trees"] * UNIT
    x, z = (trees[:, :2] + LOW).T
    away = shapely.distance(box, shapely.points(x, z))
    trees[:, 3] = np.minimum(trees[:, 3], away - 0.1)
    there = [(t.x, t.z) for t in block.trees]
    free = cKDTree(there).query(np.column_stack([x, z]))[0] > CLEAR if there else np.ones(len(trees), bool)
    trees = trees[(trees[:, 3] >= 1) & free]
    facts = dict(low=LOW.tolist(), unit=UNIT, step=STEP, n=CORNERS, dot=DOT, dots=DOTS, outer=OUTER, around=AROUND, buildings=len(keep), guessed=int((a["seen"][keep] == 0).sum()), trees=len(trees),
                 parts_low=(parts.reshape(-1, 3).min(0) if len(parts) else np.zeros(3)).tolist())
    return facts, dict(
        ground=np.diff(a["ground"].astype(np.int32), axis=1, prepend=0).astype("<i2"), cover=a["cover"],
        corners=a["corners"][keep], outlines=np.vstack([rings[k] for k in keep]) if keep else np.zeros((0, 2), "<u2"), levels=a["levels"][keep],
        trees=np.round(trees / UNIT).astype("<u2"), parts=np.round((parts - facts["parts_low"]) / UNIT).astype("<u2"), roofs=np.concatenate([r for *_, r in cuts] or [np.zeros(0, np.uint8)]), house=house)


def limits(facts):
    """What the page must say is not real about it: (id, title, text)."""
    return [("beyond", "Everything outside the block is context only, coarse",
             f"The ground out to about 500 m has one height every {STEP:.0f} m, from the same laser survey. {facts['buildings']} buildings are the city's outlines with one flat "
             f"height each, the middle of the laser points on their roof; {facts['guessed']} without enough points have the usual height of the others. Courtyards are filled. {facts['trees']} tree crowns stand where the laser "
             "saw something tall with many returns outside the outlines; their round shape is made up. Streets have the city's width, or the usual one where the city gives none, and the light and dark of the ground is how strongly it sent the laser back; its "
             "colours are made up. The first 20 m are blended so that the block's edge fits. It is drawn hazier than the air is. Nothing out there can be measured, and it has no effect on the robot.")]


if __name__ == "__main__":
    main()
