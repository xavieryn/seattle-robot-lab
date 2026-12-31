"""Downloads for one box of Seattle, cached in data/raw.

City layers: City of Seattle, ArcGIS feature services. LiDAR: USGS 3DEP, King County 2021.
Boxes are (west, south, east, north) in degrees.
"""
import datetime
import functools
import hashlib
import http.client
import inspect
import io
import json
import math
import os
import pickle
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
import laspy
import numpy as np
import shapely
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiLineString, Point

from seattle import frame

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
CITY = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/"
LIDAR = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/WA_KingCo_1_2021/"
LAYERS = {
    "sidewalks": "Sidewalks_(Active)",
    "ramps": "Curb_Ramps_(Active)",
    "observations": "Sidewalk_Observation",
    "streets": "Seattle_Streets_1",
    "crosswalks": "Marked_Crosswalks_(Active)",
    "trees": "SDOT_Trees_CDL",
    "buildings": "Building_Outlines_2023",
    "poles": "Seattle_City_Light_Poles",
    "power_lines": "Seattle_City_Light_Lines/2",
    "signs": "SDOT_Street_Signs/1",
    "driveways": "Driveways_and_Parking_Lots/10",
    "surfaces": "Surface_Type",
    "addresses": "Active_Addresses_(MAF)NEW",
    "stairs": "Stairways_(Active)",
    "walls": "Retaining_Walls_(Active)",
    "basins": "SPU_DWW_Catch_Basins_Inlets_Junction_Boxes_Sandboxes_and_Trash_Racks/2",
    "inlets": "SPU_DWW_Catch_Basins_Inlets_Junction_Boxes_Sandboxes_and_Trash_Racks/3",
    "more_trees": "Combined_Tree_Point",
}  # service, and the number of its table if that is not 0
FIELDS = {  # all that is asked for, beside OBJECTID; other layers come whole
    "poles": ("ASSET_ID", "HEIGHT", "HasStreetlight"),
    "power_lines": ("ConductorType1",),
    "signs": ("UNITID", "CATEGORY", "TEXT", "FACING", "SUPPORT", "SUPPORTID", "SIGNTYPE", "SIGNSZ", "COLOR1", "WIDTH", "CURRENT_STATUS"),
    "driveways": ("POLLUT_TYPE",),
    "surfaces": ("POLLUT_TYPE", "PERV_IMPERV"),
    "addresses": ("MAF_ADDRESS", "MAF_HSENUMMOD"),
    "stairs": ("UNITID", "STAIRWAYTYPE", "RAILTYPE", "STAIRWAYLENGTH", "STAIRWAYWIDTH", "NBR_STAIRLANDING", "NBR_STAIRRISER"),
    "walls": ("UNITID", "RETAINWALLMATRL", "RETAINWALLMAXHT", "RETAINWALLMINHT", "RETAINWALLLNGTH", "OWNERSHIP"),
    "basins": ("CB_FEATYPE_TEXT", "CB_OWNER_CODE"),
    "inlets": ("CB_FEATYPE_TEXT", "CB_OWNER_CODE", "CB_ROTATION_NBR"),
    "more_trees": ("SDOT_UNIT_ID", "SOURCE_DEPT", "SCIENTIFIC_NAME", "DBH"),
}
LEAP_SECONDS = 18  # GPS ahead of UTC since 2017
PINNED = ("trees", *FIELDS)  # layers the city changes daily: the copy in the repository stays until a refresh is asked for
PINNED_DIR = RAW.parent / "pinned"
PAGE = 2000
MARGIN = 20  # metres kept around the block
LIDAR_MARGIN = 100  # wider, so that every street touching the block is seen from end to end
NOISE = (7, 18)
TEMPORARY = (408, 429)  # retried, like every 5xx
MAX_SHIFT = 0.25  # metres between LiDAR roofs and building outlines
MIN_WALLS = 15  # facing each way; below about 30 in all, the shift is as uncertain as MAX_SHIFT

