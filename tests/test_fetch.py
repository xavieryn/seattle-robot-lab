import io
import json
import urllib.error
from pathlib import Path

import laspy
import numpy as np
import pytest

from seattle import fetch, frame

# Lon/lat box that holds exactly 14 street segments.
FOURTEEN = (-122.355566, 47.626781, -122.353434, 47.628219)
E, N = 1265400.0, 232700.0  # a point on the block, EPSG:2926 feet


def reply(features, more=False):
    return json.dumps({"features": features, "exceededTransferLimit": more}).encode()


def tree(i, status="INSVC"):
    return {"attributes": {"OBJECTID": i, "CURRENT_STATUS": status}, "geometry": {"x": E, "y": N + i}}


def ring(x0, y0, x1, y1):
    return [[E + x0, N + y0], [E + x0, N + y1], [E + x1, N + y1], [E + x1, N + y0], [E + x0, N + y0]]


@pytest.fixture(autouse=True)
def no_count_request(request, monkeypatch):
    """Offline tests answer page requests only; the count check has its own tests."""
    if not request.node.get_closest_marker("network") and "server_count" not in request.fixturenames:
        monkeypatch.setattr(fetch, "_check_count", lambda *a: None)


@pytest.fixture
def server_count(monkeypatch):
    """One page of three trees from a server that says it holds `said`."""
    def start(said, more=False, features=(1, 2, 3)):
        def answer(url):
            if "returnCountOnly=true" in url:
                return json.dumps({"count": said}).encode()
            first = "resultOffset=0" in url
            return reply([tree(i) for i in features] if first else [], more=more)
        monkeypatch.setattr(fetch, "_open", answer)
    return start


def test_count_is_checked_with_the_server(tmp_path, server_count):
    server_count(3)
    assert len(fetch.layer("trees", cache=tmp_path)) == 3
    for said, more in ((4, False), (2, False), (3, True)):  # the last: an empty page, yet "more remains"
        server_count(said, more)
        folder = tmp_path / f"{said}{more}"
        with pytest.raises(RuntimeError, match="trees"):
            fetch.layer("trees", cache=folder)
        assert not (folder / "trees.json").exists()


@pytest.mark.network
def test_partial_download_is_repeated(tmp_path):
    (tmp_path / "streets.json.part").write_text('{"feat')
    assert len(fetch.layer("streets", cache=tmp_path, box=FOURTEEN)) == 14


def test_every_page_is_read_then_cached(tmp_path, monkeypatch):
    urls = []
    pages = [reply([tree(1), tree(2)], more=True), reply([tree(3)])]
    monkeypatch.setattr(fetch, "_open", lambda url: (urls.append(url), pages.pop(0))[1])
    assert len(fetch.layer("ramps", cache=tmp_path)) == 3
    assert "resultOffset=2" in urls[1] and "outSR=2926" in urls[0]
    assert len(fetch.layer("ramps", cache=tmp_path)) == 3  # no third request
    assert not list(tmp_path.glob("*.part"))
    source = json.loads((tmp_path / "sources.json").read_text())["ramps"]
    assert source["count"] == 3 and source["url"] == urls[0] and source["time"]


def test_cache_of_another_box_is_not_reused(tmp_path, monkeypatch):
    pages = [reply([tree(1)]), reply([tree(1), tree(2)])]
    monkeypatch.setattr(fetch, "_open", lambda url: pages.pop(0))
    assert len(fetch.layer("ramps", cache=tmp_path)) == 1
    assert len(fetch.layer("ramps", cache=tmp_path, box=FOURTEEN)) == 2


def test_failed_download_leaves_no_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "_open", lambda url: b'{"error": {"code": 400}}')
    with pytest.raises(RuntimeError):
        fetch.layer("streets", cache=tmp_path)
    assert not (tmp_path / "streets.json").exists()


def test_only_trees_in_service_are_kept(tmp_path, monkeypatch):
    page = reply([tree(1), tree(2, "REMOVED"), tree(3, "PLANNED")])
    monkeypatch.setattr(fetch, "_open", lambda url: page)
    assert [t["attributes"]["OBJECTID"] for t in fetch.layer("trees", cache=tmp_path)] == [1]


@pytest.mark.parametrize("name, path, fields", [("trees", "SDOT_Trees_CDL/FeatureServer/0", "*"),
                                                ("driveways", "Driveways_and_Parking_Lots/FeatureServer/10", "OBJECTID,POLLUT_TYPE")])
