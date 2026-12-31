"""Downloads for one box of Seattle, cached in data/raw.

City layers: City of Seattle, ArcGIS feature services. LiDAR: USGS 3DEP, King County 2021.
Boxes are (west, south, east, north) in degrees.
"""
import datetime
import functools
import http.client
import io
import json
import math
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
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
}
PAGE = 2000
MARGIN = 20  # metres kept around the block
NOISE = (7, 18)

_SSL = ssl.create_default_context(cafile=certifi.where())
_sources_lock = threading.Lock()


def _block_box():
    x0, z0, x1, z1 = np.add(frame.BLOCK, (-MARGIN, -MARGIN, MARGIN, MARGIN))
    lon, lat = frame.to_lonlat([x0, x0, x1, x1], [z0, z1, z0, z1])
    return tuple(float(v) for v in (min(lon), min(lat), max(lon), max(lat)))


BOX = _block_box()


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    for wait in (1, 3, None):
        try:
            with urllib.request.urlopen(request, timeout=60, context=_SSL) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:  # URLError, timeouts, cut-off replies
            client_error = isinstance(e, urllib.error.HTTPError) and e.code < 500
            if wait is None or client_error:
                raise
            time.sleep(wait)


def _replace(path, data):
    """Write whole or not at all: a cut-off write only ever leaves a .part file."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def _record(cache, name, **entry):
    with _sources_lock:
        path = cache / "sources.json"
        sources = json.loads(path.read_text()) if path.exists() else {}
        entry["time"] = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
        sources[name] = entry
        _replace(path, json.dumps(sources, indent=1, sort_keys=True).encode())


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


def _download_layer(name, cache, box):
    query = dict(
        where="1=1", geometry=",".join(f"{v:.9f}" for v in box), geometryType="esriGeometryEnvelope",
        inSR=4326, outSR=2926, spatialRel="esriSpatialRelIntersects", outFields="*",
        orderByFields="OBJECTID", resultRecordCount=PAGE, f="json",
    )
    base = f"{CITY}{urllib.parse.quote(LAYERS[name])}/FeatureServer/0/query?"
    features, first = [], None
    while True:
        url = base + urllib.parse.urlencode(query | {"resultOffset": len(features)})
        first = first or url
        page = json.loads(_get(url))
        if "features" not in page:
            raise RuntimeError(f"{name}: {page.get('error', 'no features in reply')}")
        features += page["features"]
        if not page.get("exceededTransferLimit") or not page["features"]:
            break
    _replace(cache / f"{name}.json", json.dumps({"box": box, "features": features}).encode())
    _record(cache, name, url=first, count=len(features))


def layer(name, cache=RAW, box=BOX):
    """Features that touch the box, whole (not cut at its edge)."""
    cache, box = Path(cache), [float(v) for v in box]
    path = cache / f"{name}.json"
    if not path.exists() or json.loads(path.read_text())["box"] != box:
        cache.mkdir(parents=True, exist_ok=True)
        _download_layer(name, cache, box)
    features = json.loads(path.read_text())["features"]
    if name == "trees":
        features = [f for f in features if f["attributes"]["CURRENT_STATUS"] == "INSVC"]
    return [{"attributes": f["attributes"], "geometry": _shape(f.get("geometry"))} for f in features]


def _box_3857(box):
    mx = lambda lon: math.radians(lon) * 6378137
    my = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
    return mx(box[0]), my(box[1]), mx(box[2]), my(box[3])


def _download_lidar(cache, box):
    west, south, east, north = _box_3857(box)
    bounds = json.loads(_get(LIDAR + "ept.json"))["bounds"]
    width = bounds[3] - bounds[0]

    def touches(key):
        d, i, j, _ = map(int, key.split("-"))
        s = width / 2**d
        x, y = bounds[0] + i * s, bounds[1] + j * s
        return x <= east and x + s >= west and y <= north and y + s >= south

    def read(key):
        las = laspy.read(io.BytesIO(_get(f"{LIDAR}ept-data/{key}.laz")))
        x, y = np.asarray(las.x), np.asarray(las.y)
        m = (x >= west) & (x <= east) & (y >= south) & (y <= north)
        m &= ~np.isin(las.classification, NOISE)
        return np.column_stack([x, y, las.z, las.classification, las.return_number])[m]

    nodes, pages = [], ["0-0-0-0"]
    with ThreadPoolExecutor(12) as pool:
        while pages:  # hierarchy pages, one level of files at a time
            fetched = pool.map(lambda k: json.loads(_get(f"{LIDAR}ept-hierarchy/{k}.json")), pages)
            found = [(k, n, page) for page, h in zip(pages, fetched) for k, n in h.items() if touches(k)]
            nodes += [k for k, n, _ in found if n > 0]
            pages = [k for k, n, page in found if n == -1 and k != page]
        nodes = sorted(set(nodes))
        points = np.vstack(list(pool.map(read, nodes)))
    data = io.BytesIO()
    np.savez_compressed(data, box=box, points=points)
    _replace(cache / "lidar.npz", data.getvalue())
    _record(cache, "lidar", url=LIDAR + "ept.json", count=len(points), nodes=nodes)


def lidar(cache=RAW, box=BOX):
    """Points in the box, one row each: x, z, elevation (m), class, return number."""
    cache, box = Path(cache), [float(v) for v in box]
    path = cache / "lidar.npz"
    if path.exists():
        with np.load(path) as f:
            fresh = f["box"].tolist() == box
    if not path.exists() or not fresh:
        cache.mkdir(parents=True, exist_ok=True)
        _download_lidar(cache, box)
    with np.load(path) as f:
        points = f["points"]
    x, z = frame.from_3857(points[:, 0], points[:, 1])
    return np.column_stack([x, z, points[:, 2:]])


def _roof_points(points):
    """x, z of points on flat or evenly sloped surfaces over 2.5 m above ground.

    The LiDAR has no building class; flatness is what separates roofs from trees.
    """
    ground = points[points[:, 3] == 2]
    above = points[:, 2] - LinearNDInterpolator(ground[:, :2], ground[:, 2])(points[:, :2])
    high = points[(above > 2.5) & (points[:, 3] != 2), :3]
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
    return np.array(walls)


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


def main():
    with ThreadPoolExecutor(8) as pool:
        points = pool.submit(lidar)
        layers = dict(zip(LAYERS, pool.map(layer, LAYERS)))
        points = points.result()
    dx, dz = roof_shift(points, layers["buildings"])
    # Up to 0.25 m is left alone. Over that, a test fails: the shift must then go into lidar().
    _record(RAW, "lidar_alignment", dx=round(dx, 3), dz=round(dz, 3), applied=False)
    print({name: len(f) for name, f in layers.items()}, "lidar", points.shape)
    print(f"shift that fits LiDAR roofs to outlines: x {dx:+.2f} m, z {dz:+.2f} m, not applied")


if __name__ == "__main__":
    main()
