import numpy as np

from seattle import drive, trial


def result(end, slid=0.0, seconds=40.0):
    return drive.Result(end, np.zeros((0, 7), np.float32), int(slid > .5), seconds, 10.0, slid)


def test_every_driver_meets_the_same_conditions():
    todo, drivers = trial.conditions(), trial.drivers()
    assert drivers[0] == "map" and {d.rsplit("_", 1)[0] for d in drivers[1:]} >= {"summer", "winter", "mixed"}
    for how in (trial.SUMMER, trial.WINTER, trial.DEEP):
        assert [d for d, what, h in todo if not what and h == how] == drivers
    assert trial.COUNT == 100 and len(todo) == len({repr(q) for q in todo})
    for name in ("curbs_5cm_higher", "curbs_5cm_lower", "any_corner", "two_unsure_ramps_closed"):  # as the plan asks, in both seasons
        assert sum(what == name for _, what, _ in todo) == 2


def test_a_row_counts_every_end_once():
    got = [(result("arrived"), True), (result("arrived", seconds=60), True), (result("stuck", 2), False), (result("no_route"), False)]
    r = trial.row("map", "", trial.WINTER, got)
    assert r["deliveries"] == 4 == sum(r[e] for e in drive.ENDS) and r["arrived"] == 2 and r["can_be_done"] == 2
    assert r["median_seconds"] == 50 and r["metres_slid"] == 2 and r["slides"] == 1 and r["snow_cm"] == 2 and r["case"] == "normal"


def test_what_is_told_is_the_middle_and_the_spread():
    rows = [trial.row(f"mixed_{k}", "", trial.SUMMER, [(result("arrived" if i < n else "hit"), True) for i in range(10)]) for k, n in ((1, 9), (2, 4), (3, 8))]
    told, = trial.told(rows)
    assert told["arrived"] == "8 (4 to 9)" and told["driver"] == "learned in both seasons" and told["runs of 100"] == 3 and told["snow"] == ""
