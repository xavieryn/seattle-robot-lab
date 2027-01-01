"""Hedges, bushes and yard trees that the laser saw and the city's tree list does not have.

Measured shape, kind guessed: the points say where something stands and how high it is, not what it is. Smooth
surfaces (cars, porches, sheds, walls) are left out. What forms a thin straight line is a fence, a wall or a clipped
hedge; the points cannot tell which, so it is "low object, kind unknown".
"""
from collections import Counter, namedtuple

import numpy as np
import shapely
from scipy import ndimage
from scipy.spatial import cKDTree

from seattle import fetch, ground

CREDITS = [dict(name="City of Seattle", what="surface map, to leave out drives and parking lots and to check the yard trees the laser saw",
                licence="City of Seattle open data; the city gives no warranty that it is accurate or complete",
                date="see data/pinned/sources.json", url="https://data.seattle.gov")]
CELL = 0.5  # metres, for plants
SOIL = (ground.VERGE, ground.YARD)
LOWEST, LOW = 0.3, 2.5  # metres above our ground: lower is grass or noise, higher is a tree's crown
WALL = 0.6  # metres from a building's outline: eaves, gutters and the wall itself
POLE, WIRE, TRUNK = 0.8, 1.0, 0.4  # metres from a pole, a wire line and a listed trunk
SMOOTH, NEAR = 0.05, 10  # metres off a plane through this many points: a made surface
LINE, BESIDE, LINE_LONG = 0.17, 0.6, 2.0  # metres: half the width of a thin line, where a hedge would still have points, least length
FEW = 4  # cells in the smallest plant
TREE = 3.0  # metres: the lowest yard tree; the narrowest is 1.5 m
WIDEST = (1.2, 0.45)  # a crown reaches no farther from its top than this, in metres and in shares of its height
DENSE = 0.1  # a crown that let less than this share of the points reach the ground in mid-April had leaves: a guess
DIP = 0.75  # metres: a dip less deep than this between two tops is one crown
HEDGE = (0.5, 1.0, 2.0)  # metres: half the width of a clipped hedge, where it must have ended, how far along it we look
EVEN = 0.25  # the top of a hedge goes up and down by less than this share of its height
POINTED, NARROW, TAPERED = 0.65, 1.6, 0.35  # a dense crown is drawn as a conifer if its top is so much narrower than its foot: guesses
PLANT, UNKNOWN = 0, 1
Found = namedtuple("Found", "low trees crowns counts")


def _shape(p):
    """For each point, from its neighbours: metres off their plane, and how much they form a line (0 to 1)."""
    if len(p) < NEAR:
        return np.ones(len(p)), np.zeros(len(p))
    near = p[cKDTree(p[:, :3]).query(p[:, :3], k=NEAR)[1]][:, :, :3]
    near = near - near.mean(1, keepdims=True)
    e = np.linalg.eigvalsh(np.einsum("nki,nkj->nij", near, near) / NEAR).clip(1e-9)
    return np.sqrt(e[:, 0]), 1 - np.sqrt(e[:, 1] / e[:, 2])


def _near(shapes, p, reach):
    """Which points lie within `reach` metres of one of these shapes."""
    close = np.zeros(len(p), bool)
    if len(shapes) and len(p):
        close[shapely.STRtree(shapely.points(p[:, :2])).query(np.array(shapes), predicate="dwithin", distance=reach)[1]] = True
    return close


def _points(g, outlines, points):
    """Points above our ground, outside buildings, on the block: x, z, elevation, height, row and column of the ground cell."""
    half = (g.x[1] - g.x[0]) / 2
    p = points[(points[:, 3] == 1) & (points[:, 0] >= g.x[0] - half) & (points[:, 0] <= g.x[-1] + half)
               & (points[:, 1] >= g.z[0] - half) & (points[:, 1] <= g.z[-1] + half)]
    i, j = (np.rint((p[:, k] - v[0]) / (v[1] - v[0])).astype(int).clip(0, len(v) - 1) for k, v in ((1, g.z), (0, g.x)))
    p = np.column_stack([p[:, :3], p[:, 2] - g.H[i, j], i, j])
    p = p[(p[:, 3] > LOWEST) & (p[:, 3] < 45)]
    p = p[~_near(outlines, p, WALL)]
    if len(p) > 3:  # a lone point is noise, a bird or a wire
        p = p[cKDTree(p[:, :3]).query(p[:, :3], k=4)[0][:, 3] < 1.0]
    return p


