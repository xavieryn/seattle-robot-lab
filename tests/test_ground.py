import json
from pathlib import Path

import numpy as np
import pytest
import shapely
from scipy.ndimage import median_filter

from seattle import fetch, frame, ground
from seattle.ground import BUILDING, CURB, RAMP, ROAD, SIDEWALK, YARD, sidewalk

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
def test_curb_is_a_clean_step(g):
    seen = 0
    for curb in g.curbs:
        if curb.source != "measured":
            continue  # beside a bank the reading also holds 0.2 m of bank
        road, walk = across(g, curb, 0.1)
        if len(road) >= 10:
            seen += 1
            step = np.median(g.H[at(g, walk)] - g.H[at(g, road)])
            assert abs(step - curb.height) < 0.02, (curb.street_id, curb.side)
    assert seen >= 8


@pytest.mark.network
def test_ramp_has_no_step(g):
    assert len(g.ramps) >= 8
    for r in g.ramps:
        t = np.arange(-0.5, r.run + 0.3, 0.05)[:, None]
        cells = at(g, np.array(r.point) + t * np.array(r.out))
        h = g.H[cells][~np.isin(g.S[cells], [YARD, BUILDING])]  # not the wall of a yard behind the sidewalk
        assert len(h) * 0.05 > r.run
        assert np.abs(h[2:] - h[:-2]).max() < 0.03, r.id  # 0.10 m apart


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
def test_walls_are_few_and_real(g):
    # Ward Upper St: raw points go from 94.9 m to 98.5 m within a metre at (164.9, 8.9).
    assert 0 < g.manifest["walls"]["area_m2"] < 30
    assert (g.S[at(g, [[165.0, y] for y in np.arange(8.2, 9.4, 0.05)])] == YARD).any()


@pytest.mark.network
def test_manifest(g):
    for kind in ("elevation", "curb_height", "sidewalk", "ramps"):
        assert {"source", "measured", "estimated", "error"} <= set(g.manifest[kind])
    assert g.manifest["curb_height"]["measured"] + g.manifest["curb_height"]["estimated"] == 28
    for row in g.manifest["street_slope"]["segments"]:
        assert row["city"] is None or abs(row["ground"] - row["city"]) <= 4 or row["note"]
