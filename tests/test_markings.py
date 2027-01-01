"""Inferred road markings: made-up corners with a known answer, then the real block."""
from types import SimpleNamespace

import numpy as np
import pytest
import shapely

from seattle import fetch, frame, ground, markings, osm

network = pytest.mark.network
X, Z = 150.0, 80.0  # where the streets of the made-up block meet


def town():
    """Two streets that cross: one 10 m wide along z, one 8 m wide along x."""
    c = (np.arange(3200) + 0.5) * ground.CELL
    x, z = np.meshgrid(c + frame.BLOCK[0], c + frame.BLOCK[1])
    S = np.where((np.abs(x - X) < 5) | (np.abs(z - Z) < 4), ground.ROAD, ground.SIDEWALK).astype(np.uint8)
    return SimpleNamespace(S=S, H=np.zeros_like(S, "f4"))


@pytest.fixture(scope="module")
def made_up():
    return town()


def street(*points, **tags):
    return shapely.LineString(points), tags, 7


@pytest.mark.parametrize("text, code, status, yes", [
    ("STOP", "R1-1", "INSVC", True), ("STOP", "X", "INSVC", True), ("", "R1-1", "INSVC", True), ("STOP", "R1-1", "REMOVED", False),
    ("NO STOPS TOW AWAY ZONE PH 625-2061", "R7-STOPS", "INSVC", False), ("STOP HERE ON RED", "R10-6", "INSVC", False), (None, None, "INSVC", False)])
def test_what_a_stop_sign_is(text, code, status, yes):
    assert markings.is_stop(dict(TEXT=text, SIGNTYPE=code, CURRENT_STATUS=status)) == yes


@pytest.mark.parametrize("facing, sign, inner, outer", [  # the driver comes from where the sign faces and keeps right
    ("S", (X + 6, Z + 6), (X, Z + 5.5), (X + 5, Z + 5.5)), ("N", (X - 6, Z - 6), (X, Z - 5.5), (X - 5, Z - 5.5)),
    ("E", (X + 7, Z - 5), (X + 6.5, Z), (X + 6.5, Z - 4)), ("W", (X - 7, Z + 5), (X - 6.5, Z), (X - 6.5, Z + 4))])
def test_a_stop_bar_lies_on_the_right_half_before_the_corner(made_up, facing, sign, inner, outer):
    a, b = markings.stop_bar(made_up, sign, facing, [])
    assert np.hypot(*(a - inner)) < 0.35 and np.hypot(*(b - outer)) < 0.35


def test_a_stop_bar_lies_before_the_crossing(made_up):
    a, b = markings.stop_bar(made_up, (X + 6, Z + 12), "S", [(X, Z + 7)])
    assert a[1] == pytest.approx(Z + 7 + 1.5 + 1.2 + 0.3, abs=0.1) and a[1] == pytest.approx(b[1])
    assert np.allclose(markings.stop_bar(made_up, (X + 6, Z + 12), "S", [(X, Z - 30)]), markings.stop_bar(made_up, (X + 6, Z + 12), "S", []))
    assert markings.stop_bar(made_up, (X + 40, Z + 40), "S", []) is None


def test_which_crossings_are_marked():
    assert markings.is_marked({"crossing:markings": "zebra"}) and markings.is_marked({"crossing": "marked"})
    assert markings.is_marked({"crossing:markings": "no", "crossing": "uncontrolled"}) is False and markings.is_marked({"crossing": "unmarked"}) is False
    assert markings.is_marked({"highway": "crossing"}) is None


def test_a_marked_crossing_is_striped_from_curb_to_curb(made_up):
    roads = [street((X, Z - 50), (X, Z + 50), name="Long")]
    for tags, count in (({"crossing:markings": "zebra"}, 8), ({"crossing:markings": "lines"}, 2)):
        c, = markings.crossings(made_up, [("crossing", shapely.Point(X, Z + 20), tags, 1)], roads)
        assert c["marked"] and c["edges_found"] and sum(c["ends"]) == pytest.approx(10, abs=0.15)
        strips = markings.crosswalk(c)
        assert len(strips) == count
        for a, b, w in strips:
            assert np.abs(np.array([a, b])[:, 0] - X).max() <= 5 and np.abs(np.array([a, b])[:, 1] - Z - 20).max() <= 1.5 + 1e-6


