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
from scipy.ndimage import binary_erosion, distance_transform_edt, maximum_filter, minimum_filter

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from seattle import fetch, frame, ground, reach, seasons, things  # noqa: E402

SUN = np.array([0.792, -0.515, 0.327])  # up, east, south, 15:30 on 15 July: worked by hand from declination 21.4, hour angle 33.6
LOW_SUN = np.array([0.362, -0.004, 0.932])  # 12:20 on 15 January, by hand: declination -21.1, hour angle 0.3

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
b_points = b
big = lambda a: np.kron(a, np.ones((10, 10)))
bare = big(maximum_filter(top, 3)) < H + 1  # nothing over it
trees = [t for t in json.loads((ROOT / "web/data/meta.json").read_text())["trees"]]
for t in trees:  # drawn crowns may be wider than LiDAR saw
    bare[np.hypot(x[None] - t["x"], z[:, None] - t["z"]) < t["crown_m"] / 2 + 1] = False

# Spots of one kind, and which way they are lit
solid, any_top = minimum_filter(maximum_filter(roof, 3), 5), maximum_filter(top, 5)  # surely roof; perhaps something
I, J = np.nonzero(bare & np.isin(S, [ground.ROAD, ground.VERGE, ground.YARD]))
pick = r.choice(len(I), 40000, replace=False)
I, J = I[pick], J[pick]


def lighting(sun, reach):
    """(sunny, shaded) cells among the picked ones, for a sun in this direction."""
    flat, tall = sun[1:] / np.hypot(*sun[1:]), sun[0] / np.hypot(*sun[1:])
    dark, lit = np.zeros(len(I), bool), np.ones(len(I), bool)
    for d in np.arange(0.5, reach, 0.5):
        a, c = ((v + d * w - v0) / 0.5 for v, w, v0 in ((z[I], flat[1], frame.BLOCK[1]), (x[J], flat[0], frame.BLOCK[0])))
        ok = (a >= 0) & (a < 320) & (c >= 0) & (c < 320)
        a, c, h = a.clip(0, 319).astype(int), c.clip(0, 319).astype(int), H[I, J] + d * tall
        dark |= ok & (solid[a, c] > h + 1.5)
        if d > 2.5:  # nearer, the ground itself is among the points
            lit &= ~ok | (any_top[a, c] < h - 1)
    sunny, shade = np.zeros(H.shape, bool), np.zeros(H.shape, bool)
    shade[I[dark], J[dark]] = sunny[I[lit & ~dark], J[lit & ~dark]] = True
    return sunny, shade


sunny, shade = lighting(SUN, 70)
lawn = deep(np.isin(S, [ground.VERGE, ground.YARD]) & (Q != ground.ESTIMATED), 0.6)
# What the city's surface map calls paved or planted, in yards with no plant over them
from seattle import export  # noqa: E402

map_, plants = export.read_part("objects")[1]["surface_kind"], export.read_part("greenery")[1]
kind, clear = np.kron(map_, np.ones((2, 2), np.uint8)), np.ones_like(S, bool)
for name in ("low", "crowns"):
    for q in plants[name]:
        clear[np.ix_(np.abs(z - q[1]) < 0.8, np.abs(x - q[0]) < 0.8)] = False
grass = lawn & deep(kind == 5, 0.6)
out["road"], out["green"], out["shaded"] = some(sunny & deep(S == ground.ROAD, 1), 60), some(sunny & grass, 60), some(shade & grass, 60)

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

# Winter, normal case: how deep the snow lies at places known without the model, and which fronts are bare
saved = json.loads((ROOT / "build/manifest.json").read_text())
streets = {f["attributes"]["COMPKEY"]: f["geometry"] for f in fetch.layer("streets")}
plan = seasons.lay(low_ground := SimpleNamespace(**vars(low_ground), streets=streets, manifest=saved, walks=[], curbs=[], ramps=[SimpleNamespace(id=k["id"], point=k["point"], out=k["out"], run=k["run"]) for k in placed]), houses,
                   [SimpleNamespace(**t) for t in trees])
