"""What lies around the block: it follows the laser, says what is a guess, and stays out of the block."""
import gzip
import json

import numpy as np
import pytest
import shapely

from seattle import beyond, export, frame, looks

LOW, BOX = beyond.LOW, shapely.box(*frame.BLOCK)
HILL = lambda x, z: 60 + 0.05 * (x - LOW[0]) - 0.03 * (z - LOW[1])


def points(x, z, y, kind=1, returns=1, strong=1000):
    x, z, y = (np.ravel(v).astype(float) for v in np.broadcast_arrays(x, z, y))
    return np.column_stack([x, z, y, *(np.full(len(x), v, float) for v in (kind, returns, strong))])


def patch(x0, z0, x1, z1, over, step=1.0, **kind):
    X, Z = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(z0 + step / 2, z1, step))
    return points(X, Z, HILL(X, Z) + over, **kind)


def feature(shape, number=1):
    return dict(attributes=dict(OBJECTID=number), geometry=shape)


def test_the_block_is_a_whole_number_of_steps_wide_and_its_corners_are_corners_of_the_grid():
    for corner in (frame.BLOCK[:2], frame.BLOCK[2:]):
        steps = (np.array(corner) - LOW) / beyond.STEP
        assert np.abs(steps - steps.round()).max() < 1e-6
    assert beyond.LOW[0] + (beyond.CORNERS - 1) * beyond.STEP - beyond.MIDDLE[0] == pytest.approx(beyond.OUTER)


def test_the_ground_is_the_lasers_ground():
    rng = np.random.default_rng(3)
    x, z = LOW[0] + 200 * rng.random(20000), LOW[1] + 200 * rng.random(20000)
    grid = beyond.terrain(points(x, z, HILL(x, z), kind=2), LOW, 41)
    X, Z = np.meshgrid(LOW[0] + np.arange(41) * 5, LOW[1] + np.arange(41) * 5)
    assert np.abs(grid - HILL(X, Z))[1:-1, 1:-1].max() < 0.05
    assert beyond.read(grid, LOW, 5, LOW[0] + 52.5, LOW[1] + 98) == pytest.approx(HILL(LOW[0] + 52.5, LOW[1] + 98), abs=0.05)


def test_a_building_gets_the_height_of_its_roof_and_says_when_nobody_saw_it():
    x, z = beyond.MIDDLE + (150, 0)
    roof, other, new = (shapely.box(x + d, z, x + d + 12, z + 10) for d in (0, 30, 60))
    seen = np.vstack([patch(*roof.bounds, 9), patch(*roof.bounds, 20, step=1.7, returns=3), patch(*other.bounds, 5), patch(*new.bounds, 0, kind=2)])
    a, b, c = beyond.boxes([feature(roof, 1), feature(other, 2), feature(new, 3)], seen, HILL)
    assert a[3] == pytest.approx(HILL(x + 6, z + 5) + 9, abs=0.1) and [q[4] for q in (a, b, c)] == [True, True, False]  # a tree over it does not count
    assert a[2] == pytest.approx(HILL(x, z + 10), abs=1e-6)  # its lowest corner
    assert c[3] - c[2] == pytest.approx(np.median([a[3] - a[2], b[3] - b[2]]))


def test_far_and_tiny_buildings_are_left_out():
    x, z = beyond.MIDDLE
    features = [feature(shapely.box(x + 570, z, x + 580, z + 10)), feature(shapely.box(x + 200, z, x + 202, z + 3))]
    assert beyond.boxes(features, patch(x + 200, z, x + 210, z + 10, 5), HILL) == []


def test_a_crown_stands_where_the_laser_saw_one_and_nowhere_else():
    x, z = beyond.MIDDLE + (200, 50)
    X, Z = np.meshgrid(np.arange(-4, 4.1, 0.5), np.arange(-4, 4.1, 0.5))
    near = np.hypot(X, Z) < 4
    ball = lambda dx, **k: points(x + dx + X[near], z + Z[near], HILL(x + dx + X[near], z + Z[near]) + 6 + np.sqrt(16 - X[near]**2 - Z[near]**2), **k)
    wire = points(x + 80 + np.arange(0, 30, 0.9), z, HILL(x + 95, z) + 9, returns=2)
    seen = np.vstack([ball(0, returns=3), ball(30, returns=1), ball(60, returns=3), wire])
    found = beyond.crowns(seen, shapely.box(x + 50, z - 10, x + 70, z + 10), HILL)
    assert len(found) >= 1 and np.hypot(found[:, 0] - x, found[:, 1] - z).max() < 4.5
    assert found[:, 2].max() == pytest.approx(HILL(x, z) + 10, abs=0.5) and 2 < found[:, 3].max() < 5.5


