"""Where the robot gets with the grip it has, on made-up ground with a known answer."""
import itertools
from types import SimpleNamespace

import numpy as np
import pytest
import shapely

from seattle import ground, reach, seasons

C = ground.CELL


def strip(rise, across=0.0, length=24.0, wide=2.0):
    """A sidewalk `length` by `wide` m, running east. rise(x) is its height along it; `across` its slope to the side."""
    n = round(length / C)
    x = z = (np.arange(n) + 0.5) * C
    S = np.full((n, n), ground.YARD, np.uint8)
    S[(z >= 10) & (z < 10 + wide)] = ground.SIDEWALK
    H = (rise(x)[None] + across * z[:, None] + 100).astype(np.float32)
    return SimpleNamespace(H=H, S=S, x=x, z=z, ramps=[], curbs=[], walks=[], streets={}, manifest={})


def hill(slope, start=8.0, end=16.0):
    """Flat, then `slope` from start to end, then flat."""
    return lambda x: slope * np.clip(x - start, 0, end - start)


def get(g, patch=None, dry=False, **more):
    """Reach under 5 cm of fresh snow, normal case (grip 0.25, drag 0.2), or on wet pavement; `patch`: cells of ice."""
    plan = seasons.lay(g, [], [])
    s = seasons.make(g, [], [], "winter", plan=plan, depth=0 if dry else 0.05, ice=False)
    if patch is not None:
        s.surface[patch], s.grip[patch] = seasons.ICE, 0.1
    return reach.reach(g, reach.ways(g, plan), s, **more)


@pytest.mark.parametrize("rise, side, holds", [
    (0.049, 0, True), (0.051, 0, False),  # uphill: grip minus drag
    (0, 0.149, True), (0, 0.151, False),  # sideways: the root of grip2 - drag2
    (-0.449, 0, True), (-0.451, 0, False),  # downhill: brakes hold grip plus drag
    (-0.2, 0.24, True), (-0.2, 0.26, False)])
def test_grip_is_shared_between_climbing_and_not_sliding(rise, side, holds):
    assert reach.holds(0.25, 0.2, rise, side) == holds
    assert reach.holds(0.25, 0.2, rise, -side) == holds


def test_flat_ground_is_reached():
    assert get(strip(hill(0))).share > 0.99


def test_a_hill_stops_it_only_when_it_goes_up():
    """9% straight up is over the 5% it climbs. 9% across is under the 15% it can stand sideways."""
    narrow = dict(wide=0.8)  # no room to turn
    assert get(strip(hill(0.09), **narrow)).share == pytest.approx(1 / 3, abs=0.03)  # one flat end; not the hill, not the other end
    assert get(strip(hill(0), across=0.09, **narrow)).share > 0.97
    assert get(strip(hill(0), across=0.17, **narrow)).share < 0.05


def test_with_room_it_zigzags_up():
    """At 18 degrees to the slope 9% rises by 3%, and it holds sideways. 12% is too much even so."""
    assert get(strip(hill(0.09))).share > 0.97
    assert get(strip(hill(0.12))).share == pytest.approx(1 / 3, abs=0.03)


def test_a_place_with_no_way_back_does_not_count():
    """It could brake down 12%, but not come up again."""
    g = strip(hill(0.12, 8, 24))
    got = get(g)
    x = g.x[got.cells[got.reached, 1]]
    assert got.share == pytest.approx(1 / 3, abs=0.03) and x.max() < 9


def test_slope_is_that_of_the_ground_under_the_robot():
    """A 20% stretch of 1.5 m between flats reads as 20%, not as part of a longer mean."""
    g = strip(hill(0.20, 11.0, 12.5))
    plan = seasons.lay(g, [], [])
    k = abs(g.z - 11).argmin(), abs(g.x - 11.75).argmin()
    assert plan.slope[k] * seasons.SLOPE_STEP == pytest.approx(0.20, abs=0.01)


def test_direction_of_a_slope():
    """Uphill to the east and to the south, each on its own."""
    for g, way in ((strip(hill(0.1, 0, 24)), (1, 0)), (strip(hill(0), across=0.1), (0, 1)), (strip(hill(-0.1, 0, 24)), (-1, 0))):
        w = reach.ways(g, seasons.lay(g, [], []))
        mid = np.abs(w.cells - (220, 240)).sum(1).argmin()
        assert w.lean[mid] == pytest.approx(np.multiply(0.1, way), abs=0.004)


