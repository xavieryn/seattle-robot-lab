"""Street objects: made-up scenes with a known answer, then the real block against its records and the raw laser points."""
import json

import numpy as np
import pytest
import shapely

from seattle import fetch, frame, ground, objects, osm

RNG = np.random.default_rng


def hang(s, a, b, sag):
    return a + (b - a) * s - 4 * sag * s * (1 - s)


def scene(offsets=(-1.7, -0.6, 1.1), sag=0.8, noise=0.03, width=40.0, wires=True, lean=0.0):
    """Two poles along x with wires between them, over flat ground at 50 m, and a tree under the wires."""
    r, rows = RNG(1), []
    for x in (0, width):
        h = r.uniform(3, 12, 14)
        rows.append(np.column_stack([x + r.normal(0, .06, 14), r.normal(0, .06, 14), 50 + h]))
        d = r.uniform(-2, 2, 25)
        rows.append(np.column_stack([np.full(25, x) + lean * d, d, np.full(25, 62.0)]))
    if wires:
        for d in offsets:
            s = r.uniform(0, 1, 50)
            rows.append(np.column_stack([s * width, d + r.normal(0, noise, 50), hang(s, 62, 62, sag) + r.normal(0, noise, 50)]))
    tree = r.uniform((12, -3, 54), (20, 3, 58), (400, 3))
    p = np.vstack([*rows, tree])
    return np.column_stack([p, p[:, 2] - 50])


def test_a_pole_is_found_where_the_points_stand_up():
    x, z, top, count = objects.column(scene(), (1.5, -1.0))
    assert np.hypot(x, z) < 0.15 and top == pytest.approx(62, abs=0.1) and count >= 8
    assert objects.column(scene(), (16, 0)) is None  # a tree is not a pole
    assert objects.column(scene()[:0], (0, 0)) is None


def test_wires_are_measured_one_by_one():
    found = objects.measured_wires(scene(), (0, 0, 62), (40, 0, 62))
    assert [round(float(np.mean([a[1], b[1]])), 1) for a, b, _ in found] == [-1.7, -0.6, 1.1]
    for a, b, sag in found:
        assert sag == pytest.approx(0.8, abs=0.06) and a[2] == pytest.approx(62, abs=0.08) and b[2] == pytest.approx(62, abs=0.08)


def test_no_wire_is_measured_where_the_laser_saw_none():
    assert objects.measured_wires(scene(wires=False), (0, 0, 62), (40, 0, 62)) == []


def test_steps_are_found_again():
    riser, tread, landings = 0.17, 0.30, {10: 1.2, 21: 1.6, 32: 1.0}
    edges, s = [], 0.5
    for k in range(42):
        edges.append(s)
        s += landings.get(k + 1, tread)
    at = RNG(2).uniform(-0.5, s + 0.5, 260)
    y = 80 + riser * np.searchsorted(edges, at, side="right") + RNG(3).normal(0, 0.02, 260)
    found = objects.fit_steps(at, y, 42, 3)
    assert found["riser"] == pytest.approx(riser, abs=0.003) and len(found["edges"]) == 42
    assert np.median(np.abs(np.array(found["edges"]) - edges)) < 0.12
    assert np.sum(np.diff(found["edges"]) > 0.6) == 3


