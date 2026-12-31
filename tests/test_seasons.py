import re
from types import SimpleNamespace

import numpy as np
import pytest
import shapely
from scipy.ndimage import binary_dilation, binary_erosion

from seattle import ground, seasons, things

C = ground.CELL


def street(slope=0.0, n=480, houses=4):
    """A 24 m square: road, 15 cm curb at z = 8, verge, sidewalk from z = 10 to 12, yard, and houses behind it. Uphill to the east."""
    x = z = (np.arange(n) + 0.5) * C
    S = np.full((n, n), ground.YARD, np.uint8)
    S[z < 8] = ground.ROAD
    S[(z >= 8) & (z < 8 + C)] = ground.CURB
    S[(z > 8 + C) & (z < 10)] = ground.VERGE
    S[(z >= 10) & (z < 12)] = ground.SIDEWALK
    H = np.where(z >= 8, 0.15, 0.0)[:, None] + slope * x[None] + 100
    wide = 24 / houses
    made = []
    for k in range(houses):
        shape = shapely.box(k * wide + 0.5, 16, (k + 1) * wide - 0.5, 22)
        S[(z[:, None] > 16) & (z[:, None] < 22) & (x > k * wide + 0.5) & (x < (k + 1) * wide - 0.5)] = ground.BUILDING
        levels = SimpleNamespace(open=np.zeros((1, 1), bool), cell=1.0, x0=0.0, z0=0.0)
        made.append(SimpleNamespace(id=k + 1, outline=shape, levels=levels))
    g = SimpleNamespace(H=H.astype(np.float32), S=S, Q=np.ones_like(S), x=x, z=z, ramps=[], curbs=[], walks=[], streets={}, manifest={})
    return g, made


def tree(x, z, evergreen, crown=4.0):
    return SimpleNamespace(x=x, z=z, crown_m=crown, evergreen=evergreen, trunk_m=0.3, doubtful=False)


depth = lambda g, s: s.top - g.H
walk = lambda g: np.isin(g.S, [ground.SIDEWALK, ground.RAMP])


@pytest.fixture(scope="module")
def made():
    g, houses = street(houses=8)
    plan = seasons.lay(g, houses, [], seed=1)
    return g, houses, plan, {c: seasons.make(g, houses, [], "winter", c, seed=1, plan=plan) for c in seasons.CASES}


def test_summer_changes_nothing(made):
    g, houses, *_ = made
    s = seasons.make(g, houses, [], "summer")
    assert (s.top == g.H).all() and (s.ride == g.H).all() and (s.grip == np.float32(0.8)).all() and not s.drag.any()
    assert not s.cleared.any() and not s.ice.any()
    assert all(a.dtype == np.float32 for a in (s.top, s.ride, s.grip, s.drag))


def test_snow_is_5_cm_on_open_flat(made):
    g, _, _, w = made
    flat = (g.S == ground.YARD) | (g.S == ground.VERGE)
    assert np.median(depth(g, w["normal"])[flat]) == pytest.approx(0.05, abs=0.001)


def test_no_snow_under_a_roof_but_on_open_ground_between_walls():
    g, houses = street(houses=1)
    houses[0].levels = SimpleNamespace(open=np.array([[True, False]]), cell=12.0, x0=0.0, z0=12.0)
    d = depth(g, seasons.make(g, houses, [], "winter"))
    row = abs(g.z - 19).argmin()
    assert d[row, abs(g.x - 5).argmin()] == pytest.approx(0.05, abs=0.002) and d[row, abs(g.x - 18).argmin()] == 0


def test_snow_hides_curbs_and_is_deeper_in_the_gutter(made):
    g, _, _, w = made
    top, k = w["normal"].top, abs(g.z - 8).argmin()
    step = lambda a: np.ptp(a[k - 4:k + 5, 100])
    assert step(top) < step(g.H) - 0.02
    assert np.median(depth(g, w["normal"])[k - 4:k - 1]) > 0.055


def test_snow_is_thinner_under_evergreens_only():
    g, houses = street()
    d = depth(g, seasons.make(g, houses, [tree(6, 14, True), tree(18, 14, False)], "winter"))
    at = lambda x: d[abs(g.z - 13).argmin(), abs(g.x - x).argmin()]
    assert at(6) == pytest.approx(0.05 * (1 - seasons.UNDER_EVERGREEN), abs=0.002) and at(18) == pytest.approx(0.05, abs=0.002)


