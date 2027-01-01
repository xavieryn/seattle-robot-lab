"""Where a robot gets with the grip it has, there and back.

The robot goes in 32 directions over blocks of 2 x 2 cells. Its wheels need grip to push it up and to keep it from sliding
sideways at the same time, so a slope that is too steep to climb can still be crossed. Ice counts under the wheels that are on it.
Every wheel is driven, carries the same load and uses all of its grip: motors, balance and the way it steers are not looked at.
That grip is the mean of six wheels is an assumption. With `worst` no wheel has more than the one that has least: the other end of what is possible.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from seattle import fetch, ground, seasons, things
from seattle.ground import CELL, RAMP, SIDEWALK

STEPS = np.array([(0, 1), (1, 3), (1, 2), (2, 3), (1, 1), (3, 2), (2, 1), (3, 1),
                  (1, 0), (3, -1), (2, -1), (3, -2), (1, -1), (2, -3), (1, -2), (1, -3)])  # south and east, in blocks; then backwards.
# With 48 or 64 of them the share is up to 0.4 points higher on this block (12 mixes tried).
HALF = len(STEPS)
STEPS = np.concatenate([STEPS, -STEPS])
LONG = np.hypot(*STEPS.T) * 2 * CELL  # metres
WHEELS = [(a, b) for a in (0.25, 0.0, -0.25) for b in (0.25, -0.25)]  # metres ahead of and beside the middle
SPEED = 1.5  # metres a second
SHORT = 2.0  # metres, the longest steep spot it may take with a run-up
RISE = SPEED**2 / (2 * 9.81)  # metres it can climb on that speed alone
DRAWS, SEEDS = Path(__file__).with_name("draws.json"), 100
SMALL = 1e-6


class Crossing(NamedTuple):
    a: str
    b: str
    curb: float  # metres to climb, the higher of the two
    mapped: bool  # both ends have a city ramp at their corner
    nodes: tuple  # where it leaves and joins the sidewalk
    path: list  # points x, z


class Ways(NamedTuple):
    """What does not change with the season."""
    cells: np.ndarray  # row and column of the first cell of each block where the robot's middle can be
    island: np.ndarray  # of sidewalk, 1 and up, that the block is on
    next: np.ndarray  # [direction, n]: the block one step on, or -1
    lean: np.ndarray  # slope to the east and to the south there
    walk: np.ndarray  # cells of sidewalk and ramp that a robot covers
    nearest: np.ndarray  # for each of them, the nearest cell where the robot's middle can be
    home: np.ndarray  # for each of them, the block that cell is in
    total: float  # m2 of sidewalk and ramps wide enough for the robot
    crossings: list
    slope: np.ndarray  # [rows, columns, 2] of blocks, for the road
    edge: np.ndarray  # z and x where the grid begins


class Reach(NamedTuple):
    share: float
    area: float
    total: float
    cells: np.ndarray
    reached: np.ndarray  # by cell
    crossings: list  # (name, name) of those it can take both ways, between places it reaches


def holds(grip, drag, rise, side):
    """Whether the wheels can push it along a path that rises `rise` and leans `side`, both as slopes, and keep it from sliding."""
    return np.hypot(rise + drag, side) <= grip + SMALL


def _slopes(plan):
    turn = plan.uphill[::2, ::2] * (2 * np.pi / 256)
    return (plan.slope[::2, ::2] * seasons.SLOPE_STEP)[..., None] * np.stack([np.cos(turn), np.sin(turn)], -1)


def ways(g, plan):
    on = ground._pavement(g, None, np.inf)
    islands = seasons._any(on.islands)
    ij = np.argwhere(islands)
    pad = np.abs(STEPS).max()
    number = np.full(np.add(islands.shape, 2 * pad), -1)  # nothing around it
    number[pad:-pad, pad:-pad][islands > 0] = np.arange(len(ij))
    of = islands[tuple(ij.T)]
    after = np.stack([number[tuple((ij + pad + s).T)] for s in STEPS])
    after[(after >= 0) & (of[after] != of)] = -1  # blocks can touch where cells do not
    slope = _slopes(plan)
    tree, ends = cKDTree(ij * 2 * CELL), ground._ends(g, on)
    edge = np.array([g.z[0] - CELL / 2, g.x[0] - CELL / 2])
    number = number[pad:-pad, pad:-pad]

    def node(end):  # the block of the same island nearest to it
        far, k = tree.query(end.inner[::-1] - edge - CELL, k=200)
        return next(int(q) for q in k if of[q] == end.island)
    crossings = []
    for k, a in enumerate(ends):
        for b in ends[k + 1:]:
            if a.island and b.island and ground._may_cross(g, a.foot, b.foot, on.closed):
                nodes = node(a), node(b)
                first, last = ((ij[q] * 2 * CELL + CELL + edge)[::-1] for q in nodes)
                crossings.append(Crossing(a.name, b.name, max(a.curb, b.curb, 0.0), a.mapped and b.mapped, nodes,
                                          np.round([first, a.inner, a.foot, b.foot, b.inner, last], 3).tolist()))
    return Ways(ij * 2, of, after, slope[tuple(ij.T)], on.every, on.home, number[tuple((on.home // 2).T)], len(on.every) * CELL**2, crossings, slope, edge)


def _under(grid, at, way, worst=False):
    """Mean, or the `worst`, which is the least, of a grid under the wheels of robots at cells `at` that face `way` (south, east; length 1)."""
    out = []
    for ahead, beside in WHEELS:
        i = np.floor(at[..., 0] + (ahead * way[..., 0] + beside * way[..., 1]) / CELL + 0.5).astype(int)
        j = np.floor(at[..., 1] + (ahead * way[..., 1] - beside * way[..., 0]) / CELL + 0.5).astype(int)
        out.append(grid[i.clip(0, grid.shape[0] - 1), j.clip(0, grid.shape[1] - 1)].astype(float))
    return np.min(out, 0) if worst else sum(out) / len(WHEELS)


def _needs(w, season, worst):
    """For each direction and block: whether it holds, and by how much a run-up must help (infinite where it would slide)."""
    ok, lack = np.empty(w.next.shape, bool), np.empty(w.next.shape)
    for k in range(HALF):
        way = STEPS[k] / np.hypot(*STEPS[k])
        grip, drag = _under(season.grip, w.cells, way, worst), _under(season.drag, w.cells, way)
        along, side = w.lean @ way[::-1], w.lean @ (way * (1, -1))
        spare = np.sqrt(np.maximum(grip**2 - side**2, 0))
        for h, rise in ((k, along), (k + HALF, -along)):
            ok[h] = holds(grip, drag, rise, side)
            lack[h] = np.where(ok[h], 0, np.where(np.abs(side) <= grip, np.abs(rise + drag) - spare, np.inf))
    return ok, lack


def _run_ups(w, ok, lack):
    """Steep spots of up to SHORT metres that the robot takes on its speed, from good ground to good ground: rows of start, end, way, steps."""
    found = []
    for h in range(2 * HALF):
        start = np.flatnonzero(ok[h] & (w.next[h] >= 0))
        start = start[~ok[h][w.next[h][start]]]
        at, used = start, np.zeros(len(start))
        for k in range(1, int(SHORT / LONG[h] + SMALL) + 1):
            on = w.next[h][at]
            keep = on >= 0
            start, at, on, used = start[keep], at[keep], on[keep], used[keep]
            used = used + (lack[h][at] + lack[h][on]) / 2 * LONG[h]
            keep = used <= RISE
            start, on, used = start[keep], on[keep], used[keep]
            done = ok[h][on]
            found.append(np.column_stack([start[done], on[done], np.full(done.sum(), h), np.full(done.sum(), k)]))
            start, at, used = start[~done], on[~done], used[~done]
    return np.concatenate(found)


def _open(w, c, season, worst):
    """Whether the robot can take a crossing, both ways."""
    path = np.array(c.path)[:, ::-1]
    for p, q in zip(path[:-1], path[1:]):
        far = np.hypot(*(q - p))
        if far < SMALL:
            continue
        way, n = (q - p) / far, int(np.ceil(far / (2 * CELL)))
        at = np.floor((p + ((np.arange(n) + 0.5) / n)[:, None] * (q - p) - w.edge) / CELL).astype(int)
        at = at.clip(0, np.array(season.grip.shape) - 1)
        grip, drag, lean = _under(season.grip, at, way, worst), _under(season.drag, at, way), w.slope[tuple((at // 2).T)]
        rise, side = lean @ way[::-1], lean @ (way * (1, -1))
        if not (holds(grip, drag, rise, side) & holds(grip, drag, -rise, side)).all():
            return False
    return True


def reach(g, w, season, climb=0.08, any_corner=False, run_up=False, worst=False):
    """The largest piece of sidewalk that the robot can go all over and come back from.

    It climbs curbs of up to `climb` metres, and crosses at corners where the city has a ramp, or at `any_corner`.
    With `run_up` it also takes short steep spots on its speed, wherever good ground lies before and after them.
    With `worst` the wheel with the least grip sets the grip of all six.
    """
    n = len(w.cells)
    if not n:
        return Reach(0.0, 0.0, w.total, w.walk, np.zeros(len(w.walk), bool), [])
    ok, lack = _needs(w, season, worst)
    good = (w.next >= 0) & ok
    good &= np.take_along_axis(ok, np.maximum(w.next, 0), 1)
    way, a = np.nonzero(good)
    used = [c for c in w.crossings if c.curb <= climb and (c.mapped or any_corner) and _open(w, c, season, worst)]
    pairs = [np.column_stack([a, w.next[way, a]])] + [np.array([c.nodes, c.nodes[::-1]]) for c in used]
    runs = _run_ups(w, ok, lack) if run_up else np.empty((0, 4), int)
    a, b = np.concatenate(pairs + [runs[:, :2]]).T
    piece = connected_components(coo_matrix((np.ones(len(a), np.int8), (a, b)), (n, n)), connection="strong")[1]
    area = np.bincount(piece[w.home], minlength=piece.max() + 1)
    main = area.argmax()
    inside = piece == main
    at = runs[inside[runs[:, 0]] & inside[runs[:, 1]]]
    at, way, left = at[:, 0], at[:, 2], at[:, 3]
    while len(at):  # the steep spots themselves
        at, left = w.next[way, at], left - 1
        inside[at] = True
        at, way, left = (v[left > 0] for v in (at, way, left))
    reached = inside[w.home]
    area = float(reached.sum()) * CELL**2
    return Reach(area / w.total, area, w.total, w.walk, reached, [(c.a, c.b) for c in used if inside[list(c.nodes)].all()])


def one_draw(g, plan, w, seed, depth, case="normal"):
    s = seasons.make(g, [], [], "winter", case, plan=seasons.draw(plan, seed), depth=depth)
    return dict(within=round(s.within, 4), connected=round(reach(g, w, s).share, 4), salted=round(s.area, 4))


def draws():
    """What other draws of who salts and where ice lies would give: made by `python -m seattle.reach`, a test compares some."""
    return json.loads(DRAWS.read_text())


def usual(case, seed=seasons.SEED):
    """Whether a draw is in the middle half of the others in everything we show of this case, at every depth."""
    for rows in draws()[case].values():
        for key in rows[seed]:
            all_ = np.array([r[key] for r in rows])
            if (all_ < rows[seed][key]).mean() > 0.75 or (all_ > rows[seed][key]).mean() > 0.75:
                return False
    return True


def _row(job):
    return one_draw(*_row.block, *job)


def _start(*block):
    _row.block = block


def main():
    g, points = ground.build(), fetch.lidar()
    plan = seasons.lay(g, things.buildings(fetch.layer("buildings"), points, g), things.trees(fetch.layer("trees"), points, g, fetch.flown()))
    jobs = [(seed, depth, case) for case in seasons.CASES for depth in (0.02, 0.05) for seed in range(SEEDS)]
    with ProcessPoolExecutor(min(6, os.cpu_count()), initializer=_start, initargs=(g, plan, ways(g, plan))) as pool:
        rows = list(pool.map(_row, jobs, chunksize=5))
    out = {case: {} for case in seasons.CASES}
    for (_, depth, case), row in zip(jobs, rows):
        out[case].setdefault(str(depth), []).append(row)
    DRAWS.write_text(json.dumps(dict(seeds=list(range(SEEDS)), **out), indent=0) + "\n")


if __name__ == "__main__":
    main()
