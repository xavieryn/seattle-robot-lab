"""The test: 100 deliveries for every driver and every condition, all in MuJoCo. Run by hand: `python -m seattle.trial`.

Every delivery uses one block of Ward Street that no driver practised on (drive.HELD); the rest of the block they know. Nothing is chosen by these numbers.
It takes an hour or more at full load; what is done is kept in build/trials and not done again, until anything in inputs() changes.
It writes data/pinned/trials.csv (a row for each driver and condition), trials.json (what the page shows) and runs.npz (some replays)."""
import csv
import hashlib
import json
import multiprocessing
import pickle
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

from seattle import drive, env, fetch, ground, replay, seasons, things

PINNED, KEPT = replay.DATA / "pinned", ground.BUILD / "trials"
SEED, COUNT = 1, 100
SUMMER, WINTER, DEEP = dict(season="summer"), dict(season="winter"), dict(season="winter", depth=0.05)
WHAT = dict(  # what the follower is also tried with, in summer and in the usual winter: settings of the world, and of the run
    full_load=dict(load=10.0), meal=dict(load=3.5), weak_motors=dict(torque=4.0), strong_motors=dict(torque=12.0),
    curbs_5cm_higher=dict(curbs=0.05), curbs_5cm_lower=dict(curbs=-0.05), unmarked_crossings=dict(any_corner=True))
WORLD, RUN, LIGHT = ("curbs", "any_corner"), ("load", "torque"), ("dark", "lit")
WRITES = "trials.csv", "trials.json", "runs.npz"
TRIES = drive.STEEP, 5.0, 100.0, 1e4  # how hard the ceiling's search avoids slopes, one after the other
KINDS = {"map": "follows the map", "season_map": "follows the map, knows the season", "told_map": "is told the grip of every spot",
         "summer": "learned in summer", "winter": "learned in winter", "mixed": "learned in both seasons"}


class Run(NamedTuple):
    result: drive.Result
    stops: int
    closest: float  # metres from its body to a building or trunk, the least


def drivers():
    """The follower, called map, and every brain there is."""
    return ["map"] + sorted(f.stem for f in replay.DATA.glob("brains/*.npz"))


def conditions():
    """(driver, name of what is different, settings).

    Three of them follow a route in the same way and do not learn. The route is what differs:
      map         the usual one, the same in every season. The trained drivers get it too: only their driving is learned
      season_map  goes round what is too steep for fresh snow. It knows that it is winter, how deep the snow is, the measured heights of the bare
                  ground, and the grip and drag we take for fresh snow in the normal case. Not what is salted, where ice is, nor the real grip
      told_map    knows the grip and drag of every spot, which nobody could. It keeps to the usual route where env.possible() allows that, which is too hopeful in 5 cm of snow
    In summer all three are one."""
    out = [(d, "", s) for s in (SUMMER, WINTER, DEEP) for d in drivers()]
    out += [(d, "", s) for s in (WINTER, DEEP) for d in ("season_map", "told_map")]
    out += [(d, "", dict(WINTER, case=c)) for c in ("low", "high") for d in ("map", "season_map")]
    out += [("map", "", dict(WINTER, depth=d)) for d in (0.01, 0.03, 0.08, 0.10)]
    out += [(d, f"other_winter_{k}", dict(WINTER, seed=k)) for k in range(5) for d in ("map", "season_map")]
    out += [("map", name, dict(s, **how)) for name, how in WHAT.items() for s in (SUMMER, WINTER)]
    out += [(d, name, dict(SUMMER, dark=1.0, lit=lit)) for name, lit in (("night_street_lights", True), ("night_dark", False)) for d in drivers() if d.startswith("mixed")]
    return out


def block():
    g, points = ground.build(), fetch.lidar()
    houses, plants = things.buildings(fetch.layer("buildings"), points, g), things.trees(fetch.layer("trees"), points, g, fetch.flown())
    return g, houses, plants, seasons.lay(g, houses, plants), things.blocked(g, houses, plants)


@lru_cache(3)
def _world(**how):
    return drive.world(*_start.block, **how)


def _start(made, orders):
    _start.block, _start.orders = made, orders


@lru_cache
def _brain(name, dark, lit):
    return env.Brain(replay.DATA / "brains" / f"{name}.npz", dark=dark, lit=lit)


def orders(world, wider):
    """The deliveries of the test: {False: those on the street that is kept for it, True: others, which no marked crossing allows}. `wider`: the same World with any corner."""
    new = [d for d in drive.deliveries(world.g, world.blocked, None, SEED, wider.map) if world.map.route(d.start, d.goal) is None]
    return {False: drive.deliveries(world.g, world.blocked, COUNT, SEED, world.map, drive.HELD), True: new[:COUNT]}


