"""The test: 100 deliveries for every driver and every condition, all in MuJoCo. Run by hand: `python -m seattle.trial`.

Conditions and the way deliveries end were fixed before the first result. Nothing is chosen by these numbers.
It takes an hour or more at full load; what is done is kept in build/trials and not done again, until the code, the brains or the city data change.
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

import numpy as np

from seattle import drive, env, fetch, ground, replay, seasons, things

PINNED, KEPT = replay.DATA / "pinned", ground.BUILD / "trials"
SEED, COUNT = 1, 100
SUMMER, WINTER, DEEP = dict(season="summer"), dict(season="winter"), dict(season="winter", depth=0.05)
WHAT = dict(  # what the follower is also tried with, in summer and in the usual winter: settings of the world, and of the run
    full_load=dict(load=10.0), meal=dict(load=3.5), weak_motors=dict(torque=4.0), strong_motors=dict(torque=12.0),
    curbs_5cm_higher=dict(curbs=0.05), curbs_5cm_lower=dict(curbs=-0.05), any_corner=dict(any_corner=True), two_unsure_ramps_closed=dict(closed=drive.UNKNOWN))
WORLD = "curbs", "any_corner", "closed"


def drivers():
    """The follower, called map, and every brain there is."""
    return ["map"] + sorted(f.stem for f in replay.DATA.glob("brains/*.npz"))


def conditions():
    """(driver, name of what is different, settings)."""
    out = [(d, "", s) for s in (SUMMER, WINTER, DEEP) for d in drivers()]
    out += [("map", "", dict(WINTER, case=c)) for c in ("low", "high")]
    out += [("map", "", dict(WINTER, depth=d)) for d in (0.01, 0.03, 0.08, 0.10)]
    out += [("map", f"other_winter_{k}", dict(WINTER, seed=k)) for k in range(5)]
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


def one(job):
    """(Result, whether the route can be driven at all)."""
    driver, how, k = job[0], dict(job[1]), job[2]
    w, order = _world(**{q: how.pop(q) for q in WORLD if q in how}), _start.orders[k]
    dark, lit, name = how.pop("dark", 0.0), how.pop("lit", True), how.pop("season")
    result = drive.run(order, name, world=w, act=None if driver == "map" else _brain(driver, dark, lit), **how)
    if result.end == "no_route":
        return result, False
    season = w.season(name, *(how.get(q, v) for q, v in (("case", "normal"), ("depth", seasons.DEPTH), ("seed", seasons.SEED))))
    line = env.route(np.asarray(w.map.route(order.start, order.goal)) - w.map.edge)
    return result, bool(env.possible(env.whole(season), line, len(line)))


def row(driver, what, how, results):
    ends, slid = Counter(r.end for r, _ in results), [r.slid for r, _ in results]
    there = [r.seconds for r, _ in results if r.end == "arrived"]
    winter = how["season"] == "winter"
    return dict(driver=driver, what=what, season=how["season"], case=how.get("case", "normal") if winter else "", snow_cm=round(100 * how.get("depth", seasons.DEPTH), 1) if winter else 0,
                deliveries=len(results), can_be_done=sum(p for _, p in results), **{e: ends[e] for e in drive.ENDS}, slides=sum(r.slides for r, _ in results),
                metres_slid=round(float(sum(slid)), 1), median_seconds=round(float(np.median(there)), 1) if there else "", most_lean=round(max((r.lean for r, _ in results), default=0), 1))


def told(rows):
    """What the page shows: one row for each kind of driver in each condition, the middle of its seeds, and the least and most."""
    groups = {}
    for r in rows:
        kind = r["driver"].rsplit("_", 1)[0]
        what = "another draw of the winter" if r["what"].startswith("other_winter") else r["what"].replace("_", " ")
        groups.setdefault((r["season"], r["snow_cm"], r["case"], what, kind), []).append(r)
    out = []
    for (season, snow, case, what, kind), rs in groups.items():
        n = [r["arrived"] for r in rs]
        out.append({"driver": "follows the map" if kind == "map" else f"learned in {'both seasons' if kind == 'mixed' else kind}", "season": season, "snow": f"{snow:g} cm, {case}" if snow else "",
                    "different": what, "runs of 100": len(rs), "arrived": f"{np.median(n):g}" + (f" ({min(n)} to {max(n)})" if len(n) > 1 else ""),
                    "can be done": f"{np.median([r['can_be_done'] for r in rs]):g}", "metres slid": f"{np.median([r['metres_slid'] for r in rs]):g}"})
    return out


def _mark():
    """Of everything a result hangs on."""
    here = Path(__file__).parent
    files = [here / f"{n}.py" for n in "robot drive env sight seasons ground curbs things fetch trial".split()] + sorted((replay.DATA / "brains").glob("*.npz"))
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]


def main(processes=8, count=COUNT):
    made, mark = block(), _mark()
    KEPT.mkdir(parents=True, exist_ok=True)
    orders = drive.deliveries(made[0], made[-1], COUNT, SEED)[:count]
    todo, rows, kept, t = conditions(), [], [], time.time()
    first = {("map", "summer", 2.0), ("map", "winter", 2.0), ("map", "winter", 5.0), ("mixed_1", "summer", 2.0), ("mixed_1", "winter", 2.0)}
    with ProcessPoolExecutor(processes, mp_context=multiprocessing.get_context("spawn"), initializer=_start, initargs=(made, orders)) as pool:
        for driver, what, how in todo:
            file = KEPT / f"{mark}_{hashlib.sha256(repr((driver, what, how, count)).encode()).hexdigest()[:12]}.pickle"
            if not file.exists():
                got = list(pool.map(one, [(driver, tuple(how.items()), k) for k in range(count)], chunksize=2))
                part = file.with_suffix(".part")
                part.write_bytes(pickle.dumps(got))
                part.rename(file)
            got = pickle.loads(file.read_bytes())
            rows.append(row(driver, what, how, got))
            print(f"{time.time() - t:.0f} s", *(f"{k}={v}" for k, v in rows[-1].items() if v not in ("", 0)), flush=True)
            if not what and how.get("case", "normal") == "normal" and (driver, how["season"], round(100 * how.get("depth", 0.02), 1)) in first:
                kept += [(replay.fact(f"delivery {k + 1}", driver, orders[k], got[k][0], how["season"], "normal", how.get("depth", seasons.DEPTH)), got[k][0].path) for k in range(min(6, count))]
    PINNED.joinpath("trials.json").write_text(json.dumps(told(rows), indent=0) + "\n")
    with open(PINNED / "trials.csv", "w", newline="") as f:
        out = csv.DictWriter(f, rows[0])
        out.writeheader()
        out.writerows(rows)
    replay.save(PINNED / "runs.npz", kept)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
