import json
from pathlib import Path

import numpy as np
import pytest
import shapely
from scipy.ndimage import distance_transform_edt, median_filter
from scipy.spatial import cKDTree

from seattle import curbs, fetch, frame, ground
from seattle.ground import BUILDING, CURB, RAMP, ROAD, SIDEWALK, VERGE, YARD, sidewalk

USGS = json.loads((Path(__file__).parent / "fixtures" / "lidar_reference.json").read_text())["heights"]


def at(g, xy):
    xy = np.atleast_2d(xy)
    return ((xy[:, 1] - g.z[0]) / ground.CELL).round().astype(int), ((xy[:, 0] - g.x[0]) / ground.CELL).round().astype(int)


def inside(g, xy, edge=1):
    x0, z0, x1, z1 = frame.BLOCK
    return (xy[:, 0] > x0 + edge) & (xy[:, 0] < x1 - edge) & (xy[:, 1] > z0 + edge) & (xy[:, 1] < z1 - edge)


def across(g, curb, reach):
    """Points `reach` metres to the road side and to the sidewalk side of a curb, where it is a real curb."""
    line, street = curb.line, g.streets[curb.street_id]
    p = shapely.get_coordinates(shapely.line_interpolate_point(line, np.arange(0.5, line.length - 0.5, 0.5)))
    base = shapely.get_coordinates(shapely.line_interpolate_point(street, shapely.line_locate_point(street, shapely.points(p))))
    out = (p - base) / np.linalg.norm(p - base, axis=1)[:, None]
    ok = inside(g, p)
    p, out = p[ok], out[ok]
    if not len(p):
        return p, p
    plain = (g.S[at(g, p + 0.08 * out)] == CURB) & (g.S[at(g, p - reach * out)] == ROAD)
    clear = shapely.distance(shapely.points(p), shapely.MultiPoint([r.point for r in g.ramps] or [(0, 0)])) > 4
    return (p - reach * out)[plain & clear], (p + reach * out)[plain & clear]


@pytest.mark.network
def test_grid(g):
    x0, z0, x1, z1 = frame.BLOCK
    assert g.H.shape == g.S.shape == g.M.shape == (3200, 3200)
    assert g.H.dtype == np.float32 and g.S.dtype == np.uint8 and g.M.dtype == bool
    assert np.allclose([g.x[0], g.x[-1], g.z[0], g.z[-1]], [x0 + 0.025, x1 - 0.025, z0 + 0.025, z1 - 0.025])


@pytest.mark.network
def test_grid_step_is_the_recorded_height(g):
    seen = 0
    for curb in g.curbs:  # estimated ones too: the grid must hold what the list says
        road, walk = across(g, curb, 0.06)
        if len(road) >= 10:
            seen += 1
            step = np.median(g.H[at(g, walk)] - g.H[at(g, road)])
            assert abs(step - curb.height) < 0.02, (curb.street_id, curb.side, step)
    assert seen >= 18


@pytest.fixture(scope="module")
def raw(g):
    p = fetch.lidar()
    p = p[p[:, 3] == 2]
    return p[inside(g, p[:, :2], 0.1)]


@pytest.mark.network
def test_ramps_fit_the_ground(g, raw):
    assert len(g.ramps) >= 8
    recorded = {r["id"]: r for r in g.manifest["ramps"]["placed"]}
    for r in g.ramps:
        foot, out = np.array(r.point), np.array(r.out)
        cells = at(g, foot + np.arange(-0.5, r.run + 0.3, 0.05)[:, None] * out)
        h = g.H[cells][~np.isin(g.S[cells], [YARD, BUILDING])]
        assert len(h) * 0.05 > r.run
        assert np.abs(h[2:] - h[:-2]).max() < 0.03, r.id  # 0.10 m apart
        ends = g.H[at(g, foot + np.array([[0.05], [r.run - 0.05]]) * out)]
        slope = (ends[1] - ends[0]) / (r.run - 0.1) if r.run > 0.4 else recorded[r.id]["slope"]
        assert abs(recorded[r.id]["slope"] - slope) < 0.02, r.id
        # The city's maximum, unless the ramp has already used all the length there is.
        assert slope < 0.09 or r.run > 4.55 or recorded[r.id]["note"], r.id
        near = raw[np.hypot(*(raw[:, :2] - foot - (r.run + 0.3) * out).T) < 0.8]
        i = at(g, near[:, :2])
        near, i = near[np.isin(g.S[i], [SIDEWALK, VERGE])], tuple(k[np.isin(g.S[i], [SIDEWALK, VERGE])] for k in i)
        if len(near) >= 3:
            assert abs(np.median(near[:, 2] - g.H[i])) < 0.06, r.id


