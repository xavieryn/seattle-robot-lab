import math

import pytest

from seattle.sight import CASES, TABLE, WEATHER, reach, sight


def test_rain_shortens_the_laser_as_the_source_says():
    """Goodin et al. 2019: z = R exp(-0.01 rain^0.6 z), R the reach in clear air, here 6 m; for their 100 m it gives the 45% they print."""
    for name, rain in (("light rain", 2.5), ("heavy rain", 10)):
        fade = TABLE["conditions"][name]["fade_per_m"]
        assert fade == pytest.approx(.01 * rain ** .6, abs=5e-5)
        z = reach(6, fade)
        assert z == pytest.approx(6 * math.exp(-fade * z), abs=1e-6) and z < 6
    assert sight("clear").lidar == 6 and sight("rain").lidar == pytest.approx(5.46, abs=.03) and reach(100, .01 * 2.5 ** .6) == pytest.approx(45.5, abs=.3)
    assert "20%" in TABLE["sources"]["laser_m"]


def test_nothing_is_seen_beyond_the_ceiling():
    for weather in WEATHER:
        for dark in (0, .4, 1):
            for case in CASES:
                s = sight(weather, dark, case=case)
                assert s.curb < s.person < s.car <= TABLE["ceiling_m"] == 61


@pytest.mark.parametrize("weather", WEATHER)
def test_night_never_helps(weather):
    day, night, unlit = sight(weather), sight(weather, 1), sight(weather, 1, lit=False)
    assert day.person >= night.person >= unlit.person and day.curb >= night.curb >= unlit.curb
    assert day.noise <= night.noise <= unlit.noise and day.missed <= night.missed <= unlit.missed


def test_the_worst_of_weather_and_light_counts():
    s = sight("rain", 1)
    assert s.names == ("light rain", "night, street lights") and (s.person, s.curb, s.noise, s.lidar) == (15, 3.5, .02, sight("rain").lidar)
    assert sight("clear", low_sun=True).person == 12 and sight("overcast", low_sun=True).person == 25


def test_cases_go_from_worst_to_best():
    low, normal, high = (sight("fog", case=c) for c in CASES)
    assert low.person < normal.person < high.person and low.noise > normal.noise > high.noise
