"""What weather and light do to what the robot sees. The page reads the same table, sight.json.

Only two things in it have a source: how much a laser scanner loses in rain, and that nothing is seen beyond 61 m. The rest are guesses.
"""
import json
from pathlib import Path
from typing import NamedTuple

TABLE = json.loads(Path(__file__).with_name("sight.json").read_text())
CASES = "low", "normal", "high"  # low sees least
WEATHER = {"clear": "clear day", "overcast": "overcast", "rain": "light rain", "fog": "fog", "snowfall": "falling snow"}
DUSK, NIGHT = 0.15, 0.7  # of world.sun.dark, 0 by day to 1 at night


class Sight(NamedTuple):
    person: float  # metres
    car: float
    curb: float
    noise: float  # metres, one sigma of the ground height
    missed: float  # share of looks that miss a thing
    false_alarms: float  # a minute
    lidar: float  # share of its range left
    names: tuple  # conditions it is made of


def sight(weather="clear", dark=0.0, low_sun=False, lit=True, case="normal"):
    """The worst of what the weather and the light allow, number by number. `low_sun`: into the camera, which only a clear sky gives."""
    names = [WEATHER[weather]]
    if dark >= NIGHT:
        names.append("night, street lights" if lit else "night, dark")
    elif dark >= DUSK:
        names.append("dusk")
    elif low_sun and weather == "clear":
        names.append("low sun")
    k, rows = CASES.index(case), [TABLE["conditions"][n] for n in names]
    far = lambda key: min(min(r[key][k] for r in rows), TABLE["ceiling_m"])
    return Sight(far("person_m"), far("car_m"), far("curb_m"), max(r["noise_cm"][2 - k] for r in rows) / 100, max(r["missed"] for r in rows),
                 max(r["false_per_minute"] for r in rows), min(r["lidar_share"] for r in rows), tuple(names))