_SSL = ssl.create_default_context(cafile=certifi.where())
_sources_lock = threading.Lock()
_locks = {name: threading.Lock() for name in (*LAYERS, "lidar")}  # one download of each at a time


def _block_box(margin):
    x0, z0, x1, z1 = np.add(frame.BLOCK, (-margin, -margin, margin, margin))
    lon, lat = frame.to_lonlat([x0, x0, x1, x1], [z0, z1, z0, z1])
    return tuple(float(v) for v in (min(lon), min(lat), max(lon), max(lat)))


BOX = _block_box(MARGIN)
LIDAR_BOX = _block_box(LIDAR_MARGIN)


class _Temporary(Exception):
    pass


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(request, timeout=60, context=_SSL) as r:
        return r.read()


def _is_temporary(code):
    return isinstance(code, int) and (code in TEMPORARY or 500 <= code < 600)


def _get(url, parse=bytes):
    """The parsed reply. Temporary failures get three more tries."""
    for wait in (1, 3, 9, None):
        try:
            return parse(_open(url))
        except (OSError, http.client.HTTPException, _Temporary) as e:  # URLError, timeouts, cut-off replies
            permanent = isinstance(e, urllib.error.HTTPError) and not _is_temporary(e.code)
            if wait is None or permanent:
                raise
            time.sleep(wait)


def _features(body):
    """ArcGIS reports its own failures inside a 200 reply."""
    page = json.loads(body)
    if "features" in page:
        return page
    error = page.get("error", "no features in reply")
    if isinstance(error, dict) and _is_temporary(error.get("code")):
        raise _Temporary(f"ArcGIS: {error}")
    raise RuntimeError(f"ArcGIS: {error}")


