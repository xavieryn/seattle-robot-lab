"""Writes fixtures/lidar_reference.json from USGS data. Imports nothing from seattle on purpose.

    uv run python tests/make_lidar_reference.py

Heights: USGS Elevation Point Query Service (1 m elevation model).
Counts: USGS's own LiDAR files, bits read by hand from the LAS 1.4 layout of point format 1,
each file checked against the point count in the USGS index. Withheld points and classes 7
and 18 are left out.
"""
import datetime
import io
import json
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
import laspy
import numpy as np
import pyproj

EPT = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/WA_KingCo_1_2021/"
EPQS = "https://epqs.nationalmap.gov/v1/json?x={}&y={}&wkid=4326&units=Meters&includeDate=true"
BOX = (-122.3568, 47.6259, -122.3522, 47.6290)  # just inside the block and its margin
CELLS = 10  # the box is counted in CELLS x CELLS parts
context = ssl.create_default_context(cafile=certifi.where())


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(request, timeout=60, context=context) as r:
        return r.read()


def heights():
    lon = np.linspace(BOX[0], BOX[2], 8)[1:-1].round(6)
    lat = np.linspace(BOX[1], BOX[3], 8)[1:-1].round(6)
    spots = [(float(a), float(b)) for a in lon for b in lat]
    with ThreadPoolExecutor(4) as pool:
        found = [json.loads(r) for r in pool.map(lambda s: get(EPQS.format(*s)), spots)]
    return [dict(lon=a, lat=b, elevation=float(f["value"]), url=EPQS.format(a, b),
                 surveyed=f["attributes"]["AcquisitionDate"]) for (a, b), f in zip(spots, found)]


def counts():
    bounds = json.loads(get(EPT + "ept.json"))["bounds"]
    web = pyproj.Transformer.from_crs(4326, 3857, always_xy=True)
    corner = np.array([web.transform(BOX[0], BOX[1]), web.transform(BOX[2], BOX[3])])
    files, pages = {}, ["0-0-0-0"]
    while pages:
        page = pages.pop()
        for key, n in json.loads(get(f"{EPT}ept-hierarchy/{page}.json")).items():
            d, i, j, _ = map(int, key.split("-"))
            first, last = np.floor((corner - bounds[:2]) / (bounds[3] - bounds[0]) * 2**d)
            if first[0] <= i <= last[0] and first[1] <= j <= last[1]:
                if n > 0:
                    files[key] = n
                elif key != page:
                    pages.append(key)

    def read(key):
        las = laspy.read(io.BytesIO(get(f"{EPT}ept-data/{key}.laz")))
        raw = las.points.array
        assert las.header.point_format.id == 1 and len(raw) == files[key]
        xy = np.column_stack([raw["X"], raw["Y"]]) * las.header.scales[:2] + las.header.offsets[:2]
        lon, lat = web.transform(*xy.T, direction="INVERSE")
        code = raw["raw_classification"]  # bits 0-4 class, bit 7 withheld
        keep = (code >> 7 == 0) & ~np.isin(code & 31, [7, 18])
        keep &= (lon >= BOX[0]) & (lon < BOX[2]) & (lat >= BOX[1]) & (lat < BOX[3])
        col = ((lon - BOX[0]) / (BOX[2] - BOX[0]) * CELLS)[keep].astype(int)
        row = ((lat - BOX[1]) / (BOX[3] - BOX[1]) * CELLS)[keep].astype(int)
        table = np.zeros((CELLS, CELLS, 8), int)
        np.add.at(table, (row, col, raw["bit_fields"][keep] & 7), 1)  # bits 0-2 return number
        return table

    with ThreadPoolExecutor(12) as pool:
        tables = list(pool.map(read, sorted(files)))
    smallest = min(int(t.sum()) for t in tables if t.sum())
    return dict(url=EPT + "ept.json", files=files, smallest_file_in_box=smallest,
                by_row_column_return=sum(tables).tolist())


if __name__ == "__main__":
    out = Path(__file__).parent / "fixtures" / "lidar_reference.json"
    made = datetime.date.today().isoformat()
    out.write_text(json.dumps(dict(made=made, box=BOX, heights=heights(), counts=counts())) + "\n")
