import re
from types import SimpleNamespace

import numpy as np
import pytest
import shapely
from scipy.ndimage import binary_dilation, binary_erosion

from seattle import ground, reach, seasons, things

C = ground.CELL


DEPTHS = pytest.mark.parametrize("deep", [0.02, 0.05])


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
    plan = seasons.lay(g, houses, [])
    for seed in range(200):  # a draw with ice on the sidewalk and in the gutter, whatever the case
        plan = seasons.draw(plan, seed)
        w = {c: seasons.make(g, houses, [], "winter", c, plan=plan, roads=0) for c in seasons.CASES}
        if all((s.ice & s.salted).sum() > 30 and (s.ice & ~s.salted).sum() > 30 for s in w.values()):
            return g, houses, plan, w


def test_summer_changes_nothing(made):
    g, houses, *_ = made
    s = seasons.make(g, houses, [], "summer")
    assert (s.top == g.H).all() and (s.ride == g.H).all() and (s.grip == np.float32(0.8)).all() and not s.drag.any()
    assert not s.salted.any() and not s.ice.any()
    assert all(a.dtype == np.float32 for a in (s.top, s.ride, s.grip, s.drag))


@DEPTHS
def test_snow_is_as_deep_as_asked_on_open_flat(made, deep):
    g, houses, plan, _ = made
    flat = (g.S == ground.YARD) | (g.S == ground.VERGE)
    s = seasons.make(g, houses, [], "winter", plan=plan, depth=deep)
    assert np.median(depth(g, s)[flat]) == pytest.approx(deep, abs=0.001)


def test_two_centimetres_unless_told_otherwise(made):
    g, _, _, w = made
    assert seasons.DEPTH == 0.02 and np.median(depth(g, w["normal"])[g.S == ground.YARD]) == pytest.approx(0.02, abs=0.001)


@DEPTHS
def test_no_snow_under_a_roof_but_on_open_ground_between_walls(deep):
    g, houses = street(houses=1)
    houses[0].levels = SimpleNamespace(open=np.array([[True, False]]), cell=12.0, x0=0.0, z0=12.0)
    d = depth(g, seasons.make(g, houses, [], "winter", depth=deep))
    row = abs(g.z - 19).argmin()
    assert d[row, abs(g.x - 5).argmin()] == pytest.approx(deep, abs=0.002) and d[row, abs(g.x - 18).argmin()] == 0


@DEPTHS
def test_snow_hides_curbs_and_is_deeper_in_the_gutter(made, deep):
    g, houses, plan, _ = made
    s = seasons.make(g, houses, [], "winter", plan=plan, depth=deep, roads=0)
    k = abs(g.z - 8).argmin()
    step = lambda a: np.ptp(a[k - 4:k + 5, 100])
    assert step(s.top) < step(g.H) - 0.4 * deep  # deeper snow hides more
    assert np.median(depth(g, s)[k - 4:k - 1]) > 1.1 * deep


@DEPTHS
def test_snow_is_thinner_under_evergreens_only(deep):
    g, houses = street()
    d = depth(g, seasons.make(g, houses, [tree(6, 14, True), tree(18, 14, False)], "winter", depth=deep))
    at = lambda x: d[abs(g.z - 13).argmin(), abs(g.x - x).argmin()]
    assert at(6) == pytest.approx(deep * (1 - seasons.UNDER_EVERGREEN), abs=0.001) and at(18) == pytest.approx(deep, abs=0.001)


def test_no_snow_at_depth_zero(made):
    g, houses, plan, _ = made
    s = seasons.make(g, houses, [], "winter", plan=plan, depth=0)
    assert (s.top == g.H).all() and not s.drag.any() and set(np.unique(s.surface)) == {seasons.WET, seasons.ICE}


def test_salted_by_whole_front(made):
    g, houses, _, w = made
    owner = np.abs(g.x[:, None] - [h.outline.centroid.x for h in houses]).argmin(1)
    for s in w.values():
        mask = np.where(g.S == ground.SIDEWALK, s.salted, False)
        for k in range(len(houses)):
            strip = mask[(g.S == ground.SIDEWALK) & (owner == k)[None]]
            assert strip.all() or not strip.any()
        assert not s.salted[~walk(g)].any()  # no road is salted here
        assert (depth(g, s)[s.salted] == 0).all() and (depth(g, s)[walk(g) & ~s.salted] > 0.4 * seasons.DEPTH).all()


