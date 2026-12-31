import numpy as np
import pytest
from scipy.special import ndtr
from shapely.geometry import LineString

from seattle import curbs, fetch

LENGTH = 90
BLUR = 0.39  # sigma that spreads the step over 1 m (10 to 90%)


def street(line=((0, 0), (0, -LENGTH)), feet=25, key=7):
    return {"geometry": LineString(line), "attributes": {"COMPKEY": key, "SURFACEWIDTH": feet}}


def block(height=0.15, grade=0.0, edge=3.8, seed=0, noise=0.025, side=None, length=LENGTH):
    """Ground points of a street that runs north from the origin: crown, two curbs, 2.4 points/m2."""
    r = np.random.default_rng(seed)
    n = int(2.4 * 18 * length)
    x, z = r.uniform(-9, 9, n), r.uniform(-length, 0, n)
    d = np.abs(x)
    y = 70 - grade * z - 0.02 * np.minimum(d, edge) + 0.02 * np.maximum(d - edge, 0)
    y += height * ndtr((d - edge) / BLUR) * (1 if side is None else np.sign(x) == side)
    y += r.normal(0, noise, n)
    ground = np.column_stack([x, z, y, np.full(n, 2), np.ones(n)])
    # Class 1: shrubs, car sides and branches, low enough to ruin every fit that uses them.
    other = ground[r.random(n) < 0.6] + [0, 0, 0, -1, 0]
    other[:, 2] += np.where(np.abs(other[:, 0]) < edge, 1, 0.3) * r.uniform(0.1, 1.0, len(other))
    return np.vstack([ground, other])


def add_cars(p, share, seed=0):
    """Parked cars over a share of the kerbside strip: the ground there reads 0.05 to 0.6 m high."""
    r = np.random.default_rng(seed)
    car = (np.mod(p[:, 1], 12) < 12 * share) & (np.abs(np.abs(p[:, 0]) - 2.6) < 0.9) & (p[:, 3] == 2)
    hit = car & (r.random(len(p)) < 0.6)
    p[hit, 2] += r.uniform(0.05, 0.6, hit.sum())
    return p


def right(found):
    return next(c for c in found if c.side == 1)


def one_curb(seed=0, **kw):
    return right(curbs.find([street()], block(seed=seed, **kw)))


def offset(c):
    return np.abs(np.array(c.line.coords)[:, 0]).mean()


SEEDS = range(5)


@pytest.mark.parametrize("seed", SEEDS)
def test_recovers_curb_on_flat(seed):
    c = one_curb(height=0.15, grade=0, seed=seed)
    assert c.source == "measured" and abs(c.height - 0.15) < 0.03


@pytest.mark.parametrize("seed", SEEDS)
def test_recovers_curb_on_hill(seed):
    c = one_curb(height=0.15, grade=0.22, seed=seed)
    assert c.source == "measured" and abs(c.height - 0.15) < 0.03


# Half the city width is 3.81 m, so an edge placed there fails for both.
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("true", [3.0, 5.0])
def test_position(seed, true):
    c = one_curb(edge=true, seed=seed)
    assert c.source == "measured" and abs(offset(c) - true) < 0.3


@pytest.mark.parametrize("seed", SEEDS)
def test_no_step_is_estimated(seed):
    c = one_curb(height=0, seed=seed)
    assert c.source == "estimated" and c.half_gap is None and c.why
    assert 0 <= c.height < 0.05  # its own height, not a guess of 0.15 m


def test_fit_below_the_limit_keeps_its_height_but_never_below_zero():
    for step, low, high in ((0.015, 0, 0.03), (-0.06, 0, 0)):
        c = right(curbs.find([street()], shaped(-0.02, 0.02, step)))
        assert c.source == "estimated" and low <= c.height <= high


def test_side_1_is_right_of_the_line():
    # The street runs north, so right is east (x > 0). Only the east side has a curb.
    found = curbs.find([street()], block(side=1))
    assert {c.side: c.source for c in found} == {1: "measured", -1: "estimated"}
    assert all(np.sign(x) == c.side for c in found for x, _ in c.line.coords)
    turned = curbs.find([street(line=((0, -LENGTH), (0, 0)))], block(side=1))
    assert {c.side: c.source for c in turned} == {-1: "measured", 1: "estimated"}