def _replace(path, data):
    """Write whole or not at all: a cut-off write only ever leaves a .part file."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def _sources(cache):
    """The record of each download. In a damaged file every record that is still whole counts."""
    try:
        text = (cache / "sources.json").read_text()
    except FileNotFoundError:
        return {}
    try:
        sources = json.loads(text)
    except ValueError:
        sources = {}
        for found in re.finditer(r'^ "(\w+)": ', text, re.M):  # as _record writes them
            try:
                sources[found[1]] = json.JSONDecoder().raw_decode(text, found.end())[0]
            except ValueError:
                pass
    return {k: v for k, v in sources.items() if isinstance(v, dict)} if isinstance(sources, dict) else {}


def _home(name, cache, box=BOX):
    """Where a layer and its record are kept."""
    if name not in PINNED or list(box) != list(BOX):
        return cache
    return PINNED_DIR if cache == RAW else cache / "pinned"


def source(name, cache=RAW):
    """The record of a download: url, count, time. Empty if it was lost."""
    return _sources(_home(name, Path(cache))).get(name, {})


def _record(cache, name, **entry):
    with _sources_lock:
        sources = _sources(cache)
        entry["time"] = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
        sources[name] = entry
        _replace(cache / "sources.json", json.dumps(sources, indent=1, sort_keys=True).encode())


def _fingerprint(*parts):
    """Changes with the values given and with the source code of the functions given."""
    text = [inspect.getsource(p) if callable(p) else repr(p) for p in parts]
    return hashlib.sha256("\n".join(text).encode()).hexdigest()[:16]


def _cached(cache, name, key, read, download, refresh=False):
    """What read() finds under this key; downloads when missing, damaged, outdated or unrecorded."""
    with _locks[name]:
        if not refresh and name in _sources(cache):
            try:
                found_key, data = read()
                if found_key == key:
                    return data
            except (OSError, EOFError, ValueError, TypeError, KeyError, zipfile.BadZipFile, zlib.error,
                    pickle.UnpicklingError):
                pass
        cache.mkdir(parents=True, exist_ok=True)
        download()
        return read()[1]


def _shape(geometry):
    """ArcGIS geometry in EPSG:2926 feet to a shapely shape in the local frame."""
    if not geometry:
        return None
    local = lambda pts: np.column_stack(frame.from_2926(*np.asarray(pts, float)[:, :2].T))
    if "rings" in geometry:
        # Even-odd over all rings: holes and separate parts without trusting ring direction.
        rings = [shapely.Polygon(local(r)) for r in geometry["rings"]]
        return functools.reduce(shapely.symmetric_difference, map(shapely.make_valid, rings))
    if "paths" in geometry:
        lines = [LineString(local(p)) for p in geometry["paths"]]
        return lines[0] if len(lines) == 1 else MultiLineString(lines)
    return Point(local([[geometry["x"], geometry["y"]]])[0])


def _check_count(name, base, query, got):
    said = _get(base + urllib.parse.urlencode(query | {"returnCountOnly": "true"}), json.loads).get("count")
    if said != got:
        raise RuntimeError(f"{name}: got {got} features, the server says it has {said}")


def _download_layer(name, cache, box, key):
    query = dict(
        where="1=1", geometry=",".join(f"{v:.9f}" for v in box), geometryType="esriGeometryEnvelope",
        inSR=4326, outSR=2926, spatialRel="esriSpatialRelIntersects", outFields=",".join(("OBJECTID", *FIELDS[name])) if name in FIELDS else "*",
        orderByFields="OBJECTID", resultRecordCount=PAGE, f="json",
    )
    service, _, table = LAYERS[name].partition("/")
    base = f"{CITY}{urllib.parse.quote(service)}/FeatureServer/{table or 0}/query?"
    features, first = [], None
    while True:
        url = base + urllib.parse.urlencode(query | {"resultOffset": len(features)})
        first = first or url
        page = _get(url, _features)
        features += page["features"]
        if not page.get("exceededTransferLimit"):
            break
        if not page["features"]:
            raise RuntimeError(f"{name}: empty page after {len(features)} features, but the server says more remain")
    _check_count(name, base, query, len(features))
    _replace(cache / f"{name}.json", json.dumps({"key": key, "features": features}).encode())
    _record(cache, name, url=first, count=len(features))


def layer(name, cache=RAW, box=BOX, refresh=False):
    """Features that touch the box, whole (not cut at its edge). `refresh` downloads even if cached."""
    cache, box = Path(cache), [float(v) for v in box]
    key = _fingerprint(box, CITY, LAYERS[name], PAGE, _download_layer, _check_count)
    pinned, cache = _home(name, cache, box) != cache, _home(name, cache, box)
    file = cache / f"{name}.json"

    def read():
        saved = json.loads(file.read_text())
        return saved["key"], [dict(f) for f in saved["features"]]

    if pinned and file.exists() and not refresh:
        try:
            features = read()[1]
        except (ValueError, TypeError, KeyError) as error:
            raise RuntimeError(f"{file} is damaged. Restore it with git, or ask for a new list with refresh=True") from error
    else:
        features = _cached(cache, name, key, read, lambda: _download_layer(name, cache, box, key), refresh)
    if name == "trees":
        features = [f for f in features if f["attributes"]["CURRENT_STATUS"] == "INSVC"]
    return [{"attributes": f["attributes"], "geometry": _shape(f.get("geometry"))} for f in features]


def _box_3857(box):
    mx = lambda lon: math.radians(lon) * 6378137
    my = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
    return mx(box[0]), my(box[1]), mx(box[2]), my(box[3])


def _download_lidar(cache, box, key):
    west, south, east, north = _box_3857(box)
    bounds = _get(LIDAR + "ept.json", json.loads)["bounds"]
    width = bounds[3] - bounds[0]

    def touches(key):
        d, i, j, _ = map(int, key.split("-"))
        s = width / 2**d
        x, y = bounds[0] + i * s, bounds[1] + j * s
        return x <= east and x + s >= west and y <= north and y + s >= south

    def read(key):
        las = laspy.read(io.BytesIO(_get(f"{LIDAR}ept-data/{key}.laz")))
        if len(las) != nodes[key]:
            raise RuntimeError(f"LiDAR file {key}: {len(las)} points, the index says {nodes[key]}")
        x, y = np.asarray(las.x), np.asarray(las.y)
        m = (x >= west) & (x <= east) & (y >= south) & (y <= north)
        m &= ~np.isin(las.classification, NOISE) & (np.asarray(las.withheld) == 0)
        return np.column_stack([x, y, las.z, las.classification, las.return_number, las.gps_time])[m]

    nodes, pages = {}, ["0-0-0-0"]  # nodes: file name to its number of points
    with ThreadPoolExecutor(12) as pool:
        while pages:  # hierarchy pages, one level of files at a time
            fetched = pool.map(lambda k: _get(f"{LIDAR}ept-hierarchy/{k}.json", json.loads), pages)
            found = [(k, n, page) for page, h in zip(pages, fetched) for k, n in h.items() if touches(k)]
            nodes |= {k: n for k, n, _ in found if n > 0}
            pages = [k for k, n, page in found if n == -1 and k != page]
        points = np.vstack(list(pool.map(read, sorted(nodes))))
    data = io.BytesIO()
    np.savez_compressed(data, key=key, points=points[:, :5])
    _replace(cache / "lidar.npz", data.getvalue())
    _record(cache, "lidar", url=LIDAR + "ept.json", count=len(points), nodes=sorted(nodes),
            flown=[_utc(points[:, 5].min()), _utc(points[:, 5].max())])


def _utc(gps):
    """Adjusted standard GPS time (seconds since 1980 less 1e9) as UTC. The files' headers say week time,
    but a week has 604,800 seconds and the values are near 3e8."""
    start = datetime.datetime(1980, 1, 6, tzinfo=datetime.UTC)
    return (start + datetime.timedelta(seconds=int(gps) + 10**9 - LEAP_SECONDS)).isoformat()


def flown(cache=RAW):
    """When the laser first passed over the box, UTC, from the points' own GPS time."""
    return _sources(Path(cache))["lidar"]["flown"][0]


