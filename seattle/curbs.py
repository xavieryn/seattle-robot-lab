"""Curb position and height for each side of each street segment, from LiDAR ground points."""
import csv
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import shapely
from scipy.special import ndtr
from shapely.geometry import LineString

from seattle import fetch

FOOT = 0.3048006096
DEFAULT_HEIGHT = 0.15  # with fewer than 3 measured curbs
CORNER = 12  # metres left out at each end: crossing street, corner curve, ramps
SEARCH = 2  # metres either way from half the street width
INSIDE, OUTSIDE, MIXED = 2.5, 2.0, 0.5  # fit window; points closer than MIXED straddle the step
MIN_POINTS = 30
LIMITS = 0.03, 0.30
PIECE = 3  # metres along the street; a piece counts as seen with 3 points on each side of the edge
MIN_COVERAGE = 0.5
MAX_ERROR = 0.05  # the project's curb height target; a fit this far above the raw points is not usable
RUNS, KEEP = 12, 0.9  # stability: random subsamples per side, share of points kept
BLURS = 0.05, 0.13, 0.2, 0.3, 0.4, 0.5  # metres, sigma of the step's smear; 0.13 is the laser spot


@dataclass(frozen=True)
class Curb:
    street_id: int
    side: int  # 1 is right of the city line's direction seen from above, -1 is left
    line: LineString
    height: float
    source: str  # measured or estimated
    half_gap: float | None  # height difference between the two halves of the block
    coverage: float = 0.0  # share of the street, without its corners, with points on both sides of the edge
    why: str = ""  # reason for an estimate
    placed: str = "LiDAR"  # what puts the line where it is: LiDAR, or half the city's street width


def along_across(line, xz):
    """Distance along the line, and signed distance from it (right is positive)."""
    p = shapely.points(xz)
    s = shapely.line_locate_point(line, p)
    a, b = (shapely.get_coordinates(shapely.line_interpolate_point(line, np.clip(s + e, 0, line.length)))
            for e in (-0.1, 0.1))
    way, off = b - a, xz - a
    return s, np.sign(way[:, 0] * off[:, 1] - way[:, 1] * off[:, 0]) * shapely.distance(line, p)


def _robust(a, z):
    """Least squares that gives cars, bushes and walls little say. Returns the fit and its mean cost."""
    fit = np.linalg.lstsq(a, z, rcond=None)[0]
    for _ in range(12):
        r = np.abs(z - a @ fit)
        w = np.sqrt(1 / np.maximum(r, 0.02))
        fit = np.linalg.lstsq(a * w[:, None], z * w, rcond=None)[0]
    return fit, np.minimum(np.abs(z - a @ fit), 0.15).mean()


def _bare(a, z):
    """Fit to the ground alone: shrubs, cars and walls only ever stand above it.

    The scatter is judged from the points below the fit, then points over three times that above it go.
    """
    keep = np.ones(len(z), bool)
    for _ in range(10):
        fit = _robust(a[keep], z[keep])[0]
        r = z - a @ fit
        now = r < 3 * 1.4826 * np.median(-r[r < 0]) if (r < 0).any() else keep
        if now.sum() < 2 * a.shape[1] or (now == keep).all():
            break
        keep = now
    return fit


def _step_model(t, blur):
    """Columns: road height and slope, sidewalk height and slope; t is the distance past the edge."""
    up = ndtr(t / blur)
    return np.column_stack([1 - up, (1 - up) * t, up, up * t])


def edge(d, z, middle):
    """Steepest rise in the median profile near the middle, then the best blurred step around it.

    Returns position, blur and whether the position is free, not pressed against the end of the search range.
    """
    low, high = middle - SEARCH, middle + SEARCH
    centres = np.arange(low - 0.25, high + 0.26, 0.25)
    profile = np.array([np.median(z[m]) if (m := np.abs(d - c) < 0.125).sum() >= 3 else np.nan for c in centres])
    rise = profile[2:] - profile[:-2]
    if np.isnan(rise).all():
        return None
    rough = centres[1:-1][np.nanargmax(rise)]
    for _ in range(9):  # the fine search follows the edge, inside the range
        m = (d > rough - INSIDE) & (d < rough + OUTSIDE)
        if m.sum() < MIN_POINTS:
            return None
        tried = np.arange(max(rough - 0.5, low), min(rough + 0.5, high) + 0.01, 0.05)
        _, e, blur = min((_robust(_step_model(d[m] - e, blur), z[m])[1], e, blur) for e in tried for blur in BLURS)
        if tried[0] + 0.01 < e < tried[-1] - 0.01:
            return e, blur, True
        if min(e - low, high - e) < 0.03:
            return e, blur, False
        rough = e
    return e, blur, False


def is_step(d, z, e, blur):
    """Does a step explain the points better than a mere change of slope? (BIC, two extra parameters)"""
    m = (d > e - INSIDE) & (d < e + OUTSIDE)
    d, z = d[m] - e, z[m]

    def misfit(a):
        return np.minimum((z - a @ _robust(a, z)[0]) ** 2, 0.15**2).sum()

    bend = min(misfit(np.column_stack([np.ones(len(d)), d, np.maximum(d - c, 0)])) for c in np.arange(-1, 1.01, 0.1))
    return len(d) * np.log(bend / misfit(_step_model(d, blur))) > 2 * np.log(len(d))


