"""Street furniture and streets that volunteers mapped in OpenStreetMap, for the block.

© OpenStreetMap contributors, Open Database License (ODbL) 1.0, https://www.openstreetmap.org/copyright
Kept apart from the city's layers: its own file, its own arrays. The copy in data/pinned stays until a
refresh is asked for: python -m seattle.osm things, or roads
"""
import datetime
import json
import sys
import urllib.parse

from shapely.geometry import LineString, Point

from seattle import fetch, frame

SERVER = "https://overpass-api.de/api/interpreter"
FILE = fetch.PINNED_DIR / "osm.json"
ROADS = fetch.PINNED_DIR / "osm_roads.json"  # asked for later, so a file of its own with its own time
DRIVEN = "residential", "unclassified", "tertiary", "secondary", "primary", "service", "living_street"
NOTICE = ("Contains information from OpenStreetMap, © OpenStreetMap contributors, made available under the "
          "Open Database License (ODbL) 1.0. https://www.openstreetmap.org/copyright")
CREDIT = dict(name="OpenStreetMap", text="© OpenStreetMap contributors", licence="ODbL", url="https://www.openstreetmap.org/copyright")
WANTED = {  # what we call it: the tags that say so
    "hydrant": {"emergency": "fire_hydrant"}, "crossing": {"highway": "crossing"}, "lamp": {"highway": "street_lamp"},
    "bus stop": {"highway": "bus_stop"}, "stop sign": {"highway": "stop"}, "traffic signals": {"highway": "traffic_signals"},
    "steps": {"highway": "steps"}, "bench": {"amenity": "bench"}, "waste basket": {"amenity": "waste_basket"},
    "post box": {"amenity": "post_box"}, "bike rack": {"amenity": "bicycle_parking"}, "manhole": {"man_made": "manhole"},
    "pole": {"power": "pole"}, "cabinet": {"man_made": "street_cabinet"}, "fence": {"barrier": "fence"}, "wall": {"barrier": "wall"},
    "retaining wall": {"barrier": "retaining_wall"}, "hedge": {"barrier": "hedge"}, "bollard": {"barrier": "bollard"},
    "gate": {"barrier": "gate"}, "kerb": {"barrier": "kerb"}, "handrail": {"barrier": "handrail"},
}


def query(box):
    west, south, east, north = box
    tags = sorted({(k, v) for t in WANTED.values() for k, v in t.items()})
    keys = {k: "|".join(v for a, v in tags if a == k) for k, _ in tags}
    asked = "".join(f'nw["{k}"~"^({v})$"];' for k, v in sorted(keys.items()))
    return f"[out:json][timeout:60][bbox:{south:.7f},{west:.7f},{north:.7f},{east:.7f}];({asked});out body geom;"


def road_query(box):
    west, south, east, north = box
    return f'[out:json][timeout:60][bbox:{south:.7f},{west:.7f},{north:.7f},{east:.7f}];way["highway"~"^({"|".join(DRIVEN)})$"];out body geom;'


def kind(tags):
    return next((name for name, want in WANTED.items() if all(tags.get(k) == v for k, v in want.items())), None)


def download(file=FILE, asked=None):
    """One question to the server. The answer replaces the pinned copy only when it is whole."""
    asked = asked or query(fetch.BOX)
    answer = json.loads(fetch._open(f"{SERVER}?{urllib.parse.urlencode({'data': asked})}"))
    if "remark" in answer or "elements" not in answer:
        raise RuntimeError(f"Overpass: {answer.get('remark', 'no elements in reply')}")
    found = [{k: e[k] for k in ("type", "id", "lat", "lon", "geometry", "tags") if k in e} for e in answer["elements"]]
    saved = dict(notice=NOTICE, url=SERVER, query=asked, time=datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
                 data_of=answer.get("osm3s", {}).get("timestamp_osm_base"), count=len(found), elements=found)
    fetch._replace(file, (json.dumps(saved, indent=1, ensure_ascii=False) + "\n").encode())


def roads(file=ROADS):
    """[(shape in block metres, tags, id)] of the streets cars use, and the record of the download."""
    found, record = things(file)
    return [(shape, tags, i) for _, shape, tags, i in found], record


def things(file=FILE):
    """[(kind, shape in block metres, tags, id)], and the record of the download."""
    saved = json.loads(file.read_text())
    if len(saved["elements"]) != saved["count"]:
        raise RuntimeError(f"{file} is damaged: {len(saved['elements'])} elements, its record says {saved['count']}")
    found = []
    for e in saved["elements"]:
        if e["type"] == "node":
            shape = Point(frame.from_lonlat(e["lon"], e["lat"]))
        else:
            shape = LineString([frame.from_lonlat(p["lon"], p["lat"]) for p in e["geometry"] if p])
        found.append((kind(e["tags"]), shape, e["tags"], e["id"]))
    return found, {k: saved[k] for k in ("time", "data_of", "count")}


if __name__ == "__main__":
    for name in sys.argv[1:] or ["things"]:
        download(**dict(things={}, roads=dict(file=ROADS, asked=road_query(fetch.BOX)))[name])
        print(name, dict(things=things, roads=roads)[name]()[1])