def test_slope_on_a_path_that_runs_askew():
    """A diagonal path 0.8 m wide on a plane that rises 10% to the east and 4% to the north."""
    g = strip(hill(0))
    x, z = np.meshgrid(g.x, g.z)
    g.S[:] = np.where(abs(x - z) < 0.4 * np.sqrt(2), ground.SIDEWALK, ground.YARD)
    g.H[:] = 100 + 0.10 * x - 0.04 * z
    plan = seasons.lay(g, [], [])
    w = reach.ways(g, plan)
    inner = (w.cells > 40).all(1) & (w.cells < 440).all(1)
    assert np.allclose(w.lean[inner], (0.10, -0.04), atol=0.004)
    k = tuple(w.cells[inner].T)
    assert np.allclose(plan.slope[k] * seasons.SLOPE_STEP, np.hypot(0.10, 0.04), atol=0.003)


def test_ice_counts_under_the_wheels_that_are_on_it():
    """On 15% of wet pavement (grip 0.6) a patch of 0.3 m all across stops nothing: it is under two wheels of six at a time. A whole band of ice (grip 0.1) does."""
    g = strip(hill(0.15, 0, 24), wide=0.8)
    x, z = g.x[None], g.z[:, None]
    patch = (abs(x - 12) < 0.15) & (z > 0)
    band = (abs(x - 12) < 1.5) & (z > 0)
    assert get(g, dry=True).share > 0.98 and get(g, patch, dry=True).share > 0.98
    assert get(g, band, dry=True).share < 0.55


def test_run_up_carries_it_over_short_steep_spots_only():
    """At 1.5 m/s it has the energy to rise 11 cm. 10% is 5 points too steep: a hill of 1.5 m costs under 8 cm, one of 4 m too much."""
    short, long = strip(hill(0.10, 11, 12.5)), strip(hill(0.10, 10, 14))
    assert get(short).share < 0.6 and get(short, run_up=True).share > 0.97
    assert get(long, run_up=True).share < 0.6
    steep = strip(hill(0.24, 11, 12.5))  # short, but 19 points too steep
    assert get(steep, run_up=True).share < 0.6


def block(slope_of_road=0.0):
    """Two sidewalks along a road that runs east, with a ramp down to it on each side at x = 12."""
    n = round(24 / C)
    x = z = (np.arange(n) + 0.5) * C
    S = np.full((n, n), ground.YARD, np.uint8)
    S[(z > 8) & (z < 16)] = ground.ROAD
    S[((z > 5) & (z < 7)) | ((z > 17) & (z < 19))] = ground.SIDEWALK
    S[(((z >= 7) & (z <= 8)) | ((z >= 16) & (z <= 17)))[:, None] & (abs(x - 12) < 0.6)] = ground.RAMP
    H = np.where((z > 8) & (z < 16), slope_of_road * np.minimum(z - 8, 16 - z), 0)[:, None] + np.full((n, n), 100.0)
    ramps = [ground.Ramp(f"R{k}", (12.0, a), (0, out), 1.2, 0.0, 1.0, 0.0, "") for k, (a, out) in enumerate(((8.0, -1), (16.0, 1)))]
    return SimpleNamespace(H=H.astype(np.float32), S=S, x=x, z=z, ramps=ramps, curbs=[], walks=[], manifest={},
                           streets={1: shapely.LineString([(-5, 12), (29, 12)])})


def test_a_street_is_crossed_where_the_road_lets_it():
    g = block()
    whole = reach.reach(g, reach.ways(g, seasons.lay(g, [], [])), seasons.make(g, [], [], "summer"))
    assert whole.share > 0.97 and len(whole.crossings) == 1
    assert get(g, dry=True).share > 0.97
    glass = np.broadcast_to(abs(g.z[:, None] - 12) < 2, g.S.shape)
    hilly = block(0.08)
    assert get(hilly, dry=True).share > 0.97  # wet road, 8%
    assert get(hilly).share == pytest.approx(0.5, abs=0.03) and not get(hilly).crossings  # snow on the road: it climbs 5%
    assert get(hilly, glass, dry=True).share > 0.97  # ice: grip 0.1 still holds 8%
    assert get(block(0.12), glass, dry=True).share == pytest.approx(0.5, abs=0.03)
    spot = np.broadcast_to(abs(g.z[:, None] - 10) < 0.15, g.S.shape)  # under two wheels of six
    assert get(block(0.12), spot, dry=True).share > 0.97
    assert get(block(0.12), spot, dry=True, worst=True).share == pytest.approx(0.5, abs=0.03)


@pytest.mark.parametrize("tilt", [0.08, -0.08])
def test_a_crossing_must_work_both_ways(tilt):
    """A road that only falls from one side to the other: in snow it gets down 8%, not back up."""
    g = block()
    g.H[:] = (100 + tilt * np.clip(g.z - 8, 0, 8))[:, None]
    assert get(g, dry=True).share > 0.97 and len(get(g, dry=True).crossings) == 1
    assert get(g).share == pytest.approx(0.5, abs=0.03) and not get(g).crossings


