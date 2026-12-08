"""Small geographic helpers: local projection, distances, finding 'home'."""
import math

import numpy as np


def haversine_km(lat1, lon1, lat2, lon2):
    la1, lo1, la2, lo2 = map(np.radians, (lat1, lon1, lat2, lon2))
    d = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * np.arcsin(np.sqrt(np.clip(d, 0, 1)))


class Proj:
    """Equirectangular projection in metres around (lat0, lon0). Fine for areas up to a few hundred km."""

    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
        self.kx = 111320 * math.cos(math.radians(lat0))
        self.ky = 110540

    def __call__(self, lat, lon):
        return (np.asarray(lon) - self.lon0) * self.kx, (np.asarray(lat) - self.lat0) * self.ky

    def xy(self, lat, lon):
        x, y = self(lat, lon)
        return np.column_stack([x, y]) if np.ndim(x) else np.array([x, y])

    def inv(self, x, y):
        return self.lat0 + y / self.ky, self.lon0 + x / self.kx


def find_home(acts, radius_km=40):
    """The activity centroid with the most other centroids within radius_km."""
    if not acts:
        return None
    c = np.array([a.centroid for a in acts])
    best, best_n = 0, -1
    for i in range(len(c)):
        n = int((haversine_km(c[i, 0], c[i, 1], c[:, 0], c[:, 1]) < radius_km).sum())
        if n > best_n:
            best, best_n = i, n
    near = haversine_km(c[best, 0], c[best, 1], c[:, 0], c[:, 1]) < radius_km
    return float(np.median(c[near, 0])), float(np.median(c[near, 1]))


def split_home(acts, home, radius_km):
    home_acts, away = [], []
    for a in acts:
        lat, lon = a.centroid
        (home_acts if haversine_km(lat, lon, *home) < radius_km else away).append(a)
    return home_acts, away


def nearest(places, lat, lon, max_km):
    """Nearest labelled place (dict with name/lat/lon) within max_km, else None."""
    best, bd = None, max_km
    for p in places or []:
        d = float(haversine_km(lat, lon, p['lat'], p['lon']))
        if d < bd:
            best, bd = p, d
    return best


def fmt_latlon(lat, lon):
    return f"{abs(lat):.2f}°{'N' if lat >= 0 else 'S'} {abs(lon):.2f}°{'E' if lon >= 0 else 'W'}"
