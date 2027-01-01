"""The illustrative buildings: roofs that follow the grid, windows that fit their walls, and a record that stays as it was."""
import copy
import pickle
from types import SimpleNamespace

import numpy as np
import pytest
import shapely

from seattle import export, fetch, ground, looks, things

BOX = shapely.box(10, 10, 26, 20)


def house(height, outline=BOX, roof="pitched", eave=6.0, ridge=9.0, id=7):
    """A building whose roof grid reads height(x, z) in every cell."""
    x0, z0, x1, z1 = outline.bounds
    nx, nz = int(np.ceil(x1 - x0)), int(np.ceil(z1 - z0))
    X, Z = np.meshgrid(x0 + np.arange(nx) + 0.5, z0 + np.arange(nz) + 0.5)
    h = np.where(shapely.contains_xy(outline, X, Z), height(X, Z), np.nan).astype(float)
    none = np.zeros_like(h, bool)
    return things.Building(id, outline, 50.0, eave, ridge, roof, "measured", 0.0, things.Levels(x0, z0, 1.0, h, none, np.zeros((0, 4)), none))


def gable(x, z):
    return 9 - 0.6 * np.abs(z - 15)


def hip(x, z):
    return 6 + 0.6 * np.minimum(np.minimum(x - 10, 26 - x), np.minimum(z - 10, 20 - z))


def steps(x, z):
    return np.where(x < 18, 9.0, 6.0)


def area(made):
    return sum(shapely.Polygon(made.corners[v]).area for v, _ in made.faces)


@pytest.mark.parametrize("height, planes", [(gable, 2), (hip, 4), (steps, 2), (lambda x, z: 0 * x + 8, 1)])
def test_a_plain_roof_comes_back_as_its_planes(height, planes):
    b = house(height)
    made = looks.roof(b)
    assert len(made.planes) == planes and area(made) == pytest.approx(BOX.area)
    x, z = np.meshgrid(np.arange(10.3, 26, 0.7), np.arange(10.3, 20, 0.7))
    off = np.abs(looks.height_at(made, x, z) - height(x, z))
    assert np.percentile(off, 95) < 0.1 and np.median(off) < 0.02


@pytest.mark.parametrize("line", [15, 15.3])  # on the side of a cell, and through the middle of cells
def test_a_ridge_is_one_straight_line_at_the_right_height(line):
    made = looks.roof(house(lambda x, z: 9 - 0.6 * np.abs(z - line)))
    shared = {v for a, c, q in made.edges[0] if q is not None for v in (a, c)}
    assert np.abs(made.corners[sorted(shared)][:, 1] - line).max() < 0.1
    assert all(made.heights[v, k] == pytest.approx(9, abs=0.06) for v in shared for k in (0, 1))


def test_noise_does_not_bend_a_wall_between_two_levels():
    rng = np.random.default_rng(1)
    made = looks.roof(house(lambda x, z: steps(x, z) + rng.normal(0, 0.05, x.shape), roof="flat"))
    shared = [v for a, c, q in made.edges[0] if q is not None for v in (a, c)]
    assert len(made.planes) == 2 and np.abs(made.corners[shared][:, 0] - 18).max() < 1e-6


def test_every_wall_faces_out_and_stands_on_the_outline():
    walls, upper = looks.runs(looks.roof(house(steps, roof="flat")), None)
    assert sorted(round(r.length, 6) for r in walls) == [10, 10, 16, 16] and len(upper) == 1
    for r in walls:
        assert not BOX.contains(shapely.Point(r.at(r.length / 2, 0.1))) and BOX.contains(shapely.Point(r.at(r.length / 2, -0.1)))
    assert upper[0].out @ (1, 0) == pytest.approx(1) and (upper[0].top(5), upper[0].low(5, None)) == pytest.approx((9, 6))


def cloud(height, spike=None, wide=0.5, up=1.5, rng=None):
    """Roof points, 16 in a square metre, with a spike in the middle."""
    x, z = (v.ravel() for v in np.meshgrid(np.arange(10.1, 26, 0.25), np.arange(10.1, 20, 0.25)))
    y = 50 + height(x, z)
    if spike:
        y = np.where(np.maximum(np.abs(x - spike[0]), np.abs(z - spike[1])) < wide / 2 + 0.01, y + up, y)
    return np.column_stack([x, z, y, np.ones_like(x), np.ones_like(x)])


def test_a_chimney_stands_only_where_points_show_a_narrow_spike():
    b = house(gable)
    made = looks.roof(b)
    assert looks.chimneys(b, made, cloud(gable)) == []
    (x, z, wide, top), = looks.chimneys(b, made, cloud(gable, (15, 13), 0.75))
    assert np.hypot(x - 15, z - 13) < 0.3 and 0.5 < wide < 1.0 and top == pytest.approx(gable(15, 13) + 1.5, abs=0.4)
    assert looks.chimneys(b, made, cloud(gable, (15, 13), 3)) == []  # a tree over the roof
    assert looks.chimneys(b, made, cloud(gable, (15, 13), 0.75, up=6)) == []  # a pole or a branch


