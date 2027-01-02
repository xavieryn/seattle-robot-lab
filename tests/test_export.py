import dataclasses
import datetime
import gzip
import json
import re
from types import SimpleNamespace

import numpy as np
import pytest
import shapely

from scipy.ndimage import binary_dilation

from seattle import export, fetch, ground, reach, seasons, things

FILES = {"meta.json", "limits.json", "grid.bin.gz", "ground.bin.gz", "buildings.bin.gz", "network.bin.gz", "snow.bin.gz", "looks.gz", "objects.gz", "greenery.gz", "markings.gz", "beyond.gz", "robot.gz"}


def bumpy(n=257):
    """Smooth hills, a 0.15 m step and a 3 m wall."""
    i, j = np.mgrid[:n, :n]
    return 70 + 0.01 * i + 0.5 * np.sin(j / 40) + 0.15 * (j > 100) + 3.0 * ((i > 150) & (j > 180))


def heights_of(verts, tris, z, at):
    """Height of a triangle mesh at grid points, found by geometry alone."""
    p = verts[tris].astype(float)  # row, column
    index = shapely.STRtree(shapely.polygons(np.concatenate([p, p[:, :1]], 1)))
    q, t = index.query(shapely.points(at), predicate="intersects")
    first = np.unique(q, return_index=True)[1]
    assert len(first) == len(at), "holes in the mesh"
    a, b, c = p[t[first]].transpose(1, 0, 2)
    d = at.astype(float)
    area = lambda u, v, w: (v[:, 0] - u[:, 0]) * (w[:, 1] - u[:, 1]) - (v[:, 1] - u[:, 1]) * (w[:, 0] - u[:, 0])
    whole = area(a, b, c)
    za, zb, zc = z[tuple(verts[tris[t[first]]].transpose(2, 0, 1))].T
    return (area(d, b, c) * za + area(a, d, c) * zb + area(a, b, d) * zc) / whole


def test_mesh_is_close_everywhere_and_has_no_cracks():
    z = bumpy()
    verts, tris = export.mesh(z, np.full(z.shape, 0.01), top=64)
    p = verts[tris].astype(int)
    u, v = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]).sum() / 2
    assert area == 256**2  # covers the square exactly once
    edges = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), 1)
    pairs, count = np.unique(edges, axis=0, return_counts=True)
    lonely = verts[pairs[count == 1]]
    assert all(((e[0] == e[1]) & np.isin(e[0], (0, 256))).any() for e in lonely)  # only the border has one side
    at = np.random.default_rng(0).integers(0, 257, (4000, 2))
    assert np.abs(heights_of(verts, tris, z, at) - z[tuple(at.T)]).max() <= 0.01 + 1e-9
    assert len(tris) < 0.3 * 2 * 256**2


def test_flat_ground_needs_few_triangles():
    assert len(export.mesh(np.zeros((257, 257)), np.full((257, 257), 0.01), top=64)[1]) == 32


def test_mesh_keeps_every_layer_and_the_points_asked_for():
    z = bumpy()
    deeper = z + 0.05 * (np.hypot(*(np.mgrid[:257, :257] - 90)) < 30)  # a round patch of snow
    must = np.zeros(z.shape, bool)
    must[200, 11:90] = True
    verts, tris = export.mesh(np.stack([z, deeper]), np.stack([np.full(z.shape, 0.01), np.full(z.shape, 0.02)]), top=64, must=must)
    at = np.random.default_rng(0).integers(0, 257, (4000, 2))
    for layer, most in ((z, 0.01), (deeper, 0.02)):
        assert np.abs(heights_of(verts, tris, layer, at) - layer[tuple(at.T)]).max() <= most + 1e-9
    assert set(map(tuple, np.argwhere(must))) <= set(map(tuple, verts))


def test_sun_over_seattle():
    up, east, south = export.sun(datetime.datetime(2026, 6, 21, 20, 11, tzinfo=datetime.UTC))  # about solar noon
    assert np.degrees(np.arcsin(up)) == pytest.approx(65.8, abs=0.5) and abs(east) < 0.03 and south > 0
    up, east, south = export.sun(datetime.datetime(2026, 7, 15, 22, 30, tzinfo=datetime.UTC))  # half past three
    assert 40 < np.degrees(np.arcsin(up)) < 55 and east < -0.4
    up, east, south = export.sun(export.WINTER)  # midday in January: declination -21.1, so 90 - 47.6 - 21.1 degrees high
    assert np.degrees(np.arcsin(up)) == pytest.approx(21.3, abs=0.5) and abs(east) < 0.05 and south > 0.9