season = seasons.make(low_ground, houses, [], "winter", plan=plan)
salty = set(season.streets)
gone = {b.id for b in houses if b.id in season.fronts}
from_curb = distance_transform_edt(S != ground.CURB) * ground.CELL
from_road_edge = distance_transform_edt(S == ground.ROAD) * ground.CELL
quiet = np.hypot(*np.gradient(H.astype(float), ground.CELL)) < 0.3
rough = distance_transform_edt(quiet) * ground.CELL  # away from steps, where snow is not even
for t in trees:
    if t["evergreen"]:
        rough[np.hypot(x[None] - t["x"], z[:, None] - t["z"]) < t["crown_m"] / 2 + 1] = 0
even = bare & (rough > 0.8)
walk = deep(S == ground.SIDEWALK, 0.25) & even
i, j = np.nonzero(walk)
pick = r.choice(len(i), 4000, replace=False)
i, j = i[pick], j[pick]
away = np.array([shapely.distance(shapely.points(x[j], z[i]), b.outline) for b in houses])
near = away.argmin(0)
sure = np.sort(away, 0)[1] - away.min(0) > 1  # clearly this building's
swept = np.array([b.id in gone for b in houses])[near]
clean, left = np.zeros(H.shape, bool), np.zeros(H.shape, bool)
clean[i[sure & swept], j[sure & swept]] = left[i[sure & ~swept], j[sure & ~swept]] = True
out["swept"], out["unswept"] = some(clean, 80), some(left, 80)
# Which street a piece of road belongs to, from the city's lines; clearly so, not in a crossing
road = even & (S == ground.ROAD)
i, j = np.nonzero(road)
pick = r.choice(len(i), 4000, replace=False)
i, j = i[pick], j[pick]
names = sorted({f["attributes"]["STNAME_ORD"] for f in fetch.layer("streets")})
lines = [shapely.union_all([f["geometry"] for f in fetch.layer("streets") if f["attributes"]["STNAME_ORD"] == q]) for q in names]
away = np.array([shapely.distance(shapely.points(x[j], z[i]), q) for q in lines])
sure = np.sort(away, 0)[1] > 12
wet = np.array([q in salty for q in names])[away.argmin(0)]
wet_road, white_road = np.zeros(H.shape, bool), np.zeros(H.shape, bool)
wet_road[i[sure & wet], j[sure & wet]] = white_road[i[sure & ~wet], j[sure & ~wet]] = True
out["wet_road"], out["white_road"], out["streets"] = some(wet_road, 60), some(white_road, 60), sorted(salty)
# depth: share of what lies on open flat ground
out["snow"] = [dict(at=q, depth=1) for q in some(even & lawn, 60)] + [dict(at=q, depth=1) for q in out["unswept"][:30]] \
    + [dict(at=q, depth=0) for q in out["swept"][:30] + out["wet_road"][:30]] \
    + [dict(at=q, depth=0.2) for q in some(white_road & (from_road_edge > seasons.PARKED + 0.3), 30)] \
    + [dict(at=q, depth=1) for q in some(white_road & (from_road_edge < seasons.PARKED - 0.3) & (from_curb > 0.8), 30)]
sunny, shade = lighting(LOW_SUN, 160)
fresh = lawn & (rough > 0.5)
out["bright"], out["dim"] = some(sunny & fresh, 60), some(shade & fresh, 60)
on_walk = season.salted & (S == ground.SIDEWALK)
patch = deep(season.ice & on_walk, 0.1)
out["ice"] = some(patch & bare, 400)
i, j = np.nonzero(deep(on_walk & ~season.ice, 0.1) & bare)  # bare pavement right beside each
k = [np.hypot(x[j] - a, z[i] - b).argmin() for a, b, _ in out["ice"]]
out["beside_ice"] = [[float(x[j[q]]), float(z[i[q]]), float(H[i[q], j[q]]) - low] for q in k]
walkable = bare & (S == ground.SIDEWALK) & deep(S == ground.SIDEWALK, 0.2) & ~season.ice
steep = plan.slope * seasons.SLOPE_STEP
out["climbs"] = some(walkable & deep(steep <= season.grip - season.drag, 0.2), 60)
out["slips"] = some(walkable & deep(steep > season.grip - season.drag, 0.2), 60)
# Flat roofs in the January sun, from the laser: points around a spot that differ by under 20 cm, nothing higher towards the sun
out["roofs"] = []