@pytest.mark.parametrize("wide, count", [(0.5, 9), (0.9, 5)])  # a round pipe, a square box
def test_what_stands_on_a_flat_roof_ends_at_the_highest_point_seen_and_stays_narrow(wide, count):
    flat = house(lambda x, z: 0 * x + 8, roof="flat", eave=8, ridge=8)
    shape = looks.Shape()
    looks._stack(shape, flat, looks.roof(flat), 15.0, 13.0, wide, 9.2)
    p = np.array(shape.triangles).reshape(-1, 3)
    assert p[:, 1].max() == pytest.approx(59.2) and p[:, 1].min() == pytest.approx(57.9)
    assert np.abs(p[:, [0, 2]] - (15, 13)).max() < wide / 2 + 0.06 and set(shape.materials) <= {looks.METAL, looks.CONCRETE}
    assert len(np.unique(np.round(p[p[:, 1] < 58, 0], 3))) == (5 if count == 9 else 2)


def address(text, x, z):
    return {"attributes": {"MAF_ADDRESS": text}, "geometry": shapely.Point(x, z)}


def test_a_number_goes_only_to_the_building_it_clearly_belongs_to():
    a, b = house(gable), house(gable, shapely.box(28, 10, 40, 20), id=8)
    found = looks.numbers([a, b], [address("115 WARD ST", 15, 15), address("117 WARD ST", 27, 15), address("815A 2ND AVE N", 41, 15),
                                   address("9 WARD ST", 60, 15), address("WARD ST", 12, 12)])
    assert {k: [q[:2] for q in v] for k, v in found.items()} == {7: [("115", "WARD ST")], 8: [("815A", "2ND AVE N")]}


@pytest.fixture
def scene(monkeypatch):
    """One house on a slope with a street to the north and one to the east, and what export makes of it."""
    def make(b, addresses=(), slope=0.05):
        c = (np.arange(800) + 0.5) * 0.05
        X, _ = np.meshgrid(c, c)
        g = SimpleNamespace(H=(50 + slope * (X - 10)).astype(np.float32), S=np.full((800, 800), ground.YARD, np.uint8), x=c, z=c)
        layers = {"addresses": list(addresses), "streets": [
            {"attributes": {"STNAME_ORD": "NORTH ST"}, "geometry": shapely.LineString([(0, 5), (40, 5)])},
            {"attributes": {"STNAME_ORD": "EAST ST"}, "geometry": shapely.LineString([(38, 0), (38, 40)])}]}
        monkeypatch.setattr(fetch, "layer", lambda name: layers[name])
        return g, looks.export(export.Block(g, [b], [], np.zeros((0, 5))))
    return make


def test_the_door_faces_the_street_of_the_address_and_carries_its_number(scene):
    _, (facts, arrays) = scene(house(gable), [address("12 EAST ST", 15, 15)])
    (x, y, z, nx, nz, *_), = arrays["doors"]
    assert (x, nx, nz) == pytest.approx((26, 1, 0)) and facts["buildings"][0]["numbers"][0][0] == "12"
    assert y == pytest.approx(50.8 + 0.14, abs=0.08)
    _, (facts, arrays) = scene(house(gable))  # without an address the nearest street decides, and there is no number
    assert arrays["doors"][0, 3:5] == pytest.approx((0, -1)) and facts["buildings"][0]["numbers"] == []
    _, (facts, _) = scene(house(gable), [address("12 EAST ST", 15, 15), address("14 EAST ST", 15, 15)])
    assert facts["buildings"][0]["numbers"] == []  # two at one place: neither is shown


def check_windows(arrays, houses, g):
    """Every window lies on its wall, over the ground, under the roof, apart from the others. Returns how many were checked."""
    spots = arrays["windows"]
    for n, b in enumerate(houses):
        roofs = [looks.roof(b, p) for p in looks.pieces(b, shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1]))]
        own = spots[spots[:, 8] == n]
        assert roofs or not len(own)
        for x, y, z, nx, nz, w, h, *_ in own:
            side = np.array([nz, -nx]) * w / 2
            outer = b.outline.boundary.distance(shapely.Point(x, z)) < 0.06  # else it stands over a lower roof, where the ground is not drawn
            for end in (-1, 1):
                p = np.array([x, z]) + end * side
                behind = p - 0.15 * np.array([nx, nz])
                i, j = np.abs(g.z - p[1] - 0.1 * nz).argmin(), np.abs(g.x - p[0] - 0.1 * nx).argmin()  # the ground under a building is not drawn
                assert not outer or y > g.H[i, j] + 0.3, (b.id, x, z)
                roof = [float(looks.height_at(made, np.array(behind[0]), np.array(behind[1]))) for made in roofs]
                assert any(b.base + r > y + h for r in roof if not np.isnan(r)), (b.id, x, z)
        for k, a in enumerate(own):
            same = own[k + 1:][(np.abs(own[k + 1:, 3:5] - a[3:5]) < 1e-3).all(1)]
            d = same[:, [0, 2]] - a[[0, 2]]
            along, away = np.abs(d @ (a[4], -a[3])), np.abs(d @ a[3:5])
            clash = (along < (same[:, 5] + a[5]) / 2) & (away < 0.3) & (same[:, 1] < a[1] + a[6]) & (a[1] < same[:, 1] + same[:, 6])
            assert not clash.any(), b.id
    return len(spots)