def house(height, opened=None):
    shape = shapely.box(1, 1, 1 + height.shape[1], 1 + height.shape[0])
    levels = things.Levels(1.0, 1.0, 1.0, height, np.zeros(height.shape, bool), np.zeros((0, 4)),
                           np.zeros(height.shape, bool) if opened is None else opened)
    return SimpleNamespace(outline=shape, base=70.0, levels=levels)


FLAT = SimpleNamespace(H=np.full((400, 400), 70.0), x=(np.arange(400) + 0.5) * 0.05, z=(np.arange(400) + 0.5) * 0.05)


def area_of(t, kind=None, flat=False):
    c = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return np.abs(c[:, 1]).sum() / 2 if flat else np.linalg.norm(c, axis=1).sum() / 2


def test_a_block_is_a_block():
    t, kind = export.building_mesh(house(np.full((4, 6), 5.0)), FLAT)
    roof, wall = t[kind == export.ROOF], t[kind == export.WALL]
    assert area_of(roof) == pytest.approx(24) and np.allclose(roof[:, :, 1], 75)
    assert np.allclose(wall[:, :, 1].max(), 75) and wall[:, :, 1].min() < 70  # into the ground, no gap
    above = area_of(wall) * 5 / (75 - wall[:, :, 1].min())
    assert above == pytest.approx(20 * 5)


def test_a_step_in_the_roof_is_a_vertical_wall():
    h = np.full((4, 6), 5.0)
    h[:, 3:] = 15
    t, kind = export.building_mesh(house(h), FLAT)
    inner = t[(kind == export.WALL) & np.isclose(t[:, :, 0], 4).all(1)]
    assert area_of(inner) == pytest.approx(4 * 10)
    assert set(np.unique(t[kind == export.ROOF][:, :, 1].round(6))) == {75, 85}


def test_every_surface_faces_outward():
    """Shadows are read a little way out from a surface, so one that faces in lies in its own shadow."""
    h = np.full((4, 6), 5.0)
    h[:, 3:] = 15
    h[1:3, 1] = 8
    for outline in (shapely.box(1, 1, 7, 5), shapely.box(1, 1, 7, 5).reverse()):
        b = house(h)
        b.outline = outline
        t, kind = export.building_mesh(b, FLAT)
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        n /= np.linalg.norm(n, axis=1)[:, None]
        assert (n[kind != export.WALL][:, 1] > 0.9).all()
        roof = export.tidy(b.levels)[0]

        def height(p):
            i, j = np.floor(p[:, 2] - 1).astype(int), np.floor(p[:, 0] - 1).astype(int)
            ok = (i >= 0) & (i < 4) & (j >= 0) & (j < 6)
            return np.where(ok, roof[i.clip(0, 3), j.clip(0, 5)], 0)
        walls = kind == export.WALL
        middle = t[walls].mean(1)
        assert (height(middle + 0.2 * n[walls]) < height(middle - 0.2 * n[walls])).all()


def test_a_sloping_roof_is_smooth():
    h = np.broadcast_to(5 + 0.5 * np.arange(6), (4, 6)).copy()
    t, kind = export.building_mesh(house(h), FLAT)
    assert not (kind[np.isclose(t[:, :, 0], 4).all(1)] == export.WALL).any()  # no steps between its cells
    assert t[kind == export.ROOF][:, :, 1].max() == pytest.approx(77.5, abs=0.01)


def test_one_cell_notches_along_a_wall_are_not_drawn():
    h = np.full((6, 8), 12.0)
    h[2, 0] = h[0, 5] = 0.5  # the outline is a little off, so the laser saw the street there
    b = house(h)
    height, _, changed = export.tidy(b.levels)
    assert (height == 12).all() and changed.sum() == 2 and b.levels.height[2, 0] == 0.5  # the data stay
    t, kind = export.building_mesh(b, FLAT)
    assert area_of(t[kind == export.ROOF_FILLED]) == pytest.approx(2)


