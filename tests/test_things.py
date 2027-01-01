from types import SimpleNamespace

import numpy as np
import pytest
import shapely

from seattle import fetch, frame, ground, things

RNG = np.random.default_rng(0)


@pytest.fixture(autouse=True)
def own_random_numbers(monkeypatch):
    """The same numbers in every test, whatever ran before it on this worker."""
    monkeypatch.setitem(globals(), "RNG", np.random.default_rng(0))


BOX = shapely.box(10, 10, 22, 20)


def land(slope=0.0):
    c = (np.arange(800) + 0.5) * 0.05
    X, _ = np.meshgrid(c, c)
    return SimpleNamespace(H=(50 + slope * X).astype(np.float32), S=np.full((800, 800), ground.YARD, np.uint8), x=c, z=c)


def cover(shape, top, density=12, kind=1, noise=0.03):
    """LiDAR points over a shape at height top(x, z)."""
    # One point at a random place in each small square, as a scanner spreads them: no bare patches by chance.
    x0, z0, x1, z1 = shape.bounds
    step = density**-0.5
    x, z = (v.ravel() for v in np.meshgrid(np.arange(x0, x1, step), np.arange(z0, z1, step)))
    x, z = x + RNG.uniform(0, step, len(x)), z + RNG.uniform(0, step, len(z))
    m = shapely.contains_xy(shape, x, z)
    x, z = x[m], z[m]
    return np.column_stack([x, z, top(x, z) + RNG.normal(0, noise, len(x)), np.full(len(x), kind), np.ones(len(x))])


def one(points, outline=BOX, g=None):
    return things.buildings([{"attributes": {"OBJECTID": 1}, "geometry": outline}], points, g or land())[0]


def box_building(height, tree_over=None):
    p = [cover(BOX, lambda x, z: 50 + 0 * x + height)]
    if tree_over:  # rough canopy over 40% of the roof; half of its pulses still reach the roof
        part = shapely.box(10, 10, 14.8, 20)
        p.append(cover(part, lambda x, z: 50 + RNG.uniform(height + 2, tree_over, len(x)), density=12))
    return one(np.vstack(p))


def gable(eave, ridge):
    return one(cover(BOX, lambda x, z: 50 + ridge - (ridge - eave) * np.abs(z - 15) / 5))


FLOWN = "2021-04-14T00:29:50+00:00"


def tree(DIAM=10, genus="Acer", species="rubrum", points=None, g=None, **more):
    a = {"UNITID": "T", "DIAM": DIAM, "GENUS": genus, "SCIENTIFIC_NAME": f"{genus} {species}", "PLANTED_DATE": None} | more
    return things.trees([{"attributes": a, "geometry": shapely.Point(20, 20)}],
                        np.zeros((0, 5)) if points is None else points, g or land(), FLOWN)[0]


def test_flat_roof_height():
    b = box_building(height=9)
    assert abs(b.eave - 9) < 0.3 and b.roof == "flat" and b.source == "measured"


def test_pitched_roof():
    b = gable(eave=6, ridge=9)
    assert b.roof == "pitched" and abs(b.ridge - 9) < 0.5 and abs(b.eave - 6) < 0.6


def test_overhanging_tree_ignored():
    b = box_building(height=6, tree_over=15)
    assert abs(b.ridge - 6) < 0.5 and b.source == "measured"


def test_penthouse_does_not_lift_a_flat_roof():
    p = cover(BOX, lambda x, z: 59 + 3 * ((x > 14) & (x < 17) & (z > 13) & (z < 16)))
    b = one(p)
    assert b.roof == "flat" and abs(b.eave - 9) < 0.3 and abs(b.ridge - 9) < 0.3


def test_heights_start_at_the_lowest_ground_along_the_wall():
    b = one(cover(BOX, lambda x, z: 60 + 0 * x), g=land(slope=0.2))
    assert abs(b.base - 52) < 0.05 and abs(b.base + b.eave - 60) < 0.3