def test_cleared_by_whole_front(made):
    g, houses, _, w = made
    owner = np.abs(g.x[:, None] - [h.outline.centroid.x for h in houses]).argmin(1)
    for s in w.values():
        mask = np.where(g.S == ground.SIDEWALK, s.cleared, False)
        for k in range(len(houses)):
            strip = mask[(g.S == ground.SIDEWALK) & (owner == k)[None]]
            assert strip.all() or not strip.any()
        assert not s.cleared[~walk(g)].any()
        assert (depth(g, s)[s.cleared] == 0).all() and (depth(g, s)[walk(g) & ~s.cleared] > 0.02).all()


def test_share_of_fronts_cleared(made):
    for case, share in (("low", 0.3), ("normal", 0.5), ("high", 0.75)):
        assert abs(len(made[3][case].fronts) / 8 - share) < 0.1
    g, houses, plan, _ = made
    for share in (0, 1):
        s = seasons.make(g, houses, [], "winter", seed=1, plan=plan, cleared=share)
        assert s.cleared[g.S == ground.SIDEWALK].all() if share else not s.cleared.any()


def test_more_clearing_keeps_what_was_cleared(made):
    low, normal, high = (made[3][c].cleared for c in seasons.CASES)
    assert (low <= normal).all() and (normal <= high).all()


def test_a_ramp_is_cleared_only_with_both_fronts_beside_it():
    g, houses = street(houses=2)
    g.S[(g.z[:, None] > 8 + C) & (g.z[:, None] < 10) & (abs(g.x - 10) < 0.6)] = ground.RAMP
    g.ramps = [SimpleNamespace(id="R", point=(10.0, 8.0), out=(0, 1), run=2.0, width=1.2, slope=0.08)]
    seen = set()
    for seed in range(12):
        s = seasons.make(g, houses, [], "winter", seed=seed, cleared=0.5)
        assert len(s.fronts) == 1 and not s.cleared[g.S == ground.RAMP].any()
        seen.add(tuple(s.fronts))
    assert len(seen) == 2  # the seed decides which front
    assert seasons.make(g, houses, [], "winter", cleared=1).cleared[g.S == ground.RAMP].all()


def test_wheels_sink(made):
    g, _, _, w = made
    for s in w.values():
        assert (s.ride <= s.top).all() and (s.ride >= g.H).all()
    s = w["normal"]
    yard = g.S == ground.YARD
    assert np.median((s.top - s.ride)[yard]) == pytest.approx(0.04, abs=0.001)  # 4 of 5 cm
    assert (s.ride == s.top)[s.surface == seasons.PACKED].all()


def test_grip_and_drag_belong_to_the_surface(made):
    g, _, _, w = made
    for case, s in w.items():
        for name, code in (("cleared, wet", seasons.WET), ("fresh snow", seasons.FRESH), ("packed snow", seasons.PACKED), ("ice", seasons.ICE)):
            on = s.surface == code
            assert on.any() and np.allclose(s.grip[on], s.climb[name].grip) and np.allclose(s.drag[on], s.climb[name].drag)
            assert s.climb[name].climb == pytest.approx(s.climb[name].grip - s.climb[name].drag)
        assert (s.surface[s.cleared & ~s.ice] == seasons.WET).all()


def test_the_worst_case_has_least_grip_and_most_drag(made):
    low, normal, high = (made[3][c].climb["fresh snow"] for c in seasons.CASES)
    assert (low.grip, low.drag) == (0.2, 0.3) and (normal.grip, normal.drag) == (0.25, 0.2) and (high.grip, high.drag) == (0.5, 0.1)
    assert low.climb < 0  # stuck on the flat


def test_cars_pack_the_middle_of_the_road_only(made):
    g, _, _, w = made
    packed = w["normal"].surface == seasons.PACKED
    assert packed.any() and (g.S[packed] == ground.ROAD).all()
    assert g.z[np.nonzero(packed)[0]].max() < 8 - seasons.PARKED + C
    assert np.allclose(depth(g, w["normal"])[packed], 0.01, atol=0.001)


def test_ice_lies_on_cleared_pavement_and_in_gutters_only(made):
    g, _, _, w = made
    gutter = (g.S == ground.ROAD) & binary_dilation(g.S == ground.CURB, iterations=round(seasons.GUTTER / C) + 1)
    paved = walk(g) | gutter
    for s in w.values():
        assert not (s.ice & ~s.cleared & ~gutter).any()
        assert s.ice.sum() / paved.sum() == pytest.approx(0.02, abs=0.004)
        assert np.allclose(s.grip[s.ice], s.climb["ice"].grip)


