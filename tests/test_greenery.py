import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import shapely
from scipy.spatial import cKDTree

from seattle import crowns, export, greenery, ground

SIDE = 40.0  # metres of made-up yard, with a road along the left side
ROAD = 8.0


@pytest.fixture(autouse=True)
def own_random_numbers(monkeypatch):
    monkeypatch.setattr(np.random, "default_rng", lambda seed=0, real=np.random.default_rng: real(seed))


def land(slope=0.1):
    v = np.arange(ground.CELL / 2, SIDE, ground.CELL)
    X, _ = np.meshgrid(v, v)
    S = np.where(X < ROAD, ground.ROAD, ground.YARD).astype(np.uint8)
    return SimpleNamespace(x=v, z=v, H=50 + slope * X, S=S, Q=np.ones_like(S))


def cloud(x, z, y, slope=0.1, seed=0):
    """Points with height y above the sloping ground, blurred like the survey."""
    r = np.random.default_rng(seed)
    x, z, y = (np.broadcast_to(a, np.broadcast(x, z, y).shape) + r.normal(0, .03, np.broadcast(x, z, y).shape) for a in (x, z, y))
    return np.column_stack([x, z, 50 + slope * x + y, np.ones(len(x)), np.ones(len(x))])


def ball(x, z, radius, low, high, count=900, seed=1):
    """A crown: most returns come from its outside, as in the survey."""
    r = np.random.default_rng(seed)
    p = r.normal(size=(count, 3))
    p *= (r.random(count) ** (1 / 9) / np.linalg.norm(p, axis=1))[:, None]
    return cloud(x + radius * p[:, 0], z + radius * p[:, 1], (low + high) / 2 + (high - low) / 2 * p[:, 2])


def bush(x0, x1, z0, z1, top, count=500, seed=2):
    r = np.random.default_rng(seed)
    return cloud(r.uniform(x0, x1, count), r.uniform(z0, z1, count), r.uniform(.1, top, count))


def fence(x0, x1, z, top, seed=3):
    r = np.random.default_rng(seed)
    n = int((x1 - x0) * 12)
    return cloud(r.uniform(x0, x1, n), z, r.uniform(.1, top, n))


def look(*parts, listed=(), outlines=(), **more):
    return greenery.find(land(), list(outlines), list(listed), np.vstack(parts), **more)


def listed(x, z, crown=4.0, height=6.0):
    return SimpleNamespace(x=x, z=z, crown_m=crown, height=height)


def test_a_bush_has_its_place_and_height():
    low = look(bush(20, 23, 10, 12, 1.5)).low
    assert (low[:, 4] == greenery.PLANT).all() and len(low) * .25 == pytest.approx(6, rel=.35)
    assert low[:, 2].max() == pytest.approx(1.5, abs=.12)
    assert low[:, 0].min() > 19.5 and low[:, 0].max() < 23.5 and low[:, 1].min() > 9.5 and low[:, 1].max() < 12.5


def test_a_fence_is_a_thin_line_and_a_hedge_is_not():
    low = look(fence(12, 24, 10, 1.6), bush(12, 24, 20, 20.9, 1.6, 700)).low
    line, hedge = low[low[:, 1] < 15], low[low[:, 1] > 15]
    assert (line[:, 4] == greenery.UNKNOWN).mean() > .9 and (hedge[:, 4] == greenery.PLANT).mean() > .9
    assert np.abs(np.sin(line[line[:, 4] == 1, 5])).max() < .2 and np.abs(line[line[:, 4] == 1, 1] - 10).max() < .1