@pytest.mark.network
def test_no_holes_or_spikes(g):
    assert np.isfinite(g.H).all()
    pavement = np.isin(g.S, [ROAD, SIDEWALK, RAMP])
    odd = np.argwhere(pavement & (np.abs(g.H - median_filter(g.H, 5)) > 0.30))
    for i, j in odd:  # beside a wall the median may be yard: compare with the pavement around it
        near = np.s_[max(i - 2, 0) : i + 3, max(j - 2, 0) : j + 3]
        assert abs(g.H[i, j] - np.median(g.H[near][pavement[near]])) <= 0.30, (g.x[j], g.z[i])
    assert len(odd) < 10


def test_missing_width_is_estimated():
    assert sidewalk(surface="PCC", width=None).source == "estimated"
    assert sidewalk(surface="PCC", width=0).width > 1
    assert sidewalk(surface="PCC", width=72, filler=60).source == "measured"


def test_unimproved_is_not_a_sidewalk():
    assert sidewalk(surface="UIMPRV") is None


def test_estimated_curb_makes_the_sidewalk_estimated():
    assert sidewalk(surface="PCC", width=72, filler=60, curb="estimated").source == "estimated"


@pytest.mark.network
def test_sidewalk_starts_at_the_curb(g):
    assert len(g.walks) == 24  # 28 sides, 4 of them unimproved
    for w in g.walks:
        curb = next(c for c in g.curbs if (c.street_id, c.side) == (w.street_id, w.side))
        middle = curb.line.interpolate(0.5, normalized=True)
        assert abs(middle.distance(w.shape) - w.spec.strip) < 0.10
        assert abs(w.spec.strip - (w.filler or 0) * 0.0254) < 1e-9


@pytest.mark.network
def test_slopes_match_lidar(g):
    pairs = ground.slopes_percent(g)
    assert len(pairs) >= 7 and all(abs(a - b) < 1.0 for a, b in pairs)


@pytest.mark.network
def test_heights_match_usgs(g):
    xy = np.array([frame.from_lonlat(s["lon"], s["lat"]) for s in USGS])
    ok = inside(g, xy)
    i, want = at(g, xy[ok]), np.array([s["elevation"] for s in USGS])[ok]
    gap = (g.H[i] - want)[g.M[i]]
    assert len(gap) >= 5 and abs(np.median(gap)) < 0.1 and np.abs(gap).max() < 0.5