def test_a_robot_cannot_see_ice(made):
    """Ice changes neither the surface that sensors see nor what the wheels stand on."""
    g, _, plan, w = made
    s = w["normal"]
    assert (depth(g, s)[s.ice & s.cleared] == 0).all()
    hidden = s.ice & ~s.cleared
    ring = binary_dilation(hidden, iterations=2) & ~s.ice & (g.S == ground.ROAD)
    assert hidden.any() and abs(np.median(depth(g, s)[hidden]) - np.median(depth(g, s)[ring])) < 0.01
    assert np.allclose(s.drag[hidden], s.climb["fresh snow"].drag)  # the wheel still pushes snow


def test_same_seed_same_snow(made):
    g, houses, *_ = made
    a, b, c = (seasons.make(g, houses, [], "winter", seed=k) for k in (3, 3, 4))
    assert all(np.array_equal(getattr(a, k), getattr(b, k)) for k in ("top", "ride", "grip", "drag", "cleared", "ice"))
    assert not np.array_equal(a.ice, c.ice)


@pytest.mark.parametrize("slope", [0.03, 0.12, 0.30])
def test_slope_of_a_hill_is_found(slope):
    g, houses = street(slope)
    got = seasons.lay(g, houses, []).slope[walk(g)] * seasons.SLOPE_STEP
    assert got.min() >= slope - 0.001 and got.max() <= slope + 2 * seasons.SLOPE_STEP  # rounded up


def test_a_curb_is_not_a_slope():
    """Pavement beside a step, or road beside a curb, is as flat as it is."""
    g, houses = street()
    g.S[g.S == ground.VERGE] = ground.SIDEWALK  # right behind the curb
    plan = seasons.lay(g, houses, [])
    assert plan.slope[g.S == ground.ROAD].max() == 0 and plan.slope[walk(g)].max() == 0


def test_share_a_robot_can_climb():
    """On a 12% hill: fresh snow of the normal case lets nothing climb, cleared wet pavement does, except on ice."""
    g, houses = street(0.12, houses=8)
    s = seasons.make(g, houses, [], "winter")
    area = walk(g)
    assert s.climb["fresh snow"].share == 0 and s.climb["cleared, wet"].share == 1 and s.climb["ice"].share == 0
    assert s.within == pytest.approx((s.cleared & ~s.ice).sum() / area.sum())
    flat, houses = street(0.0)
    assert seasons.make(flat, houses, [], "winter").within == 1
    assert seasons.make(flat, houses, [], "winter", "low").within < 0.4  # snow stops it on the flat


def test_table_agrees_with_make(made):
    g, houses, plan, w = made
    rows = seasons.table(g, plan)
    assert len(rows) == 27 and sum(r["normal"] for r in rows) == 1
    for case, s in w.items():
        row = next(r for r in rows if r["grip"] == r["drag"] == r["cleared"] == case)
        assert row["within"] == pytest.approx(s.within) and row["climb"] == pytest.approx(s.climb["fresh snow"].climb)


def test_steep_roofs_hold_no_snow():
    roof = lambda rise: np.broadcast_to(rise * np.arange(6.0), (4, 6))
    assert seasons.holds_snow(roof(0)).all() and seasons.holds_snow(roof(0.9)).all()
    assert not seasons.holds_snow(roof(1.1))[:, 1:-1].any()
    assert seasons.holds_snow(np.where(np.arange(6) > 2, 9.0, 3.0) * np.ones((4, 1))).all()  # a flat roof beside a higher one
    both = 0.8 * np.arange(6.0)[None] + 0.8 * np.arange(6.0)[:, None]  # 0.8 each way is 1.13 downhill
    assert not seasons.holds_snow(both)[1:-1, 1:-1].any()


def test_unknown_names_are_refused(made):
    g, houses, *_ = made
    for bad in (dict(name="autumn"), dict(name="winter", case="worst"), dict(name="winter", cleared=1.5)):
        with pytest.raises(ValueError):
            seasons.make(g, houses, [], **bad)


# The list of assumptions

