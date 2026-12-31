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
    return np.column_stack([x, z, y, np.full(n, 2), np.ones(n)])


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


@pytest.mark.parametrize("seed", SEEDS)
def test_position(seed):
    assert abs(offset(one_curb(edge=3.8, seed=seed)) - 3.8) < 0.3


@pytest.mark.parametrize("seed", SEEDS)
def test_no_step_is_estimated(seed):
    c = one_curb(height=0, seed=seed)
    assert c.source == "estimated" and c.half_gap is None and c.why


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


def test_parked_cars_do_not_lift_the_road():
    p = block()
    car = (np.abs(p[:, 0] - 2.6) < 0.9) & (np.mod(p[:, 1], 24) < 4.5)
    p[car, 2] += 0.6
    assert abs(right(curbs.find([street()], p)).height - 0.15) < 0.05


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


@pytest.mark.network
def test_real_block():
    found = curbs.find(fetch.layer("streets"), fetch.lidar())
    assert len({(c.street_id, c.side) for c in found}) == len(found) == 28
    for c in found:
        assert c.source in ("measured", "estimated") and c.line.length > 10
        assert 0.03 <= c.height <= 0.30