def _beside(d, e):
    """Points clear of the step, on the road and on the sidewalk side."""
    return (d > e - INSIDE) & (d < e - MIXED), (d > e + MIXED) & (d < e + OUTSIDE)


def gap(d, z, e):
    """Sidewalk line minus road line at the edge, from points clear of it, and both slopes.

    None with too few points.
    """
    sides = _beside(d, e)
    if min(m.sum() for m in sides) < MIN_POINTS:
        return None
    road, walk = (_bare(np.column_stack([np.ones(m.sum()), d[m] - e]), z[m]) for m in sides)
    return float(walk[0] - road[0]), float(road[1]), float(walk[1])


def seen_step(d, z, e, slopes):
    """How far the raw points go up from 0.5 m before to 0.5 m past the edge, less what the slopes explain.

    Two lines drawn through a bank or through falling ground can meet at different heights where
    nothing steps up. The rise itself is the upper limit, so that falling ground never counts.
    """
    before, after = (z[np.abs(d - e - c) < 0.25] for c in (-0.5, 0.5))
    if min(len(before), len(after)) < 5:
        return -np.inf
    rise = np.median(after) - np.median(before)
    return float(min(rise, rise - 0.5 * sum(slopes)))


def _coverage(s, d, e, start, end):
    """Share of the pieces between start and end with points on both sides of the edge."""
    cuts = np.linspace(start, end, max(round((end - start) / PIECE), 1) + 1)
    road, walk = (np.histogram(s[m], cuts)[0] >= 3 for m in _beside(d, e))
    return float((road & walk).mean())


def _measure(line, middle, side, points):
    """dict(e, height, half_gap, coverage, why). height is None when there is no usable fit."""
    nothing = dict(e=None, height=None, half_gap=None, coverage=0.0)
    start, end = CORNER, line.length - CORNER
    s, d = along_across(line, points[:, :2])
    m = (s > start) & (s < end) & (np.abs(d) < middle + SEARCH + OUTSIDE + 1)
    s, d, z = s[m], d[m], points[m, 2]
    road = np.abs(d) < 2.5
    if road.sum() < MIN_POINTS or np.ptp(s[road]) < 10:
        return nothing | dict(why="few road points")
    mid, reach = s[road].mean(), np.ptp(s[road]) / 2
    grade = _bare(np.vander((s[road] - mid) / reach, 4), z[road])
    m = (side * d > 0) & (s >= s[road].min()) & (s <= s[road].max())
    s, d, z = s[m], side * d[m], (z - np.polyval(grade, (s - mid) / reach))[m]
    found = edge(d, z, middle)
    if found is None:
        return nothing | dict(why="no profile near the expected curb")
    e, blur, free = found
    nothing["coverage"] = coverage = _coverage(s, d, e, start, end)
    fitted = gap(d, z, e)
    if fitted is None:
        return nothing | dict(why="few points beside the curb")
    height = fitted[0]
    if not free:
        return nothing | dict(why="edge at the end of the search range")
    if height > LIMITS[1]:
        return nothing | dict(why=f"height {height:.2f} m outside limits")
    # By halves where possible: a curb that really changes along the block is no contradiction.
    first = s < (start + end) / 2
    halves = [(h, gap(d[h], z[h], e)) for h in (first, ~first)]
    if any(g is None for _, g in halves):
        halves = [(np.ones(len(d), bool), fitted)]
    steps = [seen_step(d[h], z[h], e, g[1:]) for h, g in halves]
    seen = float(np.mean(steps))
    if np.mean([g[0] for _, g in halves]) - seen > MAX_ERROR:
        return nothing | dict(why=f"fit says {height:.2f} m, points at the edge step up {seen:.2f} m")
    fit = dict(e=e, height=height, half_gap=None, coverage=coverage)
    if height < LIMITS[0]:  # a guess here would invent a barrier
        return fit | dict(height=max(height, 0.0), why=f"height {height:.2f} m below {LIMITS[0]} m")
    if seen < LIMITS[0] or not is_step(d, z, e, blur):
        return fit | dict(why="no clear step")
    if coverage < MIN_COVERAGE:
        return fit | dict(why=f"coverage {coverage:.2f}")
    return fit | dict(half_gap=abs(halves[0][1][0] - halves[1][1][0]) if len(halves) == 2 else None, why="")


def _curb_line(line, offset, others):
    """The street line moved sideways, without the parts inside other streets."""
    moved = line.offset_curve(offset)
    parts = shapely.get_parts(moved.difference(others))
    return max(parts, key=lambda p: p.length) if len(parts) and parts[0].length else moved