def test_bent_street():
    # The same block pushed sideways along a curve; the city line follows it.
    p = block()
    bend = lambda z: 4 * np.sin(z / 60)
    p[:, 0] += bend(p[:, 1])
    z = np.linspace(0, -LENGTH, 30)
    c = right(curbs.find([street(line=np.column_stack([bend(z), z]))], p))
    assert c.source == "measured" and abs(c.height - 0.15) < 0.03


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("share", [0.2, 0.4])
def test_parked_cars_do_not_lift_the_road(share, seed):
    c = right(curbs.find([street()], add_cars(block(seed=seed), share, seed)))
    assert c.source == "measured" and abs(c.height - 0.15) < 0.03


def shaped(slope_inside, slope_outside, step=0.0, seed=0):
    """Ground with its own slopes on either side of 3.8 m and perhaps a step there."""
    p = block(height=0, seed=seed)
    p = p[p[:, 3] == 2]
    d = np.abs(p[:, 0])
    p[:, 2] = 70 + slope_inside * np.minimum(d, 3.8) + slope_outside * np.maximum(d - 3.8, 0) + step * (d > 3.8)
    p[:, 2] += np.random.default_rng(seed).normal(0, 0.025, len(p))
    return p


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("inside, outside", [(-0.02, 0.3), (-0.02, 0.6), (0.1, 0.4), (-0.05, -0.3), (-0.08, -0.08)])
def test_banks_and_falling_ground_are_not_curbs(inside, outside, seed):
    assert right(curbs.find([street()], shaped(inside, outside, seed=seed))).source == "estimated"


def test_a_bump_on_a_slope_down_is_not_a_curb():
    # Falls steeply, flattens for a moment, falls on: two lines meet at different heights, nothing rises.
    p = shaped(0, 0)
    d = np.abs(p[:, 0])
    p[:, 2] += np.interp(d, [0, 2, 3.3, 4.3, 9], [0, 0, -0.35, -0.38, -1.8])
    assert right(curbs.find([street()], p)).source == "estimated"


def test_edge_outside_the_search_range_is_not_measured():
    for true in (1.4, 6.3):  # 2.4 and 2.5 m from half the city width
        c = one_curb(edge=true)
        assert c.source == "estimated"
        assert abs(offset(c) - 25 * 0.3048 / 2) < 0.01


def test_coverage():
    assert one_curb().coverage > 0.95
    p = block()
    c = right(curbs.find([street()], p[p[:, 1] > -45]))  # half the street seen: 33 of 66 m
    assert c.coverage == pytest.approx(0.5, abs=0.06)
    c = right(curbs.find([street()], p[p[:, 1] > -36]))
    assert c.coverage < 0.5 and c.source == "estimated" and "coverage" in c.why
    assert c.height == pytest.approx(0.15, abs=0.05)
    walk = (p[:, 0] > 3.8) & (p[:, 1] < -30)  # street seen whole, ground behind the curb mostly hidden
    c = right(curbs.find([street()], p[~walk]))
    assert c.coverage < 0.5 and c.source == "estimated"


def test_an_edge_seen_on_little_of_the_street_does_not_place_the_curb():
    p = block(edge=5.0)
    c = right(curbs.find([street()], p[p[:, 1] > -36]))
    assert c.coverage < 0.5 and abs(offset(c) - 25 * 0.3048 / 2) < 0.01


def test_weak_low_curb_keeps_its_own_height():
    # Measured neighbours make the usual height 0.2 m, which a robot could not climb.
    streets = [street(line=((50 * i, 0), (50 * i, -LENGTH)), key=i) for i in range(4)]
    tall = [block(height=0.2, seed=i) + [50 * i, 0, 0, 0, 0] for i in range(3)]
    weak = []
    for seed in range(8):
        low = block(height=0.05, seed=seed) + [150, 0, 0, 0, 0]
        weak += [c for c in curbs.find(streets, np.vstack([*tall, low]))
                 if c.street_id == 3 and c.why == "no clear step"]
    assert weak and max(c.height for c in weak) < 0.08


def test_half_gap_sees_a_curb_that_changes():
    p = block()
    p[(p[:, 1] < -LENGTH / 2) & (np.abs(p[:, 0]) > 3.8), 2] += 0.1
    assert right(curbs.find([street()], p)).half_gap == pytest.approx(0.1, abs=0.04)
    assert one_curb().half_gap < 0.04


