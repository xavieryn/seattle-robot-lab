"""Poles, wires, signs, steps, walls and drains, where a record puts one.

The city's records say what stands where. The laser corrects them where it saw the thing itself: the
place and top of a pole, its crossarm and lamp, the wires, the steps. Each of those is marked.
Heights are metres above sea level; directions are (x east, z south).
"""
import re
from itertools import pairwise

import numpy as np
import shapely
from scipy.interpolate import LinearNDInterpolator
from shapely.ops import linemerge

from seattle import fetch, frame, ground, osm

FOOT = 0.3048
POLE_REACH = 4.5  # metres from its record in which a pole is looked for
LINE_REACH = 3.0  # a recorded line this near a pole hangs on it
HOP = 6.0  # metres: on the map a line jumps over another in a half circle; the wire does not
WIRE_REACH = 3.0  # metres to each side of two poles in which their wires are looked for
WIRE_NOISE = 0.15  # metres between a point and its wire
ARM = 1.2  # metres from pole to end of a crossarm, where the laser did not show it
LAMP_OUT, LAMP_UP = 2.0, 8.2  # metres, usual here, for lamps the laser did not show
ON_POLE = 3.5  # a sign recorded as on a utility pole hangs on one this near
SIGN_LOWEST = 2.13  # metres, 7 feet: the usual clearance
STAIR_WIDTH = 2.4  # metres; the record has none, the laser shows level ground about this wide
GRATES = (0.62, 0.62), (0.90, 0.45)  # metres along and across the curb, usual sizes: basin, inlet
GUTTER_REACH = 1.0  # metres: a drain recorded this near the edge of our road is drawn in the gutter
APART = 4  # steps at least between two landings, and before the first and after the last
KINDS = {"Street": 1, "Sidewalk": 2, "Driveway/Parking Lot": 3, "Other Impervious": 4, "Pervious Landscape": 5, "Trees/Scrub": 6, "Building": 7}
SUPPORTS = {"3INRND": 1, "MP": 1, "TR": 1, "WP": 2}  # 0 square steel, 1 round steel, 2 wood, 3 on a utility pole
TURN = dict(N=(0, -1), S=(0, 1), E=(1, 0), W=(-1, 0), NE=(1, -1), NW=(-1, -1), SE=(1, 1), SW=(-1, 1))

_CITY = dict(name="City of Seattle", licence="open data, no explicit licence; credit the City", date="pinned 2026-12-31")
CREDITS = [
    dict(_CITY, what="poles and power lines (Seattle City Light), street signs, stairways, retaining walls (SDOT), catch basins and inlets (SPU), driveways and surface types",
         url="https://data-seattlecitygis.opendata.arcgis.com"),
    dict(name=osm.CREDIT["text"], what="fire hydrant, crossings, tactile paving, handrail of the steps", licence=osm.CREDIT["licence"],
         date="pinned 2026-12-31", url=osm.CREDIT["url"]),
]


def _inside(p):
    x0, z0, x1, z1 = frame.BLOCK
    return x0 <= p.x <= x1 and z0 <= p.y <= z1


def _cell(g, x, z):
    """Row and column of a place; outside the block the nearest cell."""
    n = g.H.shape[0]
    return (np.clip(((np.asarray(v) - o) / ground.CELL).astype(int), 0, n - 1) for v, o in ((z, frame.BLOCK[1]), (x, frame.BLOCK[0])))


def _height(g, x, z):
    i, j = _cell(g, x, z)
    return g.H[i, j].astype(float)


def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.hypot(*v), 1e-9)


# Poles and wires

def standing(feet):
    """Metres of a wood pole above the ground: a tenth of its length and two feet more are below it, the usual rule."""
    return (feet * 0.9 - 2) * FOOT


def above(points):
    """Laser points over 1 m above the ground around the block: x, z, elevation, metres above the ground."""
    x0, z0, x1, z1 = np.add(frame.BLOCK, (-60, -60, 60, 60))
    p = points[(points[:, 0] > x0) & (points[:, 0] < x1) & (points[:, 1] > z0) & (points[:, 1] < z1)]
    low = p[p[:, 3] == 2]
    p = p[p[:, 3] != 2]
    up = p[:, 2] - LinearNDInterpolator(low[:, :2], low[:, 2])(p[:, :2])
    return np.column_stack([p[:, :3], up])[up > 1]


def column(high, at, reach=POLE_REACH, tall=None):
    """(x, z, elevation of the top, points) of the thin upright thing nearest to a record, or None.

    `tall` is how high it should stand: with it, a pole is told from the tree it stands in.
    """
    near = high[np.hypot(high[:, 0] - at[0], high[:, 1] - at[1]) < reach + 1]
    best, found = -np.inf, None
    for p in near:
        d = np.hypot(near[:, 0] - p[0], near[:, 1] - p[1])
        stem = near[d < 0.3]
        top, levels = stem[:, 3].max(), len(np.unique(np.floor(stem[:, 3] / 0.75)))
        lower = stem[stem[:, 3] < top - 1.5]
        beside = (d > 0.5) & (d < 1.2)
        full = np.sum(beside & (near[:, 3] < top - 1.5) & (near[:, 3] >= stem[:, 3].min())) / max(len(lower), 1)  # in a tree about 15
        if tall:
            crowd = near[beside, 3]
            clear = stem[stem[:, 3] > (crowd[crowd < top - 2.5].max() if np.any(crowd < top - 2.5) else 0)]  # what stands out of the tree
            far = np.hypot(p[0] - at[0], p[1] - at[1]) > 2
            good, full = abs(top - tall) < 3 and np.ptp(clear[:, 3]) > 1.5 and not (far and (full > 0.5 or levels < 6)), min(full, 3)
        else:
            gap = np.diff(np.sort(stem[:, 3])).max(initial=0)  # a wire over a tree
            good = top > 7 and gap < 3.5 and np.sum(beside & (near[:, 3] < top - 1.5) & (near[:, 3] > 3)) < 2 * max(len(lower), 1)
        score = levels - full - 0.8 * np.hypot(p[0] - at[0], p[1] - at[1])
        if good and levels >= (3 if tall else 4) and np.ptp(stem[:, 3]) > 3 and score > best:
            best = score
            x, z = (lower if len(lower) > 2 else stem)[:, :2].mean(0)
            found = float(x), float(z), float(stem[:, 2].max()), len(stem)
    return found if found and np.hypot(found[0] - at[0], found[1] - at[1]) < reach else None