def test_too_few_points_is_estimated_from_the_others():
    far = shapely.box(28, 28, 36, 36)
    layer = [{"attributes": {"OBJECTID": i}, "geometry": s} for i, s in enumerate((BOX, far))]
    p = cover(BOX, lambda x, z: 58 + 0 * x)
    a, b = things.buildings(layer, p, land())
    assert (a.source, b.source) == ("measured", "estimated") and b.eave == a.eave
    ground_only = cover(far, lambda x, z: 50 + 0 * x, kind=2)
    assert things.buildings(layer, np.vstack([p, ground_only]), land())[1].source == "estimated"


def test_ground_and_low_things_are_not_a_roof():
    assert one(cover(BOX, lambda x, z: 51 + 0 * x)).source == "estimated"  # hedges at 1 m


def test_hedge_on_the_high_side_of_a_slope_is_not_a_roof():
    # Ground rises 3 m along the building; a 1 m hedge covers its upper third, well over the lowest ground.
    roof = cover(shapely.box(10, 10, 17, 20), lambda x, z: 60 + 0 * x)
    hedge = cover(shapely.box(17, 10, 22, 20), lambda x, z: 50 + 0.25 * x + 1)
    b = one(np.vstack([roof, hedge]), g=land(slope=0.25))
    assert abs(b.base + b.eave - 60) < 0.3 and b.spread < 0.5


def test_a_porch_does_not_lower_the_eaves():
    top = lambda x, z: 59 - 3 * np.abs(z - 15) / 5
    porch = lambda x, z: np.where((x < 13) & (z < 12), 53, top(x, z))
    b = one(cover(BOX, porch))
    assert b.roof == "pitched" and abs(b.eave - 6) < 1 and abs(b.ridge - 9) < 0.5


def test_a_wide_deck_is_not_the_eaves():
    b = one(cover(BOX, lambda x, z: np.where(x < 14, 52.5, 59 - 3 * np.abs(z - 15) / 5)))
    assert b.roof == "pitched" and abs(b.eave - 6) < 1


def levels(b):
    """Roof heights above base inside the outline."""
    return b.levels.height[~np.isnan(b.levels.height)]


def test_roof_levels_and_the_wall_between_them():
    b = one(cover(BOX, lambda x, z: np.where(x < 14, 54, 74)))  # a 4 m podium, a 24 m tower
    r = b.levels
    assert r.cell == 1 and r.height.shape == (10, 12) and (r.x0, r.z0) == (10, 10)
    assert np.allclose(r.height[:, :4], 4, atol=0.2) and np.allclose(r.height[:, 4:], 24, atol=0.2)
    assert r.walls.shape == (10, 4)  # one metre of wall per row: x0, z0, x1, z1
    assert np.allclose(r.walls[:, [0, 2]], 14) and np.allclose(np.abs(r.walls[:, 3] - r.walls[:, 1]), 1)
    assert b.eave == b.ridge and b.roof == "flat"  # the single numbers stay


def test_a_sloping_roof_has_no_walls_inside():
    b = gable(eave=6, ridge=9)
    assert len(b.levels.walls) == 0 and levels(b).max() == pytest.approx(9, abs=0.5)


def test_holes_in_the_roof_are_filled_and_marked():
    p = cover(BOX, lambda x, z: 58 + 0 * x)
    p = p[~((p[:, 0] > 14) & (p[:, 0] < 16) & (p[:, 1] > 14) & (p[:, 1] < 16))]
    r = one(p).levels
    used = p[shapely.contains_xy(BOX.buffer(-things.EDGE), p[:, 0], p[:, 1])]
    count = np.histogram2d(used[:, 1], used[:, 0], bins=(np.arange(10, 21), np.arange(10, 23)))[0]
    assert r.filled[4:6, 4:6].all() and (r.filled == (count == 0)).all() and np.allclose(r.height, 8, atol=0.2)


def test_a_low_level_the_survey_calls_ground_is_not_filled_from_the_roof():
    low, high = shapely.box(10, 10, 16, 20), shapely.box(16, 10, 22, 20)
    p = np.vstack([cover(low, lambda x, z: 56 + 0 * x, kind=2), cover(high, lambda x, z: 66 + 0 * x)])
    g = land()
    g.H[200:400, 200:320] = 56  # so the ground grid holds that level too
    r = one(p, g=g).levels
    assert np.allclose(r.height[:, :6], 6, atol=0.2) and np.allclose(r.height[:, 6:], 16, atol=0.2)
    assert not r.filled.any()


