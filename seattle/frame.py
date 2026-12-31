"""The one local frame: metres, x east, z south, origin at LAT0, LON0.

Transverse Mercator at the origin, scale 1, GRS80. NAD83(HARN), NAD83(2011) and the
LiDAR's longitude and latitude are treated as one datum, so nothing here shifts a datum.
"""
import numpy as np
from pyproj import Transformer

LAT0, LON0 = 47.62825, -122.3565
_TM = f"+proj=tmerc +lat_0={LAT0} +lon_0={LON0} +k=1 +x_0=0 +y_0=0 +ellps=GRS80"
_DEG = "+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad +step "
# EPSG:2926, Washington State Plane North. Input in US survey feet.
_WA_NORTH = (
    "+proj=lcc +lat_0=47 +lon_0=-120.833333333333 +lat_1=48.7333333333333 +lat_2=47.5 "
    "+x_0=500000.0001016 +y_0=0 +ellps=GRS80 +units=us-ft"
)
_from_lonlat = Transformer.from_pipeline(_DEG + _TM)
_from_2926 = Transformer.from_pipeline(f"+proj=pipeline +step +inv {_WA_NORTH} +step {_TM}")
_R = 6378137.0  # Web Mercator sphere


def from_lonlat(lon, lat):
    x, north = _from_lonlat.transform(lon, lat)
    return x, -north


def to_lonlat(x, z):
    return _from_lonlat.transform(x, np.negative(z), direction="INVERSE")


def from_2926(e, n):
    x, north = _from_2926.transform(e, n)
    return x, -north


def from_3857(mx, my):
    lat = 2 * np.arctan(np.exp(np.asarray(my) / _R)) - np.pi / 2
    return from_lonlat(np.degrees(np.asarray(mx) / _R), np.degrees(lat))


_cx, _cz = from_lonlat(-122.3545, 47.6275)
BLOCK = (_cx - 80, _cz - 80, _cx + 80, _cz + 80)  # x0, z0, x1, z1