def _split(how):
    """Settings of the world, of the season, of the run and of the light."""
    return tuple({k: v for k, v in how.items() if (k in WORLD, k not in WORLD + RUN + LIGHT, k in RUN, k in LIGHT)[n]} for n in range(4))


def stops(path):
    """Times it stood for a second or more (slower than 5 cm/s) after it first got going."""
    slow = np.hypot(*np.diff(path[:, :2], axis=0).T) < 0.05 * drive.LOOK
    going = np.flatnonzero(~slow)
    slow = np.append(slow[going[0]:] if len(going) else [], False)
    edges = np.flatnonzero(np.diff(np.concatenate([[False], slow]).astype(int)))
    return int((np.diff(edges.reshape(-1, 2)) * drive.LOOK > 1 - drive.LOOK / 2).sum())


def closest(path, edge, far):
    """`far`: env.clear() of what blocks."""
    w, _, _, k = path[:, 3:7].T
    turn = -2 * np.arctan2(k, w)
    a, b = np.meshgrid(np.linspace(-1, 1, 9) * env.HALF[0], np.linspace(-1, 1, 9) * env.HALF[1])
    c, s = np.cos(turn)[:, None], np.sin(turn)[:, None]
    x, z = path[:, :1] - edge[0] + a.ravel() * c - b.ravel() * s, path[:, 1:2] - edge[1] + a.ravel() * s + b.ravel() * c
    i, j = (np.clip(v / ground.CELL, 0, n - 1).astype(int) for v, n in zip((z, x), far.shape))
    return max(float(far[i, j].min()) - ground.CELL / 2, 0.0)


@lru_cache(3)
def _far(key):
    return env.clear(_world(**dict(key)).blocked)


def _season(w, how):
    return w.season(how["season"], how.get("case", "normal"), how.get("depth", seasons.DEPTH), how.get("seed", seasons.SEED))


@lru_cache(4)
def _slopes(place, when):
    w = _world(**dict(place))
    s = _season(w, dict(when))
    return env.whole(s), w.map.slopes(s.grip, s.drag, s.ride)


def ceiling(job):
    """(whether the usual route is within the grip, a legal route that is, or None)."""
    place, when, k = job
    w, order = _world(**dict(place)), _start.orders["any_corner" in dict(place)][k]
    season, slopes = _slopes(place, when)
    line = w.map.route(order.start, order.goal)
    within = lambda r: bool(env.possible(season, q := env.route(np.asarray(r) - w.map.edge), len(q)))
    if within(line):
        return True, line
    return False, next((r for r in (w.map.route(order.start, order.goal, slopes, t) for t in TRIES) if within(r)), None)


def season_route(w, order, depth):
    """What a dispatcher who knows the season would send: see conditions()."""
    k = seasons.CASES.index("normal")
    return w.map.route(order.start, order.goal, w.map.slopes(seasons.GRIP["fresh snow"][k], seasons.drag("fresh snow", k, depth)))


def one(job):
    """The Run of one delivery. `best`: the route of the ceiling, or None."""
    driver, how, k, best = job
    place, when, more, light = _split(dict(how))
    w, order = _world(**place), _start.orders["any_corner" in place][k]
    line = season_route(w, order, when.get("depth", seasons.DEPTH)) if driver == "season_map" else best if driver == "told_map" else None
    act = None if driver.endswith("map") else _brain(driver, light.get("dark", 0.0), light.get("lit", True))
    result = drive.run(order, world=w, act=act, line=line, season_name=when.pop("season"), **when, **more)
    return Run(result, stops(result.path), closest(result.path, w.map.edge, _far(tuple(place.items()))) if len(result.path) else 99.0)


def row(driver, what, how, results, can):
    """`can`: of each delivery, whether the usual route is within the grip, and whether some legal route is."""
    runs = [r.result for r in results]
    ends, usual = Counter(r.end for r in runs), [r for r, (own, _) in zip(runs, can) if own]
    there = [r.seconds for r in runs if r.end == "arrived"]
    winter = how["season"] == "winter"
    return dict(driver=driver, what=what, season=how["season"], case=how.get("case", "normal") if winter else "", snow_cm=round(100 * how.get("depth", seasons.DEPTH), 1) if winter else 0,
                deliveries=len(results), some_route_within_grip=sum(some for _, some in can), usual_route_within_grip=len(usual), arrived_of_usual=sum(r.end == "arrived" for r in usual),
                **{e: ends[e] for e in drive.ENDS}, slides=sum(r.slides for r in runs), metres_slid=round(float(sum(r.slid for r in runs)), 1), slid_of_usual=round(float(sum(r.slid for r in usual)), 1),
                stops=sum(r.stops for r in results), closest_cm=round(100 * min((r.closest for r in results), default=99), 1), median_seconds=round(float(np.median(there)), 1) if there else "",
                most_lean=round(max((r.lean for r in runs), default=0), 1))