@pytest.mark.parametrize("way", [(0.0, 1.0), (1.0, 0.0), (0.6, 0.8)])
def test_where_the_wheels_stand(way):
    """Three pairs, 0.25 m to each side, 0.25 m apart along the way it faces."""
    at, found = np.array([[40, 40]]), set()
    want = {(round(40 + (a * way[0] + b * way[1]) / C), round(40 + (a * way[1] - b * way[0]) / C)) for a in (0.25, 0, -0.25) for b in (0.25, -0.25)}
    for k in itertools.product(range(30, 51), repeat=2):
        grid = np.zeros((81, 81))
        grid[k] = 1
        if reach._under(grid, at, np.array(way))[0]:
            found.add(k)
    assert found == want and len(want) == 6


def test_the_worst_wheel_can_set_the_grip():
    """The patch that six wheels cross together stops a robot whose grip is that of its worst wheel."""
    g = strip(hill(0.15, 0, 24), wide=0.8)
    patch = (abs(g.x[None] - 12) < 0.15) & (g.z[:, None] > 0)
    assert get(g, patch, dry=True).share > 0.98 and get(g, patch, dry=True, worst=True).share < 0.55
    assert get(g, dry=True, worst=True).share > 0.98


def test_settings_of_curbs_and_corners_are_followed():
    """Crossings that need a curb of 9 cm, or a corner without a city ramp, count only if allowed."""
    g = block()
    plan = seasons.lay(g, [], [])
    w, s = reach.ways(g, plan), seasons.make(g, [], [], "summer")
    for change, allowed in ((dict(curb=0.09), dict(climb=0.10)), (dict(mapped=False), dict(any_corner=True))):
        other = w._replace(crossings=[c._replace(**change) for c in w.crossings])
        assert reach.reach(g, other, s).share == pytest.approx(0.5, abs=0.03)
        assert reach.reach(g, other, s, **allowed).share > 0.97


@pytest.mark.network
@pytest.mark.parametrize("climb, any_corner", [(0.08, False), (0.08, True), (0.10, False), (0.10, True)])
def test_summer_reach_is_the_network(g, winter, routes, climb, any_corner):
    """One truth: with dry grip everywhere it is the network that was there already, to the cell."""
    s = seasons.make(g, [], [], "summer", plan=winter[0])
    got = reach.reach(g, routes, s, climb=climb, any_corner=any_corner)
    want = ground.usable_at(g, np.inf, climb, any_corner=any_corner)
    assert got.area == pytest.approx(want.parts[0].area) and got.total == pytest.approx(1870, abs=1)
    assert {tuple(sorted(c)) for c in got.crossings} <= {tuple(sorted(c)) for c in want.crossings}


@pytest.mark.network
def test_winter_reach_is_ordered(g, winter, routes):
    plan, cases = winter
    summer = reach.reach(g, routes, seasons.make(g, [], [], "summer", plan=plan)).share
    low, normal, high = (reach.reach(g, routes, cases[c]).share for c in seasons.CASES)
    assert low <= normal <= high <= summer
    s = cases["normal"]
    bare = reach.reach(g, routes, seasons.make(g, [], [], "winter", plan=plan, ice=False)).share
    assert bare >= normal and reach.reach(g, routes, s, run_up=True).share >= normal


@pytest.mark.network
def test_road_matters_on_the_block(g, winter, routes):
    s = seasons.make(g, [], [], "winter", plan=winter[0])
    s.grip = np.where(g.S == ground.ROAD, 0, s.grip)
    assert not reach.reach(g, routes, s).crossings


@pytest.mark.network
@pytest.mark.parametrize("case", seasons.CASES)
def test_recorded_draws_are_current(g, winter, routes, case):
    """draws.json was made with this ground and these rules."""
    rows = reach.draws()
    assert len(rows["seeds"]) >= 100
    for seed, depth in itertools.product((seasons.SEED, 17, 63) if case == "normal" else (seasons.SEED, 41), ("0.02", "0.05")):
        got = reach.one_draw(g, winter[0], routes, seed, float(depth), case)
        assert got == pytest.approx(rows[case][depth][seed], abs=1e-3), (seed, depth)


def test_the_draw_on_show_is_usual_in_the_normal_case_only():
    assert [reach.usual(c) for c in seasons.CASES] == [False, True, False]
    assert reach.usual("low", 41)  # a draw can be usual there


def test_speed_of_a_run_up():
    """Half of 1.5 m/s squared over 9.81 m/s2."""
    assert reach.RISE == pytest.approx(0.1147, abs=1e-4)
