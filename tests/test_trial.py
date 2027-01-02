import numpy as np

import pytest
from test_drive import city, order, town

from seattle import drive, env, replay, trial
from seattle.ground import BUILDING


def result(end, slid=0.0, seconds=40.0):
    return trial.Run(drive.Result(end, np.zeros((0, 7), np.float32), int(slid > .5), seconds, 10.0, slid), 2, 0.3)


def test_every_driver_meets_the_same_conditions():
    todo, drivers = trial.conditions(), trial.drivers()
    assert drivers[0] == "map" and {d.rsplit("_", 1)[0] for d in drivers[1:]} >= {"summer", "winter", "mixed"}
    for how, more in ((trial.SUMMER, []), (trial.WINTER, ["season_map", "told_map"]), (trial.DEEP, ["season_map", "told_map"])):
        assert [d for d, what, h in todo if not what and h == how] == drivers + more
    assert (trial.SEED, trial.COUNT) == (1, 100) and len(todo) == len({repr(q) for q in todo})
    for name in trial.WHAT:  # as the plan asks, in both seasons
        assert sum(what == name for _, what, _ in todo) == 2
    assert trial.WHAT["curbs_5cm_higher"] == dict(curbs=.05) and trial.WHAT["curbs_5cm_lower"] == dict(curbs=-.05)
    assert trial.WHAT["weak_motors"]["torque"] < drive.robot.TORQUE < trial.WHAT["strong_motors"]["torque"]


def test_a_row_counts_every_end_once():
    got = [result("arrived", .25), result("arrived", seconds=60), result("stuck", 2), result("no_route"), result("hit")]
    can = [(True, True), (True, True), (False, True), (False, False), (True, True)]
    r = trial.row("map", "", trial.WINTER, got, can)
    assert r["deliveries"] == 5 == sum(r[e] for e in drive.ENDS) and r["arrived"] == 2
    assert (r["some_route_within_grip"], r["usual_route_within_grip"], r["arrived_of_usual"], r["slid_of_usual"]) == (4, 3, 2, .2)
    assert [trial.row("map", "", dict(trial.WINTER, case=c), got, can)["case"] for c in ("low", "high")] == ["low", "high"]
    assert r["median_seconds"] == 50 and r["metres_slid"] == 2.2 and r["stops"] == 10 and r["closest_cm"] == 30 and r["slides"] == 1 and r["snow_cm"] == 2 and r["case"] == "normal"


def test_what_is_told_is_the_middle_and_the_spread():
    rows = [trial.row(f"mixed_{k}", "", trial.SUMMER, [result("arrived" if i < n else "hit") for i in range(10)], [(True, True)] * 10) for k, n in ((1, 9), (2, 4), (3, 8))]
    told, = trial.told(rows)
    assert told["arrived"] == "8 (4 to 9)" and told["driver"] == "learned in both seasons" and told["runs of 100"] == 3 and told["snow"] == ""


def test_every_setting_reaches_the_run(monkeypatch):
    """A row that repeats the plain case because a setting got lost would look like a finding."""
    worlds, runs = [], []
    g = town()
    w, d, other = city(g), order((10, 25.5), (40, 25.5)), order((10, 25.5), (41, 25.5))
    monkeypatch.setattr(trial, "_world", lambda **how: worlds.append(how) or w)
    monkeypatch.setattr(trial, "season_route", lambda w, order, depth: ("season", depth))
    monkeypatch.setattr(drive, "run", lambda order, season_name, **how: runs.append((order, season_name, how)) or drive.Result("no_route", np.zeros((0, 7)), 0, 0, 0, 0))
    monkeypatch.setattr(trial._start, "orders", {False: [d], True: [other]}, raising=False)
    for driver, what, how in trial.conditions():
        trial.one((driver, tuple(how.items()), 0, "best"))
        sent, season, got = runs[-1]
        assert sent is (other if what == "unmarked_crossings" else d)
        kept = {"season": season, **worlds[-1], **{k: v for k, v in got.items() if k not in ("world", "act", "line")}}
        light = {k: how[k] for k in ("dark", "lit") if k in how}
        assert kept == {k: v for k, v in how.items() if k not in light} and got["world"] is w
        assert got["line"] == {"season_map": ("season", how.get("depth", .02)), "told_map": "best"}.get(driver)
        if driver.endswith("map"):
            assert got["act"] is None and not light
        else:
            assert np.array_equal(got["act"].eyes, env.eyes(**light))
            with np.load(replay.DATA / "brains" / f"{driver}.npz") as f:
                assert np.array_equal(got["act"].layers[0][0], f["w0"])
    assert not np.array_equal(env.eyes(dark=1.0, lit=False), env.eyes())