def flown_there(cache=RAW):
    """The same time on a clock in Seattle."""
    return datetime.datetime.fromisoformat(flown(cache)).astimezone(ZoneInfo("America/Los_Angeles")).isoformat()


def lidar(cache=RAW, box=LIDAR_BOX):
    """Points in the box, one row each: x, z, elevation (m), class, return number.

    Without withheld points and noise. Raises if roofs do not line up with the building outlines.
    """
    cache, box = Path(cache), [float(v) for v in box]
    key = _fingerprint(box, LIDAR, NOISE, _box_3857, _download_lidar, _utc)

    def read():
        with np.load(cache / "lidar.npz") as f:
            return str(f["key"]), f["points"]

    points = _cached(cache, "lidar", key, read, lambda: _download_lidar(cache, box, key))
    x, z = frame.from_3857(points[:, 0], points[:, 1])
    points = np.column_stack([x, z, points[:, 2:]])
    _check_alignment(cache, box, points, _sources(cache)["lidar"]["time"] + key)
    return points


def _roof_points(points):
    """x, z of points on flat or evenly sloped surfaces over 2.5 m above ground.

    The LiDAR has no building class; flatness is what separates roofs from trees.
    """
    ground = points[points[:, 3] == 2]
    if len(ground) < 4:
        return np.zeros((0, 2))
    above = points[:, 2] - LinearNDInterpolator(ground[:, :2], ground[:, 2])(points[:, :2])
    high = points[(above > 2.5) & (points[:, 3] != 2), :3]
    if len(high) < 10:
        return np.zeros((0, 2))
    near = high[cKDTree(high).query(high, k=10)[1]]
    near = near - near.mean(1, keepdims=True)
    spread, axes = np.linalg.eigh(np.einsum("nki,nkj->nij", near, near) / 10)
    flat = (spread[:, 0] < 0.04**2) & (np.abs(axes[:, 2, 0]) > 0.6)
    return high[flat, :2]