def test_real_low_parts_stay():
    h = np.full((6, 8), 12.0)
    h[:, :2] = 4  # a wing two cells deep
    h[2:4, 4:6] = 0.5  # a courtyard
    assert (export.tidy(house(h).levels)[0] == h).all()


def test_roofs_that_hold_snow_are_marked():
    h = np.broadcast_to(5 + 0.9 * np.arange(6), (4, 6)).copy()
    for height, holds in ((np.full((4, 6), 5.0), True), (h, True), (h * 1.6, False)):
        b = house(height)
        t, kind = export.building_mesh(b, FLAT)
        marked = export.with_snow(b, t, kind)
        roof = kind != export.WALL
        middle = roof & (t[:, :, 0].min(1) > 1.9) & (t[:, :, 0].max(1) < 6.1)
        assert ((marked & 3) == kind).all() and not (marked[~roof] & export.SNOW).any()
        assert ((marked[middle] & export.SNOW) > 0).all() == holds and middle.any()


def test_snow_is_on_the_right_part_of_a_roof():
    """Flat to the north, too steep to the south: rows run south, columns east."""
    h = np.repeat([[5.0], [5.0], [5.0], [5.0], [7.0], [9.0], [11.0], [13.0], [15.0]], 4, axis=1)
    b = house(h)
    t, kind = export.building_mesh(b, FLAT)
    marked = export.with_snow(b, t, kind)
    roof = kind != export.WALL
    z = t[:, :, 2].mean(1) - b.levels.z0
    assert ((marked[roof & (z < 3)] & export.SNOW) > 0).all() and not (marked[roof & (z > 4.2) & (z < 6)] & export.SNOW).any()


def test_open_ground_has_no_roof():
    opened = np.zeros((4, 6), bool)
    opened[1:3, :2] = True
    h = np.full((4, 6), 5.0)
    h[opened] = 0.05
    t, kind = export.building_mesh(house(h, opened), FLAT)
    assert area_of(t[kind != export.WALL]) == pytest.approx(20)


@pytest.fixture(scope="session")
def written(g, real, winter, routes, tmp_path_factory):
    out = tmp_path_factory.mktemp("data")
    export.write(g, *real[:2], out=out, plan=winter[0], routes=routes)
    return out


@pytest.mark.network
def test_page_heights_match_grid(g, real, written):
    H, S, quality = export.read_grid(written)
    assert np.abs(H - g.H).max() < 0.002 and (S == g.S).all()
    verts, tris = export.read_ground(written)
    seen = ~things.blocked(g, real[0], [])
    at = np.random.default_rng(1).integers(0, len(g.x), (60000, 2))
    edge = np.argwhere((g.S == ground.CURB) & seen)[::40]  # the hard places
    at = np.vstack([at[seen[tuple(at.T)]], edge])
    grid = np.pad(H, ((0, 1), (0, 1)), mode="edge")
    assert np.abs(heights_of(verts, tris, grid, at) - g.H[tuple(at.T)]).max() < 0.02


@pytest.mark.network
def test_quality_says_what_is_modelled(g, written):
    quality = export.read_grid(written)[2]
    assert (quality == g.Q).all() and not (quality[g.S == ground.CURB] == ground.MEASURED).any()
    assert (quality == ground.MEASURED).sum() > 0.4 * g.M.size


@pytest.mark.network
def test_download_size(written):
    assert {p.name for p in written.iterdir()} == FILES
    assert sum(p.stat().st_size for p in written.iterdir()) < 20_000_000


@pytest.mark.network
def test_network_file_is_usable_at(g, written):
    meta = json.loads((written / "meta.json").read_text())
    labels = np.frombuffer(gzip.decompress((written / "network.bin.gz").read_bytes()), np.uint8)[:-export.STAMP].reshape(4, len(g.z), -1)
    pavement = ground._pavement(g, None, export.ANY_RAMP)
    for row, label in zip(meta["network"], labels):
        cases = ground.usable_cases(g, export.ANY_RAMP, row["climb_m"], any_corner=row["corners"] == "any", pavement=pavement)
        n = cases["as recorded"]
        assert (label == 1).sum() * ground.CELL**2 == pytest.approx(n.parts[0].area) and len(row["parts"]) == len(n.parts)
        assert len(row["crossings"]) == len(n.crossings)
        for name, case in cases.items():
            assert row["cases_m2"][name] == pytest.approx(case.parts[0].area, abs=0.1)
    assert [(r["climb_m"], r["corners"]) for r in meta["network"]] == [(0.08, "mapped"), (0.08, "any"), (0.10, "mapped"), (0.10, "any")]


