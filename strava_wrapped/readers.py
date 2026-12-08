"""Read a Strava bulk export (zip or unzipped folder): activities.csv plus FIT / GPX / TCX tracks."""
import csv
import gzip
import io
import os
import re
import struct
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)

# ---------------------------------------------------------------- activity types

def normalise_type(raw):
    t = (raw or '').lower()
    if 'virtual' in t and ('ride' in t or 'cycl' in t):
        return 'virtual'
    if 'virtual' in t:
        return 'other'
    if any(k in t for k in ('ride', 'cycl', 'bike', 'velomobile', 'handcycle')):
        return 'ride'
    if 'run' in t:
        return 'run'
    if any(k in t for k in ('ski', 'snowboard')) and 'roller' not in t:
        return 'snow'
    return 'other'


@dataclass
class Track:
    lat: np.ndarray
    lon: np.ndarray
    alt: np.ndarray            # metres, NaN where missing
    dist: np.ndarray           # metres along track, computed if the file has none
    power: np.ndarray          # watts, NaN where missing
    t: np.ndarray              # seconds since start, NaN where missing
    start: datetime = None

    def __len__(self):
        return len(self.lat)

    @property
    def has_alt(self):
        return np.isfinite(self.alt).sum() > 10


@dataclass
class Activity:
    id: str
    name: str
    raw_type: str
    kind: str
    date: datetime
    filename: str
    csv_gain: float = None
    track: Track = None
    extra: dict = field(default_factory=dict)

    @property
    def km(self):
        if self.track is not None and len(self.track):
            return float(self.track.dist[-1]) / 1000
        return self.extra.get('csv_km', 0.0)

    @property
    def centroid(self):
        return float(np.mean(self.track.lat)), float(np.mean(self.track.lon))


# ---------------------------------------------------------------- FIT

_BASE = {0x00: ('B', 1), 0x01: ('b', 1), 0x02: ('B', 1), 0x83: ('h', 2), 0x84: ('H', 2), 0x85: ('i', 4),
         0x86: ('I', 4), 0x07: ('s', 1), 0x88: ('f', 4), 0x89: ('d', 8), 0x0A: ('B', 1), 0x8B: ('H', 2),
         0x8C: ('I', 4), 0x0D: ('B', 1), 0x8E: ('q', 8), 0x8F: ('Q', 8), 0x90: ('Q', 8)}
_INVALID = {'b': 0x7F, 'B': 0xFF, 'h': 0x7FFF, 'H': 0xFFFF, 'i': 0x7FFFFFFF, 'I': 0xFFFFFFFF}
_WANT = {0: 'lat', 1: 'lon', 2: 'alt', 5: 'dist', 7: 'power', 78: 'ealt', 253: 'ts'}


def _fit_fields(data, pos, d):
    out, p = {}, pos
    for f, s, bt in d['fields']:
        if f in _WANT and bt in _BASE:
            fmt, w = _BASE[bt]
            if s == w and fmt != 's' and p + s <= len(data):
                v = struct.unpack(d['e'] + fmt, data[p:p + s])[0]
                if v != _INVALID.get(fmt):
                    out[_WANT[f]] = v
        p += s
    return out


