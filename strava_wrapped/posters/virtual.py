"""Virtual rides (Rouvy, Zwift, MyWhoosh...): where in the world you rode, any stage series, and the big climbs."""
import math
import re
from collections import defaultdict

import numpy as np
from matplotlib.colors import Normalize

from .. import style as S
from ..geo import haversine_km
from .common import period_text, profile_card, track_gain, dmy


def place_name(name):
    """'ROUVY - Gatineau Park Ottawa West | Canada' -> 'Gatineau Park Ottawa West'."""
    n = re.sub(r'^(rouvy|zwift|mywhoosh|fulgaz|bkool|wahoo rgt|rgt)\s*[-–:]\s*', '', name, flags=re.I)
    n = re.split(r'\s*[|]\s*', n)[0]
    n = n.strip()
    return n if len(n) <= 24 else n[:23].rstrip() + '…'


def _dots(ax, items, norm, smin, sk):
    for lat, lon, km, g in sorted(items, key=lambda t: t[3]):
        c = S.GAIN(norm(g)); s = smin + sk * km
        ax.scatter(lon, lat, s=s * 5, color=c, alpha=0.12, lw=0, zorder=3)
        ax.scatter(lon, lat, s=s, color=c, alpha=0.95, lw=0.6, edgecolor=S.BG, zorder=4)


def _grid(ax, lons, lats):
    for lo in lons:
        ax.axvline(lo, color=S.GRID, lw=0.8, zorder=1)
    for la in lats:
        ax.axhline(la, color=S.GRID, lw=1.4 if la == 0 else 0.8, zorder=1)


def _cluster_labels(ax, rides, radius_km, max_labels, dx):
    """One label per cluster of nearby routes, biggest clusters first, avoiding overlaps."""
    left = list(rides)
    placed = []
    while left and len(placed) < max_labels:
        a = left[0]
        members = [b for b in left if haversine_km(*a.centroid, *b.centroid) < radius_km]
        left = [b for b in left if b not in members]
        lat = float(np.mean([m.centroid[0] for m in members])); lon = float(np.mean([m.centroid[1] for m in members]))
        names = defaultdict(int)
        for m in members:
            names[place_name(m.name)] += 1
        t = max(names, key=names.get)
        if len(members) > 1 and len(names) > 1:
            t += f' +{len(members) - 1}'
        if all(abs(lon - x) > dx * 6 or abs(lat - y) > dx * 1.2 for x, y in placed):
            S.label(ax, lon + dx, lat, t, size=8.5)
            placed.append((lon, lat))