@pytest.mark.parametrize("text, code, words, symbol", [
    ("NO PARKING SYMBOL, 6PM-12AM, EXCEPT BY ZONE 13 PERMIT", "R7-RPZ13", ["6PM-12AM", "EXCEPT BY", "ZONE 13", "PERMIT"], "no parking"),
    ("NO PARKING 6P-12A, EXC BY ZN 13 PERMIT", "R7-RPZ13", ["NO", "PARKING", "6PM-12AM", "EXCEPT BY", "ZONE 13", "PERMIT"], None),
    ("2 HOUR PARKING SYMBOL 7AM-6PM, EXCEPT BY ZONE 13 PERMIT", "R8-2HZ13", ["2 HOUR", "7AM-6PM", "EXCEPT BY", "ZONE 13", "PERMIT"], "parking"),
    ("NO PARKING ANYTIME", "R7-NP", ["NO", "PARKING", "ANYTIME"], None),
    ("[SLASH OVER CIRCLE] P [LEFT ARROW]", "R7-NPL", [], "no parking left"),
    ("[SLASH OVER CIRCLE] P [RIGHT ARROW]", "R7-NPR", [], "no parking right"),
    ("ONE WAY [RT ARROW?", "R6-2R", ["ONE", "WAY"], "one way right"),
    ("DO NOT [SYMBOL] ENTER", "R5-1", ["DO NOT", "ENTER"], "do not enter"),
    ("[KEEP RIGHT] [SYMBOL]", "R4-7", [], "keep right"),
    ("NO STOPS TOW AWAY ZONE PH 625-2061", "R7-STOPS", ["NO STOPS", "TOW AWAY", "ZONE", "PH 625-2061"], None),
])
def test_a_sign_says_what_the_record_says(text, code, words, symbol):
    art = objects.artwork(dict(TEXT=text, SIGNTYPE=code, SIGNSZ="12x18", COLOR1="R/W"))
    assert art["words"] == words and art["symbol"] == symbol


def test_a_sign_with_words_we_have_no_layout_for_still_shows_them_all():
    art = objects.artwork(dict(TEXT="HEAD-IN ANGLE PARKING ONLY", SIGNTYPE="X", SIGNSZ="12x18", COLOR1="RED/WHITE"))
    assert " ".join(art["words"]) == "HEAD-IN ANGLE PARKING ONLY"


def test_street_names_have_their_own_text_on_each_side():
    art = objects.blades("N SIDE: Aloha St 800\nS SIDE: Aloha St 900")
    assert art == [("N", "Aloha St", "800"), ("S", "Aloha St", "900")]
    assert objects.blades("E SIDE: 1st Ave N\nW SIDE: 1st Ave N") == [("E", "1st Ave N", ""), ("W", "1st Ave N", "")]


def test_the_standing_part_of_a_pole():
    assert objects.standing(50) == pytest.approx(43 * 0.3048)  # a tenth of its length and two feet are in the ground


# The pinned answer of OpenStreetMap

def test_openstreetmap_is_kept_whole_with_its_notice():
    saved = json.loads(osm.FILE.read_text())
    found, record = osm.things()
    assert "ODbL" in saved["notice"] and "© OpenStreetMap contributors" in saved["notice"] and "openstreetmap.org/copyright" in saved["notice"]
    assert record["count"] == len(found) == len({i for *_, i in found}) and record["time"]
    assert all(kind for kind, *_ in found)
    x0, z0, x1, z1 = np.add(frame.BLOCK, (-25, -25, 25, 25))
    assert all(shapely.box(x0, z0, x1, z1).intersects(shape) for _, shape, *_ in found)


def test_a_cut_off_file_of_openstreetmap_is_noticed(tmp_path):
    saved = json.loads(osm.FILE.read_text())
    saved["elements"].pop()
    (tmp_path / "osm.json").write_text(json.dumps(saved))
    with pytest.raises(RuntimeError, match="damaged"):
        osm.things(tmp_path / "osm.json")


# The real block

@pytest.fixture(scope="module")
def made(g, real):
    from seattle.export import Block
    return objects.export(Block(g, *real))


@pytest.fixture(scope="module")
def high(real):
    """Laser points well above the ground: x, z, elevation."""
    return objects.above(real[2])


network = pytest.mark.network


def inside(x, z):
    x0, z0, x1, z1 = frame.BLOCK
    return (x >= x0) & (x <= x1) & (z >= z0) & (z <= z1)


