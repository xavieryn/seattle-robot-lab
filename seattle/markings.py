"""Paint on the road that is inferred, never measured. The city records none on this block.

A stop bar where a city sign is a STOP sign, a painted crosswalk where OpenStreetMap says a crossing is
marked, a centre line where OpenStreetMap counts two lanes or more on a two-way street. Where the paint
lies follows from the edges of our road. Directions are (x east, z south).
"""
import numpy as np
import shapely

from seattle import fetch, frame, ground, objects, osm

STOP, CROSSWALK, CENTRE = range(3)
STONE = "sett", "cobblestone", "unhewn_cobblestone", "paving_stones"  # paint is not put on these
BAR, BEFORE = 0.6, 1.2  # metres: how wide a stop bar is, and how far before the crossing or the corner; US manual
WALK, STRIPE = 3.0, 0.6  # metres: how wide a crosswalk is, and its stripes and the gaps between them
DASH, GAP, LINE = 3.05, 9.15, 0.10  # metres, 10 feet painted and 30 not, 4 inches wide; US manual
FAR = 15.0  # metres in which the edges of the road are looked for
AHEAD = 20.0  # metres in which the corner after a STOP sign is looked for
SHORTEST = 8.0  # metres of street that get a centre line
STEP = 0.25

CREDITS = [dict(name=osm.CREDIT["text"], what="streets with their lanes and surface, crossings and whether they are marked", licence=osm.CREDIT["licence"],
                date="pinned 2027-01-01", url=osm.CREDIT["url"])]


def _road(g, x, z):
    x, z = np.asarray(x, float), np.asarray(z, float)
    x0, z0, x1, z1 = frame.BLOCK
    return (x > x0) & (x < x1) & (z > z0) & (z < z1) & (g.S[tuple(objects._cell(g, x, z))] == ground.ROAD)


def across(g, at, side):
    """How far the road goes from a place on it to one side, in metres; 0 if the place is not on the road."""
    t = np.arange(0, FAR, 0.05)
    off = ~_road(g, at[0] + side[0] * t, at[1] + side[1] * t)
    return float(t[off.argmax()]) if off.any() else FAR


# Stop bars

def is_stop(a):
    """A STOP sign, and not "NO STOPS" or "STOP HERE ON RED"."""
    return a.get("CURRENT_STATUS") == "INSVC" and ((a.get("SIGNTYPE") or "").strip().startswith("R1-1") or " ".join((a.get("TEXT") or "").split()).upper() == "STOP")


def stop_bar(g, sign, facing, crossings, one_way=False):
    """(end, end) of the bar that belongs to a STOP sign, or None if no road lies to its left.

    Who reads the sign drives towards it, so against the way it faces, with the sign on the right.
    """
    ahead = -objects._unit(objects.TURN[facing])
    right = np.array([-ahead[1], ahead[0]])
    sign = np.asarray(sign, float)
    t = np.arange(0, 6, 0.05)
    on = _road(g, *(sign[:, None] - right[:, None] * t))
    if not on.any():
        return None
    lane = sign - right * (t[on.argmax()] + 1.0)  # a metre into the road
    edge = across(g, lane, right)
    wide = edge + across(g, lane, -right)
    stations = np.arange(0, AHEAD, 0.1)
    reach = np.array([across(g, lane + ahead * s, right) for s in stations])
    corner = next((s for s, r in zip(stations, reach) if r > edge + 1.5), 0.0)  # the curb turns away: the other street
    for c in crossings:
        v = np.asarray(c, float) - lane
        if 0 < v @ ahead < (corner or AHEAD) + 6 and -wide < v @ right < edge + 1:
            corner = min(corner or np.inf, v @ ahead - WALK / 2)
    at = lane + ahead * max(corner - BEFORE - BAR / 2, 0) if corner else lane
    right_end = at + right * (across(g, at, right) - 0.1)
    left = across(g, at, -right)
    whole = left + across(g, at, right)
    return right_end - right * ((whole if one_way else whole / 2) - 0.2), right_end


# Crosswalks

