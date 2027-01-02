import numpy as np
import pytest
import shapely

from seattle import drive, robot, seasons, things
from seattle.drive import Delivery, Map, World, deliveries, run
from seattle.ground import BUILDING, CELL, CURB, RAMP, ROAD, SIDEWALK, VERGE, Ground, Ramp

HIGH, RUN = 0.10, 1.2  # metres, of the curb and of the ramps


def town(slope=0.0, ramps=(50,)):
    """A street from west to east, 70 x 40 m, with a sidewalk and houses on both sides and two ramps at each place in `ramps`."""
    x, z = np.arange(1400) * CELL + CELL / 2, np.arange(800) * CELL + CELL / 2
    X, Z = np.meshgrid(x, z)
    off = np.abs(Z - 20) - 4  # metres from the road's edge
    S = np.select([off < 0, off < .15, off < 3], [ROAD, CURB, SIDEWALK], VERGE)
    H = np.where(off < 0, 0, HIGH) + 50 + slope * X
    made = []
    for at in ramps:
        for side in (-1, 1):
            on = (np.abs(X - at) <= .6) & (off >= 0) & (off < RUN) & (side * (Z - 20) > 0)
            S[on], H[on] = RAMP, (50 + slope * X + HIGH * np.clip(off / RUN, 0, 1))[on]
            made.append(Ramp(f"R{at}{'NS'[side > 0]}", (at, 20 + side * 4.0), (0, side), 1.2, HIGH, RUN, HIGH / RUN, ""))
    for at in range(5, 65, 12):
        for side in (-1, 1):
            S[(np.abs(X - at - 3) < 3) & (off > 5) & (off < 11) & (side * (Z - 20) > 0)] = BUILDING
    return Ground(H.astype(np.float32), S.astype(np.uint8), np.zeros(S.shape, np.uint8), x, z, [], [], made,
                  {1: shapely.LineString([(0, 20), (70, 20)])}, {})


def city(g, blocked=None, change=None, **how):
    """A World of it. `change` may spoil the winter."""
    blocked = g.S == BUILDING if blocked is None else blocked

    def make(name, case, depth, seed):
        season = robot.patch(g.H)
        if name == "winter" and change:
            change(season)
        return season
    return World(g, blocked, make, Map(g, blocked, **how))


@pytest.fixture(scope="module")
def street():
    return town()


@pytest.fixture(scope="module")
def made(street):
    w = city(street)
    return w, deliveries(street, w.blocked, 12, 1, w.map)


def order(start, goal, turn=0.0, world=None):
    line = world.map.route(start, goal) if world else None
    line = [start, goal] if line is None else line
    return Delivery(start, goal, turn, tuple(map(tuple, line)), drive.length(line), 0)


def test_lengths(made):
    assert all(30 <= d.length <= 200 and d.length == pytest.approx(drive.length(d.route), abs=.1) for d in made[1])


def test_crosses_only_at_ramps(street, made):
    w, ds = made
    crossed = 0
    for d in ds:
        line = np.array(shapely.segmentize(shapely.LineString(d.route), .05).coords)
        kinds = drive.ground._look(street, line)
        on_road = np.isin(kinds, [ROAD, CURB])
        crossed += on_road.any()
        assert (np.abs(line[on_road][:, 0] - 50) < .6).all()
        assert np.isin(kinds, [ROAD, CURB, RAMP, SIDEWALK]).all()
    assert 0 < crossed < len(ds)


def test_starts_and_ends_on_the_sidewalk_in_front_of_a_building(street, made):
    homes = np.argwhere(street.S == BUILDING) * CELL
    for d in made[1]:
        for p in (d.start, d.goal):
            assert drive.ground._look(street, np.array([p]))[0] == SIDEWALK
            assert np.hypot(homes[:, 1] - p[0], homes[:, 0] - p[1]).min() < 4
            assert made[0].map.room[int(p[1] / CELL), int(p[0] / CELL)] > drive.ground.ROBOT / 2


def test_same_every_season(street, made):
    again = deliveries(street, made[0].blocked, 12, 1)
    assert again == made[1] != deliveries(street, made[0].blocked, 12, 2)


def test_too_many_deliveries_are_refused(street, made):
    with pytest.raises(ValueError, match="only"):
        deliveries(street, made[0].blocked, 10_000, 1, made[0].map)


def test_arrives_across_the_street(made):
    w, ds = made
    d = next(d for d in ds if (d.start[1] - 20) * (d.goal[1] - 20) < 0)
    r = run(d, "summer", world=w)
    assert r.end == "arrived" and r.slides == 0 and r.slid < .3
    assert np.hypot(*(r.path[-1, :2] - d.goal)) < drive.GOAL
    assert r.path.shape == (round(r.seconds / drive.LOOK), 7) and r.seconds < 20 + 1.5 * d.length
    assert np.allclose(np.linalg.norm(r.path[:, 3:], axis=1), 1, atol=1e-4)
    again = run(d, "summer", world=w)
    assert np.array_equal(again.path, r.path)


def test_no_route_is_not_failure(street):
    walled = (street.S == BUILDING)
    walled[:, 400:404] = True  # a wall across everything
    r = run(order((10, 25.5), (40, 25.5)), "summer", world=city(street, walled))
    assert r.end == "no_route" and r.slides == 0 and len(r.path) == 0


def test_hit(street):
    w = city(street)  # a trunk that the map does not know
    w.blocked = w.blocked.copy()
    w.blocked[505:515, 500:506] = True
    r = run(order((10, 25.5), (40, 25.5)), "summer", world=w)
    assert r.end == "hit" and 24 < r.path[-1, 0] < 25.1