@network
def test_every_pole_and_no_other(made):
    facts, arrays = made
    records = {f["attributes"]["ASSET_ID"]: f for f in fetch.layer("poles") if inside(f["geometry"].x, f["geometry"].y)}
    assert [p["id"] for p in facts["poles"]] and {p["id"] for p in facts["poles"]} == set(records)
    assert len(arrays["poles"]) == len(records)
    for p, row in zip(facts["poles"], arrays["poles"]):
        at = records[p["id"]]["geometry"]
        assert p["light"] == (records[p["id"]]["attributes"]["HasStreetlight"] == "Yes") and p["feet"] == records[p["id"]]["attributes"]["HEIGHT"]
        assert np.hypot(row[0] - at.x, row[1] - at.y) <= (objects.POLE_REACH if p["seen"] else 1e-3)


@network
def test_pole_tops_are_the_laser_s(made, high):
    """Worked out here on its own: the highest point within 40 cm of the pole."""
    facts, arrays = made
    for p, row in zip(facts["poles"], arrays["poles"]):
        if p["top_seen"]:
            near = high[np.hypot(high[:, 0] - row[0], high[:, 1] - row[1]) < 0.4]
            assert near[:, 2].max() == pytest.approx(row[2], abs=0.35), p["id"]
    gap = [p["standing"] - p["should_stand"] for p in facts["poles"] if p["top_seen"]]
    assert len(gap) >= 14 and abs(np.median(gap)) < 0.6  # a pole's recorded height is its length, part of it in the ground
    assert np.median([p["feet"] * 0.3048 - p["standing"] for p in facts["poles"] if p["top_seen"]]) > 1.5


@network
def test_measured_wires_lie_on_the_laser_points(made, high):
    facts, arrays = made
    w = arrays["wires"]
    seen = w[w[:, 7] == 1]
    assert len(seen) >= 12 and facts["wires"]["measured"] == len(seen)
    miss = []
    for x0, z0, y0, x1, z1, y1, sag, _ in seen.astype(float):
        s = np.linspace(0.1, 0.9, 30)
        p = np.column_stack([x0 + (x1 - x0) * s, z0 + (z1 - z0) * s, hang(s, y0, y1, sag)])
        p = p[inside(p[:, 0], p[:, 1])]
        d = np.linalg.norm(high[None, :, :3] - p[:, None], axis=2).min(1)
        miss.append(np.median(d))
    assert np.median(miss) < 0.5  # points along one wire are about 0.8 m apart
    told = facts["wires"]
    assert told["points"] > 400
    assert told["height_median"] < 0.06 and told["height_p95"] < 0.15
    assert told["side_median"] < 0.08 and told["side_p95"] < 0.25


@network
def test_wires_hang_from_pole_to_pole_along_a_recorded_line(made):
    lines = shapely.union_all([f["geometry"] for f in fetch.layer("power_lines") if f["attributes"]["ConductorType1"] == "OH"])
    for x0, z0, y0, x1, z1, y1, sag, measured in made[1]["wires"].astype(float):
        s = np.linspace(0, 1, 20)
        off = shapely.distance(lines, shapely.points(x0 + (x1 - x0) * s, z0 + (z1 - z0) * s))
        assert np.median(off) < 4.5 and sag >= 0
        assert min(y0, y1) - sag > 5 + min(made[0]["lowest"], y0)


@network
def test_every_sign_in_service_once(made):
    facts, arrays = made
    records = [f for f in fetch.layer("signs") if inside(f["geometry"].x, f["geometry"].y) and f["attributes"]["CURRENT_STATUS"] == "INSVC"]
    names = sum(f["attributes"]["CATEGORY"] == "SNS" for f in records)
    assert facts["signs"]["records"] == len(records) and len(arrays["signs"]) == len(records) + names  # a street name has two sides
    assert len({f["attributes"]["SUPPORTID"] for f in records}) == facts["signs"]["posts"] == len(arrays["posts"])
    # those of one post do not cover each other
    for k in range(len(arrays["posts"])):
        mine = arrays["signs"][arrays["signs"][:, 0] == k]
        for a in set(mine[:, 2]):
            one = mine[mine[:, 2] == a]
            one = one[np.argsort(one[:, 5])]
            assert np.all(one[1:, 5] - one[1:, 4] / 2 >= one[:-1, 5] + one[:-1, 4] / 2 - 1e-4)