def test_levels_ignore_an_overhanging_tree_and_cover_estimated_buildings():
    assert levels(box_building(height=6, tree_over=15)).max() < 7
    b = one(np.zeros((0, 5)))
    assert b.source == "estimated" and b.levels.filled.all() and np.allclose(levels(b), b.eave)


def test_trunk_on_a_road_is_doubtful_and_not_moved():
    g = land()
    g.S[:, :] = ground.ROAD
    g.S[:, 430:] = ground.VERGE  # from x = 21.5
    t = tree(g=g)
    assert (t.x, t.z) == (20, 20) and t.doubtful and t.off_by == pytest.approx(1.5, abs=0.06)
    assert not tree().doubtful and tree().off_by == 0
    assert things.blocked(g, [], [t]).any() and not things.blocked(g, [], [t], doubtful=False).any()


def test_trunk_units():
    assert abs(tree(DIAM=10).trunk_m - 0.254) < 0.001


def test_leaf_habit():
    assert not tree(genus="Prunus", species="serrulata").evergreen


@pytest.mark.parametrize("genus, evergreen", [
    ("Thuja", True), ("Pinus", True), ("Pseudotsuga", True), ("Tsuga", True), ("Cedrus", True), ("Picea", True), ("Abies", True),
    ("Sequoia", True), ("Sequoiadendron", True), ("Chamaecyparis", True), ("Ilex", True), ("Arbutus", True),
    ("Larix", False), ("Metasequoia", False), ("Taxodium", False), ("Ginkgo", False), ("Acer", False), ("Quercus", False)])
def test_evergreen_genera(genus, evergreen):
    assert things.is_evergreen(genus, genus + " sp.") == evergreen


def test_evergreen_cherry():
    assert tree(genus="Prunus", species="laurocerasus").evergreen
    assert tree(genus="Magnolia", species="grandiflora").evergreen
    assert not tree(genus="Magnolia", species="kobus").evergreen
    assert tree(genus="Pinus", species="nigra").evergreen


def crown(height, radius, at=(20, 20)):
    disc = shapely.Point(at).buffer(radius)
    under = cover(shapely.box(8, 8, 32, 32), lambda x, z: 50 + 0 * x, kind=2)
    return np.vstack([cover(disc, lambda x, z: 50 + RNG.uniform(0.5, 1, len(x)) * height, density=16), under])


def test_tree_size_from_lidar():
    t = tree(DIAM=16, points=crown(12, 4))
    assert abs(t.height - 12) < 0.8 and abs(t.crown_m - 8) < 1.6
    assert t.height_from == t.crown_from == "LiDAR" and t.trunk_from == "city"


@pytest.mark.parametrize("wide", (3, 6, 10))
def test_a_lone_crown_reads_its_own_width(wide):
    disc = shapely.Point(20, 20).buffer(wide / 2)
    p = cover(disc, lambda x, z: 50 + RNG.uniform(3, 8, len(x)), density=16)  # nothing else, not even ground
    t = tree(DIAM=16, points=p)
    assert t.crown_from == "LiDAR" and abs(t.crown_m - wide) <= 1


def test_ground_seen_through_a_thin_crown_does_not_shrink_it():
    p = crown(5, 2.5)
    through = cover(shapely.box(8, 8, 32, 32), lambda x, z: 50 + RNG.uniform(0, 0.3, len(x)), density=60)
    t = tree(DIAM=12, points=np.vstack([p, through]))
    assert t.crown_from == "LiDAR" and abs(t.crown_m - 5) <= 1


def test_a_crown_without_an_end_is_not_measured():
    t = tree(DIAM=16, points=crown(8, 14))
    assert t.height_from == "LiDAR" and t.crown_from != "LiDAR" and "limit" in t.crown_note


def test_an_unseen_crown_width_comes_from_trunk_and_height():
    """16 inches and 8 m tall, its crown without an end: the table's width, scaled by how tall it is for its trunk."""
    t = tree(DIAM=16, GENUS="Acer", points=crown(8, 14))
    expected = 1.859 * 16**0.649 * np.clip(t.height / (2.291 * 16**0.644), 0.5, 1.2)
    assert t.crown_from == "trunk and height" and t.crown_m == pytest.approx(expected) or t.crown_from == "at least, LiDAR" and t.crown_m > expected