@pytest.mark.network
def test_what_is_filled_in_is_not_measured(g):
    assert not g.M[g.S == BUILDING].any() and not g.M[g.S == RAMP].any()
    p = fetch.lidar()
    p = p[(p[:, 3] == 2)]
    p = p[inside(g, p[:, :2], 0.1)]
    count = np.zeros((160, 160))
    np.add.at(count, tuple(((p[:, i] - frame.BLOCK[1 - k]) // 1).astype(int) for k, i in enumerate((1, 0))), 1)
    empty = np.kron(median_filter(count, 5) == 0, np.ones((20, 20), bool)) & (np.kron(count, np.ones((20, 20))) == 0)
    assert empty.any() and g.M[empty].mean() < 0.2  # wide gaps in the points are not called measured
    assert (g.Q[g.S == ROAD] != ground.ESTIMATED).mean() > 0.8


@pytest.mark.network
def test_nothing_beside_a_curb_is_measured(g):
    """Points that close are left out of the fit, so the height there is a model."""
    near = distance_transform_edt(g.S != CURB) * ground.CELL <= 0.5
    assert near.sum() > 300_000 and not g.M[near].any()
    assert (g.M == (g.Q == ground.MEASURED)).all()
    told = g.manifest["elevation"]
    assert told["measured"] == g.M.sum() and told["modelled"] == (g.Q == ground.MODELLED).sum() > 300_000
    assert told["measured"] + told["modelled"] + told["estimated"] == g.M.size
    curb = g.manifest["surface"]["cells"]["CURB"]
    assert curb["elevation_measured"] == 0 and curb["elevation_modelled"] > 30_000


@pytest.mark.network
def test_height_error_comes_from_points_left_out(g):
    for name in ("road", "sidewalk", "verge"):
        told = g.manifest["elevation"]["error"][name]
        out = told["held_out"]
        assert out["points"] > 1000 and 0 < out["median"] < out["p95"] <= out["worst"]
        assert told["p95"] <= out["p95"] < 0.25, name  # points the surface was not made from fit less well


@pytest.mark.network
def test_manifest_tells_what_is_wrong_with_the_curbs(g):
    told = g.manifest["curb_height"]
    assert "15.2 cm reads about 1.7 cm low" in told["bias"] and "20 cm about 2.2 cm low" in told["bias"]
    assert "7 of 13" in told["error"] and "misses the 80% target" in told["error"]


@pytest.mark.network
def test_saved_file_has_the_ground_the_right_way_up(g, raw, tmp_path):
    ground.save(g, tmp_path)
    f = np.load(tmp_path / "ground.npz")
    i = tuple(np.abs(f[k][:, None] - raw[None, :, c]).argmin(0) for k, c in (("z", 1), ("x", 0)))
    m = f["Q"][i] == ground.MEASURED
    assert m.sum() > 10_000 and np.percentile(np.abs(f["H"][i] - raw[:, 2])[m], 99) < 0.15
    for b in fetch.layer("buildings"):  # the surface grid, by the city's own outlines
        c = np.array(b["geometry"].representative_point().coords)
        if inside(g, c).all():
            assert f["S"][np.abs(f["z"] - c[0, 1]).argmin(), np.abs(f["x"] - c[0, 0]).argmin()] == BUILDING


@pytest.mark.network
def test_sidewalks_are_on_the_side_the_city_says(g):
    """1st Ave N, Valley to Aloha: the city has 160 inches between curb and sidewalk on W and 18 on E."""
    street = next(f for f in fetch.layer("streets") if f["attributes"]["UNITDESC"] == "1ST AVE N BETWEEN VALLEY UPPER ST AND ALOHA ST")
    city = {f["attributes"]["SIDE"]: f["attributes"] for f in fetch.layer("sidewalks")
            if f["attributes"]["SEGKEY"] == street["attributes"]["COMPKEY"]}
    assert (city["W"]["FILLERWID"], city["E"]["FILLERWID"]) == (160, 18)
    for side, way in (("W", -1), ("E", 1)):  # x grows to the east
        strips = []
        for z in np.arange(130, 160, 1.0):
            x = street["geometry"].intersection(shapely.LineString([(0, z), (400, z)])).x
            kind = g.S[at(g, np.column_stack([x + way * np.arange(0, 14, ground.CELL), np.full(280, z)]))]
            road_ends = (kind != ROAD).argmax()
            if (kind == SIDEWALK).any():
                strips.append(((kind == SIDEWALK).argmax() - road_ends) * ground.CELL)
        assert len(strips) > 10, side
        assert np.median(strips) == pytest.approx(city[side]["FILLERWID"] * 0.0254, abs=0.12), side


@pytest.mark.network
def test_ramps_have_the_city_width_and_flares(g):
    city = {f["attributes"]["UNITID"]: f["attributes"]["RAMP_WIDTH"] * 0.0254 for f in fetch.layer("ramps") if f["attributes"]["RAMP_WIDTH"]}
    flares, feet = 0, np.array([r.point for r in g.ramps])
    alone = [r for r in g.ramps if np.sort(np.linalg.norm(feet - r.point, axis=1))[1] > 3]  # two at a corner may touch
    assert len(alone) >= 9
    for r in alone:
        out, along = np.array(r.out), np.array([-r.out[1], r.out[0]])
        u = np.arange(-2, 2.01, 0.02)
        row = np.array(r.point) + 0.6 * min(r.run, 1) * out + u[:, None] * along
        on = u[(g.S[at(g, row)] == RAMP) & (np.abs(u) < 1.5)]
        assert np.ptp(on) == pytest.approx(city[r.id], abs=0.12), r.id
        for side in (-1, 1):  # just inside the curb: without a flare the whole curb height comes at once
            v = np.arange(r.width / 2 - 0.1, r.width / 2 + 0.9 * r.height / ground.FLARE_SLOPE, 0.05)
            line = np.array(r.point) + 0.1 * out + side * v[:, None] * along
            if len(v) > 6 and (g.S[at(g, line)] == CURB)[4:].all():
                flares += 1
                assert np.abs(np.diff(g.H[at(g, line)])).max() < 0.3 * r.height, r.id
    assert flares >= 6


@pytest.mark.network
def test_every_city_ramp_is_used_or_listed(g):
    used, listed = {r.id for r in g.ramps}, {i["id"] for i in g.manifest["ramps"]["not_placed"]}
    assert not used & listed
    assert used | listed == {f["attributes"]["UNITID"] for f in fetch.layer("ramps")}


@pytest.mark.network
def test_measured_cells_agree_with_the_points(g, raw):
    i = at(g, raw[:, :2])
    gap = np.abs(g.H[i] - raw[:, 2])
    clear = np.ones(len(raw), bool)
    for c in g.curbs:  # points on a step may belong to either side
        clear &= shapely.distance(c.line, shapely.points(raw[:, :2])) > 0.5
    for surface in (ROAD, SIDEWALK, VERGE):
        m = g.M[i] & (g.S[i] == surface) & clear
        assert np.percentile(gap[m], 99) < 0.15 and gap[m].max() < 0.6, surface


@pytest.mark.network
def test_no_wall_or_bank_is_pavement(g):
    rise = np.maximum(np.abs(g.H[:, 10:] - g.H[:, :-10])[5:-5], np.abs(g.H[10:] - g.H[:-10])[:, 5:-5]) / 0.5
    smooth = np.isin(g.S, [ROAD, SIDEWALK])
    smooth = np.lib.stride_tricks.sliding_window_view(smooth, (11, 11))[: rise.shape[0], : rise.shape[1]].all((2, 3))
    assert (rise[:3190, :3190][smooth] > 0.45).mean() < 1e-4


@pytest.mark.network
def test_measured_needs_three_points_within_a_metre(g, raw):
    r = np.random.default_rng(0)
    i, j = r.integers(100, 3100, (2, 60000))
    m = g.M[i, j]
    third = cKDTree(raw[:, :2]).query(np.column_stack([g.x[j[m]], g.z[i[m]]]), k=3)[0][:, 2]
    assert (third > 1.1).mean() < 0.002


@pytest.mark.network
def test_nothing_beside_an_estimated_curb_is_measured(g):
    seen = 0
    for c in g.curbs:
        if c.source == "estimated":
            for reach in (0.3, 0.6, 0.8):
                _, walk = across(g, c, reach)
                seen += len(walk)
                assert not g.M[at(g, walk)].any(), (c.street_id, c.side)
    assert seen > 500


@pytest.mark.network
def test_sidewalks_have_their_width_on_the_grid(g):
    seen = 0
    for w in g.walks:
        line, d = g.streets[w.street_id], np.arange(0, 12, 0.05)
        widths = []
        for s in np.arange(15, line.length - 15, 1.0):
            a, b = (np.array(line.interpolate(s + e).coords[0]) for e in (-0.1, 0.1))
            out = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a) * w.side
            p = (a + b) / 2 + d[:, None] * out
            if inside(g, p).all():
                widths.append((g.S[at(g, p)] == SIDEWALK).sum() * 0.05)
        if len(widths) >= 10:
            seen += 1
            assert np.percentile(widths, 75) == pytest.approx(w.spec.width, abs=0.1), (w.street_id, w.side)
    assert seen >= 8


@pytest.mark.network
def test_buildings_win_over_sidewalks(g):
    for b in fetch.layer("buildings"):
        c = np.array(b["geometry"].representative_point().coords)
        if inside(g, c).all():
            assert g.S[at(g, c)] == BUILDING
    walls = shapely.union_all([b["geometry"].buffer(-0.1) for b in fetch.layer("buildings")])
    i, j = np.nonzero(np.isin(g.S, [SIDEWALK, RAMP]))
    assert not shapely.contains_xy(walls, g.x[j], g.z[i]).any()


def crossing(ramps=((14, 1), (26, -1)), width=1.2, gap=()):
    """A street from north to south, 12 m wide, a sidewalk on each side, ramps at (x of the curb, way out)."""
    x = z = (np.arange(800) + 0.5) * ground.CELL
    X, Z = np.meshgrid(x, z)
    S = np.full((800, 800), YARD, np.uint8)
    S[(X > 14) & (X < 26)] = ROAD
    S[((X > 13.85) & (X <= 14)) | ((X >= 26) & (X < 26.15))] = CURB
    S[((X > 12) & (X <= 13.85)) | ((X >= 26.15) & (X < 28))] = SIDEWALK
    made = []
    for k, (cx, way) in enumerate(ramps):
        t = (X - cx) * -way
        S[(t >= 0) & (t < 1) & (np.abs(Z - 20) < width / 2)] = RAMP
        made.append(ground.Ramp(f"R{k}", (cx, 20.0), (-way, 0.0), width, 0.15, 1.0, 0.08, ""))
    for a, b in gap:  # a break in the west sidewalk
        S[(X < 14) & (Z > a) & (Z < b)] = YARD
    line = shapely.LineString([(20, 0), (20, 40)])
    return ground.Ground(np.zeros(S.shape), S, S < 9, x, z, [], [], made, {1: line}, {})


def test_network_crosses_between_two_ramps():
    n = ground.network(crossing())
    assert len(n.parts) == 1 and n.crossings == [("R0", "R1")]
    assert n.parts[0].area == pytest.approx(2 * 1.85 * 40, rel=0.03) and set(n.parts[0].ramps) == {"R0", "R1"}


def test_network_crosses_from_a_ramp_that_faces_along_the_street():
    g = crossing()
    g.S[480:, :] = ROAD  # the crossing street, south of z = 24
    g.S[477:480, :280] = CURB
    g.S[380:420, 270:280] = SIDEWALK  # no west ramp that faces the street
    g.S[380:420, 277:280] = CURB
    south = [ground.Ramp(k, (cx, 24.0), (0.0, -1.0), 1.2, 0.15, 1.0, 0.08, "") for k, cx in (("W", 13.0), ("E", 27.0))]
    for r in south:
        rows = (g.z > 23) & (g.z < 24)
        g.S[np.ix_(rows, np.abs(g.x - r.point[0]) < 0.6)] = RAMP
    g.ramps[:] = south
    assert ground.network(g).crossings == [("W", "E")]


def test_network_does_not_cross_without_a_ramp():
    n = ground.network(crossing(ramps=((14, 1),)))
    assert len(n.parts) == 2 and not n.crossings
    assert "no ramp" in [p for p in n.parts if not p.ramps][0].why


def test_network_needs_the_width_of_the_robot():
    g = crossing(gap=((10, 11),))
    assert len(ground.network(g).parts) == 2
    g = crossing()
    g.S[(g.z > 10) & (g.z < 11)] = np.where((g.x > 12.6) & (g.x < 14), YARD, g.S[205])  # 0.6 m is left
    assert len(ground.network(g).parts) == 2
    g = crossing()
    g.S[(g.z > 10) & (g.z < 11)] = np.where((g.x > 12.8) & (g.x < 14), YARD, g.S[205])  # 0.8 m is left
    assert len(ground.network(g).parts) == 1


def test_network_does_not_cross_closed_road_or_obstacles():
    g = crossing()
    g.S[380:420, 390:400] = YARD
    assert not ground.network(g).crossings
    g = crossing()
    closed = np.zeros(g.S.shape, bool)
    closed[380:420, 390:400] = True
    assert len(ground.network(g, closed=closed).parts) == 2


def test_usable_at_leaves_out_steep_ramps():
    g = crossing()
    g.ramps[1] = g.ramps[1]._replace(slope=-0.24)
    n = ground.usable_at(g, max_ramp_slope=0.24)
    assert n.crossings == [("R0", "R1")] and n.steps["R0"] == ("ramp slope", 0.08) and n.steps["R1"] == ("ramp slope", 0.24)
    flat = ground.usable_at(g, max_ramp_slope=0.10)
    assert not flat.crossings and len(flat.parts) == 2 and "R1" not in flat.steps
    assert not any("R1" in p.ramps for p in flat.parts)


def test_a_steep_ramp_is_not_driven_over_as_pavement():
    g = crossing()
    i, j = np.nonzero(g.S == RAMP)
    ramp = g.x[j] > 20
    g.ramps[1] = g.ramps[1]._replace(slope=0.24)
    cells = {tuple(c) for p in ground.usable_at(g, max_ramp_slope=0.10).parts for c in p.cells}
    assert not cells & set(zip(i[ramp], j[ramp])) and cells & set(zip(i[~ramp], j[~ramp]))


def slanted(degrees):
    """The street of crossing(), its two ramps moved so that the way between them makes this angle with the street."""
    g = crossing()
    dz = (12 - 2 * ground.ROLL_OFF) / np.tan(np.radians(degrees))
    g.S[g.S == RAMP] = SIDEWALK
    for k, (cx, way) in enumerate(((14, 1), (26, -1))):
        z0 = 20 + (k - 0.5) * dz
        X, Z = np.meshgrid(g.x, g.z)
        t = (X - cx) * -way
        g.S[(t >= 0) & (t < 1) & (np.abs(Z - z0) < 0.6)] = RAMP
        g.ramps[k] = g.ramps[k]._replace(point=(cx, z0))
    return g


@pytest.mark.parametrize("degrees, crosses", [(90, True), (70, True), (50, False), (40, False)])
def test_a_crossing_is_nearly_square_to_the_street(degrees, crosses):
    assert bool(ground.network(slanted(degrees)).crossings) == crosses


def test_a_crossing_takes_one_street_at_a_time():
    g = crossing()
    g.streets[2] = shapely.LineString([(23, 0), (23, 40)])
    assert not ground.network(g).crossings


@pytest.mark.parametrize("road, crosses", [(5.8, False), (6.6, True)])
def test_a_crossing_is_at_least_five_metres(road, crosses):
    g = crossing()
    keep = np.concatenate([np.flatnonzero(g.x < 14 + road / 2), np.flatnonzero(g.x > 26 - road / 2)])  # cut the middle out
    pad = 800 - len(keep)
    g.S[:] = np.pad(g.S[:, keep], ((0, 0), (0, pad)), constant_values=YARD)
    g.ramps[1] = g.ramps[1]._replace(point=(14 + road, 20.0))
    g.streets[1] = shapely.LineString([(14 + road / 2, 0), (14 + road / 2, 40)])
    assert bool(ground.network(g).crossings) == crosses


def corner(heights=(0.12, 0.07), sources=("measured", "measured"), ramp=True):
    """Two sidewalks that meet at a corner west of a street, a ramp across from it, and a mapped ramp near or not."""
    g = crossing()
    g.S[380:420, :300] = np.where(g.S[380:420, :300] == RAMP, SIDEWALK, g.S[380:420, :300])
    g.S[385:415, 100:277] = SIDEWALK  # the other street's sidewalk, going west
    first = ground.sidewalk("PCC", 72, 0)
    g.streets[2] = shapely.LineString([(0, 30), (13.9, 30)])
    g.walks += [ground.Walk(1, -1, first, 0, shapely.box(12, 0, 13.85, 40)), ground.Walk(2, -1, first, 0, shapely.box(5, 19.25, 13.85, 20.75))]
    for street, line, h, source in ((1, [(14, 0), (14, 40)], heights[1], sources[1]), (2, [(0, 24), (8, 24)], heights[0], sources[0])):
        g.curbs.append(curbs.Curb(street, -1, shapely.LineString(line), h, source, None, 1.0, ""))
    g.ramps[:] = g.ramps[1:]
    if ramp:
        g.manifest["ramps"] = dict(not_placed=[dict(id="near", x=14.0, z=22.0, mapped=True, why="no room")])
    return g


def used(n):
    return {e for pair in n.crossings for e in pair if e.startswith("corner")}


def test_corner_curb_is_the_curb_there():
    n = ground.usable_at(corner(), 0.3, 0.08)
    assert len(used(n)) == 1
    kind, height = n.steps[used(n).pop()]
    assert kind == "curb height" and height == pytest.approx(0.07, abs=0.002)
    assert not used(ground.usable_at(corner(), 0.3, 0.06))


def test_corners_without_a_mapped_ramp_are_a_named_option():
    g = corner(ramp=False)
    assert not used(ground.usable_at(g, 0.3, 0.08))
    assert used(ground.usable_at(g, 0.3, 0.08, any_corner=True))
    g.manifest["ramps"] = dict(not_placed=[dict(id="none", x=14.0, z=22.0, mapped=False, why="the city says there is no ramp")])
    assert not used(ground.usable_at(g, 0.3, 0.08))


def test_usable_at_with_other_curb_heights():
    g = corner()
    assert used(ground.usable_at(g, 0.3, 0.08, higher=0.005)) and not used(ground.usable_at(g, 0.3, 0.08, higher=0.02))
    assert used(ground.usable_at(g, 0.3, 0.03, higher=-0.05))
    assert used(ground.usable_at(g, 0.3, 0.08, measured_only=True))
    g = corner(sources=("measured", "estimated"))
    assert used(ground.usable_at(g, 0.3, 0.08)) and not used(ground.usable_at(g, 0.3, 0.08, measured_only=True))


def test_usable_cases_are_usable_at():
    g = corner()
    cases = ground.usable_cases(g, 0.3, 0.08)
    assert list(cases) == ["as recorded", "measured curbs only", "2 cm higher", "5 cm higher", "5 cm lower"]
    options = {}, dict(measured_only=True), dict(higher=0.02), dict(higher=0.05), dict(higher=-0.05)
    for n, more in zip(cases.values(), options):
        assert n.crossings == ground.usable_at(g, 0.3, 0.08, **more).crossings
    assert len(cases["as recorded"].parts) < len(cases["5 cm higher"].parts)


@pytest.mark.network
def test_usable_at_on_the_block(g):
    told = g.manifest["network"]
    rows = {(r["max_ramp_slope"], r["max_curb_m"], r["corners"]): r["cases"] for r in told["usable_at"]}
    assert len(rows) == len(told["usable_at"]) == 10
    legal, anywhere = "with a mapped ramp", "any corner"
    assert set(rows[0.30, 0, legal]) == {"as recorded"} and rows[0.30, 0, legal]["as recorded"]["largest_m2"] == told["largest_m2"]
    for slope in (0.30, 0.10):
        for rule in (legal, anywhere):
            for curb in (0.08, 0.10):
                size = {k: v["largest_m2"] for k, v in rows[slope, curb, rule].items()}
                assert size["5 cm higher"] <= size["2 cm higher"] <= size["as recorded"] <= size["5 cm lower"]
                assert rows[slope, 0, legal]["as recorded"]["largest_m2"] <= size["measured curbs only"] <= size["as recorded"]
                assert size["as recorded"] <= rows[slope, curb, anywhere]["as recorded"]["largest_m2"]
    steep = {r.id for r in g.ramps if abs(r.slope) > 0.2}
    assert steep == {"CBR-39234", "CBR-30664"} and steep <= set(told["ramp_slopes"])
    n, row = ground.usable_at(g, 0.10, 0.08), rows[0.10, 0.08, legal]["as recorded"]
    assert row["largest_m2"] == pytest.approx(n.parts[0].area, abs=0.1) and row["parts"] == len(n.parts)
    assert not steep & set(n.steps) and all(v <= 0.08 for kind, v in n.steps.values() if kind == "curb height")


@pytest.mark.network
def test_corners_on_the_block(g):
    """Every corner step is the curb that stands there, and the rule goes by the city's ramps."""
    ramps = [np.array(f["geometry"].coords[0]) for f in fetch.layer("ramps") if f["attributes"]["RAMP_WIDTH"]]
    lines = {(c.street_id, c.side): c for c in g.curbs}
    n = ground.usable_at(g, 0.3, 0.5, any_corner=True)
    corners = {k: v[1] for k, v in n.steps.items() if k.startswith("corner")}
    legal = {k for k in ground.usable_at(g, 0.3, 0.5).steps if k.startswith("corner")}
    alone = 0
    for name, height in corners.items():
        p = shapely.Point([float(v) for v in name.split()[1:]])
        near = sorted((c.line.distance(p), k) for k, c in lines.items())
        if near[1][0] > 3 * max(near[0][0], 0.6):
            alone += 1
            assert height == pytest.approx(lines[near[0][1]].height, abs=0.005), name
        far = min(np.linalg.norm(r - (p.x, p.y)) for r in ramps)
        assert name in legal if far < 3 else name not in legal if far > 9 else True, (name, far)
    assert alone >= 10 and 0 < len(legal) < len(corners)


def ramp_points(angle, density, noise, seed, slope=0.083, hill=(0.03, 0.05), curb=0.12, width=0.91):
    """Points on a road (z > 0), a sidewalk behind a curb, and a ramp turned `angle` from square to the curb."""
    r = np.random.default_rng(seed)
    p = r.uniform(-3, 3, (r.poisson(36 * density), 2))
    out, road = np.array([np.sin(np.radians(angle)), -np.cos(np.radians(angle))]), p @ hill
    t, u = p @ out, np.abs(p @ [-out[1], out[0]])
    ramp = road + slope * np.maximum(t, 0) + 0.10 * np.maximum(u - width / 2, 0)  # slope is on top of the hill's
    z = np.where(p[:, 1] > 0, road, np.minimum(road + curb, ramp)) + r.normal(0, noise, len(p))
    kind = np.where(p[:, 1] > 0, ROAD, SIDEWALK)
    return np.column_stack([p, z]), kind, out, slope + out @ hill


def faced(angle, other, **more):
    points, kind, out, slope = ramp_points(angle, **more)
    turned = np.array([np.sin(np.radians(other)), -np.cos(np.radians(other))])
    r = ground.Ramp("R", (0.0, 0.0), (0.0, -1.0), 0.91, 0.12, 0.0, 0.0, "", other=((0.0, 0.0), tuple(turned)))
    return ground._face(r, points, kind), out, slope


@pytest.mark.parametrize("seed", range(8))
def test_a_diagonal_ramp_is_recovered(seed):
    r, out, slope = faced(45, 45, density=10, noise=0.015, seed=seed)
    assert r.source == "LiDAR" and r.faces == "city"
    assert np.degrees(np.arccos(np.clip(np.dot(r.out, out), -1, 1))) < 10
    assert r.lidar_slope == pytest.approx(slope, abs=0.02) and r.lidar_error < 0.02


@pytest.mark.parametrize("seed", range(4))
def test_a_wrong_city_direction_is_not_believed(seed):
    r, out, slope = faced(0, 45, density=10, noise=0.015, seed=seed)
    assert r.source == "LiDAR" and r.faces == "curb" and r.out == (0.0, -1.0)
    assert r.lidar_slope == pytest.approx(slope, abs=0.02)


def test_with_few_points_it_says_so_rather_than_guess():
    """At the density and noise of this LiDAR: often undecided, hardly ever wrong."""
    made = [faced(45, 45, density=2.4, noise=0.02, seed=k)[0] for k in range(24)]
    decided = [r for r in made if r.source == "LiDAR"]
    assert sum(r.faces == "city" for r in decided) >= len(decided) - 1 and 4 <= len(decided) < 24
    for r in made:
        if r.source == "estimated":
            assert r.out == (0.0, -1.0) and "cannot tell" in r.direction_note


def test_points_that_are_no_ramp_are_not_called_one():
    points, kind, _, _ = ramp_points(0, 10, 0.015, 1)
    points[(points[:, 1] < -1.2) & (points[:, 0] > 0), 2] += 0.6  # a bank
    r = ground._face(ground.Ramp("R", (0.0, 0.0), (0.0, -1.0), 0.91, 0.12, 0.0, 0.0, "", other=((0.0, 0.0), (0.7071, -0.7071))), points, kind)
    assert r.source == "estimated" and "do not look like a ramp" in r.direction_note


@pytest.mark.network
def test_every_ramp_says_where_its_direction_and_slope_come_from(g):
    placed = {r["id"]: r for r in g.manifest["ramps"]["placed"]}
    assert len(placed) == 13
    for r in placed.values():
        assert r["source"] in ("LiDAR", "estimated") and r["faces"] in ("curb", "city") and r["direction_note"]
        assert np.isfinite([r["lidar_slope"], r["lidar_slope_error"], r["city_direction_off_deg"]]).all() and r["lidar_points"] > 20
        if r["source"] == "LiDAR":
            assert r["run"] <= 2.0  # not stretched across the sidewalk to get the slope
            assert abs(r["slope"] - r["lidar_slope"]) < max(0.03, 2 * r["lidar_slope_error"]), r
    told = g.manifest["ramps"]
    assert told["measured"] == sum(r["source"] == "LiDAR" for r in placed.values()) and told["measured"] + told["estimated"] == 13
    off = placed["CBR-41276"]
    assert off["city_direction_off_deg"] > 120 and off["faces"] == "curb" and off["source"] == "LiDAR"
    assert all(placed[k]["source"] == "estimated" for k in ("CBR-30664", "CBR-39234"))  # a bank stands behind both


@pytest.mark.network
def test_every_ramp_touches_its_sidewalk(g):
    n = ground.network(g)
    on = {i for p in n.parts for i in p.ramps}
    assert on == {r.id for r in g.ramps}
    for p in n.parts:  # a ramp alone is not a part of a sidewalk
        assert not p.ramps or p.area > 5, p


@pytest.mark.network
def test_network_is_in_the_manifest(g):
    n, told = ground.network(g), g.manifest["network"]
    assert told["parts"] == len(n.parts) and told["largest_m2"] == pytest.approx(n.parts[0].area, abs=0.1)
    assert len(told["unreachable"]) == len(n.parts) - 1 and all(u["why"] for u in told["unreachable"])
    for a, b in n.crossings:
        ends = {r.id: np.array(r.point) for r in g.ramps}
        assert 5 < np.linalg.norm(ends[a] - ends[b]) < 32


@pytest.mark.network
def test_landings_are_listed_and_short(g):
    landings = {r["id"]: r["landing_m"] for r in g.manifest["ramps"]["placed"]}
    assert landings["CBR-1262"] > 0 and landings["CBR-18911"] > 0
    assert max(landings.values()) <= ground.RAMP_REACH


@pytest.mark.network
def test_manifest(g):
    unit = g.manifest["elevation"]["error_unit"]
    assert "capped" in unit and "modelled" in unit
    for kind in ("elevation", "curb_height", "sidewalk", "ramps"):
        assert {"source", "measured", "estimated", "error"} <= set(g.manifest[kind])
    assert g.manifest["curb_height"]["measured"] + g.manifest["curb_height"]["estimated"] == 28
    assert {"road", "sidewalk", "verge"} == set(g.manifest["elevation"]["error"])
    assert all({"points", "median", "p95", "worst"} <= set(e) for e in g.manifest["elevation"]["error"].values())
    for row in g.manifest["street_slope"]["segments"]:
        assert row["city"] is None or abs(row["ground"] - row["city"]) <= 4 or row["note"]