def test_every_assumption_has_a_source_or_is_called_a_guess():
    groups = seasons.assumptions()
    rows = [r for q in groups for r in q["rows"]]
    assert len(rows) > 12
    for r in rows:
        assert re.search(r"https?://", r["basis"]) or re.search(r"\bguess\b", r["basis"], re.I), r["what"]


def test_the_list_gives_the_values_in_use():
    rows = {r["what"]: r for q in seasons.assumptions() for r in q["rows"]}
    number = lambda t: float(t.rstrip(" %cm")) / (100 if t.endswith(("%", "cm")) else 1)
    three = lambda r: tuple(number(r[c]) for c in ("low", "normal", "high"))
    for name in ("cleared, wet", "fresh snow", "packed snow", "ice"):
        assert three(rows[f"Grip, {name}"]) == pytest.approx(seasons.GRIP[name])
        assert three(rows[f"Drag, {name}"]) == pytest.approx(seasons.DRAG[name])
    assert number(rows["Grip, dry concrete"]["normal"]) == seasons.GRIP["dry concrete"][1]
    assert three(rows["Fronts cleared"]) == pytest.approx(seasons.CLEARED)
    for what, value in (("Ice on pavement", seasons.ICE_SHARE), ("Snow depth", seasons.DEPTH), ("Wheels sink", seasons.SINK * seasons.DEPTH),
                        ("Snow under evergreens", seasons.UNDER_EVERGREEN), ("Packed snow depth", (1 - seasons.SINK) * seasons.DEPTH),
                        ("Gutter width", seasons.GUTTER), ("Lane that cars pack", seasons.PARKED), ("Roofs hold snow up to", seasons.STEEP_ROOF)):
        assert number(rows[what]["normal"]) == pytest.approx(value), what


# The real block

@pytest.mark.network
def test_block_snow(g, real, winter):
    s = winter[1]["normal"]
    d = depth(g, s)
    away = ~binary_dilation(g.S == ground.CURB, iterations=20) & ~things.blocked(g, real[0], [])
    for t in real[1]:
        away[np.hypot(g.x[None] - t.x, g.z[:, None] - t.z) < t.crown_m / 2 + 0.6] = False
    assert np.median(d[away & np.isin(g.S, [ground.VERGE, ground.YARD])]) == pytest.approx(0.05, abs=0.001)
    assert d.min() >= 0 and d.max() < 0.12 and (d[things.blocked(g, real[0], [])] == 0).all()


@pytest.mark.network
def test_block_fronts(g, real, winter):
    """All or nothing, by an owner found here from the outlines."""
    i, j = np.nonzero(g.S == ground.SIDEWALK)
    i, j = i[::37], j[::37]
    owner = np.array([shapely.distance(shapely.points(g.x[j], g.z[i]), b.outline) for b in real[0]]).argmin(0)
    for case, share in zip(seasons.CASES, seasons.CLEARED):
        s = winter[1][case]
        by = [s.cleared[i[owner == k], j[owner == k]] for k in np.unique(owner)]
        assert all(c.all() or not c.any() for c in by)
        assert abs(np.mean([c.any() for c in by]) - share) < 0.1


@pytest.mark.network
def test_block_ramps_stay_uncleared_more_often(g, winter):
    for r in g.ramps:
        i, j = np.nonzero(g.S == ground.RAMP)
        own = np.hypot(g.x[j] - r.point[0], g.z[i] - r.point[1]).argsort()[:200]
        c = winter[1]["normal"].cleared[i[own], j[own]]
        assert c.all() or not c.any(), r.id


@pytest.mark.network
def test_block_slopes(g, winter):
    """Sidewalks are about as steep as the street beside them; the steepest here climbs 22%."""
    slope = winter[0].slope * seasons.SLOPE_STEP
    inner = binary_erosion(g.S == ground.SIDEWALK, iterations=8)
    assert 0.02 < np.median(slope[inner]) < 0.15 and np.percentile(slope[inner], 99) < 0.35


@pytest.mark.network
def test_block_shares(g, winter):
    plan, cases = winter
    low, normal, high = (cases[c].within for c in seasons.CASES)
    assert low < normal < high <= 1
    whole = seasons.connected(g, plan, seasons.make(g, [], [], "summer", plan=plan))
    parts = [seasons.connected(g, plan, cases[c]) for c in seasons.CASES]
    assert whole == pytest.approx(1330 / 1870, abs=0.02)  # as the network without snow
    assert all(p <= min(whole, cases[c].within) + 0.01 for p, c in zip(parts, seasons.CASES))