def _lamp(high, pole):
    """Where the laser shows a lamp on its arm: (x, z, elevation), or None."""
    x, z, top = pole
    d = np.hypot(high[:, 0] - x, high[:, 1] - z)
    p = high[(d > 0.9) & (d < 3.5) & (high[:, 2] < top - 1.8) & (high[:, 3] > 5.5) & (high[:, 3] < 10.5)]
    best = None
    for q in p[np.hypot(p[:, 0] - x, p[:, 1] - z) > 1.2]:
        out = _unit(q[:2] - (x, z))
        level = p[np.abs(p[:, 2] - q[2]) < 0.35]
        arm = level[((level[:, :2] - (x, z)) @ out > 0.8 * np.hypot(*(level[:, :2] - (x, z)).T))]
        crowd = np.sum(np.linalg.norm(high[:, :3] - q[:3], axis=1) < 1.2) - len(arm)  # leaves all around
        if len(arm) >= 2 and crowd <= 2 and (best is None or len(arm) > best[0]):
            end = arm[np.argsort(np.hypot(*(arm[:, :2] - (x, z)).T))[-3:]]
            best = len(arm), *(float(v) for v in end[:, :3].mean(0))
    return best and best[1:]


def _hang(s, a, b, sag):
    return a + (b - a) * s - 4 * sag * s * (1 - s)


