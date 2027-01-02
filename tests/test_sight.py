import pytest

from seattle.sight import CASES, TABLE, WEATHER, sight


def test_rain_shortens_the_laser_as_the_source_says():
    assert sight("clear").lidar == 1 and sight("rain").lidar == .6 and TABLE["conditions"]["heavy rain"]["lidar_share"] == .45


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
    assert s.names == ("light rain", "night, street lights") and (s.person, s.curb, s.noise, s.lidar) == (15, 3.5, .02, .6)
    assert sight("clear", low_sun=True).person == 12 and sight("overcast", low_sun=True).person == 25


def test_cases_go_from_worst_to_best():
    low, normal, high = (sight("fog", case=c) for c in CASES)
    assert low.person < normal.person < high.person and low.noise > normal.noise > high.noise