def clear_to_sun(q):
    d = np.arange(0.5, 160, 0.5)
    a, c = ((q[k] + d * LOW_SUN[m] / np.hypot(*LOW_SUN[1:]) - frame.BLOCK[k]) / 0.5 for k, m in ((1, 2), (0, 1)))
    ok = (a >= 0) & (a < 320) & (c >= 0) & (c < 320)
    return (any_top[a[ok].astype(int), c[ok].astype(int)] < q[2] + 0.3 + d[ok] * LOW_SUN[0] / np.hypot(*LOW_SUN[1:])).all()


for q in b_points[r.choice(len(b_points), 3000, replace=False)]:
    around = b_points[np.hypot(b_points[:, 0] - q[0], b_points[:, 1] - q[1]) < 2]
    if len(around) > 12 and np.ptp(around[:, 2]) < 0.2 and len(out["roofs"]) < 60 and clear_to_sun(q):
        out["roofs"].append([float(q[0]), float(q[1]), float(q[2]) - low])
# Where it gets there and back. The street crossings come from the export, which test_reach checks.
told = json.loads((ROOT / "web/data/meta.json").read_text())["seasons"]["reach"]["crossings"]
routes = reach.ways(SimpleNamespace(**vars(low_ground) | dict(ramps=[])), plan)._replace(crossings=[
    reach.Crossing(c["a"], c["b"], c["curb"], c["mapped"], tuple(c["nodes"]), c["path"]) for c in told])


def both(case="normal", climb=0.08, any_corner=False, worst=False, seed=plan.seed, **more):
    s = seasons.make(low_ground, houses, [], "winter", case, plan=seasons.draw(plan, seed), **more)
    got = reach.reach(low_ground, routes, s, climb=climb, any_corner=any_corner, worst=worst)
    return dict(within=s.within, area=got.area), got


out["cases"] = {c: both(c)[0] for c in seasons.CASES}
out["mixed"] = [dict(set={"saltedSidewalks": a, "saltedRoads": b, "snowDepth": c, "seed": d, "robot.climb": e, "robot.crossing": "any" if f else "mapped", "robot.wheels": "worst" if w else "mean"},
                     **both(salted=a, roads=b, depth=c, seed=d, climb=e, any_corner=f, worst=w)[0])
                for a, b, c, d, e, f, w in ((0, 0.5, 0.02, 3, 0.08, False, False), (0.17, 0, 0.035, 12, 0.08, True, True), (0.62, 1, 0.05, 99, 0.1, False, True),
                                         (1, 0.3, 0.1, 0, 0.1, True, False), (0.5, 0.5, 0, 47, 0.08, False, True))]
# Places for the picture of the network in winter
got = both()[1]
yes, no = np.zeros(H.shape, bool), np.zeros(H.shape, bool)
yes[tuple(got.cells[got.reached].T)] = no[tuple(got.cells[~got.reached].T)] = True
out["gets"], out["stuck"] = some(deep(yes, 0.2) & bare, 80), some(deep(no, 0.2) & bare & (label == 1), 80)
for name, kinds in (("paved_yard", (3, 4)), ("lawn", (5,))):
    out[name] = some(sunny & clear & lawn & deep(np.isin(kind, kinds), 1), 60)
# Poles: where the city and the laser put them, x, z and top above the page's 0
facts, arrays = export.read_part("objects")
out["poles"] = [[float(p[0]), float(p[1]), float(p[2]) - low] for p in arrays["poles"]]
out["lamps"], out["lamps_seen"] = (sum(1 for p in facts["poles"] if p["light"] and (p["lamp_seen"] or not only)) for only in (False, True))
print(json.dumps(out))