def measured_wires(high, a, b):
    """[(end at a, end at b, sag)], one for each wire the laser saw between two pole tops (x, z, elevation)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    along, length = _unit(b[:2] - a[:2]), np.hypot(*(b - a)[:2])
    s, d = (high[:, :2] - a[:2]) @ along / length, (high[:, :2] - a[:2]) @ np.array([-along[1], along[0]])
    drop = high[:, 2] - _hang(s, a[2], b[2], 0)
    m = (s > 0.06) & (s < 0.94) & (np.abs(d) < WIRE_REACH) & (drop > -3) & (drop < 0.8)
    s, d, y = s[m], d[m], high[m, 2]
    if len(s) < 12:
        return []
    shape = lambda s: np.column_stack([1 - s, s, -4 * s * (1 - s)])
    pick, best = np.random.default_rng(0), np.zeros(len(s), bool)
    for _ in range(600):  # one curve shared by all wires of the span
        k = pick.choice(len(s), 3, replace=False)
        if np.ptp(s[k]) < 0.3:
            continue
        fit = np.linalg.lstsq(shape(s[k]), y[k], rcond=None)[0]
        good = np.abs(shape(s) @ fit - y) < 1.5 * WIRE_NOISE
        if 0 <= fit[2] < 2.5 and np.abs(fit[:2] - (a[2], b[2])).max() < 1 and good.sum() > best.sum():
            best = good
    if best.sum() < 12 or len(np.unique((s[best] * 8).astype(int))) < 5:
        return []
    s, d, y = s[best], d[best], y[best]
    shared = np.linalg.lstsq(shape(s), y, rcond=None)[0]
    found, left = [], np.ones(len(s), bool)
    flat = lambda s: np.column_stack([1 - s, s])
    while left.sum() >= 4:  # seen from above each wire is straight: take the best line, then the next
        t, e, group = s[left], d[left], None
        for _ in range(300):
            k = pick.choice(len(t), 2, replace=False)
            if np.ptp(t[k]) < 0.25:
                continue
            side = np.linalg.solve(flat(t[k]), e[k])
            good = np.abs(flat(s) @ side - d) < 1.5 * WIRE_NOISE
            if abs(side[1] - side[0]) < 1.5 and (group is None or (good & left).sum() > group.sum()):
                group = good & left
        if group is None or group.sum() < 4 or np.ptp(s[group]) < 0.3:
            break
        left &= ~group
        own = group.sum() >= 8 and np.ptp(s[group]) > 0.6
        side = np.linalg.lstsq(flat(s[group]), d[group], rcond=None)[0]
        fit = np.linalg.lstsq(shape(s[group]), y[group], rcond=None)[0] if own else shared
        ends = [np.array((*(p[:2] + o * np.array([-along[1], along[0]])), h)) for p, o, h in zip((a, b), side, fit)]
        found.append((*ends, max(float(fit[2]), 0.0)))
    return sorted(found, key=lambda w: (w[0][:2] - a[:2]) @ np.array([-along[1], along[0]]))


def _spans(lines, poles):
    """Pairs of names that a recorded line joins, pole to pole. A line that goes on past the last pole ends in a place."""
    spans = {}
    whole = shapely.get_parts(linemerge(shapely.MultiLineString(list(shapely.set_precision(lines, 0.2)))))
    for line in whole:
        straight = line.simplify(HOP)
        near = lambda p: line.distance(p) < LINE_REACH or (line.distance(p) < HOP + 0.5 and straight.distance(p) < LINE_REACH)
        on = sorted((line.project(shapely.Point(p["record"])), k) for k, p in enumerate(poles) if near(shapely.Point(p["record"])))
        stops = [(s, k) for s, k in on]
        for s in (0.0, line.length):
            if not _inside(line.interpolate(s)):
                stops.append((s, tuple(line.interpolate(s).coords[0])))
        for (_, a), (_, b) in pairwise(sorted(stops, key=lambda v: v[0])):
            if a != b and not (isinstance(a, tuple) and isinstance(b, tuple)):
                spans.setdefault(tuple(sorted((a, b), key=str)), line)
    # A line that touches no pole, drawn between two: held by those two
    for line in whole:
        if line.length > 10 and all(line.distance(shapely.Point(p["record"])) >= LINE_REACH for p in poles):
            ends = [min(range(len(poles)), key=lambda k: shapely.Point(c).distance(shapely.Point(poles[k]["record"]))) for c in (line.coords[0], line.coords[-1])]
            if ends[0] != ends[1]:
                spans.setdefault(tuple(sorted(ends)), line)
    return spans


def _poles(g, high):
    poles = []
    for f in fetch.layer("poles"):
        at, a = (f["geometry"].x, f["geometry"].y), f["attributes"]
        seen = column(high, at, tall=standing(a["HEIGHT"]))
        x, z = seen[:2] if seen else at
        inside = _inside(f["geometry"])
        close = high[np.hypot(high[:, 0] - x, high[:, 1] - z) < 1.5]
        base = float(_height(g, x, z)) if inside else float(np.median(close[:, 2] - close[:, 3])) if len(close) else np.nan
        stem = high[np.hypot(high[:, 0] - x, high[:, 1] - z) < 0.4]
        top = stem[:, 2].max() if len(stem) else np.nan
        beside = np.hypot(close[:, 0] - x, close[:, 1] - z) > 0.5
        bare = len(stem) >= 3 and not np.any(beside & (close[:, 2] < top - 1.5) & (close[:, 2] > top - 2.5))  # no tree up there
        top_seen = bool(abs(top - base - standing(a["HEIGHT"])) < 3 and (seen or bare))
        poles.append(dict(id=a["ASSET_ID"], record=at, feet=a["HEIGHT"], light=a["HasStreetlight"] == "Yes", inside=inside, seen=bool(seen),
                          x=float(x), z=float(z), base=base, top=float(top) if top_seen else base + standing(a["HEIGHT"]), top_seen=top_seen))
    return poles


def _arm(high, pole, along):
    """A crossarm square to the wires: direction and how far it reaches to each side, as seen or as usual."""
    out = np.array([-along[1], along[0]])
    v = high[:, :2] - (pole["x"], pole["z"])
    m = (np.abs(v @ along) < 0.45) & (np.abs(v @ out) < 2.2) & (np.abs(high[:, 2] - pole["top"] + 0.3) < 0.5)
    low, far = np.percentile(v[m] @ out, [3, 97]) if m.sum() >= 6 else (0, 0)
    if far - low > 1.0 and low < 0.3 and far > -0.3:
        return out, min(low, -0.2), max(far, 0.2), True
    return out, -ARM, ARM, False


def _wires(g, high, poles):
    """Rows x, z, elevation at each end, sag, measured; and what was found."""
    lines = [f["geometry"] for f in fetch.layer("power_lines") if f["attributes"]["ConductorType1"] == "OH"]
    spans, rows, seen, off, side, up = _spans(lines, poles), [], {}, [], [], []
    near_block = shapely.box(*frame.BLOCK)
    usual = float(np.median([p["top"] - p["base"] for p in poles if p["top_seen"]]))
    place = {}
    for end in {e for s in spans for e in s if isinstance(e, tuple)}:  # poles past the edge, not in our list
        found = column(high, end)
        close = high[np.hypot(high[:, 0] - end[0], high[:, 1] - end[1]) < 8]
        place[end] = found[:3] if found else (*end, float(np.median(close[:, 2] - close[:, 3])) + usual if len(close) else np.nan)
    get = lambda e: place[e] if isinstance(e, tuple) else (poles[e]["x"], poles[e]["z"], poles[e]["top"])
    for (a, b), line in spans.items():
        p, q = get(a), get(b)
        if not near_block.intersects(shapely.LineString([p[:2], q[:2]])) or np.isnan(p[2] + q[2]):
            continue
        seen[a, b] = measured_wires(high, p, q)
        for u, v, sag in seen[a, b]:
            rows.append((*u, *v, sag, 1))
            s = np.linspace(0.05, 0.95, 40)
            off += list(shapely.distance(line, shapely.points(*(u[k] + (v[k] - u[k]) * s for k in (0, 1)))))
            along, length = _unit(np.subtract(v, u)[:2]), np.hypot(*np.subtract(v, u)[:2])
            t, d = (high[:, :2] - u[:2]) @ along / length, (high[:, :2] - u[:2]) @ np.array([-along[1], along[0]])
            m = (t > 0.06) & (t < 0.94) & (np.abs(d) < 0.5)
            over = high[m, 2] - _hang(t[m], u[2], v[2], sag)
            near = np.abs(over) < 0.5
            side += list(d[m][near])
            up += list(over[near])
    bend = float(np.median([r[6] / ((r[0] - r[3]) ** 2 + (r[1] - r[4]) ** 2) for r in rows])) if rows else 5e-4
    for (a, b), found in seen.items():
        if found:
            continue
        p, q = np.array(get(a)), np.array(get(b))
        out = _unit((q - p)[:2])[::-1] * (-1, 1)
        for o in (-1, -0.35, 1):  # as on the avenue where the laser saw them
            rows.append((*(p[:2] + o * out), p[2] - 0.15, *(q[:2] + o * out), q[2] - 0.15, bend * np.sum((q - p)[:2] ** 2), 0))
    naive = [p["base"] + p["feet"] * FOOT - p["top"] for p in poles if p["top_seen"]]
    told = dict(spans=len(seen), spans_measured=sum(map(bool, seen.values())), measured=sum(r[7] for r in rows), drawn=len(rows),
                underground=sum(f["attributes"]["ConductorType1"] == "UG" for f in fetch.layer("power_lines")), sag_per_m2=round(bend, 6),
                points=len(up), **_spread("side", side), **_spread("height", up), **_spread("record_off", off), **_spread("record_height_over", naive),
                sags=[round(float(r[6]), 2) for r in rows if r[7]])
    return np.array(rows, "f4").reshape(-1, 8), told, spans, get


def _spread(name, values):
    v = np.abs(values) if len(values) else [np.nan]
    return {f"{name}_median": round(float(np.median(v)), 2), f"{name}_p95": round(float(np.percentile(v, 95)), 2)}


def _to_road(g, x, z):
    """Unit vector from a place to the road nearest to it."""
    step = 10
    i, j = np.nonzero(g.S[::step, ::step] == ground.ROAD)
    v = np.column_stack([g.x[j * step] - x, g.z[i * step] - z])
    return _unit(v[np.argmin(np.hypot(*v.T))])


# Signs

_SHORT = ((r"\bEXC\b", "EXCEPT"), (r"\bZN\b", "ZONE"), (r"\b(\d+)P\b", r"\1PM"), (r"\b(\d+)A\b", r"\1AM"))
_LINES = {"R7-RPZ13": r"NO|PARKING|\d+[AP]M-\d+[AP]M|EXCEPT BY|ZONE \d+|PERMIT", "R8-2HZ13": r"\d+ HOUR|\d+[AP]M-\d+[AP]M|EXCEPT BY|ZONE \d+|PERMIT",
          "R7-NP": r"NO|PARKING|ANYTIME", "R7-STOPS": r"NO STOPS|TOW AWAY|ZONE|PH [\d-]+", "R5-1": r"DO NOT|ENTER", "R7-SPACE": r"NO|PARKING|THIS SPACE",
          "R8-LUL": r"\d+ MINUTE|LOAD AND|UNLOAD|ONLY|TOW-AWAY|ZONE|PHONE|[\d-]{8}", "R7-N": r"NORTH|OF HERE"}
_SIZES = {"R6-2R": (18, 24), "R4-7": (24, 30), "R5-1": (30, 30), "I6-110": (24, 12)}  # inches, usual ones, where the record has none
_COLOURS = {"G": "green", "R": "red", "K": "black", "B": "black", "Y": "yellow", "W": "white"}


def artwork(a):
    """What a sign shows: lines of its own text, a symbol if the record names one, its colours and size in metres."""
    text, code = " ".join(a["TEXT"].split()), (a.get("SIGNTYPE") or "").strip()
    symbol = None
    if "SLASH OVER CIRCLE" in text or "NO PARKING SYMBOL" in text:
        symbol = "no parking" + (" left" if "LEFT ARROW" in text else " right" if "RIGHT ARROW" in text else "")
    elif "PARKING SYMBOL" in text:
        symbol = "parking"
    elif "ONE WAY" in text:
        symbol = "one way right" if re.search(r"\[R(IGH)?T ARROW", text) else "one way left"
    elif "KEEP RIGHT" in text:
        symbol = "keep right"
    elif "DO NOT" in text and "ENTER" in text:
        symbol = "do not enter"
    partly = "TXT:" in text  # a note to the sign shop: only the words after it are known
    words = re.sub(r"\[[^\]]*(\]|$)|\bP \[", " ", text if symbol != "keep right" else "")
    words = re.sub(r"^.*TXT:\s*(\*CHG LN \d+:)?", "", words)
    words = re.sub(r"NO PARKING SYMBOL,?|PARKING SYMBOL", " ", words) if symbol else words
    if symbol and symbol.startswith("no parking") and "SLASH" in text:
        words = ""
    for short, full in _SHORT:
        words = re.sub(short, full, words)
    words = " ".join(words.replace(",", " ").split())
    lines = re.findall(_LINES[code], words) if code in _LINES else []
    if re.sub(r"\W", "", "".join(lines)) != re.sub(r"\W", "", words):  # no layout that holds every word
        lines = words.split()
    size = re.match(r"(\d+)\s*[xX]\s*(\d+)", a.get("SIGNSZ") or "")
    wide, high = map(int, size.groups()) if size else _SIZES.get(code, (12, 18))
    ink = [_COLOURS.get(c.strip()[:1], "black") for c in (a.get("COLOR1") or "").replace("BLACK", "K").split("/")]
    return dict(words=lines, symbol=symbol, colours=ink if len(ink) == 2 else ["red", "white"], size=[round(wide * 0.0254, 3), round(high * 0.0254, 3)],
                size_recorded=bool(size), partly=partly)


def blades(text):
    """A street name sign: (way it faces, name, block number) for each side."""
    found = re.findall(r"\b([NSEW]) SIDE:\s*(.*?)\s*(\d{3,})?\s*(?:\n|$)", text)
    return [(side, name, number) for side, name, number in found]


def _signs(g, poles):
    records = [f for f in fetch.layer("signs") if f["attributes"]["CURRENT_STATUS"] == "INSVC" and _inside(f["geometry"])]
    supports, art, posts, signs, ids = {}, [], [], [], []
    for f in records:
        supports.setdefault(f["attributes"]["SUPPORTID"], []).append(f)

    def picture(a):
        if a not in art:
            art.append(a)
        return art.index(a)

    told = dict(records=len(records), posts=len(supports), on_poles=0, pole_not_found=0, in_road=0, size_assumed=0, moved_most=0.0)
    for k, group in enumerate(supports.values()):
        x, z = group[0]["geometry"].x, group[0]["geometry"].y
        code = (group[0]["attributes"]["SUPPORT"] or "").strip()
        kind, out = SUPPORTS.get(code, 0), 0.0
        if code == "UP":
            p = min((p for p in poles if p["inside"]), key=lambda p: np.hypot(p["x"] - x, p["z"] - z))
            far = np.hypot(p["x"] - x, p["z"] - z)
            if far < ON_POLE:
                x, z, kind, out = p["x"], p["z"], 3, 0.17
                told["on_poles"] += 1
                told["moved_most"] = round(max(told["moved_most"], float(far)), 2)
            else:
                told["pole_not_found"] += 1
                kind = 2
        told["in_road"] += int(g.S[tuple(_cell(g, x, z))] == ground.ROAD)
        stacks = {}
        for f in group:
            a = f["attributes"]
            if a["CATEGORY"] == "SNS":
                sides = blades(a["TEXT"])
                name = max((n for _, n, _ in sides), key=len)
                w = round(0.16 + 0.085 * len(name) + 0.12, 3)  # the record says 9 inches high and varying width
                stacks.setdefault("names", []).append([(side, dict(words=[n, number], symbol="street name", colours=["white", "green"], size=[w, 0.229],
                                                                   size_recorded=False, partly=False), a["UNITID"]) for side, n, number in sides])
            else:
                made = artwork(a)
                told["size_assumed"] += not made["size_recorded"]
                stacks.setdefault(a["FACING"].strip(), []).append([(a["FACING"].strip(), made, a["UNITID"])])
        top = SIGN_LOWEST
        for name in sorted(stacks, key=lambda s: s == "names"):  # street names above the rest
            at = top + 0.05 if name == "names" else SIGN_LOWEST
            for sides in sorted(stacks[name], key=lambda s: (s[0][1]["symbol"] or "").startswith("no") or s[0][1]["colours"][0] == "red"):
                h = sides[0][1]["size"][1]
                for side, made, unit in sides:
                    turn = float(np.arctan2(*TURN[side]))
                    signs.append((k, picture(made), turn, made["size"][0], h, at + h / 2, out))
                    ids.append(unit)
                at += h + 0.03
                top = max(top, at)
        posts.append((x, z, kind, top + 0.03))
    return np.array(posts, "f4"), np.array(signs, "f4"), dict(signs=told, art=art, sign_ids=ids)


# Steps and walls

def _step(cost, came, new, shift, landing):
    better = new < cost[shift:]
    cost[shift:][better], came[shift:][better] = new[better], landing


def fit_steps(s, y, risers, landings):
    """Where along a line each step begins, from points that lie on the treads.

    Equal risers, equal treads, and as many landings as recorded; the best of all ways to lay them out.
    """
    step = 0.05
    first = s.min()
    bins = ((s - first) / step).astype(int)
    n = bins.max() + 1
    count = np.bincount(bins, minlength=n).astype(float)
    best = np.inf, None
    low, high = np.median(y[s < first + 0.5]), np.median(y[s > s.max() - 0.5])
    for riser in np.arange(0.155, 0.1851, 0.0025):
        for floor in np.arange(low - 0.06, low + 0.061, 0.03):
            if abs(floor + riser * risers - high) > 0.2:
                continue
            # cost[k][i]: of laying bins before i on the first k levels; level k is floor + k risers
            level = np.minimum((y[:, None] - floor - riser * np.arange(risers + 1)) ** 2, 0.15**2)
            total = np.zeros((risers + 1, n + 1))
            for k in range(risers + 1):
                total[k, 1:] = np.cumsum(np.bincount(bins, level[:, k], minlength=n))
            for tread in range(5, 8):  # 25 to 35 cm
                # cost[k, used][i]: riser k at bin i. After a landing come at least APART - 1 usual treads.
                cost = np.full((risers, landings + 1, n + 1), np.inf)
                came = np.zeros((risers, landings + 1, n + 1), int)
                cost[0, 0] = total[0]
                for k in range(risers):
                    flight = np.zeros(n + 1)  # the treads after a landing that ends at bin i
                    for a in range(1, APART):
                        if k + APART < risers + 1 and k + 1 + a <= risers:
                            flight += np.pad(total[k + 1 + a], (0, a * tread), mode="edge")[a * tread:] - np.pad(total[k + 1 + a], (0, a * tread), mode="edge")[(a - 1) * tread:n + 1 + (a - 1) * tread]
                    for used in range(landings + 1):
                        here = cost[k, used]
                        if k + 1 < risers:
                            _step(cost[k + 1, used], came[k + 1, used], here[:-tread] + total[k + 1, tread:] - total[k + 1, :-tread], tread, 0)
                        if used < landings and APART <= k + 1 <= risers - APART:
                            for w in range(16, 41):  # a landing is 0.8 to 2 m
                                long = w + (APART - 1) * tread
                                if long <= n:
                                    c = here[:-long] + total[k + 1, w:w + n + 1 - long] - total[k + 1, :n + 1 - long] + flight[w:w + n + 1 - long]
                                    _step(cost[k + APART, used + 1], came[k + APART, used + 1], c, long, w)
                end = cost[-1, landings] + total[risers, -1] - total[risers]
                i = int(end.argmin())
                if end[i] < best[0]:
                    value, k, used, edges = end[i], risers - 1, landings, [i]
                    while k:
                        w = came[k, used, i]
                        for _ in range(APART - 1 if w else 1):
                            i, k = i - tread, k - 1
                            edges.append(i)
                        if w:
                            i, k, used = i - w, k - 1, used - 1
                            edges.append(i)
                    best = value, dict(riser=float(riser), floor=float(floor), tread=tread * step, edges=[float(first + e * step) for e in reversed(edges)])
    return best[1] and best[1] | dict(rms=float(np.sqrt(best[0] / count.sum())))


def _steps(points):
    record = next(f for f in fetch.layer("stairs") if _inside(f["geometry"].centroid))
    a, line = record["attributes"], np.array(record["geometry"].coords)
    line = np.vstack([line[0] + 1.5 * _unit(line[0] - line[1]), line[1:-1], line[-1] + 2.5 * _unit(line[-1] - line[-2])])  # the steps may go on
    path = shapely.LineString(line)
    p = points[shapely.dwithin(path, shapely.points(points[:, :2]), 0.9)]
    s = shapely.line_locate_point(path, shapely.points(p[:, :2]))
    low = np.array([np.median(p[(p[:, 3] == 2) & (np.abs(s - v) < 0.6), 2]) if np.any((p[:, 3] == 2) & (np.abs(s - v) < 0.6)) else np.nan for v in s])
    m = np.abs(p[:, 2] - low) < 0.3
    if p[s > s.max() - 2, 2].mean() < p[s < 2, 2].mean():
        raise ValueError("the recorded steps go down")
    found = fit_steps(s[m], p[m, 2], a["NBR_STAIRRISER"], a["NBR_STAIRLANDING"])
    edges = np.array(found["edges"])
    deep = np.append(np.diff(edges), found["tread"])
    rows = []
    for k, (e, w) in enumerate(zip(edges, deep)):
        q, r = (np.array(path.interpolate(v).coords[0]) for v in (e, e + w))
        rows.append((*q, found["floor"] + (k + 1) * found["riser"], *_unit(r - q), np.hypot(*(r - q))))
    told = dict(id=a["UNITID"], risers=a["NBR_STAIRRISER"], landings=int(np.sum(deep > 0.6)), riser=round(found["riser"], 4), tread=round(found["tread"], 2),
                rise=round(found["riser"] * len(rows), 2), run=round(float(edges[-1] - edges[0] + deep[-1]), 2), record_length=round(a["STAIRWAYLENGTH"] * FOOT, 2),
                rms=round(found["rms"], 3), points=int(m.sum()), width=STAIR_WIDTH, material=a["STAIRWAYTYPE"])
    return np.array(rows, "f4"), told


def _even(v):
    """Middle of seven neighbours, then their mean over five; gaps are bridged."""
    pad = lambda v, n: np.lib.stride_tricks.sliding_window_view(np.pad(v, n // 2, mode="edge"), n)
    filled = np.interp(np.arange(len(v)), np.nonzero(~np.isnan(v))[0], v[~np.isnan(v)])
    return pad(np.median(pad(filled, 7), axis=1), 5).mean(1)


def _walls(g):
    """A face along each recorded wall, where our ground begins to rise, as high as our ground rises within a metre."""
    rows, told = [], []
    for n, f in enumerate(fetch.layer("walls")):
        a, line = f["attributes"], f["geometry"]
        wall = dict(id=a["UNITID"], material=a["RETAINWALLMATRL"], record_min=a["RETAINWALLMINHT"] and round(a["RETAINWALLMINHT"] * FOOT, 2),
                    record_max=a["RETAINWALLMAXHT"] and round(a["RETAINWALLMAXHT"] * FOOT, 2), drawn=False)
        told.append(wall)
        s = np.arange(0.25, line.length, 0.5)
        middle = np.array([line.interpolate(v).coords[0] for v in s])
        along = np.array([_unit(np.subtract(line.interpolate(v + 0.5).coords[0], line.interpolate(v - 0.5).coords[0])) for v in s])
        out, t = np.column_stack([-along[:, 1], along[:, 0]]), np.arange(0, 5.01, 0.05)
        reach = lambda side: _height(g, middle[:, :1] + side * out[:, :1] * t, middle[:, 1:] + side * out[:, 1:] * t)
        uphill = 1 if np.median(reach(1)[:, 60]) > np.median(reach(-1)[:, 60]) else -1
        h = reach(uphill)
        rise = np.median(h[:, 40] - h[:, 0])
        if not wall["record_max"]:
            wall["ground_rise_2m"] = round(float(rise), 2)
            continue
        kept, foot = [], np.full(len(s), np.nan)
        for k in range(len(s)):
            steep = h[k, 10:71] - h[k, :61]  # rise over half a metre
            hit = np.nonzero(steep > 0.25)[0]
            if len(hit):
                foot[k] = t[hit[0] + np.argmax(h[k, hit[0]:hit[0] + 11] > h[k, hit[0]] + 0.04)]
        rises, foot = ~np.isnan(foot), _even(foot)  # a wall runs straighter than what the laser made of it
        place = lambda t: _height(g, middle[:, 0] + uphill * out[:, 0] * t, middle[:, 1] + uphill * out[:, 1] * t)
        base = place(foot)
        top = np.minimum(_even(np.max([place(foot + d) for d in t[:21]], axis=0) - base), wall["record_max"]) + base
        for k in np.nonzero(rises & (top - base > 0.3))[0]:
            back = next((d for d in t[:31] if place(foot + d)[k] >= top[k]), 1.0)
            kept.append((n, *(middle[k] + uphill * out[k] * foot[k]), base[k], *(uphill * out[k]), top[k], max(back, 0.25), s[k], foot[k]))
        kept = np.array(kept)
        rows.append(kept)
        high = kept[:, 6] - kept[:, 3]
        wall.update(drawn=True, height_median=round(float(np.median(high)), 2), height_max=round(float(high.max()), 2), length=round(len(kept) * 0.5, 1),
                    record_length=round(a["RETAINWALLLNGTH"] * FOOT, 1), no_step=round((len(s) - len(kept)) * 0.5, 1),
                    off_median=round(float(np.median(kept[:, 9])), 2), off_max=round(float(kept[:, 9].max()), 2))
    return np.vstack(rows)[:, :9].astype("f4"), told


# Drains and kinds of surface

def _drains(g):
    edge = shapely.union_all([shapely.LineString([(p[0], p[1]) for p in c]) for c in _gutters(g)])
    rows, told = [], []
    for kind, name in enumerate(("basins", "inlets")):
        for f in fetch.layer(name):
            p = f["geometry"]
            if not _inside(p):
                continue
            near = shapely.shortest_line(p, edge)
            q = np.array(near.coords[-1])
            a, b = (np.array(edge_part.interpolate(edge_part.project(shapely.Point(q)) + d).coords[0]) for edge_part in [min(shapely.get_parts(edge), key=p.distance)] for d in (-1.5, 1.5))  # the edge runs in small steps
            u = _unit(b - a)
            out = np.array([-u[1], u[0]])
            i, j = _cell(g, *(q + 0.3 * out))
            out = out if g.S[i, j] == ground.ROAD else -out
            drawn = _into_gutter(g, q, u, out, GRATES[kind]) if near.length <= GUTTER_REACH else (p.x, p.y)
            rows.append((p.x, p.y, np.arctan2(-u[1], u[0]), kind, *drawn, *GRATES[kind]))
            told.append(dict(kind=f["attributes"]["CB_FEATYPE_TEXT"], owner=f["attributes"]["CB_OWNER_CODE"], gutter_m=round(near.length, 2), moved=round(float(np.hypot(*np.subtract(drawn, (p.x, p.y)))), 2),
                             on_road=bool(g.S[tuple(_cell(g, p.x, p.y))] == ground.ROAD)))
    return np.array(rows, "f4"), told


def _into_gutter(g, edge, along, out, size):
    """The place nearest to a point of the road's edge where a grate along the curb lies whole on the road."""
    a, b = np.meshgrid(np.linspace(-0.5, 0.5, 13) * (size[0] + 0.04), np.linspace(-0.5, 0.5, 13) * (size[1] + 0.04))
    for d in size[1] / 2 + np.arange(0.02, 0.6, 0.02):
        at = edge + out * d
        i, j = _cell(g, at[0] + along[0] * a + out[0] * b, at[1] + along[1] * a + out[1] * b)
        if np.all(g.S[i, j] == ground.ROAD):
            break
    return at