def _line(p):
    """Which points stand on a thin straight line with little beside it, seen from above, and the line's direction."""
    thin, angle = np.zeros(len(p), bool), np.zeros(len(p))
    turns, half = np.arange(0, np.pi, np.radians(5)), int(LINE_LONG / 0.4) + 1
    along, across = np.array([np.cos(turns), np.sin(turns)]), np.array([-np.sin(turns), np.cos(turns)])
    for k, near in enumerate(cKDTree(p[:, :2]).query_ball_point(p[:, :2], LINE_LONG) if len(p) else ()):
        q = p[near, :2] - p[k, :2]
        step, off = (q @ along // 0.4).astype(int), np.abs(q @ across)
        core = off < LINE
        there = np.zeros((2 * half, len(turns)), bool)
        u, t = np.nonzero(core)
        there[step[u, t] + half, t] = True
        steps = there.sum(0)
        best = np.lexsort((core.sum(0), steps))[-1]
        beside = ((off[:, best] >= LINE) & (off[:, best] < BESIDE)).sum()
        thin[k] = steps[best] * 0.4 >= LINE_LONG and beside < 0.5 * core[:, best].sum()
        angle[k] = turns[best]
    return thin, angle


def _low(g, p):
    """Cells of low plants and of thin lines: x, z, height, number of the plant, kind, direction."""
    n = int(round(len(g.x) * (g.x[1] - g.x[0]) / CELL))
    x0, z0 = g.x[0] - (g.x[1] - g.x[0]) / 2, g.z[0] - (g.z[1] - g.z[0]) / 2
    thin, angle = _line(p)
    i, j = (((p[:, k] - v) // CELL).astype(int).clip(0, n - 1) for k, v in ((1, z0), (0, x0)))
    cell = i * n + j
    count, lines = np.bincount(cell, minlength=n * n), np.bincount(cell, thin, n * n)
    top = np.zeros(n * n)
    np.maximum.at(top, cell, p[:, 3])
    wide = int(round(CELL / (g.x[1] - g.x[0])))
    soil = np.isin(g.S, SOIL)[: n * wide, : n * wide].reshape(n, wide, n, wide).all((1, 3)).ravel()  # the whole cell
    there, line = (count > 0) & soil, lines > count / 2
    bulky = ndimage.binary_opening((there & ~line).reshape(n, n), np.ones((2, 2)))  # a metre each way, as a hedge is and a fence is not
    label, _ = ndimage.label(there.reshape(n, n) & ~bulky, np.ones((3, 3)))
    straight = np.zeros(label.max() + 1, bool)
    for k, box in enumerate(ndimage.find_objects(label), 1):  # long, and half of its points on a thin line
        its = label.ravel() == k
        straight[k] = max(b.stop - b.start for b in box) * CELL >= LINE_LONG and lines[its].sum() > count[its].sum() / 2
    line = straight[label].ravel() & (lines > 0)
    rows, number = [], 0
    for kind, mask in ((PLANT, there & ~line), (UNKNOWN, there & line)):
        label, _ = ndimage.label(mask.reshape(n, n), np.ones((3, 3)))
        label = label.ravel()
        for cells in np.split(np.argsort(label, kind="stable"), np.cumsum(np.bincount(label))[:-1])[1:]:
            if len(cells) < FEW or count[cells].sum() < 2 * FEW:
                continue
            a, b = np.divmod(cells, n)
            for c, u, v in zip(cells, a, b):
                mine = (cell == c) & thin if kind == UNKNOWN else None
                at = p[mine, :2].mean(0) if kind == UNKNOWN else (x0 + (v + 0.5) * CELL, z0 + (u + 0.5) * CELL)
                turn = 0.5 * np.arctan2(np.sin(2 * angle[mine]).sum(), np.cos(2 * angle[mine]).sum()) if kind == UNKNOWN else 0
                rows.append((*at, top[c], number, kind, turn))
            number += 1
    return np.array(rows, float).reshape(-1, 6)


def _hedges(low):
    """Strips of low plants that look clipped: straight, as wide as a hedge, with an even top and nothing beside them.

    Returns x and z of the middle, the direction, the length and the width.
    """
    p = low[low[:, 4] == PLANT]
    if not len(p):
        return []
    at = np.floor(p[:, :2] / CELL + 1e-3).astype(int)
    at -= at.min(0) - 6
    high = np.zeros(at.max(0) + 7)
    high[tuple(at.T)] = p[:, 2]
    a, b = (v.ravel() for v in np.mgrid[-6:7, -6:7])
    near = high[at[:, :1] + a, at[:, 1:] + b]
    there = (near > 0).astype(float)
    best, turn = np.zeros(len(p)), np.zeros(len(p))
    half, end, reach = HEDGE
    for t in np.radians(np.arange(0, 180, 7.5)):
        along, across = (a * np.cos(t) + b * np.sin(t)) * CELL, (b * np.cos(t) - a * np.sin(t)) * CELL
        for shift in (-CELL / 2, 0, CELL / 2):
            off = np.abs(across - shift)
            inside, beside = (np.abs(along) <= reach) & (off <= half), (np.abs(along) <= reach) & (off >= end) & (off <= end + 0.75)
            n = np.maximum(there @ inside, 1)
            mean = near @ inside / n
            uneven = np.sqrt(np.maximum(near**2 @ inside / n - mean**2, 0))
            full, free = there @ inside / inside.sum(), 1 - there @ beside / beside.sum()
            fits = (full > 0.85) & (free > 0.8) & (uneven < EVEN * mean)
            score = np.where(fits, full + free - 2 * uneven / np.maximum(mean, 0.1), 0)
            turn, best = np.where(score > best, t, turn), np.maximum(best, score)
    mask = np.zeros(high.shape, bool)
    mask[tuple(at.T)] = best > 0
    label = ndimage.label(mask, np.ones((3, 3)))[0][tuple(at.T)]
    found = []
    for k in range(1, label.max() + 1):
        its = label == k
        if its.sum() < 5:
            continue
        t = 0.5 * np.arctan2(np.sin(2 * turn[its]).sum(), np.cos(2 * turn[its]).sum())
        way, side = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
        middle = p[its, :2].mean(0)
        u, v = ((p[:, :2] - middle) @ d for d in (way, side))
        ahead = np.abs(u[its]).max() + CELL  # the last cells of a strip have less beside them to go by; the page stops where the plant stops
        wide = float(np.clip(((np.abs(u) < ahead) & (np.abs(v) < 1)).sum() * CELL**2 / (2 * ahead), 0.6, 1.4))
        if 2 * ahead >= LINE_LONG:
            found.append([round(float(c), 2) for c in (*middle, t, 2 * ahead, wide)])
    return found


def _taper(q):
    """How wide the top quarter of a crown is, as a share of its lower half: small for a cone, near 1 for a column."""
    f = (q[:, 3] - q[:, 3].min()) / max(np.ptp(q[:, 3]), 0.1)
    off = np.hypot(*(q[:, :2] - np.median(q[f > 0.8, :2], 0)).T)
    top, foot = off[f > 0.75], off[f < 0.5]
    return float(np.percentile(top, 80) / max(np.percentile(foot, 80), 0.1)) if min(len(top), len(foot)) >= 5 else 1.0


def _tops(high):
    """Parts a canopy into crowns: each cell joins the top above it, unless that is too far off for a tree of its height.

    A top hardly above the dip to a higher one near it is the same crown.
    """
    n, m = high.shape
    flat, order = high.ravel(), np.argsort(-high, axis=None, kind="stable")
    parent, own = np.full(n * m, -1), np.full(n * m, -1)

    def root(k):
        while parent[k] != k:
            parent[k] = k = parent[parent[k]]
        return k

    def apart(c, k):
        return np.hypot(c // m - k // m, c % m - k % m) * CELL / (WIDEST[0] + WIDEST[1] * flat[k])

    for c in order:
        if flat[c] <= 0:
            break
        i, j = divmod(int(c), m)
        around = {root(own[a * m + b]) for a in range(max(i - 1, 0), min(i + 2, n)) for b in range(max(j - 1, 0), min(j + 2, m))
                  if own[a * m + b] >= 0}
        around = sorted((k for k in around if apart(c, k) <= 1), key=lambda k: (apart(c, k), k))
        if not around:
            parent[c] = own[c] = c
            continue
        own[c], high_one = around[0], max(around, key=lambda k: (flat[k], k))
        for k in around:
            if k != high_one and flat[k] - flat[c] < DIP and apart(k, high_one) < 0.6:
                parent[k] = high_one
    return np.array([root(k) if k >= 0 else -1 for k in own]).reshape(n, m)


def _trees(g, p, listed):
    """Crowns that belong to no listed tree, and their cells: x, z, lowest and highest return, number of the tree.

    A crown that touches a listed tree is no new tree. What of it lies outside the width drawn for the listed ones is kept
    as cells numbered -1 - k, k the nearest listed tree that is high enough.
    """
    n = int(round(len(g.x) * (g.x[1] - g.x[0]) / CELL))
    x0, z0 = g.x[0] - (g.x[1] - g.x[0]) / 2, g.z[0] - (g.z[1] - g.z[0]) / 2
    i, j = (((p[:, k] - v) // CELL).astype(int).clip(0, n - 1) for k, v in ((1, z0), (0, x0)))
    top, least = np.zeros((n, n)), np.full((n, n), np.inf)
    np.maximum.at(top, (i, j), p[:, 3])
    np.minimum.at(least, (i, j), p[:, 3])
    weight = ndimage.gaussian_filter((top > 0).astype(float), 1.2)
    crown = _tops(np.where(top > 0, ndimage.gaussian_filter(top, 1.2) / np.maximum(weight, 1e-6), 0))
    mine = crown[i, j]
    spots = np.stack(np.meshgrid(x0 + (np.arange(n) + 0.5) * CELL, z0 + (np.arange(n) + 0.5) * CELL), -1)
    a, b = (np.rint((spots[:, :, k] - v[0]) / (v[1] - v[0])).astype(int).clip(0, len(v) - 1) for k, v in ((1, g.z), (0, g.x)))
    soil = np.isin(g.S[a, b], SOIL)
    stems = np.array([(t.x, t.z, max(t.crown_m / 2, 1)) for t in listed]).reshape(-1, 3)
    trunks = {crown[int((z - z0) // CELL), int((x - x0) // CELL)] for x, z, _ in stems}
    found, cells, counts, spill = [], [], Counter(), np.zeros((n, n), bool)
    for k in np.unique(mine[mine >= 0]):
        its, q = crown == k, p[mine == k]
        height, wide = float(np.percentile(q[:, 3], 98)), 2 * np.sqrt(its.sum() * CELL**2 / np.pi)
        if height < TREE or len(q) < 20 or not ndimage.binary_erosion(its, np.ones((3, 3))).any():
            counts["too small"] += 1
            continue
        middle = spots[its].mean(0)
        gap = np.hypot(*(stems[:, :2] - middle).T) - stems[:, 2] - wide / 2
        if k in trunks or (gap < 0).any():  # crowns that touch a listed tree's: nobody can say whose they are
            counts["part of a listed tree or touching one"] += 1
            spill |= its
            continue
        where = spots[its & soil]  # its foot: the middle, or the nearest place under the crown where a tree can stand
        foot = where[np.hypot(*(where - middle).T).argmin()] if len(where) else middle
        if not len(where) or np.hypot(*(foot - middle)) > wide / 2:
            counts["no soil under it"] += 1
            continue
        cells += [(*spots[u, v], least[u, v], min(top[u, v], height), len(found)) for u, v in np.argwhere(its) if least[u, v] < height]
        found.append(dict(x=round(float(foot[0]), 2), z=round(float(foot[1]), 2), height=round(height, 2), crown_m=round(float(wide), 2),
                          leaves_from=round(float(np.percentile(q[:, 3], 5)), 2), points=len(q), taper=round(_taper(q), 2)))
    tall = np.array([t.height for t in listed])
    for x, z, r in stems:
        spill &= np.hypot(spots[:, :, 0] - x, spots[:, :, 1] - z) > r - CELL / 2
    spill &= top >= TREE
    spill = ndimage.binary_opening(spill, np.ones((2, 2)))
    for u, v in np.argwhere(spill):
        gap = np.hypot(*(stems[:, :2] - spots[u, v]).T)
        gap[tall < 0.6 * top[u, v]] += 1000  # a low tree has no crown up there
        cells.append((*spots[u, v], least[u, v], top[u, v], -1 - gap.argmin()))
    return found, np.array(cells, float).reshape(-1, 5), counts


def _dense(points, g, x, z, radius, index):
    """Whether the crown here hid the ground. In mid-April most trees that drop their leaves are still thin."""
    q = points[index.query_ball_point((x, z), radius)]
    bare = (q[:, 3] == 2).sum()
    at = np.abs(g.z - z).argmin(), np.abs(g.x - x).argmin()
    over = ((q[:, 3] == 1) & (q[:, 2] > g.H[at] + 1)).sum()
    return bool(bare < DENSE * (bare + over))


def _leaves(points, g, trees, listed):
    """Guesses which yard trees are evergreen; returns how the same guess does on the city's trees."""
    index = cKDTree(points[:, :2])
    for t in trees:
        t["evergreen"] = _dense(points, g, t["x"], t["z"], 0.4 * t["crown_m"], index)
        t["conifer"] = t["evergreen"] and bool(t["taper"] < TAPERED or t["taper"] < POINTED and t["height"] > NARROW * t["crown_m"])
    known = [(t.evergreen, _dense(points, g, t.x, t.z, min(0.4 * t.crown_m, 2.5), index)) for t in listed if t.height_from == "LiDAR"]
    return dict(evergreen=sum(e for e, _ in known), found=sum(e and d for e, d in known),
                bare=sum(not e for e, _ in known), wrong=sum(d and not e for e, d in known))


def find(g, outlines, listed, points, poles=(), wires=(), paved=()):
    """Low plants as cells, yard trees as a list. `paved`: drives and parking lots, where a low thing is a car."""
    p = _points(g, outlines, points)
    off, line = _shape(p)
    i, j = p[:, 4].astype(int), p[:, 5].astype(int)
    made = off < SMOOTH
    pole = _near(poles, p, POLE)
    real = ~made & ~pole & ~((line > 0.7) | _near(wires, p, WIRE) & (line > 0.4))
    low = (p[:, 3] <= np.where(_column_top(p, real) < TREE, TREE, LOW)) & np.isin(g.S[i, j], SOIL) & ~pole & ~_near(paved, p, 0.3)
    low &= ~_near([shapely.Point(t.x, t.z) for t in listed], p, TRUNK)
    flat = made & ~_line_mask(p, made & low)  # a fence is smooth too, but thin and upright
    plants = _low(g, p[low & ~flat])
    high = (p[:, 3] > LOW) & real
    trees, crowns, counts = _trees(g, p[high], listed)
    return Found(plants, trees, crowns, dict(counts, points=len(p), smooth=int(made.sum())))


def _column_top(p, real):
    """Height of the highest real point over each point's cell."""
    cell = (p[:, 1] // CELL).astype(int) * 100003 + (p[:, 0] // CELL).astype(int)
    _, k = np.unique(cell, return_inverse=True)
    top = np.zeros(k.max(initial=0) + 1)
    np.maximum.at(top, k[real], p[real, 3])
    return top[k]


def _line_mask(p, which):
    out = np.zeros(len(p), bool)
    out[which] = _line(p[which])[0]
    return out


def _lines(name):
    return [s for f in fetch.layer(name) for s in shapely.get_parts(f["geometry"])]


def from_block(block):
    surfaces = fetch.layer("surfaces")
    return find(block.g, [b.outline for b in block.buildings], block.trees, block.points, _lines("poles"), _lines("power_lines"),
                [f["geometry"] for f in surfaces if f["attributes"]["POLLUT_TYPE"] in ("Driveway/Parking Lot", "Street", "Sidewalk")])


def export(block):
    """Facts for the page, and arrays of numbers by name.

    low: x, z, height, number of the plant, kind (0 plant, 1 unknown thin line), direction of the line.
    crowns: x, z, lowest and highest return over the ground, number of the yard tree, or -1 - k for a listed tree k.
    """
    g, found = block.g, from_block(block)
    low, crowns = found.low, found.crowns
    guess = _leaves(block.points, g, found.trees, block.trees)
    at = [np.rint((low[:, c] - v[0]) / (v[1] - v[0])).astype(int).clip(0, len(v) - 1) for c, v in ((1, g.z), (0, g.x))]
    scrub = shapely.union_all([f["geometry"] for f in fetch.layer("surfaces") if f["attributes"]["POLLUT_TYPE"] == "Trees/Scrub"])
    recorded = np.array([f["geometry"].coords[0][:2] for f in fetch.layer("more_trees")]).reshape(-1, 2)
    facts = dict(
        label="measured shape, kind guessed", cell=CELL, trees=found.trees, evergreen_guess=guess, hedges=_hedges(low),
        plants=len(np.unique(low[low[:, 4] == PLANT, 3])), plant_cells=int((low[:, 4] == PLANT).sum()),
        unknown=len(np.unique(low[low[:, 4] == UNKNOWN, 3])), unknown_cells=int((low[:, 4] == UNKNOWN).sum()),
        on_measured_ground=round(float((g.Q[tuple(at)] == ground.MEASURED).mean()), 2) if len(low) else 0,
        beyond_cells=int((crowns[:, 4] < 0).sum()), beyond_trees=len(np.unique(crowns[crowns[:, 4] < 0, 4])),
        in_city_scrub=sum(scrub.covers(shapely.Point(t["x"], t["z"])) for t in found.trees),
        in_more_trees=sum(bool((np.hypot(*(recorded - (t["x"], t["z"])).T) < 2).any()) for t in found.trees), counts=found.counts)
    return facts, dict(low=low.round(2).astype("f4"), crowns=crowns.round(2).astype("f4"))


def limits(facts):
    """What the page must say is not real about them: (id, title, text)."""
    if not facts:
        return []
    t, guess = facts["trees"], facts["evergreen_guess"]
    area = facts["cell"] ** 2
    return [
        ("yard-trees", "Yard trees",
         f"{len(t)} trees that are not on the city's list are drawn where the laser saw a crown of 3 m or higher. Place, height and the outline "
         f"of the crown are measured, in cells of {facts['cell']} m; where one crown ends and the next begins is our rule. The kind is guessed: "
         f"{sum(k['evergreen'] for k in t)} are drawn as evergreen because their crown hid the ground, {sum(k['conifer'] for k in t)} of these as conifers because the top is pointed, which nobody could check here: the city lists too few conifers. That guess is weak: on the city's list it finds {guess['found']} of "
         f"{guess['evergreen']} evergreens and wrongly picks {guess['wrong']} of {guess['bare']} other trees. Trunks, branches and leaves are made up. {facts['in_city_scrub']} of the {len(t)} stand where the "
         f"city's surface map says trees or scrub; the city's larger tree list has {facts['in_more_trees']} of them. Nobody checked them on the ground."),
        ("low-plants", "Hedges and bushes",
         f"{facts['plants']} low plants ({facts['plant_cells'] * area:.0f} m2): the place, the outline and the height are measured, the kind is guessed. They are drawn as round "
         f"bushes that fill the outline and stay under the laser's height in each cell; the single bushes, their leaves and colours are made up. "
         f"{len(facts['hedges'])} straight strips with an even top are drawn as clipped hedges: our rule. Up to 2.5 m high, or 3 m where nothing "
         f"is above. Some may be fences, steps or things left in a yard. Where the ground itself is estimated their height is less "
         f"sure: {facts['on_measured_ground']:.0%} of the cells stand on measured ground. Smooth things and all low things on drives and "
         "parking lots are left out, because parked cars look like that."),
        ("low-lines", "Low things of unknown kind",
         f"{facts['unknown']} thin straight lines of laser points, 0.3 to 3 m high, are drawn as plain panels. They may be fences, walls or clipped hedges; the "
         "points cannot tell. Their thickness is made up."),
        ("crowns-beyond", "Crowns wider than drawn",
         f"Around {facts['beyond_trees']} of the city's trees the laser saw {facts['beyond_cells'] * area:.0f} m2 of crown outside the width drawn for the tree, or a "
         "crown that touches it. It is drawn where it was seen; which tree it belongs to is not known."),
        ("plants-april", "Leaves in April", "The laser flew in mid-April, when leaves were thin: plants and crowns may be larger in summer, and some were missed."),
    ]