def test_windows_stand_in_rows_by_storey_and_fit_their_walls(scene):
    b = house(lambda x, z: 0 * x + 9.4, roof="flat", eave=9.4, ridge=9.4)
    g, (facts, arrays) = scene(b)
    assert facts["buildings"][0]["storeys"] == 3 and check_windows(arrays, [b], g) > 20
    wide = arrays["windows"][arrays["windows"][:, 5] > 0.9]
    rows = np.unique(np.round(wide[:, 1], 3))
    assert len(rows) == 3 and np.diff(rows) == pytest.approx([3, 3], abs=0.01)


def test_the_same_building_always_looks_the_same_and_its_record_is_not_touched(scene):
    b = house(hip)
    before = pickle.dumps(copy.deepcopy(b))
    _, (facts, one) = scene(b)
    _, (again, two) = scene(b)
    assert facts == again and all((one[k] == two[k]).all() for k in one) and pickle.dumps(copy.deepcopy(b)) == before


def test_eaves_reach_a_little_over_the_walls_and_nothing_else_does(scene):
    _, (facts, a) = scene(house(hip))
    p = a["corners"].reshape(-1, 3) * facts["size"] + facts["low"]
    out = shapely.distance(BOX, shapely.points(p[:, [0, 2]]))
    high = p[:, 1] > 55
    assert out[high].max() == pytest.approx(looks.EAVE * 2**0.5, abs=0.01) and 54.9 < p[high & (out > 0.1), 1].min()


def test_the_page_is_told_what_is_made_up(scene):
    _, (facts, _) = scene(house(gable))
    told = {i: (title, text) for i, title, text in looks.limits(facts)}
    assert told["looks"][0] == "Windows, doors, colours and wall materials are illustrative, not measured"
    assert "estimated from height" in told["storeys"][0]


@pytest.fixture(scope="module")
def block(g, real):
    houses, _, points = real
    return sorted(houses, key=lambda b: b.id), looks.export(export.Block(g, houses, [], points))


@pytest.mark.network
def test_both_settings_report_the_same_buildings(g, real, block):
    houses, (facts, _) = block
    assert [(b.id, b.base, b.eave, b.ridge) for b in houses] == [(h["id"], h["base"], h["eave"], h["ridge"]) for h in facts["buildings"]]
    box = shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1])
    for b in houses:
        drawn = sum(area(looks.roof(b, p)) for p in looks.pieces(b, box))
        open_ground = export.tidy(b.levels)[1].sum()
        assert abs(drawn - b.outline.intersection(box).area) < (1 if drawn == 0 else 0.01) + 1.5 * open_ground, b.id


@pytest.mark.network
def test_the_drawn_roofs_stay_close_to_the_laser_grid(g, real, block):
    houses, (facts, _) = block
    assert facts["roof"]["cells"] > 5000 and facts["roof"]["median"] < 0.10 and facts["roof"]["p95"] < 1.0 and facts["roof"]["within_half"] > 0.9
    whole = [b for b in houses if shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1]).contains(b.outline)]
    middles = [np.median(np.abs(looks.roof_error(b, looks.roof(b)))) for b in whole]
    assert len(whole) > 15 and max(middles) < 0.25


@pytest.mark.network
def test_windows_and_doors_of_the_block_fit_their_walls(g, block):
    houses, (facts, arrays) = block
    assert check_windows(arrays, houses, g) > 1000
    for x, y, z, nx, nz, _, h, n in arrays["doors"]:
        b = houses[int(n)]
        assert b.outline.boundary.distance(shapely.Point(x, z)) < 0.06
        i, j = np.abs(g.z - z - nz).argmin(), np.abs(g.x - x - nx).argmin()
        assert -0.05 < y - g.H[i, j] < 1.2, b.id


@pytest.mark.network
def test_house_numbers_are_the_citys(block):
    _, (facts, _) = block
    known = {(f["attributes"]["MAF_ADDRESS"].split()[0]) for f in fetch.layer("addresses")}
    shown = [q[0] for h in facts["buildings"] for q in h["numbers"]]
    assert len(shown) > 15 and set(shown) <= known
    row = next(h for h in facts["buildings"] if h["id"] == 102414)
    assert {"817", "819", "821", "823", "825", "827"} <= {q[0] for q in row["numbers"]}
