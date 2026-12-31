"""What the page should show, as JSON for page.mjs. From the raw points, the city's outlines and the saved grid,
not from the files the page reads: only the network's parts come from the export (test_export checks those).
"""
import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from scipy.ndimage import binary_erosion, maximum_filter, minimum_filter

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from seattle import fetch, frame, ground, things  # noqa: E402

SUN = np.array([0.792, -0.515, 0.327])  # up, east, south, 15:30 on 15 July: worked by hand from declination 21.4, hour angle 33.6

f = np.load(ROOT / "build" / "ground.npz")
H, Q, S, x, z = (f[k] for k in "HQSxz")
r = np.random.default_rng(5)
at = lambda p: (abs(z - p[1]).argmin(), abs(x - p[0]).argmin())
low = float(np.floor(H.min()))  # the page's height 0
out = dict(lowest=low, middle=[(frame.BLOCK[0] + frame.BLOCK[2]) / 2, (frame.BLOCK[1] + frame.BLOCK[3]) / 2])

# Ten pairs to measure, and one from beside a curb to a measured place
out["pairs"] = []
for _ in range(10):
    a, b = ([float(r.uniform(x[0], x[-1])), float(r.uniform(z[0], z[-1]))] for _ in range(2))
    out["pairs"].append(dict(a=a, b=b, distance=float(np.hypot(b[0] - a[0], b[1] - a[1])), rise=float(H[at(b)]) - float(H[at(a)]),
                             source=["measured", "modelled", "estimated"][max([2, 0, 1][Q[at(p)]] for p in (a, b))]))


def some(mask, count):
    """Random cells of a mask as [x, z, height above the page's 0]."""
    i, j = np.nonzero(mask)
    k = r.choice(len(i), min(count, len(i)), replace=False)
    return [[float(x[c]), float(z[a]), float(H[a, c]) - low] for a, c in zip(i[k], j[k])]


deep = lambda mask, m: binary_erosion(mask, np.ones((3, 3)), iterations=round(m / ground.CELL))
out["beside"] = [some(Q == ground.MODELLED, 1)[0][:2], some(Q == ground.MEASURED, 1)[0][:2]]

# Heights of everything above the ground, half-metre squares: what may cover or shade a spot
p = fetch.lidar()
p = p[(p[:, 0] > frame.BLOCK[0]) & (p[:, 0] < frame.BLOCK[2]) & (p[:, 1] > frame.BLOCK[1]) & (p[:, 1] < frame.BLOCK[3])]
cell = lambda q, k: ((q[:, k] - frame.BLOCK[k]) / 0.5).astype(int)
top, roof = np.full((320, 320), -np.inf), np.full((320, 320), -np.inf)
np.maximum.at(top, (cell(p, 1), cell(p, 0)), p[:, 2])
inside = shapely.union_all([h["geometry"] for h in fetch.layer("buildings")]).buffer(-0.3)
b = p[(p[:, 3] == 1) & shapely.contains_xy(inside, p[:, 0], p[:, 1])]  # this LiDAR has no class for buildings
b = b[b[:, 2] > H[((b[:, 1] - z[0]) / 0.05).round().astype(int).clip(0, len(z) - 1), ((b[:, 0] - x[0]) / 0.05).round().astype(int).clip(0, len(x) - 1)] + 2]
np.maximum.at(roof, (cell(b, 1), cell(b, 0)), b[:, 2])
big = lambda a: np.kron(a, np.ones((10, 10)))
bare = big(maximum_filter(top, 3)) < H + 1  # nothing over it
trees = [t for t in json.loads((ROOT / "web/data/meta.json").read_text())["trees"]]
for t in trees:  # drawn crowns may be wider than LiDAR saw
    bare[np.hypot(x[None] - t["x"], z[:, None] - t["z"]) < t["crown_m"] / 2 + 1] = False

# Spots of one kind, and which way they are lit
flat, tall = SUN[1:] / np.hypot(*SUN[1:]), SUN[0] / np.hypot(*SUN[1:])
shade, clear = np.zeros(H.shape, bool), np.ones(H.shape, bool)
I, J = np.nonzero(bare & np.isin(S, [ground.ROAD, ground.VERGE, ground.YARD]))
pick = r.choice(len(I), 40000, replace=False)
I, J = I[pick], J[pick]
dark, lit = np.zeros(len(I), bool), np.ones(len(I), bool)
solid, any_top = minimum_filter(maximum_filter(roof, 3), 5), maximum_filter(top, 5)  # surely roof; perhaps something
for d in np.arange(0.5, 70, 0.5):
    a, c = ((v + d * w - v0) / 0.5 for v, w, v0 in ((z[I], flat[1], frame.BLOCK[1]), (x[J], flat[0], frame.BLOCK[0])))
    ok = (a >= 0) & (a < 320) & (c >= 0) & (c < 320)
    a, c, h = a.clip(0, 319).astype(int), c.clip(0, 319).astype(int), H[I, J] + d * tall
    dark |= ok & (solid[a, c] > h + 1.5)
    if d > 2.5:  # nearer, the ground itself is among the points
        lit &= ~ok | (any_top[a, c] < h - 1)