def test_estimates():
    empty = np.zeros((0, 5))
    # Fewer than 3 measured: 0.15 m. City width 0 means unknown, not a street without width.
    found = curbs.find([street(feet=0)], empty)
    assert [c.height for c in found] == [0.15, 0.15] and offset(found[0]) > 2.5
    # Three or more: their median.
    far = [street(line=((50 * i, 0), (50 * i, -LENGTH)), key=i) for i in range(3)]
    p = np.vstack([block(height=h, seed=i) + [50 * i, 0, 0, 0, 0] for i, h in enumerate((0.08, 0.1, 0.12))])
    found = curbs.find(far[:2] + [far[2] | {}] + [street(line=((500, 0), (500, -LENGTH)), key=9)], p)
    measured = [c.height for c in found if c.source == "measured"]
    assert len(measured) == 6
    assert {c.height for c in found if c.street_id == 9} == {np.median(measured)}


def test_curb_stops_at_the_crossing_street():
    crossing = street(line=((-60, 0), (60, 0)), feet=40, key=8)
    found = curbs.find([street(), crossing], block())
    c = next(c for c in found if c.street_id == 7 and c.side == 1)
    assert max(z for _, z in c.line.coords) == pytest.approx(-20 * 0.3048, abs=0.1)


@pytest.fixture(scope="module")
def real():
    streets, points = fetch.layer("streets"), fetch.lidar()
    return streets, points, curbs.find(streets, points)


@pytest.mark.network
def test_real_block(real):
    streets, points, found = real
    assert len({(c.street_id, c.side) for c in found}) == len(found) == 28
    width = {f["attributes"]["COMPKEY"]: f["attributes"]["SURFACEWIDTH"] for f in streets}
    measured = [c for c in found if c.source == "measured"]
    assert len(measured) >= 7  # a quarter: far below any goal, but not nothing
    for c in found:
        assert 0 <= c.height <= 0.30 and c.line.length > 10
        assert (c.source == "measured") == (not c.why)
    for c in measured:
        assert c.coverage >= 0.5
    # Found edges are not simply half the city width.
    line = {f["attributes"]["COMPKEY"]: f["geometry"] for f in streets}
    away = [abs(c.line.interpolate(0.5, normalized=True).distance(line[c.street_id]) - width[c.street_id] * 0.1524)
            for c in measured if width[c.street_id]]
    assert np.median(away) > 0.05


@pytest.mark.network
def test_real_streets_are_seen_whole(real):
    streets, points, _ = real
    x0, z0, x1, z1 = *points[:, :2].min(0), *points[:, :2].max(0)
    for f in streets:
        a, b, c, d = f["geometry"].bounds
        assert x0 < a - 8 and z0 < b - 8 and x1 > c + 8 and z1 > d + 8


@pytest.mark.network
def test_only_ground_points_count(real):
    streets, points, found = real
    assert found == curbs.find(streets, points[points[:, 3] == 2])


def test_stability_of_a_clear_and_of_a_missing_curb(tmp_path):
    streets, cache = [street()], tmp_path / "stability.json"
    clear = curbs.stability(streets, block(height=0.15), cache, workers=1)
    share, low, high = clear[7, 1]
    assert share == 1 and 0.12 < low < high < 0.18
    none = curbs.stability(streets, block(height=0), cache, workers=1)
    assert none[7, 1][0] < 0.5


def test_stability_is_repeatable_and_cached(tmp_path, monkeypatch):
    streets, p, cache = [street()], block(), tmp_path / "stability.json"
    first = curbs.stability(streets, p, cache, workers=1)
    assert curbs.stability(streets, p, tmp_path / "other.json", workers=1) == first
    monkeypatch.setattr(curbs, "_resample", None)  # not called again
    assert curbs.stability(streets, p, cache, workers=1) == first


def test_stability_leaves_labels_alone(tmp_path):
    p = block()
    before = curbs.find([street()], p)
    curbs.stability([street()], p, tmp_path / "s.json", workers=1)
    assert curbs.find([street()], p) == before


def test_no_points_measures_nothing():
    assert {c.source for c in curbs.find([street()], np.zeros((0, 5)))} == {"estimated"}