def test_a_crown_that_runs_into_a_taller_one_is_not_measured():
    tall = cover(shapely.box(22, 8, 34, 32), lambda x, z: 50 + RNG.uniform(6, 14, len(x)), density=16)
    around = cover(shapely.Point(20, 20).buffer(9).difference(shapely.Point(20, 20).buffer(2)),
                   lambda x, z: 50 + RNG.uniform(6, 14, len(x)), density=16)
    t = tree(DIAM=16, points=np.vstack([crown(5, 2), around, tall]))
    assert t.crown_from != "LiDAR" and "neighbour" in t.crown_note


def test_two_listed_trees_do_not_share_one_crown():
    layer = [{"attributes": {"UNITID": k, "DIAM": 16, "GENUS": "Acer", "SCIENTIFIC_NAME": "Acer rubrum"},
              "geometry": shapely.Point(x, 20)} for k, x in (("A", 18), ("B", 22))]
    p = np.vstack([crown(9, 4, at=(18, 20)), crown(9, 4, at=(22, 20))])
    assert all(t.crown_from != "LiDAR" for t in things.trees(layer, p, land(), FLOWN))


def test_a_crown_that_meets_a_neighbour_is_at_least_as_wide_as_seen():
    layer = [{"attributes": {"UNITID": k, "DIAM": 4, "GENUS": "Acer", "SCIENTIFIC_NAME": "Acer rubrum"},
              "geometry": shapely.Point(x, 20)} for k, x in (("A", 15), ("B", 25))]
    p = np.vstack([crown(9, 6, at=(15, 20)), crown(9, 6, at=(25, 20))])
    for t in things.trees(layer, p, land(), FLOWN):  # 25 trunk widths would be 2.5 m
        assert t.crown_from == "at least, LiDAR" and 9 <= t.crown_m <= 11


def test_wires_above_a_tree_are_not_its_top():
    wire = np.column_stack([np.linspace(10, 30, 60), np.full(60, 20.3), np.full(60, 62.0), np.ones(60), np.ones(60)])
    p = np.vstack([crown(4, 2), wire])
    t = tree(DIAM=6, points=p)
    assert t.height_from == "LiDAR" and abs(t.height - 4) < 0.5


def test_a_tall_crown_over_a_shrub_keeps_its_height():
    shrub = cover(shapely.Point(20, 20).buffer(2), lambda x, z: 50 + RNG.uniform(1, 2, len(x)), density=8)
    top = cover(shapely.Point(20, 20).buffer(4), lambda x, z: 50 + RNG.uniform(6, 15, len(x)), density=16)
    assert abs(tree(DIAM=16, points=np.vstack([shrub, top])).height - 15) < 0.8


def test_a_building_beside_a_tree_is_not_its_crown():
    g = land()
    g.S[300:500, 410:700] = ground.BUILDING  # from x = 20.5
    p = np.vstack([crown(5, 2), cover(shapely.box(20.5, 15, 35, 25), lambda x, z: 56.5 + 0 * x)])
    assert abs(tree(DIAM=12, points=p, g=g).height - 5) < 0.6


def test_check_fit_reports_the_miss():
    found = []
    for k in range(12):
        t = tree(DIAM=10)
        found.append(t._replace(trunk_m=0.1 * (k + 1), height=10.0 * (k + 1), height_from="LiDAR"))
    assert np.abs(things.check_fit(found)).max() < 1e-6
    found[5] = found[5]._replace(height=30.0)  # its line says 60
    miss = things.check_fit(found)
    assert miss[5] == pytest.approx(30, abs=1e-6) and len(miss) == 12


def test_a_few_roof_points_are_not_a_measured_roof():
    p = cover(BOX.buffer(-0.5), lambda x, z: 58 + 0 * x, density=0.6)
    assert len(p) > things.ROOF_POINTS and one(p).source == "estimated"


