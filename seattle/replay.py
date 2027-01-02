"""The robot for the page: recorded runs, trained brains, results of the tests, what it sees, and where it may drive. Writes web/data/robot.gz.

Runs, brains and results are made by hand, see docs/PAGE.md. Each may be missing: then its list is empty and the page says so.

data/pinned/runs.npz, written by save(): `facts`, a JSON text with one entry of FACTS for each run, and `path_0`, `path_1`, ... as in drive.Result.
data/brains/<practice>_<seed>.npz: `w0, b0, w1, b1, w2, b2`, weights as rows of outputs, from the senses to the command.
"""
import json
from pathlib import Path

import numpy as np

from seattle import drive, robot, seasons, things
from seattle.sight import TABLE

DATA = Path(__file__).resolve().parent.parent / "data"
RUNS, TRIALS, BRAINS = "pinned/runs.npz", "pinned/trials.json", "brains"
FACTS = "name", "driver", "season", "case", "depth", "load", "end", "slides", "seconds", "start", "goal", "length"
MOST = 1_500_000  # bytes of robot.gz
WALL, SHUT, SHARE = 255, 0, 50  # of `where`: a building or trunk, no place for the robot, and steps in a cost of 1
GRAIN = 1 / 2048  # metres, and share of a quaternion: finer than any result, and small once compressed
CREDITS = []  # all of it is our own work


def fact(name, driver, delivery, result, season, case="normal", depth=seasons.DEPTH, load=0.0):
    """What the page says about one run."""
    return dict(name=name, driver=driver, season=season, case=case, depth=depth, load=load, end=result.end, slides=int(result.slides),
                seconds=round(float(result.seconds), 1), start=[round(float(v), 2) for v in delivery.start], goal=[round(float(v), 2) for v in delivery.goal], length=round(delivery.length, 1))


def save(path, runs):
    """`runs`: pairs of a fact() and the path of its Result."""
    for f, p in runs:
        if set(f) != set(FACTS) or f["end"] not in drive.ENDS or np.ndim(p) != 2 or np.shape(p)[1] != 7:
            raise ValueError(f"not a run: {f}, {np.shape(p)}")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, facts=json.dumps([f for f, _ in runs]), **{f"path_{k}": np.asarray(p, np.float32) for k, (_, p) in enumerate(runs)})


def read_runs(path):
    if not Path(path).exists():
        return [], []
    with np.load(path) as f:
        facts = json.loads(str(f["facts"]))
        return facts, [f[f"path_{k}"] for k in range(len(facts))]


def read_brains(folder):
    """(facts, flat numbers) of each brain, by name of its file."""
    facts, flat = [], []
    for path in sorted(Path(folder).glob("*.npz")):
        practice, _, seed = path.stem.rpartition("_")
        with np.load(path) as f:
            layers = [(f[f"w{k}"], f[f"b{k}"]) for k in range(3)]
        sizes = [layers[0][0].shape[1]] + [w.shape[0] for w, _ in layers]
        if any(w.shape != (b, a) or v.shape != (b,) for (w, v), a, b in zip(layers, sizes, sizes[1:])):
            raise ValueError(f"{path.name}: its layers do not fit together")
        facts.append(dict(name=path.stem, practice=practice, seed=int(seed), layers=sizes))
        flat.append(np.concatenate([a.ravel() for pair in layers for a in pair]).astype(np.float32))
    return facts, flat


def where(g, blocked):
    """The map the robot has, in squares of 0.1 m: WALL, SHUT, or 1 + SHARE * (cost - 1) for a metre there. Crossings are not in it."""
    room = drive.Map(g, blocked).room
    # As in drive.Map, before the crossings
    cost = np.where(room >= drive.ground.ROBOT / 2, 1 + SHARE * 4 * np.clip(0.8 - room, 0, 1), 1e3)
    four = lambda a, f: f(a.reshape(len(a) // drive.WIDE, drive.WIDE, -1, drive.WIDE), (1, 3))
    worst = four(cost, np.max)
    return np.where(four(blocked, np.any), WALL, np.where(worst < WALL, np.round(worst), SHUT)).astype(np.uint8)


def export(block, data=DATA):
    data = Path(data)
    runs, paths = read_runs(data / RUNS)
    brains, flat = read_brains(data / BRAINS)
    trials = json.loads((data / TRIALS).read_text()) if (data / TRIALS).exists() else []
    paths = [(np.round(p / GRAIN) * GRAIN).astype(np.float32) for p in paths]
    facts = dict(sight=TABLE, brains=brains, runs=runs, trials=trials, where=dict(wall=WALL, shut=SHUT, share=SHARE, cell=drive.WIDE * drive.CELL),
                 size=dict(length=robot.LENGTH, width=robot.WIDTH, height=robot.HEIGHT, wheel=robot.WHEEL, tread=robot.TREAD, axles=robot.AXLES, track=robot.TRACK,
                           clearance=robot.CLEARANCE, empty=robot.EMPTY, loads=robot.LOADS, faster=drive.FASTER, slower=drive.SLOWER, turning=drive.TURNING,
                           speeds=drive.SPEEDS, spin=drive.SPIN, goal=drive.GOAL, look=drive.LOOK, legal=drive.LEGAL, off=drive.OFF))
    blocked = things.blocked(block.g, block.buildings, block.trees)
    return facts, {"where": where(block.g, blocked), "blocked": np.packbits(blocked, axis=1),  # eight cells in a byte, the first one highest
                   **{f"brain_{k}": a for k, a in enumerate(flat)}, **{f"path_{k}": a for k, a in enumerate(paths)}}


def limits(facts):
    runs, brains = len(facts["runs"]), len(facts["brains"])
    return [("robot", "The robot: our own, and nobody's product",
             f"Its size, weight and motors are in our list of assumptions; most are guesses. Its looks are made up. "
             + (f"The {runs} recorded runs were driven in a physics program, not on the street. " if runs else "There are no recorded runs yet. ")
             + "When you drive it, or press Go, a simpler simulation moves it: the wheels of one side always turn together there, nothing tips over, and no result of ours comes from it. "
             + (f"{brains} trained drivers can take the wheel; they learned in the same simpler simulation, on this same block, so how they do elsewhere is not known. The tests use one stretch of street where none had practised. There none of them arrives clearly more often than the robot that just follows the map, and practice in snow does not change that: the route decides, and the luck of what is salted. Going round steep slopes helps a lot in the winter shown here, and not at all on average over six winters we drew. On snow, drivers that practised in snow slide less. " if brains else "No trained driver is in the page yet: Go follows the map. ")
             + "People and cars are not there to be met."),
            ("robot_sight", "What the robot sees: mostly guesses",
             f"How far it makes out a person, a car or a curb is a guess for every weather and light. Two things have a source: a laser scanner loses part of its range in rain, and a maker says its robots see {facts['sight']['ceiling_m']} m at most. "
             "In the picture houses block its view; trees, bushes, cars and hills do not.")]