def test_stuck_and_late(street):
    w, d = city(street), order((10, 25.5), (40, 25.5))
    r = run(d, "summer", world=w, act=lambda s: (0, 0))
    assert r.end == "stuck" and r.seconds == pytest.approx(15, abs=.5)
    r = run(d, "summer", world=w, act=lambda s: (.06, 0))
    assert r.end == "late" and r.seconds == pytest.approx(60 + 2 * 30, abs=3)


def test_left_sidewalk(street):
    def south(s):
        off = (-np.pi / 2 - s.turn + np.pi) % (2 * np.pi) - np.pi  # to the north, into the road
        return (1.0 if abs(off) < .2 else 0), np.clip(3 * off, -1.5, 1.5)
    r = run(order((20, 25.5), (55, 25.5), -np.pi / 2), "summer", world=city(street), act=south)
    assert r.end == "left_sidewalk" and r.path[-1, 1] < 24 - .2
    at = run(order((50, 25.5), (15, 25.5), -np.pi / 2), "summer", world=city(street), act=south)
    assert at.end != "left_sidewalk" or at.path[-1, 1] < 16  # over the crossing it may


def test_tipped(street):
    made = city(street, change=lambda s: None)
    season = robot.patch(street.H)
    season.ride[:, 420:] -= np.linspace(0, 1, 1400 - 420, dtype=np.float32) * 60  # a cliff of 50 degrees
    season.grip[:] = 3
    made.make = lambda *a: season
    r = run(order((15, 25.5), (40, 25.5)), "winter", world=made, act=lambda s: (1.0, 0))
    assert r.end == "tipped" and r.lean > 45


def icy(season):
    season.grip[:, 300:420] = .04


def test_slide_alone_continues():
    g = town(slope=-.12)
    w = city(g, change=icy)
    d = order((10, 25.5), (45, 25.5), world=w)
    r = run(d, "winter", world=w, act=drive.Follower(.8))
    assert r.slides >= 1 and r.end == "arrived" and r.slid > .5
    assert run(d, "summer", world=w, act=drive.Follower(.8)).slides == 0


def test_spinning_wheels_are_no_slide():
    assert drive._unasked(0, 0, 1.5) == 0 and drive._unasked(.5, 0, 1.5) == 0
    assert drive._unasked(1.5, 0, 1) == .5 and drive._unasked(-1, 0, .5) == 1.5 and drive._unasked(0, .3, 0) == .3


def test_higher_curbs_leave_the_ramps_drivable(street):
    up = drive.higher(street, .05)
    assert np.array_equal(up.H[street.S == ROAD], street.H[street.S == ROAD])
    assert np.allclose((up.H - street.H)[np.isin(street.S, [CURB, SIDEWALK, VERGE])], .05, atol=1e-4)
    column = up.H[480:510, 1000] - up.H[479, 1000]
    assert column[0] < .01 and column[RAMP == street.S[480:510, 1000]].max() == pytest.approx(.15, abs=.01) and np.diff(column).max() < .02


def test_a_ramp_of_unknown_slope_can_be_closed(street):
    assert len(Map(street, street.S == BUILDING).crossings) == 1
    shut = Map(street, street.S == BUILDING, closed=("R50N",))
    assert not shut.crossings and shut.route((10, 25.5), (10, 14.5)) is None


def test_which_corners_it_may_cross_at(street, monkeypatch):
    """Only where the city has a ramp, unless any corner will do, and never over a curb that is too high."""
    def crossings(curb, mapped, **how):
        ends = [drive.ground.End(f"corner {side}", np.array([30, 20 + side * 3.4]), np.array([30, 20 + side * 5.5]), 1, curb, True, mapped) for side in (-1, 1)]
        monkeypatch.setattr(drive.ground, "_ends", lambda g, on: ends)
        return len(Map(street, street.S == BUILDING, **how).crossings)
    assert crossings(.07, True) == 1 and crossings(.07, False) == 0 and crossings(.07, False, any_corner=True) == 1
    assert crossings(.09, True) == 0 and crossings(.09, True, climb=.1) == 1


@pytest.mark.network
def test_deliveries_on_the_block(g, real, winter):
    g, (houses, plants, _), plan = g, real, winter[0]
    blocked = things.blocked(g, houses, plants)
    w = drive.world(g, houses, plants, plan, blocked)
    ds = deliveries(g, blocked, 100, 1, w.map)
    assert len({(d.start, d.goal) for d in ds}) == 100 and all(30 <= d.length <= 200 for d in ds)
    for d in ds:
        line = np.array(shapely.segmentize(shapely.LineString(d.route), .05).coords)
        i, j = ((line[:, k] - w.map.edge[k]) / CELL for k in (1, 0))
        off = ~np.isin(g.S[i.astype(int), j.astype(int)], [SIDEWALK, RAMP])
        assert w.map.legal[i.astype(int), j.astype(int)][off].all()  # off the sidewalk only on a crossing
        assert not blocked[i.astype(int), j.astype(int)].any()
    assert all(max(c, 0) <= drive.CLIMB for *_, c in w.map.crossings)
    for season, case in (("summer", "normal"), ("winter", "high")):
        r = run(ds[0], season, case, w)
        assert r.end == "arrived" and r.slides == 0
    shallow, deep = w.season("winter"), w.season("winter", depth=.05)
    assert np.quantile(deep.top - g.H, .9) == pytest.approx(.05, abs=.003) and np.quantile(shallow.top - g.H, .9) == pytest.approx(.02, abs=.003)
    assert not np.array_equal(w.season("winter", seed=0).salted, shallow.salted) and w.season("winter") is shallow
    assert np.array_equal(w.season("summer").grip[:1, :1], [[np.float32(seasons.GRIP["dry concrete"][1])]])