def wall_offsets(points, buildings):
    """Per outer wall over 5 m long: outward normal (x, z), then how far past it the roof ends (m)."""
    roof = _roof_points(points)
    outlines = [b["geometry"] for b in buildings]
    everything = shapely.union_all(outlines)
    x0, z0, x1, z1 = *points[:, :2].min(0), *points[:, :2].max(0)
    inside_data = shapely.box(x0 + 2, z0 + 2, x1 - 2, z1 - 2)
    walls = []
    for outline in outlines:
        if outline.area < 40 or not inside_data.contains(outline):
            continue
        for part in shapely.get_parts(outline.simplify(0.1)):
            corners = np.array(shapely.geometry.polygon.orient(part).exterior.coords)
            for a, b in zip(corners, corners[1:]):
                length = np.hypot(*(b - a))
                if length < 5:
                    continue
                along = (b - a) / length
                out = np.array([along[1], -along[0]])
                if everything.contains(Point((a + b) / 2 + out)):
                    continue  # shared with a neighbour
                s, d = (roof - a) @ along, (roof - a) @ out
                d = d[(s > 0.5) & (s < length - 0.5) & (np.abs(d) < 2)]
                per_m = np.sum(d < -1)  # points in one metre of depth, well inside
                if per_m < 30 or np.sum(d > 1.2) / 0.8 > 0.25 * per_m:
                    continue  # too few points, or another flat thing right outside
                end = len(d) / per_m - 2
                if abs(end) < 1.5:
                    walls.append([*out, end])
    return np.array(walls).reshape(-1, 3)


def fit_shift(walls):
    """x, z to add to the LiDAR. Fits one shift plus one common roof overhang, least absolute error."""
    a, end = np.column_stack([walls[:, :2], np.ones(len(walls))]), walls[:, 2]
    weight = np.ones(len(walls))
    for _ in range(30):
        fit = np.linalg.lstsq(a * weight[:, None], end * weight, rcond=None)[0]
        weight = 1 / np.sqrt(np.maximum(np.abs(end - a @ fit), 0.05))
    return -fit[:2]


def roof_shift(points, buildings):
    return fit_shift(wall_offsets(points, buildings))


def _check_alignment(cache, box, points, lidar_key):
    """Record the shift for this LiDAR in sources.json; raise if it is too large or cannot be judged."""
    # The layers have their own, smaller default box; asking for another would replace their cache.
    buildings = layer("buildings", cache, BOX if tuple(box) == LIDAR_BOX else box)
    key = _fingerprint(lidar_key, MIN_WALLS, [b["geometry"].wkb_hex for b in buildings],
                       _roof_points, wall_offsets, fit_shift, _check_alignment)
    found = _sources(cache).get("lidar_alignment", {})
    if found.get("key") != key:
        walls = wall_offsets(points, buildings)
        # Walls that face the least covered direction, counted by how squarely they face it.
        facing = float(np.linalg.eigvalsh(walls[:, :2].T @ walls[:, :2])[0])
        dx, dz = fit_shift(walls) + 0.0 if facing >= MIN_WALLS else (None, None)
        found = dict(key=key, walls=len(walls), walls_weakest_direction=round(facing, 1),
                     dx=dx if dx is None else round(float(dx), 3), dz=dz if dz is None else round(float(dz), 3))
        _record(cache, "lidar_alignment", **found)
    if found["dx"] is None or found["walls_weakest_direction"] < MIN_WALLS:
        raise RuntimeError(f"LiDAR alignment: too few walls to judge ({found['walls']} in all, "
                           f"{found['walls_weakest_direction']} in the weakest direction, need {MIN_WALLS})")
    size = math.hypot(found["dx"], found["dz"])
    if size > MAX_SHIFT:
        raise RuntimeError(f"LiDAR alignment: roofs are {size:.2f} m from the building outlines, over "
                           f"{MAX_SHIFT} m (x {found['dx']:+.2f}, z {found['dz']:+.2f} would fit)")


def main():
    with ThreadPoolExecutor(8) as pool:
        points = pool.submit(lidar)
        layers = dict(zip(LAYERS, pool.map(layer, LAYERS)))
        points = points.result()
    print({name: len(f) for name, f in layers.items()}, "lidar", points.shape)
    print("shift that fits LiDAR roofs to outlines, not applied:", _sources(RAW)["lidar_alignment"])


if __name__ == "__main__":
    main()
