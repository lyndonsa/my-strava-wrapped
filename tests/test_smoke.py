"""Smoke test: build a small fake export (GPX, gzipped TCX) and check posters come out.

Run with:  python -m unittest discover tests
"""
import csv
import gzip
import math
import os
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta

from strava_wrapped.__main__ import main
from strava_wrapped.readers import Export, parse_track

LAT0, LON0 = 51.0, -1.0


def loop(i, n=400, r_km=6.0, hill=120.0):
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        lat = LAT0 + (r_km + 0.3 * (i % 3)) / 111 * math.sin(a)
        lon = LON0 + (r_km + 0.3 * (i % 3)) / 70 * math.cos(a)
        ele = 50 + hill * max(0.0, math.sin(a)) ** 2
        pts.append((lat, lon, ele))
    return pts


def gpx(pts, start):
    rows = ''.join(f'<trkpt lat="{la:.6f}" lon="{lo:.6f}"><ele>{e:.1f}</ele><time>{(start + timedelta(seconds=5 * k)).isoformat()}Z</time></trkpt>'
                   for k, (la, lo, e) in enumerate(pts))
    return f'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{rows}</trkseg></trk></gpx>'.encode()


def tcx(pts, start):
    rows = ''.join(f'<Trackpoint><Time>{(start + timedelta(seconds=5 * k)).isoformat()}Z</Time><Position><LatitudeDegrees>{la:.6f}</LatitudeDegrees>'
                   f'<LongitudeDegrees>{lo:.6f}</LongitudeDegrees></Position><AltitudeMeters>{e:.1f}</AltitudeMeters></Trackpoint>'
                   for k, (la, lo, e) in enumerate(pts))
    return ('\n  <?xml version="1.0"?><TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
            f'<Activities><Activity><Lap><Track>{rows}</Track></Lap></Activity></Activities></TrainingCenterDatabase>').encode()


def build(folder):
    os.makedirs(os.path.join(folder, 'activities'))
    rows = [['Activity ID', 'Activity Date', 'Activity Name', 'Activity Type', 'Elapsed Time', 'Distance', 'Filename']]
    now = datetime.now() - timedelta(days=2)
    for i in range(12):
        when = now - timedelta(days=20 * i)
        kind = 'Ride' if i % 2 == 0 else 'Run'
        pts = loop(i, r_km=6 if kind == 'Ride' else 1.5, hill=150 if kind == 'Ride' else 20)
        if i % 4 == 1:
            name = f'activities/{i}.tcx.gz'
            data = gzip.compress(tcx(pts, when))
        else:
            name = f'activities/{i}.gpx'
            data = gpx(pts, when)
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)
        rows.append([str(i), when.strftime('%b %d, %Y, %I:%M:%S %p'), f'{kind} {i}', kind, '3600', '10', name])
    with open(os.path.join(folder, 'activities.csv'), 'w', newline='') as f:
        csv.writer(f).writerows(rows)


class Smoke(unittest.TestCase):
    def test_tracks_and_posters(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'export'); build(src)
            acts = Export(src).activities()
            self.assertEqual(len(acts), 12)
            t = parse_track('a.gpx', gpx(loop(0), datetime(2026, 1, 1)))
            self.assertGreater(t.dist[-1], 30000)
            # same export as a zip with a top-level folder, as Strava sometimes does
            z = os.path.join(tmp, 'export_1.zip')
            with zipfile.ZipFile(z, 'w') as zf:
                for root, _, files in os.walk(src):
                    for fn in files:
                        p = os.path.join(root, fn)
                        zf.write(p, os.path.relpath(p, tmp))
            out = os.path.join(tmp, 'out')
            main([z, '--out', out, '--only', 'rides', 'runs'])
            made = sorted(os.listdir(out))
            self.assertIn('A Year on the Bike.png', made)
            self.assertIn('A Year on Foot.png', made)


if __name__ == '__main__':
    unittest.main()
