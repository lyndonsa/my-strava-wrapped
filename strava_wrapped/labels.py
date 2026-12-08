"""Optional hand-written labels (towns, peaks, lakes, climb names, ski resorts) from a JSON file."""
import json

from .geo import haversine_km, nearest


class Labels:
    def __init__(self, data=None):
        d = data or {}
        self.area = d.get('area')                 # e.g. "Kendal and the South Lakes"
        self.home = tuple(d['home']) if d.get('home') else None   # [lat, lon] to force the home map centre
        self.places = d.get('places', [])          # [{"name", "lat", "lon"}]
        self.landmarks = d.get('landmarks', [])    # like places, but only drawn on zoomed-in maps (runs)
        self.peaks = d.get('peaks', [])            # [{"name", "height", "lat", "lon"}]
        self.water = d.get('water', [])            # [{"name", "lat", "lon", "rotation"}]
        self.climbs = d.get('climbs', [])          # [{"name", "subtitle", "lat", "lon"}]  lat/lon = summit
        self.resorts = d.get('resorts', [])        # [{"name", "lat", "lon"}]

    @classmethod
    def load(cls, path):
        if not path:
            return cls()
        with open(path, encoding='utf-8') as f:
            return cls(json.load(f))

    def climb(self, summit, start=None):
        """A configured climb whose summit is within 600 m (and start, if given in config, within 1.5 km)."""
        for c in self.climbs:
            if haversine_km(c['lat'], c['lon'], *summit) < 0.6:
                if start and 'start' in c and haversine_km(c['start'][0], c['start'][1], *start) > 1.5:
                    continue
                return c
        return None

    def place_near(self, lat, lon, max_km=15, landmarks=True):
        return nearest(self.places + (self.landmarks if landmarks else []), lat, lon, max_km)

    def resort_near(self, lat, lon, max_km=25):
        return nearest(self.resorts, lat, lon, max_km)