def test_points_at_the_wall_are_left_out():
    rim = BOX.difference(BOX.buffer(-0.4))
    b = one(np.vstack([cover(BOX.buffer(-0.4), lambda x, z: 60 + 0 * x), cover(rim, lambda x, z: 54 + 0 * x, density=40)]))
    assert abs(b.eave - 10) < 0.2 and b.spread < 0.5


def test_ground_beyond_the_grid_comes_from_raw_points():
    out = shapely.box(34, 10, 46, 20)  # the grid ends at x = 40; the ground falls to 45 beyond it
    fall = cover(shapely.box(40, 5, 50, 25), lambda x, z: 45 + 0 * x, kind=2)
    b = one(np.vstack([cover(out, lambda x, z: 60 + 0 * x), fall]), outline=out)
    assert abs(b.base - 45) < 0.2 and abs(b.eave - 15) < 0.3


def yard(floor, door=False):
    """A 12 by 10 m building with a 6 by 4 m hole in the middle whose floor is at `floor`, open to the west with a door."""
    hole = shapely.box(10 if door else 13, 13, 19, 17)
    outside = shapely.box(5, 5, 27, 25).difference(BOX)
    return one(np.vstack([cover(BOX.difference(hole), lambda x, z: 60 + 0 * x), cover(hole, lambda x, z: floor + 0 * x, kind=2),
                          cover(outside, lambda x, z: 50 + 0 * x, kind=2)]))


def test_courtyards():
    free = lambda b: not things.blocked(land(), [b], [])[300, 320]  # x = 16, z = 15
    opened, closed, deck = yard(50, door=True), yard(50), yard(56, door=True)
    assert opened.levels.open[5, 6] and free(opened) and opened.levels.height[5, 6] < 0.2
    assert not closed.levels.open[5, 6] and not free(closed) and closed.levels.height[5, 6] < 0.2
    assert not deck.levels.open[5, 6] and not free(deck) and deck.levels.height[5, 6] == pytest.approx(6, abs=0.2)
    assert not opened.levels.open[1].any()


def test_a_low_wing_does_not_pull_down_the_main_roof():
    b = one(cover(BOX, lambda x, z: np.where(x < 14, 53 + 0.3 * (x - 10), 59 - 0.2 * np.abs(z - 15))))
    assert np.nanmin(b.levels.height[:, 5:]) > 7.5 and np.nanmax(b.levels.height[:, :3]) < 4.5

def test_a_sapling_under_a_big_crown_does_not_get_its_height():
    t = tree(DIAM=2, points=crown(15, 5))
    assert t.height_from != "LiDAR" and t.height < 6


def test_no_crown_around_the_trunk_means_no_crown_measured():
    p = crown(8, 1.0, at=(21.4, 20))  # the crown stands beside the city's point
    assert tree(DIAM=10, points=p).crown_from != "LiDAR"


def test_trees_planted_after_the_survey_are_not_measured_by_it():
    assert tree(DIAM=16, points=crown(12, 4), PLANTED_DATE=1_672_531_200_000).height_from != "LiDAR"  # 2023


def test_missing_trunk_is_estimated():
    assert tree(DIAM=None).trunk_from == "estimated" and tree(DIAM=None).trunk_m > 0


def test_blocked():
    g = land()
    t = tree(DIAM=20)
    m = things.blocked(g, [one(cover(BOX, lambda x, z: 59 + 0 * x))], [t])
    assert m.shape == g.H.shape and m.dtype == bool
    assert m[300, 300] and not m[300, 450] and m[400, 400] and not m[400, 412]
    assert m.sum() * 0.0025 == pytest.approx(120 + np.pi * 0.254**2, rel=0.02)


@pytest.mark.network
def test_real_buildings(g, real):
    found, _, p = real
    block = shapely.box(*frame.BLOCK)
    assert len(found) == sum(b["geometry"].intersects(block) for b in fetch.layer("buildings"))
    measured = [b for b in found if b.source == "measured"]
    assert len(measured) >= len(found) * 0.7
    for b in found:
        assert 2 <= b.eave <= b.ridge < 60 and b.roof in ("flat", "pitched")
        assert b.roof == "pitched" or b.eave == b.ridge