def told(rows):
    """What the page shows: one row for each kind of driver in each condition, the middle of its seeds, and the least and most."""
    groups = {}
    for r in rows:
        kind = r["driver"] if r["driver"] in KINDS else r["driver"].rsplit("_", 1)[0]
        what = "another draw of the winter" if r["what"].startswith("other_winter") else r["what"].replace("_", " ")
        groups.setdefault((r["season"], r["snow_cm"], r["case"], what, kind), []).append(r)
    out = []
    for (season, snow, case, what, kind), rs in groups.items():
        n, middle = [r["arrived"] for r in rs], lambda name: f"{np.median([r[name] or 0 for r in rs]):g}"
        out.append({"driver": KINDS[kind], "season": season, "snow": f"{snow:g} cm, {case}" if snow else "", "different": what, "runs of 100": len(rs),
                    "arrived": f"{np.median(n):g}" + (f" ({min(n)} to {max(n)})" if len(n) > 1 else ""), "some legal route is within the grip": middle("some_route_within_grip"),
                    "the usual route is": middle("usual_route_within_grip"), "arrived of those": middle("arrived_of_usual"), "metres slid on those": middle("slid_of_usual"),
                    "seconds": middle("median_seconds"), "touched a wall": middle("hit")})
    return out


def inputs():
    """Every file a result hangs on: the code that makes it, its tables, the city data, the brains, and the versions of the libraries."""
    here = Path(__file__).parent
    code = [here / f"{n}.py" for n in "robot drive env sight seasons ground curbs things fetch trial".split()] + sorted(here.glob("*.json"))
    raw = sorted(fetch.RAW.glob("*.*")) if fetch.RAW.is_dir() else []
    data = [f for f in sorted(PINNED.iterdir()) + raw if f.is_file() and f.name not in (*WRITES, "sources.json") and not f.name.startswith(".")]
    return code + data + sorted((replay.DATA / "brains").glob("*.npz")) + [here.parent / "uv.lock"]


def _mark():
    return hashlib.sha256(b"".join(hashlib.sha256(f.read_bytes()).digest() for f in inputs())).hexdigest()[:12]


def main(processes=8, count=COUNT):
    made, mark = block(), _mark()
    KEPT.mkdir(parents=True, exist_ok=True)
    tested = {k: v[:count] for k, v in orders(drive.world(*made), drive.world(*made, any_corner=True)).items()}
    rows, kept, t = [], [], time.time()
    first = {("map", "summer", 2.0), ("map", "winter", 2.0), ("map", "winter", 5.0), ("season_map", "winter", 2.0), ("mixed_1", "summer", 2.0), ("mixed_1", "winter", 2.0)}
    with ProcessPoolExecutor(processes, mp_context=multiprocessing.get_context("spawn"), initializer=_start, initargs=(made, tested)) as pool:
        def done(what, work, jobs):
            """What these jobs give, from the disk if it is there."""
            file = KEPT / f"{mark}_{hashlib.sha256(repr((what, count)).encode()).hexdigest()[:12]}.pickle"
            if not file.exists():
                part = file.with_suffix(".part")
                part.write_bytes(pickle.dumps(list(pool.map(work, jobs, chunksize=2))))
                part.rename(file)
            return pickle.loads(file.read_bytes())

        for driver, what, how in conditions():
            place, when = (tuple(q.items()) for q in _split(how)[:2])
            best = done(("ceiling", place, when), ceiling, [(place, when, k) for k in range(count)])
            got = done((driver, what, how), one, [(driver, tuple(how.items()), k, best[k][1]) for k in range(count)])
            rows.append(row(driver, what, how, got, [(own, r is not None) for own, r in best]))
            print(f"{time.time() - t:.0f} s", *(f"{k}={v}" for k, v in rows[-1].items() if v not in ("", 0)), flush=True)
            if not what and how.get("case", "normal") == "normal" and (driver, how["season"], round(100 * how.get("depth", 0.02), 1)) in first:
                kept += [(replay.fact(f"delivery {k + 1}", driver, tested[False][k], got[k].result, how["season"], "normal", how.get("depth", seasons.DEPTH)), got[k].result.path) for k in range(min(6, count))]
    PINNED.joinpath("trials.json").write_text(json.dumps(told(rows), indent=0) + "\n")
    with open(PINNED / "trials.csv", "w", newline="") as f:
        out = csv.DictWriter(f, rows[0])
        out.writeheader()
        out.writerows(rows)
    replay.save(PINNED / "runs.npz", kept)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