def _gutters(g):
    """The edge of our road as lines."""
    road = shapely.union_all([shapely.box(g.x[a * 4] - 0.1, g.z[i * 4] - 0.11, g.x[b * 4 - 4] + 0.1, g.z[i * 4] + 0.11)  # rows overlap, so that they join
                              for i, row in enumerate(np.pad(g.S[::4, ::4] == ground.ROAD, ((0, 0), (1, 1))).astype(int))
                              for a, b in zip(np.nonzero(np.diff(row) == 1)[0], np.nonzero(np.diff(row) == -1)[0])])
    border = shapely.box(*frame.BLOCK).buffer(-0.3)
    lines = [ring.intersection(border) for part in shapely.get_parts(road) for ring in (part.exterior, *part.interiors)]
    return [list(q.coords) for line in lines for q in shapely.get_parts(shapely.line_merge(line)) if q.length > 2]


def surface_kind(surfaces, driveways, g):
    """The city's surface polygons as 0.1 m cells, row 0 at the north edge; 0 where there is none."""
    n = 1600
    out, c = np.zeros((n, n), np.uint8), (np.arange(n) + 0.5) * 0.1
    for shape, kind in [(f["geometry"], KINDS[f["attributes"]["POLLUT_TYPE"]]) for f in surfaces] + [(f["geometry"], 3) for f in driveways]:
        x0, z0, x1, z1 = np.array(shape.bounds) - np.tile(frame.BLOCK[:2], 2)
        j, i = (slice(max(int(a * 10) - 1, 0), max(int(b * 10) + 2, 0)) for a, b in ((x0, x1), (z0, z1)))
        X, Z = np.meshgrid(c[j] + frame.BLOCK[0], c[i] + frame.BLOCK[1])
        if X.size:
            out[i, j][ground._cells(shape, X, Z)] = kind
    told = {}
    for name, kind, ours in (("street", 1, np.isin(g.S, (ground.ROAD,))), ("sidewalk", 2, np.isin(g.S, (ground.SIDEWALK, ground.RAMP)))):
        a, b = ours[::2, ::2], out == kind
        told[name] = dict(of_ours=round(float(np.mean(b[a])), 3), of_theirs=round(float(np.mean(a[b])), 3), overlap=round(float((a & b).sum() / (a | b).sum()), 3))
    return out, told | dict(unknown=round(float(np.mean(out == 0)), 4))