def is_marked(tags):
    """True, False, or None where OpenStreetMap does not say."""
    if (said := tags.get("crossing:markings")) is not None:
        return said != "no"
    if (said := tags.get("crossing")) in ("marked", "zebra", "unmarked"):
        return said != "unmarked"
    return None


def crossings(g, things, roads):
    """Every mapped crossing of the block: where, over which street, and whether OpenStreetMap says it is marked."""
    found = []
    for kind, place, tags, i in things:
        if kind != "crossing" or place.geom_type != "Point" or not objects._inside(place):
            continue
        shape, street, _ = min(roads, key=lambda r: r[0].distance(place))
        s, at = shape.project(place), np.array(place.coords[0])
        a, b = (np.array(shape.interpolate(np.clip(s + o, 0, shape.length)).coords[0]) for o in (-1, 1))
        along = objects._unit(b - a)
        side = np.array([-along[1], along[0]])
        ends = across(g, at, -side), across(g, at, side)
        seen = 2 < sum(ends) < FAR and min(ends) > 0  # else it crosses a driveway, or the open corner
        found.append(dict(id=i, place=at, along=along, side=side, ends=ends if seen else (1.5, 1.5), edges_found=bool(seen), marked=is_marked(tags), style=tags.get("crossing:markings"), street=street.get("name")))
    return found