@network
def test_signs_face_as_recorded(made):
    facts, arrays = made
    turn = dict(N=(0, -1), S=(0, 1), E=(1, 0), W=(-1, 0), NE=(1, -1), NW=(-1, -1), SE=(1, 1), SW=(-1, 1))
    for row, unit in zip(arrays["signs"], facts["sign_ids"]):
        record = next(f["attributes"] for f in fetch.layer("signs") if f["attributes"]["UNITID"] == unit)
        if record["FACING"].strip():
            x, z = turn[record["FACING"]]
            assert np.cos(row[2] - np.arctan2(x, z)) > 0.999
            assert " ".join(facts["art"][int(row[1])]["words"]) or facts["art"][int(row[1])]["symbol"]


@network
def test_steps_follow_the_laser(made, real):
    facts, arrays = made
    steps, said = arrays["steps"].astype(float), facts["steps"]
    assert len(steps) == 42 and said["landings"] == 3 and 0.14 < said["riser"] < 0.20
    p = real[2][real[2][:, 3] == 2]
    miss = []
    for x, z, top, dx, dz, deep in steps:
        near = p[np.hypot(p[:, 0] - x - dx * deep / 2, p[:, 1] - z - dz * deep / 2) < 0.4]
        if len(near):
            miss.append(top - np.median(near[:, 2]))
    assert len(miss) > 25 and abs(np.median(miss)) < 0.06 and np.percentile(np.abs(miss), 95) < 0.25


@network
def test_walls_fit_our_ground(made, g):
    facts, arrays = made
    w = arrays["walls"].astype(float)  # wall, foot x, z, its height, uphill x, z, top, depth
    at = lambda x, z: g.H[np.clip(((z - frame.BLOCK[1]) / 0.05).astype(int), 0, 3199), np.clip(((x - frame.BLOCK[0]) / 0.05).astype(int), 0, 3199)]
    assert np.abs(at(w[:, 1], w[:, 2]) - w[:, 3]).max() < 0.02
    assert np.median(np.abs(at(w[:, 1] + w[:, 4] * w[:, 7], w[:, 2] + w[:, 5] * w[:, 7]) - w[:, 6])) < 0.1
    for wall in facts["walls"]:
        if wall["drawn"]:
            assert 0.3 < wall["height_median"] <= wall["record_max"] + 0.01
    assert [v["id"] for v in facts["walls"] if not v["drawn"]] == ["RTW-856"]