def test_layers_ask_for_their_table_and_only_the_fields_in_use(tmp_path, monkeypatch, name, path, fields):
    urls = []
    monkeypatch.setattr(fetch, "_open", lambda url: (urls.append(url), b'{"features": []}')[1])
    fetch.layer(name, cache=tmp_path)
    assert f"/{path}/query?" in urls[0] and urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)["outFields"] == [fields]


def test_shapes_are_in_local_metres_with_holes(tmp_path, monkeypatch):
    rings = [ring(0, 0, 100, 100), ring(40, 40, 60, 60), ring(200, 0, 210, 10)]
    page = reply([{"attributes": {}, "geometry": {"rings": rings}}])
    monkeypatch.setattr(fetch, "_open", lambda url: page)
    shape = fetch.layer("buildings", cache=tmp_path)[0]["geometry"]
    assert shape.is_valid and shape.geom_type == "MultiPolygon"
    # State Plane is 21 ppm off true length here, so areas get twice the 0.001 allowed for lengths.
    area = (100**2 - 20**2 + 10**2) * 0.3048006096**2
    assert abs(shape.area - area) / area < 0.002
    x, z = frame.from_2926(E, N)
    assert np.allclose([shape.bounds[0], shape.bounds[3]], [x, z], atol=1)  # north is smaller z


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "", {}, None)


@pytest.fixture
def server(monkeypatch):
    """Replies in order; an exception is raised, the last one repeats. No real waiting."""
    calls, waits = [], []

    def start(*replies):
        def answer(url):
            calls.append(url)
            r = replies[min(len(calls), len(replies)) - 1]
            if isinstance(r, Exception):
                raise r
            return r

        monkeypatch.setattr(fetch, "_open", answer)
        monkeypatch.setattr(fetch.time, "sleep", waits.append)
        return calls

    return start


TEMPORARY = {
    "408": http_error(408), "429": http_error(429), "503": http_error(503),
    "timeout": TimeoutError(), "200 with 500": b'{"error": {"code": 500}}',
    "200 with 504": b'{"error": {"code": 504}}', "200 with 429": b'{"error": {"code": 429}}',
}


@pytest.mark.parametrize("failure", TEMPORARY.values(), ids=TEMPORARY)
def test_temporary_failure_is_retried_with_a_limit(tmp_path, server, failure):
    calls = server(failure, failure, reply([tree(1)]))
    assert len(fetch.layer("ramps", cache=tmp_path)) == 1 and len(calls) == 3
    calls.clear()
    server(failure)
    with pytest.raises(Exception):
        fetch.layer("streets", cache=tmp_path)
    assert len(calls) == 4
    assert not (tmp_path / "streets.json").exists()


@pytest.mark.parametrize("failure", [http_error(404), b'{"error": {"code": 400}}'], ids=["404", "200 with 400"])
def test_permanent_failure_is_not_retried(tmp_path, server, failure):
    calls = server(failure)
    with pytest.raises(Exception):
        fetch.layer("ramps", cache=tmp_path)
    assert len(calls) == 1


@pytest.mark.parametrize("damage", ["", '{"feat', "[]", "{}", '{"features": 3}'])
def test_damaged_layer_is_downloaded_again(tmp_path, server, damage):
    calls = server(reply([tree(1)]))
    fetch.layer("ramps", cache=tmp_path)
    (tmp_path / "ramps.json").write_text(damage)
    assert len(fetch.layer("ramps", cache=tmp_path)) == 1 and len(calls) == 2


def test_damaged_sources_file_is_rebuilt(tmp_path, server):
    server(reply([tree(1)]))
    fetch.layer("ramps", cache=tmp_path)
    (tmp_path / "sources.json").write_text('{"tre')
    fetch.layer("ramps", cache=tmp_path)
    assert json.loads((tmp_path / "sources.json").read_text())["ramps"]["count"] == 1


def test_changed_layer_code_refreshes_the_cache(tmp_path, server, monkeypatch):
    calls = server(reply([tree(1)]))
    fetch.layer("ramps", cache=tmp_path)
    monkeypatch.setattr(fetch, "PAGE", 1000)
    fetch.layer("ramps", cache=tmp_path)
    assert len(calls) == 2
    original = fetch._download_layer
    monkeypatch.setattr(fetch, "_download_layer", lambda *a: original(*a))
    fetch.layer("ramps", cache=tmp_path)
    assert len(calls) == 3