# OpenStreetMap, in arrays of its own

def _mapped(g):
    found, record = osm.things()
    inside = [(k, s, t) for k, s, t, _ in found if s.geom_type == "Point" and _inside(s)]
    hydrants = [(s.x, s.y, *_to_road(g, s.x, s.y)) for k, s, _ in inside if k == "hydrant"]
    crossings = [(s.x, s.y) for k, s, _ in inside if k == "crossing"]
    plates = []
    for k, s, t in inside:
        if k == "kerb" and t.get("tactile_paving") == "yes":
            r = min(g.ramps, key=lambda r: s.distance(shapely.Point(r.point)))
            if s.distance(shapely.Point(r.point)) < 3:
                plates.append((*r.point, *r.out, r.width))
    lowered = [s for k, s, t in inside if k == "kerb" and t.get("kerb") == "lowered"]
    counts = {}
    for k, *_ in inside:
        counts[k] = counts.get(k, 0) + 1
    rail = next((t.get("handrail") for k, _, t, _ in found if k == "steps"), None)
    arrays = dict(osm_hydrants=np.array(hydrants, "f4").reshape(-1, 4), osm_crossings=np.array(crossings, "f4").reshape(-1, 2), osm_tactile=np.array(plates, "f4").reshape(-1, 5))
    return arrays, dict(credit=osm.CREDIT, **record, kinds=counts, arrays=list(arrays), handrail=rail, lowered_kerbs=len(lowered),
                        lowered_by_our_ramps=sum(min(s.distance(shapely.Point(r.point)) for r in g.ramps) < 3 for s in lowered),
                        tactile=len(plates), tactile_mapped=sum(t.get("tactile_paving") == "yes" for _, _, t in inside),
                        marked_crossings=sum(k == "crossing" and t.get("crossing:markings", "no") != "no" for k, _, t in inside))


