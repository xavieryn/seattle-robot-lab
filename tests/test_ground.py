import json
from pathlib import Path

import numpy as np
import pytest
import shapely
from scipy.ndimage import median_filter
from scipy.spatial import cKDTree

from seattle import fetch, frame, ground
from seattle.ground import BUILDING, CURB, RAMP, ROAD, SIDEWALK, VERGE, YARD, sidewalk

USGS = json.loads((Path(__file__).parent / "fixtures" / "lidar_reference.json").read_text())["heights"]


@pytest.fixture(scope="module")
def g():
    return ground.build()  # one build serves every test here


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
    assert g.M[g.S == ROAD].mean() > 0.8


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


@pytest.mark.network
def test_manifest(g):
    for kind in ("elevation", "curb_height", "sidewalk", "ramps"):
        assert {"source", "measured", "estimated", "error"} <= set(g.manifest[kind])
    assert g.manifest["curb_height"]["measured"] + g.manifest["curb_height"]["estimated"] == 28
    assert {"road", "sidewalk", "verge"} == set(g.manifest["elevation"]["error"])
    assert all({"points", "median", "p95", "worst"} <= set(e) for e in g.manifest["elevation"]["error"].values())
    for row in g.manifest["street_slope"]["segments"]:
        assert row["city"] is None or abs(row["ground"] - row["city"]) <= 4 or row["note"]