def steep_town():
    """The straight way west to east climbs a bank of 20%, on the south sidewalk only; the north one is level."""
    g = town(ramps=(8, 62))
    south = np.meshgrid(g.x, g.z)[1] > 23.9
    bank = .2 * np.minimum(np.clip(g.x - 30, 0, 5), np.clip(42 - g.x, 0, 5))
    g.H[:] = g.H + np.where(south, bank, 0).astype(np.float32)
    return g


def snowy(w, grip=.25, drag=.1):
    def change(name, case, depth, seed):
        season = drive.robot.patch(w.g.H, grip=grip if name == "winter" else .8, drag=drag if name == "winter" else 0)
        season.depth = depth
        return season
    w.make = change
    return w


def test_the_ceiling_looks_for_another_way(monkeypatch):
    w = snowy(city(steep_town()))
    d = order((12, 25.5), (58, 25.5), world=w)
    monkeypatch.setattr(trial, "_world", lambda **how: w)
    monkeypatch.setattr(trial._start, "orders", {False: [d]}, raising=False)
    trial._slopes.cache_clear()
    try:
        own, line = trial.ceiling(((), tuple(trial.SUMMER.items()), 0))
        assert own and np.array_equal(line, w.map.route(d.start, d.goal))
        own, round_ = trial.ceiling(((), tuple(trial.WINTER.items()), 0))
        assert not own and round_[:, 1].min() < 16 and drive.length(round_) > drive.length(line) + 10  # over to the north sidewalk and back
        w.g.H[:] = town(ramps=(8, 62)).H + .2 * np.minimum(np.clip(w.g.x - 30, 0, 5), np.clip(42 - w.g.x, 0, 5)).astype(np.float32)
        w.kept.clear()
        trial._slopes.cache_clear()
        assert trial.ceiling(((), tuple(trial.WINTER.items()), 0)) == (False, None)
    finally:
        trial._slopes.cache_clear()


def test_the_ceiling_is_judged_in_the_snow_of_the_row(monkeypatch):
    w = snowy(city(town()))
    monkeypatch.setattr(trial, "_world", lambda **how: w)
    for how in (dict(trial.DEEP), dict(trial.WINTER, case="low"), dict(trial.WINTER, seed=3)):
        seen = []
        monkeypatch.setattr(w, "season", lambda *a: seen.append(a))
        trial._season(w, how)
        assert seen == [(how["season"], how.get("case", "normal"), how.get("depth", .02), how.get("seed", drive.seasons.SEED))]


def test_who_knows_the_season_goes_round_the_bank_and_reads_no_grip():
    w = snowy(city(steep_town()))
    d = order((12, 25.5), (58, 25.5), world=w)
    w.season = None  # it may not look
    line = trial.season_route(w, d, .02)
    assert line[:, 1].min() < 16
    w = snowy(city(steep_town()))
    usual, other = drive.run(d, "winter", world=w), drive.run(d, "winter", world=w, line=line)
    assert usual.end == "stuck" and other.end == "arrived" and other.seconds < 60 + 2 * d.length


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
    both = trial.orders(w, drive.world(g, houses, plants, plan, blocked, any_corner=True))
    test, new = both[False], both[True]
    assert len(new) == 100 and all(w.map.route(d.start, d.goal) is None for d in new)
    learn, choose = train.errands(w)
    ends = lambda ds: {frozenset((d.start, d.goal)) for d in ds}
    assert len(test) == 100 == len({(d.start, d.goal) for d in test}) and len(learn) > 150 and len(choose) == train.CHOOSING
    assert not ends(test) & ends(learn + choose) and not ends(learn) & ends(choose)
    assert min(drive.along(g, d.route, drive.HELD) for d in test) > 15 and max(drive.along(g, d.route, drive.HELD) for d in learn + choose) < .5