def test_a_centre_line_runs_in_the_middle_and_stops_at_the_corner(made_up):
    shifted = (X + 1.5, Z - 70), (X + 1.5, Z + 70)  # the map is a little off; our road is not
    dashes, told = markings.centre_lines(made_up, [street(*shifted, lanes="2", name="Long")], [(X, Z + 20)])
    assert len(dashes) > 6 and told[0]["dashes"] == len(dashes)
    for a, b, _ in dashes:
        assert abs(a[0] - X) < 0.08 and abs(b[0] - X) < 0.08 and np.hypot(*(b - a)) == pytest.approx(markings.DASH, abs=0.01)
        for v in (a[1], b[1]):
            assert abs(v - Z) > 4 and abs(v - Z - 20) > 2.6


@pytest.mark.parametrize("tags", [dict(), dict(lanes="1"), dict(lanes="2", oneway="yes"), dict(lanes="2", surface="sett")])
def test_no_centre_line_without_a_reason(made_up, tags):
    assert markings.centre_lines(made_up, [street((X, Z - 70), (X, Z + 70), **tags)], [])[0] == []


def test_roads_are_kept_whole_with_their_notice():
    import json
    saved, (found, record) = json.loads(osm.ROADS.read_text()), osm.roads()
    assert "ODbL" in saved["notice"] and record["count"] == len(found) == 21 and record["time"]
    assert all(t["highway"] in osm.DRIVEN and s.length > 0 for s, t, _ in found)


@pytest.fixture(scope="module")
def made(g, real):
    from seattle.export import Block
    return markings.export(Block(g, *real))


@network
def test_the_block_gets_only_what_has_a_reason(made):
    facts, arrays = made
    stops = [f["attributes"]["UNITID"] for f in fetch.layer("signs") if f["attributes"]["SIGNTYPE"] == "R1-1"]
    assert facts["stop_signs"] == stops == [] and facts["stop_bars"] == 0
    marked = [t for k, _, t, _ in osm.things()[0] if k == "crossing" and (t.get("crossing:markings", "no") != "no" or t.get("crossing") in ("marked", "zebra"))]
    assert marked == [] and facts["crosswalks"] == 0
    assert len(facts["crossings"]) == len(arrays["crossings"]) == 20
    assert set(arrays["strips"][:, 5]) == {markings.CENTRE} and {u["how"] for u in facts["units"]} == {"inferred"}
    assert {s["street"] for s in facts["streets"] if s["dashes"]} == {"Aloha Street"}


@network
def test_paint_lies_on_the_road_and_off_the_crossings(made, g):
    strips, places = made[1]["strips"].astype(float), made[1]["crossings"].astype(float)
    for x0, z0, x1, z1, *_ in strips:
        t = np.linspace(0, 1, 30)
        x, z = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
        assert markings._road(g, x, z).all()
        side = np.array([-(z1 - z0), x1 - x0]) / np.hypot(x1 - x0, z1 - z0)
        assert abs(markings.across(g, (x[15], z[15]), side) - markings.across(g, (x[15], z[15]), -side)) < 0.8
    near = [c for c in places if c[3] ** 2 > 0.5]  # those that cross a street along x
    for c in near:
        assert shapely.distance(shapely.Point(c[:2]), shapely.linestrings(strips[:, :4].reshape(-1, 2, 2))).min() > 2.6


@network
def test_what_the_page_must_say(made):
    (_, title, text), = markings.limits(made[0])
    assert "inferred" in title
    for word in ("estimated", "Stop bars: 0", "Painted crosswalks: 0", "20 crossings", "Aloha", "stone", "OpenStreetMap contributors", "Measured?"):
        assert word in text, word
