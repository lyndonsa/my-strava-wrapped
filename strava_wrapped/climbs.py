"""Find climbs in GPS tracks and group repeats of the same climb."""
import numpy as np

from .geo import Proj, haversine_km

STEP = 20.0  # resample spacing, metres


def despike(alt, win=9, tol=15.0):
    """Replace altitude readings that jump away from their neighbours' median (barometer/GPS glitches)."""
    if len(alt) < win:
        return alt
    pad = np.pad(alt, win // 2, mode='edge')
    med = np.median(np.lib.stride_tricks.sliding_window_view(pad, win), axis=1)
    out = alt.copy()
    bad = np.abs(alt - med) > tol
    out[bad] = med[bad]
    return out


def usable_altitude(alt):
    """False for tracks whose altitude is mostly junk (e.g. a dead barometer reading far below sea level)."""
    a = alt[np.isfinite(alt)]
    return len(a) > 30 and np.percentile(a, 2) > -60 and np.mean(np.abs(np.diff(a)) > 20) < 0.01


def _resample(track, proj, smooth):
    ok = np.isfinite(track.alt)
    if not usable_altitude(track.alt):
        return None
    if ok.sum() < 30:
        return None
    lat, lon, alt, dist = track.lat[ok], track.lon[ok], track.alt[ok], track.dist[ok]
    keep = np.r_[True, np.diff(dist) > 0]
    lat, lon, alt, dist = lat[keep], lon[keep], alt[keep], dist[keep]
    if len(dist) < 30 or dist[-1] < 500:
        return None
    alt = despike(alt)
    g = np.arange(0, dist[-1], STEP)
    a = np.interp(g, dist, alt)
    k = smooth
    a = np.convolve(np.pad(a, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')
    return np.interp(g, dist, lat), np.interp(g, dist, lon), a


def find(acts, min_gain=50, min_grad=0.035, max_dip=25, max_flat=900, smooth=7, lead_grad=0.04):
    """Return a list of climbs (dicts), one per climb per activity."""
    out = []
    for act in acts:
        r = _resample(act.track, None, smooth)
        if r is None:
            continue
        lat, lon, a = r
        n, i = len(a), 0
        while i < n - 1:
            if a[i + 1] <= a[i]:
                i += 1; continue
            s = top = j = i
            while j < n - 1:
                j += 1
                if a[j] > a[top]:
                    top = j
                if a[top] - a[j] > max_dip or (j - top) * STEP > max_flat:
                    break
            gain, length = a[top] - a[s], (top - s) * STEP
            if gain >= min_gain and length > 0 and gain / length >= min_grad:
                # trim a flat lead-in: start where the next 300 m climb at >= lead_grad
                w = int(300 / STEP)
                while s < top - w and (a[s + w] - a[s]) / (w * STEP) < lead_grad:
                    s += 1
                gain, length = a[top] - a[s], (top - s) * STEP
                if gain >= min_gain and gain / length >= min_grad:
                    out.append({'act': act, 'lat': lat[s:top + 1], 'lon': lon[s:top + 1], 'alt': a[s:top + 1],
                                'gain': float(gain), 'len': float(length), 'grad': float(gain / length * 100),
                                'start': (float(lat[s]), float(lon[s])), 'end': (float(lat[top]), float(lon[top])),
                                'top_alt': float(a[top])})
            i = max(top, i + 1)
    return out


def group(climbs, start_km=1.6, end_km=0.5):
    """Group climbs that share a start and summit. Each group keeps its biggest instance."""
    groups = []
    for c in sorted(climbs, key=lambda c: -c['gain']):
        for g in groups:
            b = g['best']
            if (haversine_km(*b['end'], *c['end']) < end_km and
                    haversine_km(*b['start'], *c['start']) < start_km):
                g['members'].append(c); break
        else:
            groups.append({'best': c, 'members': [c]})
    for g in groups:
        g['count'] = len({id(m['act']) for m in g['members']})
        g['dates'] = sorted({m['act'].date for m in g['members'] if m['act'].date})
    return groups


def pick(groups, n=8, min_sep_km=0.6):
    """Pick the n most impressive climbs, scoring gain x gradient, skipping ones that overlap a pick."""
    ranked = sorted(groups, key=lambda g: -g['best']['gain'] * g['best']['grad'] * (1 + 0.15 * min(g['count'] - 1, 5)))
    chosen = []
    for g in ranked:
        b = g['best']
        if any(haversine_km(*b['end'], *c['best']['end']) < min_sep_km and
               haversine_km(*b['start'], *c['best']['start']) < 2.0 for c in chosen):
            continue
        chosen.append(g)
        if len(chosen) == n:
            break
    return chosen