@pytest.mark.network
def test_snow_file_gives_every_season(g, winter, routes, written):
    """What the page works out from the file is what seasons.make says, for any depth and any share salted."""
    plan, meta = export.read_snow(written), json.loads((written / "meta.json").read_text())["seasons"]
    own, cases = winter
    assert np.allclose(plan.drape, own.drape, atol=1e-6) and np.allclose(plan.cover, own.cover, atol=1e-6)
    for k in ("zone", "freezes", "pattern", "slope", "uphill"):
        assert np.array_equal(getattr(plan, k), getattr(own, k)), k
    for k in ("needs", "order", "fronts", "streets", "rank", "road_order", "road_cells", "shift", "seed"):
        assert getattr(plan, k) == getattr(own, k), k
    assert [w["depth"] for w in meta["winter"]] == [0.02, 0.05] and all(len(w["table"]) == 27 for w in meta["winter"])
    for case in seasons.CASES:
        s, row = cases[case], meta["winter"][0]["cases"][case]
        assert row["within"] == pytest.approx(s.within, abs=5e-4) and (row["fronts"], row["streets"]) == (len(s.fronts), s.streets)
        assert row["connected"] == pytest.approx(reach.reach(g, routes, s).share, abs=5e-4)
        assert row["salted"] == pytest.approx(s.area, abs=5e-4)
        low, middle, high = row["spread"]["connected"]
        assert low <= middle <= high and row["connected"] <= row["run_up"] + 1e-9
        assert {n: r["share"] for n, r in row["surfaces"].items()} == pytest.approx({n: q.share for n, q in s.climb.items()}, abs=5e-4)
        assert row["within"] >= meta["winter"][1]["cases"][case]["within"]  # deeper snow is never easier


@pytest.mark.network
@pytest.mark.parametrize("deep", [0.02, 0.05])
def test_drawn_snow_is_close(g, real, winter, written, deep):
    """The triangles follow the snow. Where salt ends its edge lies within 0.1 m of its place, so there the height may
    still be that of the other side."""
    H = np.pad(export.read_grid(written)[0], ((0, 1), (0, 1)), mode="edge")
    verts, tris = export.read_ground(written)
    s = seasons.make(g, [], [], "winter", plan=winter[0], depth=deep)
    depth = np.pad(s.top - g.H, ((0, 1), (0, 1)), mode="edge")
    seen = ~things.blocked(g, real[0], [])
    r = np.random.default_rng(2)
    border = binary_dilation(np.abs(np.gradient(s.salted.astype(float))).max(0) > 0, iterations=2)
    miss = lambda at: np.abs(heights_of(verts, tris, H + depth, at) - s.top[tuple(at.T)])
    assert miss(r.permutation(np.argwhere(seen & ~border))[:20000]).max() < 0.032
    beside = binary_dilation(border, iterations=3) & ~border
    assert np.percentile(miss(r.permutation(np.argwhere(seen & beside))[:5000]), 99) < 0.012


@pytest.mark.network
def test_limits_have_every_winter_assumption(written):
    told = {i["id"]: i for i in json.loads((written / "limits.json").read_text())["items"]}
    groups = seasons.assumptions()
    assert len(groups) >= 5
    for q in groups:
        item = told[q["id"]]
        assert item["title"] == q["title"] and item["text"].startswith(q["text"])
        for r in q["rows"]:
            assert r["what"] in item["text"] and r["normal"] in item["text"]
            for name, url in re.findall(r"\[([^]]+)\]\((\S+?)\)", r["basis"]):
                assert dict(name=name, url=url) in item["links"] and url not in item["text"]
            assert ("guess" in item["text"]) >= ("guess" in r["basis"])