def test_a_street_without_a_width_gets_the_usual_one_and_stairs_get_none():
    street = lambda width, kind: dict(attributes=dict(SURFACEWIDTH=width, SURFACETYPE_1=kind), geometry=shapely.LineString([(0, 0), (9, 0)]))
    found = beyond.roads([street(20, "AC"), street(30, "PCC"), street(40, "AC"), street(0, "PCC"), street(0, "ST"), street(None, None)])
    assert [w for _, w in found] == pytest.approx([6.096, 9.144, 12.192, 9.144])


def test_the_repository_holds_the_small_file():
    assert beyond.PINNED.stat().st_size < 2e6
    with np.load(beyond.PINNED) as f:
        assert f["ground"].shape == (beyond.CORNERS,) * 2 and f["cover"].shape == (3, beyond.DOTS, beyond.DOTS)
        assert len(f["ids"]) == len(f["corners"]) == len(f["levels"]) == len(f["seen"]) and f["corners"].sum() == len(f["outlines"])
        tall = (f["levels"][:, 1].astype(float) - f["levels"][:, 0]) * beyond.UNIT
        assert tall.min() > 1.5 and 4 < np.median(tall) < 15 and f["seen"].mean() > 0.9


@pytest.fixture(scope="module")
def made(g, real):
    houses, plants, p = real
    return beyond.export(export.Block(g, houses, plants, p))


@pytest.mark.network
def test_nothing_is_drawn_inside_the_block(made, real):
    facts, a = made
    unit, low = facts["unit"], np.array(facts["low"])
    rings = np.split(a["outlines"] * unit + low, np.cumsum(a["corners"])[:-1])
    assert len(rings) == facts["buildings"] > 700 and not any(shapely.Polygon(r).intersects(BOX) for r in rings)
    x, z = (a["trees"][:, :2] * unit + low).T
    assert len(x) > 2000 and (shapely.distance(BOX, shapely.points(x, z)) >= a["trees"][:, 3] * unit).all()
    there = np.array([(t.x, t.z) for t in real[1]])
    assert min(np.hypot(*(there - p).T).min() for p in zip(x, z)) > beyond.CLEAR - 0.05
    parts = a["parts"] * unit + facts["parts_low"]
    inside = shapely.box(*frame.BLOCK).buffer(-0.1, join_style="mitre")
    assert len(parts) and not shapely.contains_xy(inside, *parts.reshape(-1, 3)[:, [0, 2]].T).any()


@pytest.mark.network
def test_the_coarse_ground_meets_the_block_within_a_metre_or_so(made, g):
    facts, a = made
    grid = np.cumsum(a["ground"], axis=1) * facts["unit"]
    at = np.arange(20, len(g.x) - 20, 50)
    miss = np.concatenate([g.H[i, j] - beyond.read(grid, facts["low"], facts["step"], g.x[j], g.z[i])
                           for i, j in ((0 * at, at), (0 * at - 1, at), (at, 0 * at), (at, 0 * at - 1))])
    assert np.median(np.abs(miss)) < 0.25 and np.percentile(np.abs(miss), 90) < 1.2


@pytest.mark.network
def test_a_cut_building_goes_on_at_the_height_it_has_inside(made, g, real):
    facts, a = made
    parts = a["parts"] * facts["unit"] + facts["parts_low"]
    rim, checked = shapely.box(g.x[0], g.z[0], g.x[-1], g.z[-1]), 0
    for n, b in enumerate(sorted(real[0], key=lambda q: q.id)):
        top = parts[(a["house"] == n) & (a["roofs"] > 0)].reshape(-1, 3)
        if not len(top) or b.outline.intersection(rim).area < 20:
            continue
        inside = [m for p in looks.pieces(b, rim) if (m := looks.roof(b, p))]
        highest = b.base + max(max(m.heights.values()) for m in inside)
        edge = top[shapely.distance(rim.boundary, shapely.points(top[:, [0, 2]])) < 0.05]
        if len(edge):
            checked += 1
            assert edge[:, 1].max() < highest + 2.5 and edge[:, 1].min() > b.base + 1, b.id
    assert checked >= 5


@pytest.mark.network
def test_the_file_for_the_page_is_small_and_the_page_is_told(made, tmp_path, monkeypatch, g, real):
    monkeypatch.setitem(export.PARTS, "beyond", beyond)
    facts = export.write_part("beyond", export.Block(g, *real), "x" * export.STAMP, tmp_path)
    assert (tmp_path / "beyond.gz").stat().st_size < 1.5e6
    assert json.loads(gzip.decompress((tmp_path / "beyond.gz").read_bytes()).split(b"\n", 1)[0])["facts"] == json.loads(json.dumps(facts))
    (name, title, text), = beyond.limits(facts)
    assert name == "beyond" and "context only, coarse" in title and str(facts["guessed"]) in text and "made up" in text