def export(block):
    """Facts for the page, and arrays of numbers by name."""
    g, high = block.g, above(block.points)
    poles = _poles(g, high)
    wires, wires_told, spans, get = _wires(g, high, poles)
    rows, told = [], []
    for k, p in enumerate(poles):
        if not p["inside"]:
            continue
        ways = [_unit(np.subtract(get(b if a == k else a)[:2], (p["x"], p["z"]))) for a, b in spans if k in (a, b)]
        arm, arm_seen = (0, 0, 0, 0), False
        if ways:
            along = max(ways, key=lambda w: sum(abs(w @ v) > 0.8 for v in ways))
            out, low, far, arm_seen = _arm(high, p, along)
            arm = (*out, low, far)
        lamp, lamp_seen = (0, 0, 0), False
        if p["light"]:
            lamp = _lamp(high, (p["x"], p["z"], p["top"])) if p["seen"] else None
            lamp_seen = lamp is not None
            if not lamp_seen:
                road = _to_road(g, p["x"], p["z"])
                lamp = (p["x"] + road[0] * LAMP_OUT, p["z"] + road[1] * LAMP_OUT, p["base"] + min(LAMP_UP, p["top"] - p["base"] - 1))
        rows.append((p["x"], p["z"], p["top"], *arm, *lamp, p["light"], bool(ways)))
        told.append(dict(id=p["id"], feet=p["feet"], light=p["light"], seen=p["seen"], top_seen=p["top_seen"], arm_seen=arm_seen, lamp_seen=lamp_seen,
                         standing=round(p["top"] - p["base"], 2), should_stand=round(standing(p["feet"]), 2),
                         off=round(float(np.hypot(p["x"] - p["record"][0], p["z"] - p["record"][1])), 2),
                         in_road=bool(g.S[tuple(_cell(g, p["x"], p["z"]))] == ground.ROAD),
                         record_in_road=bool(g.S[tuple(_cell(g, *p["record"]))] == ground.ROAD)))
    posts, signs, signs_told = _signs(g, poles)
    steps, steps_told = _steps(block.points)
    walls, walls_told = _walls(g)
    drains, drains_told = _drains(g)
    kinds, kinds_told = surface_kind(fetch.layer("surfaces"), fetch.layer("driveways"), g)
    mapped, mapped_told = _mapped(g)
    arrays = dict(poles=np.array(rows, "f4"), wires=wires, posts=posts, signs=signs, steps=steps, walls=walls, drains=drains, surface_kind=kinds, **mapped)
    facts = dict(poles=told, wires=wires_told, **signs_told, steps=steps_told, walls=walls_told, drains=drains_told, surface_kind=kinds_told,
                 osm=mapped_told, lowest=round(float(g.H.min()), 2))
    return facts, arrays


