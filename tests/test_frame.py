import math

import numpy as np
import pyproj
import pytest

from seattle import fetch, frame


def test_3857_is_not_used_as_metres():
    k = 6378137 * math.pi / 180
    my = lambda a: 6378137 * math.log(math.tan(math.pi / 4 + math.radians(a) / 2))
    x0, _ = frame.from_3857(-122.3545 * k, my(47.6275))
    x1, _ = frame.from_3857(-122.3545 * k + 148.4, my(47.6275))
    assert abs((x1 - x0) - 100) < 0.5


def test_directions():
    x, z = frame.from_lonlat(-122.3545, 47.6275)
    assert x > 0 and z > 0  # east and south of the origin


def test_origin_is_zero():
    assert np.allclose(frame.from_lonlat(-122.3565, 47.62825), 0, atol=1e-6)


def test_distances_match_the_ellipsoid():
    # Independent check of scale and of both axes: geodesic distance on GRS80.
    geod = pyproj.Geod(ellps="GRS80")
    east = geod.inv(-122.3565, 47.62825, -122.3545, 47.62825)[2]
    south = geod.inv(-122.3565, 47.62825, -122.3565, 47.6275)[2]
    assert abs(frame.from_lonlat(-122.3545, 47.62825)[0] - east) < 0.001
    assert abs(frame.from_lonlat(-122.3565, 47.6275)[1] - south) < 0.001


def test_all_three_inputs_give_the_same_point():
    # Same longitude and latitude through each route: no datum shift anywhere.
    lon, lat = np.array([-122.3565, -122.3545, -122.353]), np.array([47.62825, 47.6275, 47.629])
    want = np.array(frame.from_lonlat(lon, lat))
    e, n = pyproj.Proj("EPSG:2926")(lon, lat)  # US survey feet
    mx = np.radians(lon) * 6378137
    my = 6378137 * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))
    assert want.shape == (2, 3)
    assert np.allclose(frame.from_2926(e, n), want, atol=1e-4)
    assert np.allclose(frame.from_3857(mx, my), want, atol=1e-4)


def test_block_is_160_m_around_its_centre():
    x0, z0, x1, z1 = frame.BLOCK
    x, z = frame.from_lonlat(-122.3545, 47.6275)
    assert np.allclose([x1 - x0, z1 - z0], 160)
    assert np.allclose([(x0 + x1) / 2, (z0 + z1) / 2], [x, z])


def ten_street_lengths():
    streets = sorted(fetch.layer("streets"), key=lambda f: -f["attributes"]["Shape__Length"])[:10]
    assert len(streets) == 10
    return [(f["geometry"].length, f["attributes"]["Shape__Length"]) for f in streets]


@pytest.mark.network
def test_ten_city_lengths_survive_conversion():
    # 10 longest street segments: local length against Shape__Length in US survey feet
    for local_m, feet in ten_street_lengths():
        assert abs(local_m - feet * 0.3048006096) / local_m < 0.001