def test_trees_stay_pinned_until_asked(tmp_path, server, monkeypatch):
    calls = server(reply([tree(1)]), reply([tree(1), tree(2)]))
    fetch.layer("trees", cache=tmp_path)
    monkeypatch.setattr(fetch, "PAGE", 1000)  # new code refreshes other layers, not this one
    assert len(fetch.layer("trees", cache=tmp_path)) == 1 and len(calls) == 1
    assert len(fetch.layer("trees", cache=tmp_path, refresh=True)) == 2 and len(calls) == 2
    assert len(fetch.layer("trees", cache=tmp_path)) == 2 and len(calls) == 2


@pytest.mark.parametrize("record", ['{"tre', "", "[]", None])
def test_a_damaged_record_never_replaces_pinned_trees(tmp_path, server, record):
    calls = server(reply([tree(1)]), reply([tree(1), tree(2)]))
    fetch.layer("trees", cache=tmp_path)
    for file in tmp_path.rglob("sources.json"):
        file.unlink() if record is None else file.write_text(record)
    assert len(fetch.layer("trees", cache=tmp_path)) == 1 and len(calls) == 1


def test_damaged_pinned_trees_are_not_replaced_unasked(tmp_path, server):
    calls = server(reply([tree(1)]), reply([tree(1), tree(2)]))
    fetch.layer("trees", cache=tmp_path)
    (tmp_path / "pinned" / "trees.json").write_text('{"feat')
    with pytest.raises(RuntimeError, match="refresh"):
        fetch.layer("trees", cache=tmp_path)
    assert len(calls) == 1 and len(fetch.layer("trees", cache=tmp_path, refresh=True)) == 2


def test_a_damaged_record_leaves_the_others(tmp_path, server):
    calls = server(reply([tree(1)]), reply([tree(1)]), reply([tree(1)]))
    for name in ("ramps", "sidewalks"):
        fetch.layer(name, cache=tmp_path)
    file = tmp_path / "sources.json"
    whole = file.read_text()
    before = json.loads(whole)
    for damaged in (whole.replace('"count": 1', '"count": ', 1), whole[:-20]):  # the first record, then the last
        file.write_text(damaged)
        hurt = "ramps" if damaged[-20:] == whole[-20:] else "sidewalks"
        other = {"ramps": "sidewalks", "sidewalks": "ramps"}[hurt]
        done = len(calls)
        fetch.layer(other, cache=tmp_path)
        assert len(calls) == done  # its record still counts
        fetch.layer(hurt, cache=tmp_path)
        after = json.loads(file.read_text())
        assert after[other] == before[other] and after[hurt]["count"] == 1 and len(calls) == done + 1
        file.write_text(whole)


@pytest.mark.parametrize("name", fetch.PINNED)
def test_the_repository_holds_every_pinned_layer(name):
    """With its date, its count and no field we did not ask for."""
    features = json.loads((fetch.PINNED_DIR / f"{name}.json").read_text())["features"]
    source = fetch.source(name)
    assert len(features) == source["count"] > 0 and source["time"].startswith("2026-12-31")
    if name in fetch.FIELDS:
        assert {k for f in features for k in f["attributes"]} == {"OBJECTID", *fetch.FIELDS[name]}


def test_the_repository_holds_the_trees():
    """A fresh clone, with nothing downloaded, gets the same trees and knows their date."""
    features = json.loads((fetch.PINNED_DIR / "trees.json").read_text())["features"]
    source = json.loads((fetch.PINNED_DIR / "sources.json").read_text())["trees"]
    assert len(features) == source["count"] == 122 and source["time"].startswith("2026-12-31")
    assert fetch.source("trees") == source
    assert len(fetch.layer("trees")) == sum(f["attributes"]["CURRENT_STATUS"] == "INSVC" for f in features)