def test_share_of_fronts_salted(made):
    for case, share in (("low", 0.3), ("normal", 0.5), ("high", 0.75)):
        assert abs(len(made[3][case].fronts) / 8 - share) < 0.1
    g, houses, plan, _ = made
    for share in (0, 1):
        s = seasons.make(g, houses, [], "winter", seed=1, plan=plan, salted=share)
        assert s.salted[g.S == ground.SIDEWALK].all() if share else not s.salted.any()


def test_more_clearing_keeps_what_was_salted(made):
    low, normal, high = (made[3][c].salted for c in seasons.CASES)
    assert (low <= normal).all() and (normal <= high).all()


def test_a_ramp_is_salted_only_with_both_fronts_beside_it():
    g, houses = street(houses=2)
    g.S[(g.z[:, None] > 8 + C) & (g.z[:, None] < 10) & (abs(g.x - 10) < 0.6)] = ground.RAMP
    g.ramps = [SimpleNamespace(id="R", point=(10.0, 8.0), out=(0, 1), run=2.0, width=1.2, slope=0.08)]
    seen = set()
    plan = seasons.lay(g, houses, [])
    for seed in range(12):
        s = seasons.make(g, houses, [], "winter", plan=seasons.draw(plan, seed), salted=0.5)
        assert len(s.fronts) == 1 and not s.salted[g.S == ground.RAMP].any()
        seen.add(tuple(s.fronts))
    assert len(seen) == 2  # the seed decides which front
    assert seasons.make(g, houses, [], "winter", salted=1).salted[g.S == ground.RAMP].all()


def two_streets():
    """Two roads that meet: A along the top, B down the left side, B four times as large."""
    g, houses = street()
    g.S[:, :] = ground.YARD
    g.S[:60], g.S[60:, :160] = ground.ROAD, ground.ROAD
    g.streets = {1: shapely.LineString([(0, 1.5), (24, 1.5)]), 2: shapely.LineString([(4, 3), (4, 24)]), 3: shapely.LineString([(4, 0), (4, 3)])}
    g.manifest = dict(street_names={"1": ("A ST", 0), "2": ("B ST", 0), "3": ("B ST", 0)})
    return g


def test_roads_are_salted_by_whole_street():
    g = two_streets()
    plan = seasons.lay(g, [], [])
    plan = next(p for p in (seasons.draw(plan, k) for k in range(9)) if p.streets[p.road_order[0]] == "B ST")
    for share, streets in ((0, []), (0.1, []), (0.8, ["B ST"]), (1, ["A ST", "B ST"])):
        s = seasons.make(g, [], [], "winter", plan=plan, roads=share)
        assert sorted(s.streets) == streets, share
        road = g.S == ground.ROAD
        assert not s.salted[~road].any()
        for name, spot in (("A ST", (20, 400)), ("B ST", (300, 100))):
            assert s.salted[spot] == (name in streets)
        assert (depth(g, s)[s.salted] == 0).all() and (s.surface[road & ~s.salted] != seasons.WET).all()


def test_arterials_come_first_then_1st_ave():
    g = two_streets()

    def first():
        plan = seasons.lay(g, [], [])
        return {p.streets[p.road_order[0]] for p in (seasons.draw(plan, k) for k in range(6))}
    assert first() == {"A ST", "B ST"}  # chance
    g.manifest["street_names"]["1"] = ("1ST AVE N", 0)
    assert first() == {"1ST AVE N"}
    g.manifest["street_names"]["2"] = ("B ST", 2)
    assert first() == {"B ST"}


@DEPTHS
def test_wheels_sink_in_proportion(made, deep):
    g, houses, plan, _ = made
    s = seasons.make(g, houses, [], "winter", plan=plan, depth=deep, roads=0)
    assert (s.ride <= s.top).all() and (s.ride >= g.H).all()
    assert np.median((s.top - s.ride)[g.S == ground.YARD]) == pytest.approx(0.8 * deep, abs=0.001)
    assert (s.ride == s.top)[s.surface == seasons.PACKED].all()


def test_the_belly_touches_only_in_deep_snow(made):
    g, houses, plan, _ = made
    walks = g.S == ground.YARD
    share = [seasons.make(g, houses, [], "winter", plan=plan, depth=d).belly[walks].mean() for d in (0.02, 0.05, 0.07, 0.08, 0.10)]
    assert share[0] == 0 and share == sorted(share) and share[2] < 0.05 and share[3] > 0.9  # 0.06 m of clearance, wheels 0.8 of the way in
    assert not seasons.make(g, houses, [], "winter", plan=plan, depth=0.02).belly.any()  # also not in gutters