@network
def test_drains(made, g):
    facts, arrays = made
    drains = [f["geometry"] for n in ("basins", "inlets") for f in fetch.layer(n) if inside(f["geometry"].x, f["geometry"].y)]
    assert sorted((round(p.x, 2), round(p.y, 2)) for p in drains) == sorted((round(float(x), 2), round(float(z), 2)) for x, z, *_ in arrays["drains"])
    assert np.hypot(*(arrays["drains"][:, 4:6] - arrays["drains"][:, :2]).T).max() < 1.0
    for (*_, turn, kind, x, z, w, d), told in zip(arrays["drains"].astype(float), facts["drains"]):  # whole on the road, and hard by the curb
        if told["gutter_m"] <= objects.GUTTER_REACH:
            u, v = np.array([np.cos(turn), -np.sin(turn)]), np.array([np.sin(turn), np.cos(turn)])
            lies = lambda grow: [g.S[int((z + a * u[1] + b * v[1] - frame.BLOCK[1]) / 0.05), int((x + a * u[0] + b * v[0] - frame.BLOCK[0]) / 0.05)] == ground.ROAD
                                 for a in np.linspace(-w / 2, w / 2, 9) for b in np.linspace(-d / 2 - grow, d / 2 + grow, 9)]
            assert all(lies(0)) and not all(lies(0.3))
            assert told["moved"] > 0
    road = g.S == ground.ROAD  # the distance to the road's edge, worked out on the grid
    from scipy.ndimage import distance_transform_edt
    edge = np.where(road, distance_transform_edt(np.pad(road, 1, mode="edge"))[1:-1, 1:-1], distance_transform_edt(~road)) * 0.05
    for (x, z, *_), d in zip(arrays["drains"].astype(float), facts["drains"]):
        assert d["gutter_m"] == pytest.approx(edge[int((z - frame.BLOCK[1]) / 0.05), int((x - frame.BLOCK[0]) / 0.05)], abs=0.3)
    checked = 0
    for x, z, turn, *_ in arrays["drains"].astype(float)[[d["gutter_m"] <= 1 for d in facts["drains"]]]:
        near = [c.line for c in g.curbs if c.line.distance(shapely.Point(x, z)) < 4]
        if len(near) == 1:  # away from the round corners, where two curbs meet
            s = near[0].project(shapely.Point(x, z))
            a, b = (np.array(near[0].interpolate(s + o).coords[0]) for o in (-0.5, 0.5))
            assert abs(np.array([np.cos(turn), -np.sin(turn)]) @ (b - a)) / np.hypot(*(b - a)) > 0.95
            checked += 1
    assert checked == 3  # as many lie on a straight curb
    rows = [d for d in facts["drains"] if d["owner"] == "SPU"]
    assert sum(d["gutter_m"] <= 1.0 for d in rows) >= 0.6 * len(rows)


@network
def test_the_kinds_of_surface(made, g):
    facts, arrays = made
    a = arrays["surface_kind"]
    assert a.shape == (1600, 1600) and a.dtype == np.uint8 and a.max() <= 7
    layers = {k: [f["geometry"] for f in fetch.layer("surfaces") if f["attributes"]["POLLUT_TYPE"] == n] for n, k in objects.KINDS.items()}
    r = RNG(4)
    for _ in range(300):
        i, j = r.integers(0, 1600, 2)
        x, z = frame.BLOCK[0] + (j + 0.5) / 10, frame.BLOCK[1] + (i + 0.5) / 10
        if a[i, j]:
            assert any(p.intersects(shapely.Point(x, z)) for p in layers[a[i, j]]) or a[i, j] == 3
    street = np.isin(g.S[::2, ::2], ground.ROAD)
    assert np.mean(a[street] == 1) > 0.8 and facts["surface_kind"]["street"]["of_ours"] > 0.8


@network
def test_openstreetmap_stays_apart(made):
    facts, arrays = made
    assert facts["osm"]["credit"]["text"] == "© OpenStreetMap contributors" and facts["osm"]["credit"]["licence"] == "ODbL"
    assert {k for k in arrays if "osm" in k} == set(facts["osm"]["arrays"])
    hydrants = [s for k, s, *_ in osm.things()[0] if k == "hydrant" and inside(s.x, s.y)]
    assert len(arrays["osm_hydrants"]) == len(hydrants) == 1


@network
def test_nothing_of_the_ground_is_changed_and_the_answer_repeats(made, g, real):
    from seattle.export import Block
    before = g.H.tobytes(), g.S.tobytes()
    facts, arrays = objects.export(Block(g, *real))
    assert (g.H.tobytes(), g.S.tobytes()) == before
    assert json.dumps(facts) == json.dumps(made[0]) and all(np.array_equal(arrays[k], made[1][k]) for k in arrays)


@network
def test_what_the_page_must_say(made):
    told = " ".join(t for _, _, t in objects.limits(made[0]))
    for word in ("sag", "crossarm", "artwork", "no lane lines", "crosswalks", "benches", "OpenStreetMap", "illustrative", "length"):
        assert word in told, word
