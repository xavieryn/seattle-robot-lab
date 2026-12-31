"""Curb position and height for each side of each street segment, from LiDAR ground points."""
import csv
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
BLURS = 0.05, 0.13, 0.2, 0.3, 0.4, 0.5  # metres, sigma of the step's smear; 0.13 is the laser spot


@dataclass(frozen=True)
class Curb:
    street_id: int
    side: int  # 1 is right of the city line's direction seen from above, -1 is left
    line: LineString
    height: float
    source: str  # measured or estimated
    half_gap: float | None  # height difference between the two halves of the block
    why: str = ""  # reason for an estimate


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


def _step_model(t, blur):
    """Columns: road height and slope, sidewalk height and slope; t is the distance past the edge."""
    up = ndtr(t / blur)
    return np.column_stack([1 - up, (1 - up) * t, up, up * t])


def edge(d, z, middle):
    """Steepest rise in the median profile near the middle, then the best blurred step around it."""
    centres = np.arange(middle - SEARCH - 0.25, middle + SEARCH + 0.26, 0.25)
    profile = np.array([np.median(z[m]) if (m := np.abs(d - c) < 0.125).sum() >= 3 else np.nan for c in centres])
    rise = profile[2:] - profile[:-2]
    if np.isnan(rise).all():
        return None
    rough = centres[1:-1][np.nanargmax(rise)]
    best = None
    m = (d > rough - INSIDE) & (d < rough + OUTSIDE)
    for e in np.arange(rough - 0.5, rough + 0.51, 0.05):
        for blur in BLURS:
            fit, cost = _robust(_step_model(d[m] - e, blur), z[m])
            if best is None or cost < best[0]:
                best = cost, e, blur, fit[2] - fit[0]
    return best[1:]


def is_step(d, z, e, blur):
    """Does a step explain the points better than a mere change of slope? (BIC, two extra parameters)"""
    m = (d > e - INSIDE) & (d < e + OUTSIDE)
    d, z = d[m] - e, z[m]

    def misfit(a):
        return np.minimum((z - a @ _robust(a, z)[0]) ** 2, 0.15**2).sum()

    bend = min(misfit(np.column_stack([np.ones(len(d)), d, np.maximum(d - c, 0)])) for c in np.arange(-1, 1.01, 0.1))
    return len(d) * np.log(bend / misfit(_step_model(d, blur))) > 2 * np.log(len(d))


def gap(d, z, e):
    """Sidewalk line minus road line at the edge, from points clear of it. None with too few points."""
    sides = [(d > e - INSIDE) & (d < e - MIXED), (d > e + MIXED) & (d < e + OUTSIDE)]
    if min(m.sum() for m in sides) < MIN_POINTS:
        return None
    road, walk = (_robust(np.column_stack([np.ones(m.sum()), d[m] - e]), z[m])[0][0] for m in sides)
    return walk - road


def _measure(line, middle, side, points):
    """(edge, height, half gap, "") for one block side, or a reason why not in the last place."""
    s, d = along_across(line, points[:, :2])
    m = (s > CORNER) & (s < line.length - CORNER) & (np.abs(d) < middle + SEARCH + OUTSIDE + 1)
    s, d, z = s[m], d[m], points[m, 2]
    road = np.abs(d) < 2.5
    if road.sum() < MIN_POINTS or np.ptp(s[road]) < 10:
        return None, None, None, "few road points"
    mid, reach = s[road].mean(), np.ptp(s[road]) / 2
    grade = np.polyfit((s[road] - mid) / reach, z[road], 3)
    m = (side * d > 0) & (s >= s[road].min()) & (s <= s[road].max())
    s, d, z = s[m], side * d[m], (z - np.polyval(grade, (s - mid) / reach))[m]
    found = edge(d, z, middle)
    if found is None:
        return None, None, None, "no profile near the expected curb"
    e = found[0]
    height = gap(d, z, e)
    if height is None:
        return e, None, None, "few points beside the curb"
    if not LIMITS[0] <= height <= LIMITS[1]:
        return e, height, None, f"height {height:.2f} m outside limits"
    if not is_step(d, z, e, found[1]):
        return e, height, None, "no clear step"
    first = s < (s.min() + s.max()) / 2
    halves = [gap(d[h], z[h], e) for h in (first, ~first)]
    return e, height, None if None in halves else float(abs(halves[0] - halves[1])), ""


def _curb_line(line, offset, others):
    """The street line moved sideways, without the parts inside other streets."""
    moved = line.offset_curve(offset)
    parts = shapely.get_parts(moved.difference(others))
    return max(parts, key=lambda p: p.length) if len(parts) and parts[0].length else moved


def find(streets, points):
    ground = points[points[:, 3] == 2]
    widths = [f["attributes"]["SURFACEWIDTH"] or 0 for f in streets]
    known = [w for w in widths if w > 0]
    unknown = np.median(known) if known else 25  # 25 ft is Seattle's usual street here
    half = [(w or unknown) * FOOT / 2 for w in widths]
    found = []
    for i, f in enumerate(streets):
        line = f["geometry"]
        others = shapely.union_all([g["geometry"].buffer(h, cap_style="flat")
                                    for j, (g, h) in enumerate(zip(streets, half)) if j != i])
        for side in (-1, 1):
            e, height, half_gap, why = _measure(line, half[i], side, ground)
            source = "estimated" if why else "measured"
            place = _curb_line(line, side * (half[i] if why else e), others)
            found.append(Curb(f["attributes"]["COMPKEY"], side, place, height, source, half_gap, why))
    measured = [c.height for c in found if c.source == "measured"]
    usual = float(np.median(measured)) if len(measured) >= 3 else DEFAULT_HEIGHT
    return [replace(c, height=usual) if c.source == "estimated" else replace(c, height=float(c.height)) for c in found]


def main():
    streets = fetch.layer("streets")
    names = {f["attributes"]["COMPKEY"]: f["attributes"]["UNITDESC"] for f in streets}
    found = find(streets, fetch.lidar())
    out = Path(__file__).resolve().parent.parent / "build" / "curbs.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["street_id", "street", "side", "height_m", "source", "half_gap_m", "why", "line_wkt"])
        for c in found:
            w.writerow([c.street_id, names[c.street_id], c.side, f"{c.height:.3f}", c.source,
                        "" if c.half_gap is None else f"{c.half_gap:.3f}", c.why, c.line.wkt])
    measured = [c for c in found if c.source == "measured"]
    steady = [c for c in measured if c.half_gap is not None and c.half_gap <= 0.05]
    print(f"measured {len(measured)} of {len(found)}; halves agree within 0.05 m: {len(steady)} of {len(measured)}; "
          f"median height {np.median([c.height for c in measured]):.3f} m; {out}")


if __name__ == "__main__":
    main()