def half_widths(streets):
    """Half the city width of every street, or half the usual one."""
    widths = [f["attributes"]["SURFACEWIDTH"] or 0 for f in streets]
    known = [w for w in widths if w > 0]
    unknown = np.median(known) if known else 25  # 25 ft is Seattle's usual street here
    return [(w or unknown) * FOOT / 2 for w in widths]


def _near(streets, points):
    """half_widths, and the ground points around every street."""
    ground, half, near = points[points[:, 3] == 2], half_widths(streets), []
    for f in streets:
        x0, z0, x1, z1 = f["geometry"].buffer(20).bounds
        x, z = ground[:, 0], ground[:, 1]
        near.append(ground[(x > x0) & (x < x1) & (z > z0) & (z < z1)])
    return half, near


def find(streets, points):
    """Both curbs of every street. A usable fit with weak evidence keeps its own height, marked estimated;
    without a usable fit the height is the median of the measured curbs."""
    half, near = _near(streets, points)
    found = []
    for i, f in enumerate(streets):
        line = f["geometry"]
        others = shapely.union_all([g["geometry"].buffer(h, cap_style="flat")
                                    for j, (g, h) in enumerate(zip(streets, half)) if j != i])
        for side in (-1, 1):
            m = _measure(line, half[i], side, near[i])
            seen = m["e"] is not None and m["coverage"] >= MIN_COVERAGE
            place = _curb_line(line, side * (m["e"] if seen else half[i]), others)
            found.append(Curb(f["attributes"]["COMPKEY"], side, place, m["height"],
                              "estimated" if m["why"] else "measured", m["half_gap"], m["coverage"], m["why"],
                              "LiDAR" if seen else "city width"))
    measured = [c.height for c in found if c.source == "measured"]
    usual = float(np.median(measured)) if len(measured) >= 3 else DEFAULT_HEIGHT
    return [replace(c, height=usual) if c.height is None else c for c in found]


def _resample(line, middle, side, points, run):
    """One fit on a random KEEP share of the points: called measured?, height or None."""
    keep = np.random.default_rng(run).random(len(points)) < KEEP
    m = _measure(line, middle, side, points[keep])
    return not m["why"], m["height"]


def stability(streets, points, cache, workers=None):
    """{(street, side): (share of runs called measured, lowest height, highest height)} over RUNS random
    subsamples; heights are None if no run had a usable fit. For the record only: it changes no label."""
    half, near = _near(streets, points)
    key = hashlib.sha256(Path(__file__).read_bytes())
    for f, h, p in zip(streets, half, near):
        key.update(repr((f["attributes"]["COMPKEY"], f["geometry"].wkt, h)).encode() + p.tobytes())
    key = key.hexdigest()
    if cache.exists():
        old = json.loads(cache.read_text())
        if old["key"] == key:
            return {(k, side): tuple(v) for k, side, *v in old["rows"]}
    jobs = [(f["geometry"], h, side, p, run) for f, h, p in zip(streets, half, near) for side in (-1, 1) for run in range(RUNS)]
    if workers == 1:
        runs = [_resample(*j) for j in jobs]
    else:
        with ProcessPoolExecutor(workers or os.cpu_count()) as pool:
            runs = list(pool.map(_resample, *zip(*jobs)))
    rows = []
    for k, (f, side) in enumerate((f, side) for f in streets for side in (-1, 1)):
        mine = runs[k * RUNS:(k + 1) * RUNS]
        heights = [float(h) for _, h in mine if h is not None]
        rows.append([f["attributes"]["COMPKEY"], side, sum(ok for ok, _ in mine) / RUNS,
                     min(heights, default=None), max(heights, default=None)])
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(dict(key=key, rows=rows)))
    return {(k, side): tuple(v) for k, side, *v in rows}


def main():
    streets = fetch.layer("streets")
    names = {f["attributes"]["COMPKEY"]: f["attributes"]["UNITDESC"] for f in streets}
    points = fetch.lidar()
    found = find(streets, points)
    out = Path(__file__).resolve().parent.parent / "build" / "curbs.csv"
    out.parent.mkdir(exist_ok=True)
    again = stability(streets, points, out.with_name("curb_stability.json"))
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["street_id", "street", "side", "height_m", "source", "half_gap_m", "coverage", "why",
                    "runs_measured", "lowest_m", "highest_m", "line_wkt"])
        for c in found:
            share, low, high = again[c.street_id, c.side]
            w.writerow([c.street_id, names[c.street_id], c.side, f"{c.height:.3f}", c.source,
                        "" if c.half_gap is None else f"{c.half_gap:.3f}", f"{c.coverage:.2f}", c.why,
                        f"{share:.2f}", *("" if h is None else f"{h:.3f}" for h in (low, high)), c.line.wkt])
    measured = [c for c in found if c.source == "measured"]
    steady = [c for c in measured if c.half_gap is not None and c.half_gap <= 0.05]
    print(f"measured {len(measured)} of {len(found)}; halves agree within 0.05 m: {len(steady)} of {len(measured)}; "
          f"median height {np.median([c.height for c in measured]):.3f} m; {out}\n"
          "Agreement between halves shows the method repeats itself, not that the height is right.")


if __name__ == "__main__":
    main()