def test_an_even_straight_strip_is_a_clipped_hedge_and_a_row_of_bushes_is_not():
    r = np.random.default_rng(9)
    even = cloud(r.uniform(12, 24, 2500), r.uniform(20, 21, 2500), 1.5 * r.random(2500) ** .3)
    rough = np.vstack([ball(x, 30, .8, 0, h, 200) for x, h in zip(range(12, 24, 2), (2.2, .9, 2, .7, 2.3, 1))])
    (hedge,) = greenery._hedges(look(even, rough).low)
    x, z, turn, long, wide = hedge
    assert (x, z) == pytest.approx((18, 20.5), abs=.4) and abs(np.sin(turn)) < .15 and 9 < long < 13 and .8 < wide < 1.45
    assert greenery._hedges(np.zeros((0, 6))) == []


def test_a_pointed_crown_is_told_from_a_round_one():
    r = np.random.default_rng(10)
    f = r.random(2000) ** .5  # a cone: wide below, a point above
    a = r.uniform(0, 2 * np.pi, 2000)
    q = f * r.random(2000) ** .3
    cone = cloud(25 + 1.6 * q * np.cos(a), 25 + 1.6 * q * np.sin(a), 9 - 6 * f)
    pointed, blunt = look(cone).trees, look(ball(25, 25, 1.6, 3, 9, 2000)).trees
    assert pointed[0]["taper"] < greenery.POINTED < blunt[0]["taper"]


def test_cars_on_the_road_and_on_a_drive_are_no_plants():
    r = np.random.default_rng(4)
    def car(x, z):
        u, v = r.uniform(0, 1.8, 300), r.uniform(0, 4.5, 300)
        return cloud(x + u, z + v, 1.0 + .5 * ((v > 1) & (v < 3.4)) - .2 * r.random(300))
    on_drive = shapely.box(20, 4, 24, 12)
    assert not len(look(car(3, 20), car(21, 5), paved=[on_drive]).low)
    assert len(look(car(21, 5)).low)  # without the city's drive nothing else would keep it out


def test_a_yard_tree_has_place_height_and_width():
    found = look(ball(25, 25, 3, 2.8, 9))
    (t,) = found.trees
    assert (t["x"], t["z"]) == pytest.approx((25, 25), abs=.4)
    assert t["height"] == pytest.approx(9, abs=.5) and t["crown_m"] == pytest.approx(6, abs=.7)
    assert (found.crowns[:, 3] <= t["height"] + 1e-9).all() and (found.crowns[:, 2] > 2.5).all()


def test_two_trees_side_by_side_are_two():
    assert len(look(ball(18, 25, 2.5, 3, 9), ball(25, 25, 2.5, 3, 7, seed=5)).trees) == 2


def test_a_listed_tree_is_not_found_again_but_its_wide_crown_is_kept():
    found = look(ball(25, 25, 4, 3, 9, 2000), listed=[listed(25, 25, 4)])
    assert not found.trees and len(found.crowns) and (found.crowns[:, 4] == -1).all()
    assert np.hypot(found.crowns[:, 0] - 25, found.crowns[:, 1] - 25).min() > 1.7


def test_a_crown_over_the_road_stands_on_soil():
    found = look(ball(7.5, 20, 3, 3, 9))
    (t,) = found.trees
    assert t["x"] > ROAD and (found.crowns[:, 0] < ROAD).any()


def test_wires_poles_roofs_and_walls_are_left_out():
    r = np.random.default_rng(6)
    wire = cloud(np.linspace(10, 39, 200), 20, 8)
    pole = cloud(30, 30, r.uniform(0, 10, 200))
    porch = cloud(r.uniform(15, 19, 400), r.uniform(5, 9, 400), 3.2)
    eaves = bush(10, 14, 30.55, 30.95, 2.4)  # the wall is at 31
    found = look(wire, pole, porch, eaves, wires=[shapely.LineString([(10, 20), (39, 20)])], poles=[shapely.Point(30, 30)],
                 outlines=[shapely.box(10, 31, 14, 39)])
    assert not found.trees and not len(found.low)


def test_nothing_from_nothing():
    found = look(np.zeros((0, 5)))
    assert found.low.shape == (0, 6) and not found.trees and found.crowns.shape == (0, 5) and greenery.limits({}) == []


