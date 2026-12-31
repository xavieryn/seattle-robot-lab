import json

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


@pytest.mark.network
def test_partial_download_is_repeated(tmp_path):
    (tmp_path / "streets.json.part").write_text('{"feat')
    assert len(fetch.layer("streets", cache=tmp_path, box=FOURTEEN)) == 14


def test_every_page_is_read_then_cached(tmp_path, monkeypatch):
    urls = []
    pages = [reply([tree(1), tree(2)], more=True), reply([tree(3)])]
    monkeypatch.setattr(fetch, "_get", lambda url: (urls.append(url), pages.pop(0))[1])
    assert len(fetch.layer("trees", cache=tmp_path)) == 3
    assert "resultOffset=2" in urls[1] and "outSR=2926" in urls[0]
    assert len(fetch.layer("trees", cache=tmp_path)) == 3  # no third request
    assert not list(tmp_path.glob("*.part"))
    source = json.loads((tmp_path / "sources.json").read_text())["trees"]
    assert source["count"] == 3 and source["url"] == urls[0] and source["time"]


def test_cache_of_another_box_is_not_reused(tmp_path, monkeypatch):
    pages = [reply([tree(1)]), reply([tree(1), tree(2)])]
    monkeypatch.setattr(fetch, "_get", lambda url: pages.pop(0))
    assert len(fetch.layer("trees", cache=tmp_path)) == 1
    assert len(fetch.layer("trees", cache=tmp_path, box=FOURTEEN)) == 2


def test_failed_download_leaves_no_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "_get", lambda url: b'{"error": {"code": 400}}')
    with pytest.raises(RuntimeError):
        fetch.layer("streets", cache=tmp_path)
    assert not (tmp_path / "streets.json").exists()


def test_only_trees_in_service_are_kept(tmp_path, monkeypatch):
    page = reply([tree(1), tree(2, "REMOVED"), tree(3, "PLANNED")])
    monkeypatch.setattr(fetch, "_get", lambda url: page)
    assert [t["attributes"]["OBJECTID"] for t in fetch.layer("trees", cache=tmp_path)] == [1]


def test_shapes_are_in_local_metres_with_holes(tmp_path, monkeypatch):
    rings = [ring(0, 0, 100, 100), ring(40, 40, 60, 60), ring(200, 0, 210, 10)]
    page = reply([{"attributes": {}, "geometry": {"rings": rings}}])
    monkeypatch.setattr(fetch, "_get", lambda url: page)
    shape = fetch.layer("buildings", cache=tmp_path)[0]["geometry"]
    assert shape.is_valid and shape.geom_type == "MultiPolygon"
    # State Plane is 21 ppm off true length here, so areas get twice the 0.001 allowed for lengths.
    area = (100**2 - 20**2 + 10**2) * 0.3048006096**2
    assert abs(shape.area - area) / area < 0.002
    x, z = frame.from_2926(E, N)
    assert np.allclose([shape.bounds[0], shape.bounds[3]], [x, z], atol=1)  # north is smaller z


@pytest.fixture(scope="module")
def points():
    return fetch.lidar()


@pytest.mark.network
def test_lidar_covers_block_and_margin(points):
    assert points.ndim == 2 and points.shape[1] == 5
    x0, z0, x1, z1 = frame.BLOCK
    assert np.allclose(points[:, :2].min(0), [x0 - 20, z0 - 20], atol=0.5)
    assert np.allclose(points[:, :2].max(0), [x1 + 20, z1 + 20], atol=0.5)
    assert 10 < len(points) / 200**2 < 40  # points per square metre
    assert not np.isin(points[:, 3], [7, 18]).any()
    assert points[:, 4].min() >= 1


@pytest.mark.network
def test_lidar_elevation_is_metres_above_sea_level(points):
    # This side of Queen Anne hill is roughly 40 to 110 m; in feet it would be 130 to 360.
    ground = points[points[:, 3] == 2, 2]
    assert 30 < ground.min() and ground.max() < 120


@pytest.mark.network
def test_lidar_roofs_line_up_with_buildings(points):
    assert np.hypot(*fetch.roof_shift(points, fetch.layer("buildings"))) <= 0.25


@pytest.mark.network
def test_roof_shift_finds_a_known_shift(points):
    buildings = fetch.layer("buildings")
    moved = points + [0.4, -0.3, 0, 0, 0]
    change = np.subtract(fetch.roof_shift(moved, buildings), fetch.roof_shift(points, buildings))
    assert np.allclose(change, [-0.4, 0.3], atol=0.1)