def read_fit(data):
    hsize = data[0]
    end = min(hsize + struct.unpack('<I', data[4:8])[0], len(data))
    pos, defs, recs, last_ts = hsize, {}, [], None
    try:
        while pos < end:
            h = data[pos]; pos += 1
            if h & 0x80:  # compressed-timestamp data message
                d = defs[(h >> 5) & 0x3]
                if d['g'] == 20:
                    r = _fit_fields(data, pos, d)
                    if last_ts is not None:
                        off = h & 0x1F
                        ts = (last_ts & ~0x1F) + off
                        if off < (last_ts & 0x1F):
                            ts += 0x20
                        r['ts'] = last_ts = ts
                    recs.append(r)
                pos += d['size']
                continue
            lt = h & 0x0F
            if h & 0x40:  # definition message
                arch = data[pos + 1]; e = '>' if arch else '<'
                g = struct.unpack(e + 'H', data[pos + 2:pos + 4])[0]
                n = data[pos + 4]; pos += 5
                fields = [(data[pos + 3 * i], data[pos + 3 * i + 1], data[pos + 3 * i + 2]) for i in range(n)]
                pos += 3 * n
                size = sum(s for _, s, _ in fields)
                if h & 0x20:  # developer fields
                    nd = data[pos]; pos += 1
                    size += sum(data[pos + 3 * i + 1] for i in range(nd)); pos += 3 * nd
                defs[lt] = {'g': g, 'e': e, 'fields': fields, 'size': size}
            else:
                d = defs[lt]
                if d['g'] == 20:
                    r = _fit_fields(data, pos, d)
                    if 'ts' in r:
                        last_ts = r['ts']
                    recs.append(r)
                pos += d['size']
    except (KeyError, IndexError, struct.error):
        pass  # truncated or odd file: keep what we have
    lat, lon, alt, dist, pw, ts = [], [], [], [], [], []
    for r in recs:
        if 'lat' not in r or 'lon' not in r:
            continue
        lat.append(r['lat'] * 180 / 2 ** 31); lon.append(r['lon'] * 180 / 2 ** 31)
        a = r['ealt'] / 5 - 500 if 'ealt' in r else (r['alt'] / 5 - 500 if 'alt' in r else np.nan)
        alt.append(a)
        dist.append(r['dist'] / 100 if 'dist' in r else np.nan)
        pw.append(r.get('power', np.nan)); ts.append(r.get('ts', np.nan))
    start = FIT_EPOCH + timedelta(seconds=ts[0]) if ts and np.isfinite(ts[0]) else None
    return lat, lon, alt, dist, pw, ts, start


# ---------------------------------------------------------------- GPX / TCX

def _parse_time(s):
    try:
        return datetime.fromisoformat(s.strip().replace('Z', '+00:00'))
    except ValueError:
        return None


def _local(tag):
    return tag.rsplit('}', 1)[-1]


def read_gpx(data):
    lat, lon, alt, pw, times = [], [], [], [], []
    root = ET.fromstring(data.lstrip())
    for pt in root.iter():
        if _local(pt.tag) != 'trkpt':
            continue
        lat.append(float(pt.get('lat'))); lon.append(float(pt.get('lon')))
        a, t, p = np.nan, None, np.nan
        for ch in pt.iter():
            n = _local(ch.tag).lower()
            if n == 'ele' and ch.text:
                a = float(ch.text)
            elif n == 'time' and ch.text:
                t = _parse_time(ch.text)
            elif n in ('power', 'powerinwatts', 'watts') and ch.text:
                p = float(ch.text)
        alt.append(a); pw.append(p); times.append(t)
    return lat, lon, alt, [np.nan] * len(lat), pw, times


def read_tcx(data):
    lat, lon, alt, dist, pw, times = [], [], [], [], [], []
    root = ET.fromstring(data.lstrip())
    for tp in root.iter():
        if _local(tp.tag) != 'Trackpoint':
            continue
        v = {}
        for ch in tp.iter():
            n = _local(ch.tag)
            if ch.text and n in ('LatitudeDegrees', 'LongitudeDegrees', 'AltitudeMeters', 'DistanceMeters', 'Watts', 'Time'):
                v[n] = ch.text
        if 'LatitudeDegrees' not in v:
            continue
        lat.append(float(v['LatitudeDegrees'])); lon.append(float(v['LongitudeDegrees']))
        alt.append(float(v.get('AltitudeMeters', 'nan'))); dist.append(float(v.get('DistanceMeters', 'nan')))
        pw.append(float(v.get('Watts', 'nan'))); times.append(_parse_time(v['Time']) if 'Time' in v else None)
    return lat, lon, alt, dist, pw, times