def crosswalk(c):
    """Strips (end, end, width) of one marked crossing: two lines where OpenStreetMap says so, else stripes."""
    left, right = -c["ends"][0] + 0.2, c["ends"][1] - 0.2
    if c["style"] == "lines":
        return [(c["place"] + c["along"] * o + c["side"] * left, c["place"] + c["along"] * o + c["side"] * right, 0.3) for o in (-WALK / 2, WALK / 2)]
    count = int((right - left + STRIPE) // (2 * STRIPE))
    first = (left + right) / 2 - (count - 1) * STRIPE
    return [(c["place"] + c["side"] * o - c["along"] * WALK / 2, c["place"] + c["side"] * o + c["along"] * WALK / 2, STRIPE) for o in first + np.arange(count) * 2 * STRIPE]


# Centre lines

def centre_lines(g, roads, places):
    """Dashes (end, end) down the middle of our road, and what was done with each street that has lanes."""
    dashes, told = [], []
    for shape, tags, i in roads:
        lanes = int(tags["lanes"]) if tags.get("lanes", "").isdigit() else 0
        if not lanes or not shape.intersects(shapely.box(*frame.BLOCK)):
            continue
        entry = dict(way=i, street=tags.get("name"), lanes=lanes, surface=tags.get("surface"), dashes=0)
        told.append(entry)
        if lanes < 2 or tags.get("oneway") == "yes":
            entry["why_not"] = "one lane, one way"
            continue
        if tags.get("surface") in STONE:
            entry["why_not"] = f"{tags['surface']} on OpenStreetMap, which is not painted"
            continue
        s = np.arange(0, shape.length, STEP)
        at = np.array([shape.interpolate(v).coords[0] for v in s])
        way = np.array([objects._unit(np.subtract(shape.interpolate(v + 0.5).coords[0], shape.interpolate(max(v - 0.5, 0)).coords[0])) for v in s])
        side = np.column_stack([-way[:, 1], way[:, 0]])
        ends = np.array([(across(g, p, -n), across(g, p, n)) for p, n in zip(at, side)])
        wide = ends.sum(1)
        street = (ends.min(1) > 0) & (wide < FAR)
        if not street.any():
            entry["why_not"] = "only the open corner lies in the block"
            continue
        street &= wide < 1.3 * np.median(wide[street])  # wider is a corner
        for c in places:
            if shape.distance(shapely.Point(c)) < 3:
                street &= np.abs(s - shape.project(shapely.Point(c))) > WALK / 2 + BEFORE
        runs = np.flatnonzero(np.diff(np.pad(street.astype(int), 1)))
        for a, b in zip(runs[::2], runs[1::2]):
            long = (b - a) * STEP
            if long < SHORTEST:
                continue
            middle = objects._even((ends[a:b, 1] - ends[a:b, 0]) / 2)
            line = shapely.LineString(at[a:b] + side[a:b] * middle[:, None]).simplify(0.05)
            count = int((line.length + GAP) // (DASH + GAP)) or 1
            first = (line.length - count * DASH - (count - 1) * GAP) / 2
            for k in range(count):
                d = first + k * (DASH + GAP)
                dashes.append((np.array(line.interpolate(d).coords[0]), np.array(line.interpolate(d + DASH).coords[0]), i))
                entry["dashes"] += 1
        if not entry["dashes"]:
            entry["why_not"] = "only its corner lies in the block"
    return dashes, told


def export(block):
    """Strips of paint: x, z of both ends, width, kind, number. Crossings: x, z, unit vector over the road, metres to each side, marked 1, not 0, not said 2."""
    g, (roads, record), (things, _) = block.g, osm.roads(), osm.things()
    mapped = crossings(g, things, roads)
    places = [c["place"] for c in mapped]
    strips, units, signs = [], [], [f for f in fetch.layer("signs") if is_stop(f["attributes"])]

    def add(a, b, width, kind):
        strips.append((*a, *b, width, kind, len(units)))

    for f in signs:
        p, a = f["geometry"], f["attributes"]
        one_way = min(roads, key=lambda r: r[0].distance(p))[1].get("oneway") == "yes"
        if bar := stop_bar(g, (p.x, p.y), a["FACING"].strip(), places, one_way) if a["FACING"].strip() in objects.TURN else None:
            add(*bar, BAR, STOP)
            units.append(dict(kind="stop bar", source=a["UNITID"], how="inferred"))
    for c in mapped:
        if c["marked"]:
            for strip in crosswalk(c):
                add(*strip, CROSSWALK)
            units.append(dict(kind="crosswalk", source=c["id"], how="inferred"))
    dashes, streets = centre_lines(g, roads, places)
    for way in dict.fromkeys(i for *_, i in dashes):
        for a, b, i in dashes:
            if i == way:
                add(a, b, LINE, CENTRE)
        units.append(dict(kind="centre line", source=way, how="inferred"))
    count = lambda kind: sum(u["kind"] == kind for u in units)
    facts = dict(units=units, streets=streets, stop_signs=[f["attributes"]["UNITID"] for f in signs], signs_looked_at=len(fetch.layer("signs")),
                 stop_bars=count("stop bar"), crosswalks=count("crosswalk"), centre_lines=count("centre line"), dashes=len(dashes),
                 crossings=[dict(id=c["id"], street=c["street"], marked=c["marked"], edges_found=c["edges_found"]) for c in mapped], osm=dict(credit=osm.CREDIT, **record))
    return facts, dict(strips=np.array(strips, "f4").reshape(-1, 7),
                       crossings=np.array([(*c["place"], *c["side"], *c["ends"], 2 if c["marked"] is None else int(c["marked"])) for c in mapped], "f4").reshape(-1, 7))


def limits(facts):
    marks = [c["marked"] for c in facts["crossings"]]
    painted = sorted({s["street"] for s in facts["streets"] if s["dashes"]})
    stone = sorted({s["street"] for s in facts["streets"] if "not painted" in s.get("why_not", "")})
    return [("markings", "Road markings: inferred, not measured",
             f"The city records no road markings on this block, and we did not go and look. What is painted here is estimated, and goes with \"Measured only\". "
             f"Stop bars: {facts['stop_bars']}, one for each STOP sign on the city's list; it has {len(facts['stop_signs'])} among the {facts['signs_looked_at']} signs here. "
             f"Painted crosswalks: {facts['crosswalks']}; of the {len(marks)} crossings on OpenStreetMap {marks.count(True)} are tagged as marked, {marks.count(False)} as unmarked, and {marks.count(None)} do not say. They are shown in the view \"Measured?\" only. "
             f"Centre lines: {', '.join(painted) or 'none'}, because OpenStreetMap counts two lanes there. That does not say that a line is painted, and quiet streets in Seattle often have none. Its place is the middle of our road; colour, width and dashes follow the US manual. "
             + (f"{' and '.join(stone)} {'get' if len(stone) > 1 else 'gets'} none where OpenStreetMap says the surface is stone. " if stone else "") + "© OpenStreetMap contributors, ODbL.")]