def test_drag_grows_with_the_snow():
    fresh = [[seasons.drag("fresh snow", c, d) for d in (0.02, 0.05, 0.10)] for c in range(3)]
    assert fresh[0] == pytest.approx([0.12, 0.3, 0.6]) and fresh[1] == pytest.approx([0.1, 0.2, 0.4]) and fresh[2] == pytest.approx([0.1, 0.1, 0.2])
    assert all(seasons.drag("packed snow", c, d) == 0.1 for c in range(3) for d in (0.02, 0.1))  # and never less than on packed snow
    assert seasons.drag("salted, wet", 0, 0.1) == 0


def test_grip_and_drag_belong_to_the_surface(made):
    g, _, _, w = made
    for case, s in w.items():
        for name, code in (("salted, wet", seasons.WET), ("fresh snow", seasons.FRESH), ("packed snow", seasons.PACKED), ("ice", seasons.ICE)):
            on = s.surface == code
            assert on.any() and np.allclose(s.grip[on], s.climb[name].grip) and np.allclose(s.drag[on], s.climb[name].drag)
            assert s.climb[name].climb == pytest.approx(s.climb[name].grip - s.climb[name].drag)
        assert (s.surface[s.salted & ~s.ice] == seasons.WET).all()


def test_the_worst_case_has_least_grip_and_most_drag(made):
    g, houses, plan, _ = made
    low, normal, high = (seasons.make(g, houses, [], "winter", c, plan=plan, depth=0.05).climb["fresh snow"] for c in seasons.CASES)
    assert (low.grip, low.drag) == (0.2, 0.3) and (normal.grip, normal.drag) == (0.25, 0.2) and (high.grip, high.drag) == (0.5, 0.1)
    assert low.climb < 0  # stuck on the flat
    assert made[3]["low"].climb["fresh snow"].climb == pytest.approx(0.08) and made[3]["normal"].climb["fresh snow"].climb == pytest.approx(0.15)  # 2 cm


def test_cars_pack_the_middle_of_the_road_only(made):
    g, _, _, w = made
    packed = w["normal"].surface == seasons.PACKED
    assert packed.any() and (g.S[packed] == ground.ROAD).all()
    assert g.z[np.nonzero(packed)[0]].max() < 8 - seasons.PARKED + C
    assert np.allclose(depth(g, w["normal"])[packed], 0.2 * seasons.DEPTH, atol=0.0005)


def test_ice_lies_on_salted_pavement_and_in_gutters_only(made):
    g, _, _, w = made
    gutter = (g.S == ground.ROAD) & binary_dilation(g.S == ground.CURB, iterations=round(seasons.GUTTER / C) + 1)
    for s in w.values():
        assert not (s.ice & ~s.salted & ~gutter).any()
        assert np.allclose(s.grip[s.ice], s.climb["ice"].grip)


def test_ice_is_as_dense_however_much_is_salted(made):
    """2% of what is salted and of gutters, on the average of many draws."""
    g, houses, plan, _ = made
    for share in (0.25, 1):
        ice = salted = 0
        for seed in range(150):
            s = seasons.make(g, houses, [], "winter", plan=seasons.draw(plan, seed), salted=share)
            ice, salted = ice + (s.ice & walk(g)).sum(), salted + (s.salted & walk(g)).sum()
        assert ice / salted == pytest.approx(0.02, abs=0.004), share
    assert not seasons.make(g, houses, [], "winter", plan=plan, ice=False).ice.any()


def test_a_draw_changes_luck_only(made):
    g, houses, plan, _ = made
    other = seasons.draw(plan, 7)
    again = seasons.lay(g, houses, [], seed=7)
    assert (other.order, other.shift, other.road_order) == (again.order, again.shift, again.road_order)
    assert other.order != plan.order and other.shift != plan.shift and sorted(other.order) == sorted(plan.order)
    s = seasons.make(g, houses, [], "winter", plan=plan, salted=0.5)
    assert s.area == pytest.approx(s.salted[walk(g)].mean()) and 0.3 < s.area < 0.7


def test_snow_is_even_again_a_step_away_from_the_curb(made):
    """The foot of the curb gathers snow over some 0.3 m, not farther."""
    g, houses, plan, _ = made
    d = depth(g, seasons.make(g, houses, [], "winter", plan=plan, depth=0.05, roads=0))
    row = lambda z: d[abs(g.z - z).argmin(), 100]
    assert row(7.9) > 0.06 and row(7.55) == pytest.approx(0.05, abs=0.002)