def limits(facts):
    """What the page must say is not real about them: (id, title, text)."""
    p, w, s, m = facts["poles"], facts["wires"], facts["signs"], facts["osm"]
    drawn = [v for v in facts["walls"] if v["drawn"]]
    lamps = [v for v in p if v["light"]]
    spu = [d for d in facts["drains"] if d["owner"] == "SPU"]
    moved = [d["moved"] for d in spu if d["gutter_m"] <= GUTTER_REACH]
    short = float(np.median([v["feet"] * FOOT - v["standing"] for v in p if v["top_seen"]]))
    return [
        ("objects-poles", "Poles: recorded, corrected by the laser",
         f"{len(p)} utility poles are on the city's list. The laser shows the place of {sum(v['seen'] for v in p)} (up to {max(v['off'] for v in p):.1f} m from the record) and the top of {sum(v['top_seen'] for v in p)}. "
         f"The recorded height is the length of the pole with the part in the ground: tops stand {short:.1f} m lower, so they are drawn where the laser saw them. "
         f"{len(lamps)} have a street light; the laser shows the arm of {sum(v['lamp_seen'] for v in lamps)}, the others are illustrative. "
         f"The width of {sum(v['arm_seen'] for v in p)} crossarms is measured. Wood, insulators, lamp shape, colour of the light and the other crossarms are illustrative. "
         f"{sum(v['in_road'] for v in p)} poles stand in the road by our grid."),
        ("objects-wires", "Wires: some measured, some not",
         f"Drawn along the city's overhead lines; {w['underground']} underground ones are left out. {w['measured']} of {w['drawn']} wires were seen by the laser and hang as it saw them; near a pole each is bent a little to end on its insulator. "
         f"The others are illustrative: number of wires, height on the pole and sag, which is borrowed from the measured ones. Wires to houses are on no record we use."),
        ("objects-signs", "Signs: real text, our artwork",
         f"{s['records']} signs on {s['posts']} supports, with text, side and place from the city. The artwork is ours and plain. Not recorded, so illustrative: height above the ground, order on the post, and the size of {s['size_assumed']} signs and of street names. "
         f"{s['on_poles']} supports are moved to the utility pole they hang on, up to {s['moved_most']} m; {s['pole_not_found']} more are recorded on a pole that is not near, and get a wood post. {s['in_road']} supports stand in the road by our grid. Where a record gives only part of the text, only that part is shown."),
        ("objects-steps", "Steps and walls",
         f"The Warren Avenue stairway has {facts['steps']['risers']} steps and {facts['steps']['landings']} landings on record. Their places are fitted to the laser points, {facts['steps']['rms'] * 100:.0f} cm apart on average: that shows the slope and the long middle landing, not each single step. They are drawn 9 cm higher than our smooth ground, which would else show through. The width is estimated, and the handrail, on the side OpenStreetMap gives, is illustrative. "
         + " ".join(f"Wall {v['id']}: recorded {v['record_min']} to {v['record_max']} m high, our ground rises {v['height_median']} m (at most {v['height_max']}); the face is drawn where the ground rises, {v['off_median']} m from the record." for v in drawn)
         + " The laser has few points on walls, so the true face may be steeper and higher than our ground. One private wall has no height on record and no step in our ground, and is not drawn."),
        ("objects-drains", "Drains",
         f"{len(facts['drains'])} catch basins and inlets. {len(moved)} of the {len(spu)} public ones are recorded within {GUTTER_REACH:.0f} m of our gutter; those are drawn in it, along the curb, {np.median(moved):.2f} m from the record (at most {max(moved):.2f}). The others lie where the record puts them. Size and pattern of the grates, and how deep they look, are illustrative."),
        ("objects-osm", "From OpenStreetMap",
         f"© OpenStreetMap contributors, ODbL. {m['kinds'].get('hydrant', 0)} fire hydrant and {m['tactile']} curbs with tactile paving; shape and colour are illustrative. Its {m['kinds'].get('crossing', 0)} crossings here have no markings."),
        ("objects-none", "What no record has",
         "The city records no lane lines, stop bars, symbols, marked crosswalks, bike racks, litter cans or benches on this block. Some may be there. Racks, cans and benches are not drawn; paint on the road is inferred, see Road markings."),
    ]