@pytest.mark.network
def test_real_roof_levels(real):
    found = {b.id: b for b in real[0]}
    for b in found.values():
        area = (~np.isnan(b.levels.height)).sum()
        assert abs(area - b.outline.area) < 0.25 * b.outline.area + 4
        assert (levels(b) > 0).all() and levels(b).max() < 60
    tower = found[121495]  # roofs 24 m apart
    assert np.ptp(levels(tower)) > 15 and len(tower.levels.walls) > 20
    garage = found[105083].levels.height  # raw points show a flat level of about 650 m2 at 6 m
    assert 550 < (np.abs(garage - 6) < 0.6).sum() < 800


@pytest.mark.network
def test_doubtful_trunks_are_listed(g, real):
    doubtful = [t for t in real[1] if t.doubtful]
    listed = things.summary(*real[:2])["trees"]["position_doubtful"]
    assert {t.id for t in doubtful} == {r["id"] for r in listed} and all(r["metres_to_verge_or_yard"] > 0 for r in listed)


@pytest.mark.network
def test_walls_meet_the_ground(g, real):
    for b in real[0]:
        line = shapely.intersection(b.outline.boundary, shapely.box(*frame.BLOCK).buffer(-0.1))
        if line.is_empty:
            continue
        xy = shapely.get_coordinates(shapely.segmentize(line, 0.1))
        h = g.H[((xy[:, 1] - g.z[0]) / 0.05).round().astype(int), ((xy[:, 0] - g.x[0]) / 0.05).round().astype(int)]
        assert b.base <= h.min() + 0.01  # never floats
        assert b.base + b.eave > np.median(h) + 1.5  # and the roof is above ground
        if b.outline.within(shapely.box(*frame.BLOCK).buffer(-1)):
            assert b.base > h.min() - 0.3  # not sunk either


@pytest.mark.network
def test_real_trees(g, real):
    found = real[1]
    x0, z0, x1, z1 = frame.BLOCK
    assert found and all(x0 <= t.x <= x1 and z0 <= t.z <= z1 for t in found)
    assert all(0 < t.trunk_m < 1.5 and 0.5 < t.height < 45 and 0.3 < t.crown_m < 30 for t in found)
    assert all(t.height <= things.SLENDER * t.trunk_m + 1e-6 for t in found if t.height_from == "LiDAR")


@pytest.mark.network
def test_real_roofs_against_another_way(real):
    """Highest-count half metre of the raw returns well inside a flat roof, without using our filters."""
    checked = 0
    for b in real[0]:
        if b.roof != "flat" or b.spread > 2 or b.source != "measured":
            continue
        p = real[2]
        inside = p[shapely.contains_xy(b.outline.buffer(-1.5), p[:, 0], p[:, 1]), 2] - b.base
        count, edges = np.histogram(inside[inside > 2], np.arange(2, 60, 0.5))
        top = edges[count.argmax()] + 0.25
        assert abs(b.eave - top) < 0.6 and abs(np.nanmedian(b.levels.height) - top) < 0.6, b.id
        checked += 1
    assert checked >= 4


@pytest.mark.network
def test_real_trees_against_another_way(g, real):
    """The highest 2 m slab, counted up from the lowest, that still holds returns; ground from raw points."""
    trees = {t.id: t for t in real[1]}
    p = real[2]
    bare = p[p[:, 3] == 2]
    for name in ("TRE-1142217", "TRE-1142218", "TRE-1142219", "TRE-42983", "TRE-42984", "TRE-42978"):
        t = trees[name]
        floor = np.median(bare[np.hypot(bare[:, 0] - t.x, bare[:, 1] - t.z) < 1.5, 2])
        h = p[np.hypot(p[:, 0] - t.x, p[:, 1] - t.z) < 2, 2] - floor
        top = next(k for k in np.arange(2, 40, 0.5) if ((h >= k) & (h < k + 2)).sum() < 3)
        assert t.height_from == "LiDAR" and abs(t.height - top) < 0.8, (name, t.height, top)
        assert t.height < 6 and t.crown_m > 2, name
    for name in ("TRE-1140520", "TRE-1140522", "TRE-1140577"):
        assert trees[name].crown_from != "LiDAR" and trees[name].crown_note