def make(acts, labels, out_path, start, end):
    rides = [a for a in acts if a.kind == 'virtual' and a.track is not None and len(a.track) > 20]
    if len(rides) < 3:
        return None
    all_virtual = [a for a in acts if a.kind == 'virtual']
    gains = {id(a): track_gain(a) for a in rides}
    gmax = max(500, float(np.percentile(list(gains.values()), 95)))
    norm = Normalize(0, gmax)
    items = [(a.centroid[0], a.centroid[1], a.km, gains[id(a)]) for a in rides]
    total_km = sum(a.km for a in all_virtual)
    total_up = sum(track_gain(a) for a in all_virtual)

    fig = S.new_poster()
    S.header(fig, 'A YEAR ON THE TRAINER', f'Virtual rides on real roads  ·  {period_text(start, end)}', [], stats_x=0.62)
    for i, (v, l) in enumerate([(f'{len(all_virtual)}', 'rides'), (f'{total_km:,.0f}', 'kilometres'), (f'{total_up:,.0f}', 'metres climbed')]):
        fig.text(0.05 + i * 0.15, 0.885, v, color=S.INK, fontsize=22, fontweight='bold', va='center')
        fig.text(0.05 + i * 0.15, 0.86, l, color=S.MUTED, fontsize=10, va='center')
    S.gradient_legend(fig, S.GAIN, norm, [0, round(gmax / 2, -2), round(gmax, -2)], '', x=0.6, y=0.885, w=0.28, fmt='{:,.0f}')
    fig.text(0.6, 0.902, 'metres climbed per ride  ·  dot size = distance', color=S.MUTED, fontsize=9.5, va='center')

    # world
    wa = fig.add_axes([0.05, 0.6, 0.9, 0.235]); wa.set_facecolor(S.BG)
    wa.set_xlim(-180, 180); wa.set_ylim(-58, 78); wa.set_aspect('equal'); wa.axis('off')
    _grid(wa, range(-180, 181, 30), range(-60, 76, 30))
    _dots(wa, items, norm, 10, 3)

    # densest region for an inset: the ride with most neighbours within 1500 km
    c = np.array([a.centroid for a in rides])
    counts = [int((haversine_km(c[i, 0], c[i, 1], c[:, 0], c[:, 1]) < 1500).sum()) for i in range(len(c))]
    hub = int(np.argmax(counts))
    region = [a for a in rides if haversine_km(*a.centroid, *c[hub]) < 1500]
    others = [a for a in rides if a not in region]
    show_inset = 5 <= len(region) < len(rides)
    _cluster_labels(wa, others if show_inset else rides, 600, 14, 4)

    # stage series, e.g. "Alpine Panorama | Stage 3"
    series = defaultdict(dict)
    for a in rides:
        m = re.search(r'(.*?)[\s|:–-]*stage\s*(\d+)', a.name, flags=re.I)
        if m:
            series[place_name(m.group(1)) or 'Series'][int(m.group(2))] = a
    series_name, stages = max(series.items(), key=lambda kv: len(kv[1]), default=(None, {}))
    show_series = len(stages) >= 3

    panels = [p for p, on in (('inset', show_inset), ('series', show_series)) if on]
    if panels:
        slots = {1: [(0.05, 0.9)], 2: [(0.05, 0.43), (0.53, 0.42)]}[len(panels)]
        for which, (left, width) in zip(panels, slots):
            if which == 'inset':
                la = np.array([a.centroid[0] for a in region]); lo = np.array([a.centroid[1] for a in region])
                wa.add_patch(S.plt.Rectangle((lo.min() - 4, la.min() - 3), np.ptp(lo) + 8, np.ptp(la) + 6, fill=False,
                                             ec=S.MUTED, lw=0.8, ls=(0, (3, 3)), zorder=2))
                S.section(fig, 0.578, 'CLOSER IN')
                ea = fig.add_axes([left, 0.315, width, 0.25]); ea.set_facecolor(S.BG); ea.axis('off')
                kx = math.cos(math.radians(float(la.mean())))
                cx, cy = float(lo.min() + lo.max()) / 2, float(la.min() + la.max()) / 2
                hy = max(np.ptp(la) / 2, np.ptp(lo) * kx / 2 * (0.25 * S.H) / (width * S.W)) + 2
                hx = hy * (width * S.W) / (0.25 * S.H) / kx
                ea.set_xlim(cx - hx, cx + hx); ea.set_ylim(cy - hy, cy + hy)
                _grid(ea, range(-180, 181, 10), range(-80, 81, 10))
                _dots(ea, [i for i, a in zip(items, rides) if a in region], norm, 12, 5)
                _cluster_labels(ea, region, 120, 14, hx * 0.04)
            else:
                fig.text(left, 0.578, series_name.upper(), color=S.INK, fontsize=15, fontweight='bold', va='center')
                fig.text(left, 0.558, f'{len(stages)} stages ridden', color=S.MUTED, fontsize=9.5, va='center')
                aa = fig.add_axes([left, 0.33, width, 0.215]); aa.set_facecolor(S.BG); aa.axis('off')
                order = sorted(stages)
                allP = np.vstack([np.c_[stages[s].track.lon, stages[s].track.lat] for s in order])
                k2 = math.cos(math.radians(allP[:, 1].mean()))
                aa.set_aspect(1 / k2, adjustable='datalim')
                for i in range(len(order) - 1):
                    a, b = stages[order[i]].track, stages[order[i + 1]].track
                    aa.plot([a.lon[-1], b.lon[0]], [a.lat[-1], b.lat[0]], color=S.MUTED, lw=0.9, ls=(0, (2, 3)), zorder=2)
                span = np.ptp(allP[:, 1]) or 0.1
                for s in order:
                    t = stages[s].track
                    aa.plot(t.lon, t.lat, color=S.GOLD, lw=6, alpha=0.15, solid_capstyle='round', zorder=3)
                    aa.plot(t.lon, t.lat, color=S.GOLD, lw=2, solid_capstyle='round', zorder=4)
                    m = len(t.lat) // 2
                    aa.text(t.lon[m], t.lat[m] + span * 0.08, str(s), ha='center', va='center', fontsize=9.5, fontweight='bold',
                            color=S.BG, zorder=6, bbox=dict(boxstyle='circle,pad=0.3', fc=S.GOLD, ec='none'))
                aa.autoscale_view()

    # biggest climbs by gain, absolute-altitude profiles on one scale
    top5 = sorted([a for a in rides if a.track.has_alt], key=lambda a: -gains[id(a)])[:5]
    y0 = 0.265 if panels else 0.55
    if top5:
        S.section(fig, y0, 'THE BIG CLIMBS', 'profiles share one scale')
        xmax = max(a.km for a in top5) * 1.03
        amin = min(float(np.nanmin(a.track.alt)) for a in top5); amax = max(float(np.nanmax(a.track.alt)) for a in top5)
        ymin = max(0, amin - 150); ymax = amax + 250
        cw = 0.9 / 5
        for i, a in enumerate(top5):
            ok = np.isfinite(a.track.alt)
            profile_card(fig, 0.05 + i * cw, y0 - 0.03, cw - 0.02, None, place_name(a.name), dmy(a.date),
                         a.track.dist[ok] / 1000, a.track.alt[ok], xmax, ymax,
                         f'{a.km:.1f} km  ·  {gains[id(a)]:,.0f} m', f'tops out at {np.nanmax(a.track.alt):,.0f} m', ymin=ymin)
    S.footer(fig, 'Made with strava-wrapped  ·  dots sit at the middle of each route  ·  no coastlines drawn')
    return S.save(fig, out_path)
