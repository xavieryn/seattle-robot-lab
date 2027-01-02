import numpy as np

import pytest
from test_drive import city, order, town

from seattle import drive, env, replay, trial
from seattle.ground import BUILDING


def result(end, slid=0.0, seconds=40.0, can=True):
    return trial.Run(drive.Result(end, np.zeros((0, 7), np.float32), int(slid > .5), seconds, 10.0, slid), can, 2, 0.3)


def test_every_driver_meets_the_same_conditions():
    todo, drivers = trial.conditions(), trial.drivers()
    assert drivers[0] == "map" and {d.rsplit("_", 1)[0] for d in drivers[1:]} >= {"summer", "winter", "mixed"}
    for how in (trial.SUMMER, trial.WINTER, trial.DEEP):
        assert [d for d, what, h in todo if not what and h == how] == drivers
    assert trial.COUNT == 100 and len(todo) == len({repr(q) for q in todo})
    for name in ("curbs_5cm_higher", "curbs_5cm_lower", "any_corner", "two_unsure_ramps_closed"):  # as the plan asks, in both seasons
        assert sum(what == name for _, what, _ in todo) == 2


def test_a_row_counts_every_end_once():
    got = [result("arrived", .25), result("arrived", seconds=60), result("stuck", 2, can=False), result("no_route", can=False), result("hit")]
    r = trial.row("map", "", trial.WINTER, got)
    assert r["deliveries"] == 5 == sum(r[e] for e in drive.ENDS) and r["arrived"] == 2 and r["can_be_done"] == 3 and r["arrived_of_those"] == 2 and r["slid_of_those"] == .2
    assert [trial.row("map", "", dict(trial.WINTER, case=c), got)["case"] for c in ("low", "high")] == ["low", "high"]
    assert r["median_seconds"] == 50 and r["metres_slid"] == 2.2 and r["stops"] == 10 and r["closest_cm"] == 30 and r["slides"] == 1 and r["snow_cm"] == 2 and r["case"] == "normal"


def test_what_is_told_is_the_middle_and_the_spread():
    rows = [trial.row(f"mixed_{k}", "", trial.SUMMER, [result("arrived" if i < n else "hit") for i in range(10)]) for k, n in ((1, 9), (2, 4), (3, 8))]
    told, = trial.told(rows)
    assert told["arrived"] == "8 (4 to 9)" and told["driver"] == "learned in both seasons" and told["runs of 100"] == 3 and told["snow"] == ""


def test_every_setting_reaches_the_run(monkeypatch):
    """A row that repeats the plain case because a setting got lost would look like a finding."""
    worlds, runs = [], []
    g = town()
    w, d = city(g), order((10, 25.5), (40, 25.5))
    monkeypatch.setattr(trial, "_world", lambda **how: worlds.append(how) or w)
    monkeypatch.setattr(drive, "run", lambda order, season, **how: runs.append((season, how)) or drive.Result("no_route", np.zeros((0, 7)), 0, 0, 0, 0))
    monkeypatch.setattr(trial._start, "orders", [d], raising=False)
    for driver, what, how in trial.conditions():
        trial.one((driver, tuple(how.items()), 0))
        season, got = runs[-1]
        sent = {"season": season, **worlds[-1], **{k: v for k, v in got.items() if k not in ("world", "act")}}
        light = {k: how[k] for k in ("dark", "lit") if k in how}
        assert sent == {k: v for k, v in how.items() if k not in light} and got["world"] is w
        if driver == "map":
            assert got["act"] is None and not light
        else:
            assert np.array_equal(got["act"].eyes, env.eyes(**light))
    assert not np.array_equal(env.eyes(dark=1.0, lit=False), env.eyes()) and sum("torque" in how for _, how in runs) == 4


def test_the_mark_follows_everything_a_result_hangs_on(monkeypatch, tmp_path):
    files = trial.inputs()
    names = {f.name for f in files}
    assert {"drive.py", "robot.py", "env.py", "sight.json", "trees.json", "draws.json", "mixed_1.npz", "uv.lock"} <= names
    assert not names & {"trials.csv", "trials.json", "runs.npz"}  # what it writes itself
    copies = []
    for k, f in enumerate(files):
        copies.append(tmp_path / f"{k}_{f.name}")
        copies[-1].write_bytes(f.read_bytes())
    monkeypatch.setattr(trial, "inputs", lambda: copies)
    marks = {trial._mark()}
    for f in copies:
        f.write_bytes(f.read_bytes() + b" ")
        marks.add(trial._mark())
    assert len(marks) == len(files) + 1


def test_stops_and_the_closest_wall():
    still, go = np.zeros((10, 2)), np.column_stack([np.arange(1, 11) * .2, np.zeros(10)])
    xz = np.vstack([still, go, np.repeat(go[-1:], 6, 0), go + go[-1], np.repeat(2 * go[-1:], 3, 0), go + 2 * go[-1]])  # the wait at the start and the short one do not count
    path = np.column_stack([xz + 10, np.zeros(len(xz)), np.ones(len(xz)), np.zeros((len(xz), 3))])
    assert trial.stops(path) == 1
    blocked = np.zeros((600, 600), bool)
    blocked[220:230, 200:400] = True  # from z = 11
    assert trial.closest(path, np.zeros(2), env.clear(blocked)) == pytest.approx(1 - env.HALF[1], abs=.04)


@pytest.mark.network
def test_the_test_shares_nothing_with_practice():
    from seattle import train
    g, houses, plants, plan, blocked = trial.block()
    w = drive.world(g, houses, plants, plan, blocked)
    test = trial.orders(w)
    learn, choose = train.errands(w)
    ends = lambda ds: {frozenset((d.start, d.goal)) for d in ds}
    assert len(test) == 100 == len({(d.start, d.goal) for d in test}) and len(learn) > 150 and len(choose) == train.CHOOSING
    assert not ends(test) & ends(learn + choose) and not ends(learn) & ends(choose)
    assert min(drive.along(g, d.route, drive.HELD) for d in test) > 15 and max(drive.along(g, d.route, drive.HELD) for d in learn + choose) < .5