@pytest.fixture
def fake_lidar(monkeypatch):
    """One small LiDAR file: 6 points in the box, of which 1 withheld, 1 class 7 and 1 class 18."""
    west, south, east, north = fetch._box_3857(fetch.LIDAR_BOX)
    las = laspy.LasData(laspy.LasHeader(point_format=1, version="1.2"))
    las.header.scales, las.header.offsets = [0.01] * 3, [west, south, 0]
    las.x, las.y = np.linspace(west + 1, east - 1, 6), np.linspace(south + 1, north - 1, 6)
    las.z = np.arange(6) + 70.0
    las.classification = [2, 1, 1, 7, 18, 1]
    las.withheld = [0, 0, 1, 0, 0, 0]
    las.return_number, las.number_of_returns = [1, 2, 1, 1, 1, 3], [4] * 6
    las.gps_time = [302395408.0] * 5 + [302395934.0]
    data = io.BytesIO()
    las.write(data, do_compress=True)
    files = {"declared": 6, "downloads": 0}

    def answer(url):
        if url.endswith("ept.json"):
            half = 2.0**22
            return json.dumps({"bounds": [west - half, south - half, -half, west + half, south + half, half]}).encode()
        if "ept-hierarchy" in url:
            return json.dumps({"0-0-0-0": files["declared"]}).encode()
        files["downloads"] += 1
        return data.getvalue()

    monkeypatch.setattr(fetch, "_open", answer)
    monkeypatch.setattr(fetch, "_check_alignment", lambda *a: None)
    return files


def test_withheld_and_noise_points_are_dropped(tmp_path, fake_lidar):
    p = fetch.lidar(cache=tmp_path)
    assert p[:, 2].tolist() == [70, 71, 75] and p[:, 3].tolist() == [2, 1, 1]
    assert p[:, 4].tolist() == [1, 2, 3]


def test_flight_date_comes_from_the_points(tmp_path, fake_lidar):
    fetch.lidar(cache=tmp_path)
    assert fetch.flown(tmp_path) == "2021-04-14T00:29:50+00:00"
    assert fetch.flown_there(tmp_path) == "2021-04-13T17:29:50-07:00"


def test_lidar_file_with_missing_points_is_refused(tmp_path, fake_lidar):
    fake_lidar["declared"] = 7
    with pytest.raises(RuntimeError, match="7"):
        fetch.lidar(cache=tmp_path)
    assert not (tmp_path / "lidar.npz").exists()