def _haversine_steps(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    d = np.sin(np.diff(la) / 2) ** 2 + np.cos(la[:-1]) * np.cos(la[1:]) * np.sin(np.diff(lo) / 2) ** 2
    return 2 * 6371000 * np.arcsin(np.sqrt(np.clip(d, 0, 1)))


def parse_track(name, data):
    if name.endswith('.gz'):
        data = gzip.decompress(data); name = name[:-3]
    ext = name.rsplit('.', 1)[-1].lower()
    start = None
    if ext == 'fit':
        lat, lon, alt, dist, pw, ts, start = read_fit(data)
        t = np.array(ts, float); t = t - t[0] if len(t) and np.isfinite(t[0]) else t
    elif ext in ('gpx', 'tcx'):
        lat, lon, alt, dist, pw, times = (read_gpx if ext == 'gpx' else read_tcx)(data)
        start = next((x for x in times if x), None)
        t = np.array([(x - start).total_seconds() if (x and start) else np.nan for x in times], float)
    else:
        return None
    if len(lat) < 2:
        return None
    lat, lon = np.array(lat, float), np.array(lon, float)
    ok = (np.abs(lat) > 1e-6) | (np.abs(lon) > 1e-6)   # drop 0,0 fixes
    lat, lon = lat[ok], lon[ok]
    alt, dist, pw, t = (np.array(a, float)[ok] for a in (alt, dist, pw, t))
    if len(lat) < 2:
        return None
    if not np.isfinite(dist).all() or dist[-1] <= 0:
        dist = np.concatenate([[0], np.cumsum(_haversine_steps(lat, lon))])
    return Track(lat, lon, alt, dist, pw, t, start)


# ---------------------------------------------------------------- activities.csv

_DATE_FORMATS = ['%b %d, %Y, %I:%M:%S %p', '%d %b %Y, %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M:%S',
                 '%m/%d/%Y %H:%M:%S', '%b %d, %Y %I:%M:%S %p']


def _parse_date(s):
    s = (s or '').strip()
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    return None


class Export:
    """Opens a Strava export zip or folder and yields Activity objects."""

    def __init__(self, path):
        self.path = path
        if os.path.isdir(path):
            self._zip = None
            self._names = None
        else:
            self._zip = zipfile.ZipFile(path)
            self._names = {n.split('/', 1)[-1] if n.count('/') > 1 else n: n for n in self._zip.namelist()}

    def _read(self, rel):
        rel = rel.lstrip('/')
        if self._zip is None:
            with open(os.path.join(self.path, rel), 'rb') as f:
                return f.read()
        for cand in (rel, self._names.get(rel)):
            if cand and cand in self._zip.NameToInfo:
                return self._zip.read(cand)
        hits = [n for n in self._zip.namelist() if n.endswith('/' + rel) or n == rel]
        if hits:
            return self._zip.read(hits[0])
        raise FileNotFoundError(rel)

    def activities(self):
        text = self._read('activities.csv').decode('utf-8-sig')
        rows = list(csv.reader(io.StringIO(text)))
        head, body = rows[0], rows[1:]

        def col(names, fallback):
            for n in names:
                if n in head:
                    return head.index(n)
            return fallback

        i_id, i_date, i_name, i_type = col(['Activity ID'], 0), col(['Activity Date'], 1), col(['Activity Name'], 2), col(['Activity Type'], 3)
        i_file = col(['Filename'], None)
        if i_file is None:  # localised export: find the column that holds activity file paths
            for j in range(len(head)):
                if any(re.search(r'\.(fit|gpx|tcx)(\.gz)?$', r[j] if j < len(r) else '') for r in body[:50]):
                    i_file = j; break
        i_gain = col(['Elevation Gain'], None)
        i_dist = [j for j, h in enumerate(head) if h == 'Distance']
        out = []
        for r in body:
            if len(r) <= max(i_id, i_date, i_name, i_type):
                continue
            a = Activity(id=r[i_id], name=r[i_name], raw_type=r[i_type], kind=normalise_type(r[i_type]),
                         date=_parse_date(r[i_date]), filename=r[i_file] if i_file is not None and i_file < len(r) else '')
            try:
                a.csv_gain = float(r[i_gain]) if i_gain is not None and r[i_gain] else None
            except ValueError:
                pass
            if i_dist:
                try:  # first "Distance" column is km
                    a.extra['csv_km'] = float(r[i_dist[0]].replace(',', ''))
                except ValueError:
                    pass
            out.append(a)
        return out

    def load_track(self, a):
        if a.track is not None or not a.filename:
            return a.track
        try:
            a.track = parse_track(a.filename, self._read(a.filename))
        except Exception:
            a.track = None
        if a.track is not None and a.date is None and a.track.start:
            a.date = a.track.start.replace(tzinfo=None)
        return a.track