shade[I[dark], J[dark]] = True
sunny = np.zeros(H.shape, bool)
sunny[I[lit & ~dark], J[lit & ~dark]] = True
lawn = deep(np.isin(S, [ground.VERGE, ground.YARD]) & (Q != ground.ESTIMATED), 0.6)
out["road"], out["green"], out["shaded"] = some(sunny & deep(S == ground.ROAD, 1), 60), some(sunny & lawn, 60), some(shade & lawn, 60)

# Overlays
n = len(x)
label = np.frombuffer(gzip.decompress((ROOT / "web/data/network.bin.gz").read_bytes()), np.uint8)[: n * n].reshape(n, n)
out["reached"], out["cut"] = some(bare & deep(label == 1, 0.5), 60), some(bare & deep(label > 1, 0.5), 60)
out["measured"], out["estimated"] = (some(bare & deep((Q == k) & (S != ground.BUILDING), 0.3), 60) for k in (ground.MEASURED, ground.ESTIMATED))

# Buildings: roof height just inside each long wall, and open ground just outside
out["walls"] = []
block = shapely.box(*frame.BLOCK).buffer(-3)
for k, house in enumerate(fetch.layer("buildings")):
    shape = shapely.orient_polygons(max(shapely.get_parts(house["geometry"]), key=lambda q: q.area))
    ring = shapely.get_coordinates(shape.exterior)
    for u, v in zip(ring[:-1], ring[1:]):
        long = np.linalg.norm(v - u)
        if long < 5 or not block.contains(shapely.LineString([u, v])):
            continue
        side = np.array([v[1] - u[1], u[0] - v[0]]) / long
        inner, outer = (u + v) / 2, (u + v) / 2
        inside = inner - 1.6 * side if shape.contains(shapely.Point(inner - 0.1 * side)) else inner + 1.6 * side
        outside = 2 * outer - inside
        near = b[np.hypot(b[:, 0] - inside[0], b[:, 1] - inside[1]) < 1.2]
        i, j = at(outside)
        if len(near) > 5 and np.ptp(near[:, 2]) < 1 and np.median(near[:, 2]) > H[i, j] + 3 and bare[i, j] and S[i, j] != ground.BUILDING:
            out["walls"].append(dict(building=k, roof=[*inside.tolist(), float(np.median(near[:, 2])) - low],
                                     ground=[*outside.tolist(), float(H[i, j]) - low]))


def tree_top(heights, foot):
    """Highest point over the trunk that hangs together with those below: wires leave a gap of over 3 m."""
    h = np.sort(heights[heights > foot + 0.5])
    gap = np.flatnonzero((np.diff(h) > 3) & (h[:-1] > foot + 2))
    return float(h[gap[0]] if len(gap) else h[-1])


# Trees that stand alone
out["trees"] = []
city = {t["attributes"]["UNITID"]: t["geometry"] for t in fetch.layer("trees")}
for t in trees:
    q = city[t["id"]]
    others = min(np.hypot(q.x - o["x"], q.y - o["z"]) for o in trees if o is not t)
    near = p[np.hypot(p[:, 0] - q.x, p[:, 1] - q.y) < 1.5]
    if t["height_from"] == "LiDAR" and others > 7 and block.contains(q) and t["crown_m"] > 2.5:
        foot = float(H[at((q.x, q.y))])
        out["trees"].append(dict(at=[q.x, q.y, foot - low], top=tree_top(near[:, 2], foot) - low, crown=t["crown_m"]))

# The middle of each ramp on the saved grid, by the ramp cells nearest to the city's point
out["ramps"] = []
placed = json.loads((ROOT / "build/manifest.json").read_text())["ramps"]["placed"]
i, j = np.nonzero(S == ground.RAMP)
for q in fetch.layer("ramps"):
    if q["attributes"]["UNITID"] in {k["id"] for k in placed}:
        k = np.argsort(np.hypot(x[j] - q["geometry"].x, z[i] - q["geometry"].y))[:60]
        c = k[len(k) // 2]
        out["ramps"].append(dict(id=q["attributes"]["UNITID"], at=[float(x[j[c]]), float(z[i[c]]), float(H[i[c], j[c]]) - low]))

# Open ground inside a building's outline, a little away from its walls
low_ground = SimpleNamespace(H=H, S=S, x=x, z=z)
houses = things.buildings(fetch.layer("buildings"), fetch.lidar(), low_ground)
out["yards"] = some(deep(~things.blocked(low_ground, houses, []) & (S == ground.BUILDING), 0.2), 400)
print(json.dumps(out))