def test_a_ramp_asks_the_fronts_on_its_own_sidewalk():
    """A front across the street is nearer, but its sidewalk is another piece."""
    g, _ = street(houses=1)
    g.S[(g.z >= 5) & (g.z < 6)] = ground.SIDEWALK  # an island in the road, 2 m from the ramp's middle
    g.S[(g.z[:, None] > 8 + C) & (g.z[:, None] < 10) & (abs(g.x - 12) < 0.6)] = ground.RAMP
    g.ramps = [SimpleNamespace(id="R", point=(12.0, 8.0), out=(0, 1), run=1.0, width=1.2, slope=0.08)]
    far = [SimpleNamespace(id=k, outline=shapely.box(x0, 16, x1, 22), levels=SimpleNamespace(open=np.zeros((1, 1), bool), cell=1.0, x0=0.0, z0=0.0))
           for k, x0, x1 in ((1, 0, 14), (2, 22, 24))]  # the second is 6 m along the sidewalk
    near = SimpleNamespace(id=3, outline=shapely.box(10, 1, 14, 2), levels=far[0].levels)
    plan = seasons.lay(g, [*far, near], [])
    assert {plan.fronts[k] for k in plan.needs[-1]} == {1, 2}


def test_a_robot_cannot_see_ice(made):
    """Ice changes neither the surface that sensors see nor what the wheels stand on."""
    g, _, plan, w = made
    s = w["normal"]
    assert (depth(g, s)[s.ice & s.salted] == 0).all()
    hidden = s.ice & ~s.salted
    without = seasons.make(g, made[1], [], "winter", plan=plan, roads=0, ice=False)
    assert hidden.any() and np.array_equal(s.top, without.top) and np.array_equal(s.ride, without.ride)
    assert np.allclose(s.drag[hidden], s.climb["fresh snow"].drag)  # the wheel still pushes snow


def test_same_seed_same_snow(made):
    g, houses, *_ = made
    a, b, c = (seasons.make(g, houses, [], "winter", seed=k) for k in (3, 3, 4))
    assert all(np.array_equal(getattr(a, k), getattr(b, k)) for k in ("top", "ride", "grip", "drag", "salted", "ice"))
    assert not np.array_equal(a.ice, c.ice)


@pytest.mark.parametrize("slope", [0.03, 0.12, 0.30])
def test_slope_of_a_hill_is_found(slope):
    g, houses = street(slope)
    got = seasons.lay(g, houses, []).slope[walk(g)] * seasons.SLOPE_STEP
    assert got.min() >= slope - 0.001 and got.max() <= slope + 2 * seasons.SLOPE_STEP  # rounded up


@pytest.mark.parametrize("slope", [0.0511, 0.0533, 0.101])
def test_slopes_are_rounded_up(slope):
    """Between two steps the steeper one counts, so the robot is never sent up more than its grip allows."""
    g, houses = street(slope)
    got = np.median(seasons.lay(g, houses, []).slope[walk(g)]) * seasons.SLOPE_STEP
    assert slope - 1e-6 <= got < slope + seasons.SLOPE_STEP


def test_more_salt_can_lower_the_high_case(made):
    """Ice is worse than fresh snow there, and lies on sidewalk only where salt was."""
    climb = made[3]["high"].climb
    assert climb["ice"].climb < climb["fresh snow"].climb
    assert made[3]["low"].climb["ice"].climb < 0.06 and made[3]["low"].climb["salted, wet"].climb > made[3]["low"].climb["fresh snow"].climb


@pytest.mark.parametrize("case, most", [(0, 1 / 60), (1, 0.025), (2, 0.05)])
def test_up_to_some_depth_drag_is_that_of_packed_snow(case, most):
    assert seasons.drag("fresh snow", case, 0.005) == seasons.drag("fresh snow", case, most) == 0.1
    assert case == 2 or seasons.drag("fresh snow", case, most + 0.005) > 0.1


def test_a_curb_is_not_a_slope():
    """Pavement beside a step, or road beside a curb, is as flat as it is."""
    g, houses = street()
    g.S[g.S == ground.VERGE] = ground.SIDEWALK  # right behind the curb
    plan = seasons.lay(g, houses, [])
    assert plan.slope[g.S == ground.ROAD].max() == 0 and plan.slope[walk(g)].max() == 0