@pytest.fixture(scope="module")
def made(g, real):
    return greenery.export(export.Block(g, *real))


def _surface(g, xz):
    return g.S[tuple(np.rint((xz[:, k] - v[0]) / ground.CELL).astype(int) for k, v in ((1, g.z), (0, g.x)))]


@pytest.mark.network
def test_no_plant_stands_on_the_street_or_the_sidewalk(g, made):
    facts, arrays = made
    low, high = arrays["low"], arrays["crowns"]
    hard = (ground.ROAD, ground.CURB, ground.SIDEWALK, ground.RAMP, ground.BUILDING)
    corners = np.concatenate([low[:, :2] + d for d in np.array([(a, b) for a in (-.2, .2) for b in (-.2, .2)])])
    assert not np.isin(_surface(g, corners[np.tile(low[:, 4] == 0, 4)]), hard).any()
    assert not np.isin(_surface(g, low[:, :2]), hard).any()
    assert not np.isin(_surface(g, np.array([(t["x"], t["z"]) for t in facts["trees"]])), hard).any()
    assert high[:, 2].min() > 2


@pytest.mark.network
def test_plants_are_as_high_as_the_points_over_them(g, real, made):
    """Worked out again from the raw points: no cell is higher than what the laser saw in it, and each holds a return of that height."""
    p = real[2][real[2][:, 3] == 1]
    for name, height in (("low", 2), ("crowns", 3)):
        a = made[1][name]
        a = a[a[:, 4] == 0] if name == "low" else a
        for row in a[:: len(a) // 150]:
            q = p[(np.abs(p[:, 0] - row[0]) <= .26) & (np.abs(p[:, 1] - row[1]) <= .26)]
            over = q[:, 2] - g.H[np.abs(g.z[:, None] - q[:, 1]).argmin(0), np.abs(g.x[:, None] - q[:, 0]).argmin(0)]
            assert over.max() >= row[height] - .02
            assert name == "crowns" or np.abs(over - row[height]).min() < .02


@pytest.mark.network
def test_what_the_block_has(made):
    facts, arrays = made
    assert 60 < len(facts["trees"]) < 140 and facts["in_more_trees"] == 0  # the larger list adds no tree on the block
    assert facts["in_city_scrub"] >= len(facts["trees"]) / 3  # a tenth of the block is scrub: chance would give far fewer
    said = " ".join(text for _, _, text in greenery.limits(facts))
    assert "guess" in said and "mid-April" in said and str(len(facts["trees"])) in said
    assert all(a.dtype.str[1:] == "f4" and np.isfinite(a).all() for a in arrays.values())


# What the page draws, from web/trees.js and web/greenery.js, run without a page

DRAW = """
import { readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
const [web, grid, data, out] = process.argv.slice(1);
const { grow, corners, tube, timber } = await import(web + '/trees.js'), { grown, stand } = await import(web + '/greenery.js'), { random, unpack } = await import(web + '/state.js');
const { trees, x0, z0, n, cell, version } = JSON.parse(readFileSync(data + '/in.json')), raw = readFileSync(grid), H = new Float32Array(raw.buffer, raw.byteOffset, n * n);
const clip = v => Math.min(n - 1, Math.max(0, Math.round(v))), up = (x, z) => H[clip((z - z0) / cell) * n + clip((x - x0) / cell)];
const flat = s => corners(s).flat(), save = (name, a) => writeFileSync(out + '/' + name, new Float32Array(a));
trees.forEach((t, k) => { const g = grow(t, random(k + 11), { most: k % 2 ? 380 : 1300 }); save(`leaves${k}`, g.leaves.flatMap(flat)); save(`twigs${k}`, g.twigs.flatMap(flat)); save(`wood${k}`, g.wood.position); });
const file = unpack(new Uint8Array(gunzipSync(readFileSync(data + '/greenery.gz'))), version), g = grown(file, trees, up, random), again = grown(file, trees, up, random);
const all = k => { const a = []; for (const s of g[k]) a.push(...flat(s)); return a; };
for (const k of ['green', 'summer', 'winter', 'low']) save(k, all(k)); save('wood', g.wood.position); 
const body = [], feet = []; for (const b of g.clumps) { const m = stand(b); g.forms[b.k].position.forEach((p, i) => { const q = [0, 1, 2].map(k => m[k] * p[0] + m[4 + k] * p[1] + m[8 + k] * p[2] + m[12 + k]); (p[1] ? body : feet).push(...q); }); }
save('body', body); save('feet', feet); save('hedges', g.hedges.flatMap(h => h.rings.flat(2)));
save('phone', grown(file, trees, up, random, .4).low.flatMap(flat));
save('same', Array(3).fill(+(JSON.stringify(g.low.slice(0, 500).map(s => s.at)) === JSON.stringify(again.low.slice(0, 500).map(s => s.at)) && g.winter.length === again.winter.length)));
"""


@pytest.fixture(scope="module")
def drawn(g, real, made, tmp_path_factory):
    """Corners of every spray and every point of the wood, as the page makes them."""
    folder = tmp_path_factory.mktemp("drawn")
    lowest = float(g.H.min())
    (g.H - lowest).astype("<f4").tofile(folder / "grid")
    trees = [dict(t._asdict(), conifer=t.genus in crowns.CONIFERS) for t in real[1]]
    part = SimpleNamespace(export=lambda _: made)
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(export.PARTS, "greenery", part)
        export.write_part("greenery", None, "test", folder)
    (folder / "in.json").write_text(json.dumps(dict(trees=trees, x0=g.x[0], z0=g.z[0], n=len(g.x), cell=ground.CELL, version="test"), default=float))
    web = Path(export.__file__).parents[1] / "web"
    subprocess.run(["node", "--input-type=module", "-e", DRAW, str(web), str(folder / "grid"), str(folder), str(folder)], check=True, timeout=120)
    return trees, lambda name: np.fromfile(folder / name, "<f4").reshape(-1, 3)


@pytest.mark.network
def test_listed_trees_fill_their_recorded_size_and_never_exceed_it(drawn):
    trees, read = drawn
    for k, t in enumerate(trees):
        p, half, high = read(f"leaves{k}"), t["crown_m"] / 2, t["height"]
        out = np.hypot(p[:, 0], p[:, 2])
        assert .97 * half < out.max() <= half * 1.001 and .97 * high < p[:, 1].max() <= high * 1.001, t["id"]
        part = (np.arctan2(p[:, 2], p[:, 0]) // (np.pi / 4)).astype(int)
        assert min(out[part == s].max() for s in range(-4, 4)) > .7 * half, t["id"]
        for name in ("twigs", "wood"):
            q = read(f"{name}{k}")
            if len(q):
                assert np.hypot(q[:, 0], q[:, 2]).max() <= half * 1.02 and q[:, 1].max() <= high * 1.02, (t["id"], name)
        w = read(f"wood{k}")
        ring = w[np.abs(w[:, 1] - 1.37) < 1e-4]
        across = np.hypot(ring[:, 0], ring[:, 2])
        assert (np.abs(across - t["trunk_m"] / 2) < 1e-3).sum() >= 4, t["id"]  # as wide as recorded, at breast height
        assert np.hypot(w[:, 0], w[:, 2])[w[:, 1] < .01].max() < t["trunk_m"] / 2 * 1.35  # the flare of the root


@pytest.mark.network
def test_plants_are_drawn_inside_what_was_measured(g, made, drawn):
    _, read = drawn
    arrays, lowest = made[1], float(g.H.min())
    level = lambda q: g.H[tuple(np.rint((q[:, k] - v[0]) / ground.CELL).astype(int).clip(0, len(v) - 1) for k, v in ((1, g.z), (0, g.x)))] - lowest
    for name, cells, top in (("low", arrays["low"], 2), ("crowns", arrays["crowns"], 3)):
        p = read("low") if name == "low" else np.vstack([read("green"), read("summer")])
        near = cKDTree(cells[:, :2])
        d, _ = near.query(p[:, [0, 2]])
        assert np.percentile(d, 99) < .55 and d.max() < 1.0, name
        high = cells[:, top] + level(cells)
        over = [y - high[k].max() for y, k in zip(p[::3, 1], near.query_ball_point(p[::3, :][:, [0, 2]], 1.1)) if k]
        assert max(over) < .02, name
    cells = arrays["low"][arrays["low"][:, 4] == 0]
    edge = cKDTree(cells[:, :2], boxsize=None)
    for name in ("low", "phone", "body", "feet", "hedges"):  # every corner against the cell it is in, or the cells within 0.3 m of it
        p = read(name)
        off, k = edge.query(p[:, [0, 2]], p=np.inf)
        assert len(p) > 100 and off.max() <= 0.25 + 0.3, name  # a cell reaches 0.25 m from its middle
        here = p[:, 1] - level(p[:, [0, 2]])
        assert (here[off < 0.245] - cells[k[off < 0.245], 2]).max() <= 0.1, name
        for y, near_ in zip(here[off >= 0.245], edge.query_ball_point(p[off >= 0.245][:, [0, 2]], 0.56, p=np.inf)):
            assert y <= cells[near_, 2].max() + 0.1, name
    feet = read("feet")
    assert (feet[:, 1] - level(feet[:, [0, 2]])).max() < -0.05  # no ground shows under a bush
    hedges = read("hedges").reshape(-1, 12, 3)
    assert (hedges[:, [0, -1], 1] - level(hedges[:, [0, -1]][:, :, [0, 2]].reshape(-1, 2)).reshape(-1, 2)).max() < -0.05
    leaves = cKDTree(read("low").reshape(-1, 6, 3).mean(1)[:, [0, 2]])  # and the plants are there: hardly a cell without leaves
    assert (leaves.query(cells[:, :2])[0] < 0.5).mean() > 0.97
    y, tall = read("low").reshape(-1, 6, 3)[:, :, 1].max(1), []
    for c in cells[::9]:
        i = leaves.query_ball_point(c[:2], 0.4)
        tall.append((y[i].max() - level(c[None, :2])[0]) / c[2] if i else 0)
    assert np.median(tall) > 0.8  # about as high as measured
    twigs, near = read("winter").reshape(-1, 6, 3), cKDTree(arrays["crowns"][:, :2])
    d, _ = near.query(twigs.reshape(-1, 3)[:, [0, 2]], p=np.inf)
    assert len(twigs) > 5000 and d.max() <= 0.25 + 0.3
    high = arrays["crowns"][:, 3] + level(arrays["crowns"])
    assert max(y - high[k].max() for y, k in zip(read("winter")[::5, 1], near.query_ball_point(read("winter")[::5][:, [0, 2]], 0.9))) < 0.3
    assert read("same").all()  # the same seed, the same plants


@pytest.mark.network
def test_nothing_hangs_low_over_the_street(g, made, drawn):
    _, read = drawn
    feet = cKDTree([(t["x"], t["z"]) for t in made[0]["trees"]])  # a trunk beside the sidewalk may touch it
    lowest = float(g.H.min())
    for name in ("green", "summer", "winter", "wood"):
        p = read(name)
        i, j = (np.rint((p[:, a] - v[0]) / ground.CELL).astype(int).clip(0, 3199) for a, v in ((2, g.z), (0, g.x)))
        hard = np.isin(g.S[i, j], (ground.ROAD, ground.CURB, ground.RAMP, ground.SIDEWALK)) & (feet.query(p[:, [0, 2]])[0] > .5)
        over = p[:, 1] - (g.H[i, j] - lowest)
        assert over[hard].min() > 2, name