@pytest.mark.parametrize("damage", ["empty", "cut", "flipped", "text"])
def test_damaged_lidar_is_downloaded_again(tmp_path, fake_lidar, damage):
    want = fetch.lidar(cache=tmp_path)
    path = tmp_path / "lidar.npz"
    good = path.read_bytes()
    bad = bytearray(good)
    bad[len(bad) // 2] ^= 255
    path.write_bytes({"empty": b"", "cut": good[: len(good) // 2], "flipped": bytes(bad), "text": b"hello"}[damage])
    assert np.array_equal(fetch.lidar(cache=tmp_path), want)
    if damage != "flipped":  # a flipped byte may land where it changes nothing
        assert fake_lidar["downloads"] == 2


def test_changed_lidar_filter_refreshes_the_cache(tmp_path, fake_lidar, monkeypatch):
    assert len(fetch.lidar(cache=tmp_path)) == 3
    assert len(fetch.lidar(cache=tmp_path)) == 3 and fake_lidar["downloads"] == 1
    monkeypatch.setattr(fetch, "NOISE", (7,))
    assert len(fetch.lidar(cache=tmp_path)) == 4 and fake_lidar["downloads"] == 2


def walls(dx, dz, n=100, ways=((1, 0), (-1, 0), (0, 1), (0, -1))):
    """Walls whose roofs stop 0.1 m past the outline, seen by a LiDAR that needs (dx, dz) added."""
    out = np.array([ways[i % len(ways)] for i in range(n)], float)
    return np.column_stack([out, 0.1 - out @ [dx, dz]])


def align(tmp_path, monkeypatch, found, key="a"):
    tmp_path.mkdir(exist_ok=True)
    monkeypatch.setattr(fetch, "layer", lambda *a, **k: [])
    monkeypatch.setattr(fetch, "wall_offsets", lambda *a: found)
    fetch._check_alignment(tmp_path, fetch.BOX, np.zeros((0, 5)), key)


def test_alignment_is_recorded_and_follows_the_lidar(tmp_path, monkeypatch):
    read = lambda: json.loads((tmp_path / "sources.json").read_text())["lidar_alignment"]
    align(tmp_path, monkeypatch, walls(0.1, -0.05))
    assert (read()["dx"], read()["dz"], read()["walls"]) == (0.1, -0.05, 100)
    align(tmp_path, monkeypatch, walls(0.0, 0.2), key="b")
    assert (read()["dx"], read()["dz"]) == (0, 0.2)


@pytest.mark.parametrize("found, message", [
    (walls(0.2, 0.2), "0.28 m"),
    (walls(0, 0, n=12), "too few"),
    (walls(0, 0, ways=((1, 0), (-1, 0))), "too few"),  # says nothing about z
    (np.zeros((0, 3)), "too few"),
])
def test_bad_alignment_is_an_error_every_time(tmp_path, monkeypatch, found, message):
    for _ in range(2):
        with pytest.raises(RuntimeError, match=message):
            align(tmp_path, monkeypatch, found)


@pytest.mark.network
def test_alignment_record_is_current(points):
    sources = json.loads((fetch.RAW / "sources.json").read_text())
    dx, dz = fetch.roof_shift(points, fetch.layer("buildings"))
    record = sources["lidar_alignment"]
    assert np.allclose([record["dx"], record["dz"]], [dx, dz], atol=0.001)


@pytest.fixture(scope="module")
def points():
    return fetch.lidar()


@pytest.mark.network
def test_lidar_covers_block_and_margin(points):
    assert points.ndim == 2 and points.shape[1] == 5
    x0, z0, x1, z1 = frame.BLOCK
    assert np.allclose(points[:, :2].min(0), [x0 - 100, z0 - 100], atol=0.5)
    assert np.allclose(points[:, :2].max(0), [x1 + 100, z1 + 100], atol=0.5)


REFERENCE = json.loads((Path(__file__).parent / "fixtures" / "lidar_reference.json").read_text())


def check_against_usgs(points):
    """USGS elevation service heights, and point counts read from USGS's files by another program."""
    # Heights: median ground point within 1 m of each spot that has open ground.
    ground, gaps = points[points[:, 3] == 2], []
    for spot in REFERENCE["heights"]:
        x, z = frame.from_lonlat(spot["lon"], spot["lat"])
        near = ground[np.hypot(ground[:, 0] - x, ground[:, 1] - z) < 1, 2]
        if len(near) >= 3:
            gaps.append(np.median(near) - spot["elevation"])
    assert len(gaps) >= 12
    assert abs(np.median(gaps)) < 0.1 and np.percentile(np.abs(gaps), 90) < 0.5
    # Counts: exact, in 10 x 10 parts of the box, per return number.
    want = np.array(REFERENCE["counts"]["by_row_column_return"])
    assert points[:, 4].max() < want.shape[2]
    west, south, east, north = REFERENCE["box"]
    lon, lat = frame.to_lonlat(points[:, 0], points[:, 1])
    m = (lon >= west) & (lon < east) & (lat >= south) & (lat < north)
    got = np.zeros_like(want)
    row, col = ((lat - south) / (north - south) * 10)[m], ((lon - west) / (east - west) * 10)[m]
    np.add.at(got, (row.astype(int), col.astype(int), points[m, 4].astype(int)), 1)
    assert np.array_equal(got, want)


@pytest.mark.network
def test_lidar_matches_usgs(points):
    check_against_usgs(points)
    read = json.loads((fetch.RAW / "sources.json").read_text())["lidar"]["nodes"]
    assert read == sorted(REFERENCE["counts"]["files"])  # also files that only touch the outer edge


def with_column(points, i, values):
    return np.column_stack([points[:, :i], values, points[:, i + 1 :]])


DAMAGE = {
    "3 m high": lambda p: p + [0, 0, 3, 0, 0],
    "0.3 m high": lambda p: p + [0, 0, 0.3, 0, 0],
    "heights x1.1": lambda p: p * [1, 1, 1.1, 1, 1],
    "3 points missing": lambda p: np.delete(p, [1000, 200000, 400000], axis=0),
    "return number off by one": lambda p: p + [0, 0, 0, 0, 1],
    "return number all 1": lambda p: with_column(p, 4, np.ones(len(p))),
    "x and z swapped": lambda p: p[:, [1, 0, 2, 3, 4]],
}


@pytest.mark.network
@pytest.mark.parametrize("damage", DAMAGE.values(), ids=DAMAGE)
def test_usgs_check_notices(points, damage):
    with pytest.raises(AssertionError):
        check_against_usgs(damage(points))


@pytest.mark.network
def test_lidar_roofs_line_up_with_buildings(points):
    assert np.hypot(*fetch.roof_shift(points, fetch.layer("buildings"))) <= 0.25


@pytest.mark.network
def test_roof_shift_finds_a_known_shift(points):
    buildings = fetch.layer("buildings")
    moved = points + [0.4, -0.3, 0, 0, 0]
    change = np.subtract(fetch.roof_shift(moved, buildings), fetch.roof_shift(points, buildings))
    assert np.allclose(change, [-0.4, 0.3], atol=0.1)