def test_share_a_robot_can_climb():
    """On a 12% hill under 5 cm: fresh snow of the normal case lets nothing climb, salted wet pavement does, except on ice."""
    g, houses = street(0.12, houses=8)
    s = seasons.make(g, houses, [], "winter", depth=0.05)
    area = walk(g)
    assert s.climb["fresh snow"].share == 0 and s.climb["salted, wet"].share == 1 and s.climb["ice"].share == 0
    assert s.within == pytest.approx((s.salted & ~s.ice).sum() / area.sum())
    flat, houses = street(0.0)
    assert seasons.make(flat, houses, [], "winter").within == 1
    assert seasons.make(flat, houses, [], "winter", "low", depth=0.05).within < 0.4  # snow stops it on the flat


def test_table_agrees_with_make(made):
    g, houses, plan, w = made
    rows = seasons.table(g, plan)
    assert rows != seasons.table(g, plan, 0.05)
    assert len(rows) == 27 and sum(r["normal"] for r in rows) == 1
    for case, s in w.items():
        row = next(r for r in rows if r["grip"] == r["drag"] == r["salted"] == case)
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
    for bad in (dict(name="autumn"), dict(name="winter", case="worst"), dict(name="winter", salted=1.5),
                dict(name="winter", roads=-0.1), dict(name="winter", depth=0.2)):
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
    for name in ("salted, wet", "fresh snow", "packed snow", "ice"):
        assert three(rows[f"Grip, {name}"]) == pytest.approx(seasons.GRIP[name])
        assert three(rows[f"Drag, {name}" + (" of 5 cm" if name == "fresh snow" else "")]) == pytest.approx(seasons.DRAG[name])
    assert number(rows["Grip, dry concrete"]["normal"]) == seasons.GRIP["dry concrete"][1]
    assert three(rows["Fronts salted"]) == pytest.approx(seasons.SALTED)
    for what, value in (("Ice, where water froze again", seasons.ICE_SHARE), ("Snow depth", seasons.DEPTH), ("Wheels sink", seasons.SINK), ("Roads salted", seasons.ROADS),
                        ("Snow under evergreens", seasons.UNDER_EVERGREEN), ("Packed snow depth", 1 - seasons.SINK), ("Belly above the wheels' ground", seasons.BELLY),
                        ("Wheels from the middle", max(max(w) for w in reach.WHEELS)), ("Speed of a run-up", reach.SPEED), ("Longest spot with a run-up", reach.SHORT),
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
    assert np.median(d[away & np.isin(g.S, [ground.VERGE, ground.YARD])]) == pytest.approx(seasons.DEPTH, abs=0.001)
    assert d.min() >= 0 and d.max() <= 2 * seasons.DEPTH + 1e-6 and (d[things.blocked(g, real[0], [])] == 0).all()


@pytest.mark.network
def test_block_fronts(g, real, winter):
    """All or nothing, by an owner found here from the outlines."""
    i, j = np.nonzero(g.S == ground.SIDEWALK)
    i, j = i[::37], j[::37]
    owner = np.array([shapely.distance(shapely.points(g.x[j], g.z[i]), b.outline) for b in real[0]]).argmin(0)
    for case, share in zip(seasons.CASES, seasons.SALTED):
        s = winter[1][case]
        by = [s.salted[i[owner == k], j[owner == k]] for k in np.unique(owner)]
        assert all(c.all() or not c.any() for c in by)
        assert abs(np.mean([c.any() for c in by]) - share) < 0.1


@pytest.mark.network
def test_block_ramps_stay_unsalted_more_often(g, winter):
    for r in g.ramps:
        i, j = np.nonzero(g.S == ground.RAMP)
        far = np.hypot(g.x[j] - r.point[0], g.z[i] - r.point[1])
        own = [k for k in far.argsort()[:200] if far[k] < 3]
        c = winter[1]["normal"].salted[i[own], j[own]]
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


@pytest.mark.network
def test_block_ice(g, winter):
    """Near 2% of where it can lie on one real draw too, and counted there."""
    paved = np.isin(g.S, [ground.SIDEWALK, ground.RAMP])
    share = np.mean([s.ice[s.salted & paved].mean() for s in winter[1].values()])
    assert 0.01 < share < 0.03


@pytest.mark.network
def test_block_roads(g, winter):
    """1st Ave N first. The city marks no street here as an arterial."""
    plan, cases = winter
    assert plan.streets[plan.road_order[0]] == "1ST AVE N" and set(plan.streets) == {"1ST AVE N", "ALOHA ST", "WARD ST", "WARREN AVE N"}
    assert not any(c for _, c in g.manifest["street_names"].values())
    s = cases["normal"]
    road = g.S == ground.ROAD
    assert "1ST AVE N" in s.streets and 0.3 < s.salted[road].mean() < 0.7