@pytest.mark.network
def test_limits_are_told(g, real, written):
    told = {i["id"]: i for i in json.loads((written / "limits.json").read_text())["items"]}
    assert {"curbs", "curb_repeat", "road_edges", "unreachable", "ramps", "crowns", "looks", "trunks", "ground",
            "not_a_test"} <= set(told)
    assert all(i["title"] and i["text"] for i in told.values())
    assert f"{sum(int(export.tidy(b.levels)[2].sum()) for b in real[0])} cells" in told["roofs"]["text"]
    assert "labelled measured" in told["ground"]["text"]
    c = g.manifest["curb_height"]
    assert f"{c['measured']} of {c['measured'] + c['estimated']}" in told["curbs"]["text"]
    assert "1.7 cm" in told["curb_repeat"]["text"] and "measured curbs only" in told["unreachable"]["text"].lower()
    assert "CBR-39234" in told["ramps"]["text"] and "CBR-30664" in told["ramps"]["text"]
    fitted = sum(t.crown_from != "LiDAR" for t in real[1])
    assert f"{fitted} of {len(real[1])}" in told["crowns"]["text"]
    assert sum(k.placed == "city width" for k in g.curbs) == told["road_edges"]["count"] > 0


@pytest.mark.network
def test_every_file_has_the_same_stamp(g, real, written, tmp_path):
    stamp = json.loads((written / "meta.json").read_text())["version"]
    assert json.loads((export.OUT / "meta.json").read_text())["version"] == stamp, "web/data is old: run python -m seattle.export"
    assert json.loads((written / "limits.json").read_text())["version"] == stamp and len(stamp) == export.STAMP
    for name in FILES - {"meta.json", "limits.json"}:
        assert gzip.decompress((written / name).read_bytes())[-export.STAMP:].decode() == stamp, name
    other = g.H.copy()
    other[0, 0] += 0.01
    assert export.stamp(g, *real[:2]) == stamp != export.stamp(dataclasses.replace(g, H=other), *real[:2])


@pytest.mark.network
def test_page_facts(g, real, written):
    meta = json.loads((written / "meta.json").read_text())
    assert len(meta["trees"]) == len(real[1]) and len(meta["buildings"]) == len(real[0])
    for t, row in zip(real[1], meta["trees"]):
        assert row["crown_m"] <= t.crown_m + 0.005 and row["crown_from"] == t.crown_from
    assert len(meta["curbs"]) >= 20 and all(0 <= c["runs_measured"] <= 1 for c in meta["curbs"])
    assert meta["flown"] == "2021-04-13" and meta["flown_utc"].startswith("2021-04-14")  # 17:09 in Seattle
    assert "2021-04-13" in next(c["date"] for c in meta["credits"] if c["name"] == "USGS 3DEP")
    assert set(meta["errors"]["rise_m"]) == {"road", "sidewalk", "verge"}
    assert meta["errors"]["rise_m"]["road"] == g.manifest["elevation"]["error"]["road"]["held_out"]["p95"]
    ramps = {r["id"]: r for r in g.manifest["ramps"]["placed"]}
    assert len(meta["ramps"]) == len(ramps)
    for r in meta["ramps"]:
        assert (r["slope"], r["source"], r["lidar_slope_error"]) == tuple(ramps[r["id"]][k] for k in ("slope", "source", "lidar_slope_error"))
    edge = meta["errors"]["edge_m"]
    assert 0.2 < edge["median"] < 0.5 and 0.8 < edge["worst"] < 1.3 and edge["curbs"] == sum(c.placed == "LiDAR" for c in g.curbs)
    assert {"City of Seattle", "USGS 3DEP"} <= {c["name"] for c in meta["credits"]}


def test_a_detail_file_reads_back(tmp_path, monkeypatch):
    kinds = np.array([[1, 10], [3, 4]], np.uint8)
    at = np.array([[0.5, -2, 7]], np.float32)
    part = lambda *arrays: SimpleNamespace(export=lambda block: ({"count": 2}, dict(arrays)))
    monkeypatch.setitem(export.PARTS, "looks", part(("kinds", kinds), ("at", at)))
    assert export.write_part("looks", None, "v" * export.STAMP, tmp_path) == {"count": 2}
    facts, arrays = export.read_part("looks", tmp_path)
    assert facts == {"count": 2} and (arrays["kinds"] == kinds).all() and (arrays["at"] == at).all()
    monkeypatch.setitem(export.PARTS, "looks", part(("at", at.astype(float))))
    with pytest.raises(ValueError, match="at"):
        export.write_part("looks", None, "v" * export.STAMP, tmp_path)
