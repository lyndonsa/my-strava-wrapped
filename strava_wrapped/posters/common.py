"""Pieces shared by several posters."""
from datetime import datetime

import numpy as np

from .. import style as S
from ..geo import Proj, fmt_latlon, haversine_km


def dmy(d):
    """Day month year without platform-specific strftime flags (works on Windows too)."""
    return f"{d.day} {d:%b %Y}"


def period_text(start, end):
    return f"{start:%b %Y} – {end:%b %Y}"


def track_gain(act):
    """Elevation gain: Strava's own figure if present, else smoothed from the track."""
    if act.csv_gain is not None:
        return act.csv_gain
    tr = act.track
    if tr is None or not tr.has_alt:
        return 0.0
    a = tr.alt[np.isfinite(tr.alt)]
    k = 5
    a = np.convolve(np.pad(a, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')
    d = np.diff(a)
    return float(d[d > 0].sum())


_SIDES = {'right': (1, 0.6, 'left', 'center'), 'left': (-1, 0.6, 'right', 'center'),
          'above': (0, 1.6, 'center', 'bottom'), 'below': (0, -1.6, 'center', 'top')}


def _text_at(ax, x, y, side, span, text, **kw):
    sx, sy, ha, va = _SIDES.get(side, _SIDES['right'])
    return S.label(ax, x + sx * span * 0.009, y + sy * span * 0.005, text, ha=ha, va=va, **kw)


def draw_places(ax, proj, labels):
    """Towns, landmarks (only on zoomed-in maps), peaks with heights and water names that fall inside the axes."""
    xl, yl = ax.get_xlim(), ax.get_ylim()
    span = xl[1] - xl[0]

    def inside(x, y):
        return xl[0] < x < xl[1] and yl[0] < y < yl[1]

    towns = list(labels.places) + (list(labels.landmarks) if span < 15000 else [])
    for p in towns:
        x, y = proj(p['lat'], p['lon'])
        if inside(x, y):
            ax.plot(x, y, 'o', ms=3.4, color=S.INK, alpha=0.8, mec=S.BG, mew=0.6, zorder=6)
            _text_at(ax, x, y, p.get('side', 'right'), span, p['name'].upper(), color=S.INK, size=8.5, alpha=0.8)
    for p in labels.peaks:
        x, y = proj(p['lat'], p['lon'])
        if inside(x, y):
            ax.plot(x, y, marker='^', ms=7, color=S.LABEL, mec=S.BG, mew=0.8, zorder=6)
            text = p['name'] + (f"  {p['height']} m" if p.get('height') else '')
            _text_at(ax, x, y, p.get('side', 'left'), span, text, size=8.5, style='italic')
    for p in labels.water:
        x, y = proj(p['lat'], p['lon'])
        if inside(x, y):
            S.label(ax, x, y, ' '.join(p['name']), color=S.WATER, size=10.5, ha='center', style='italic',
                    rotation=p.get('rotation', 0))


def place_pins(ax, points, others=()):
    """Choose an offset direction for each numbered pin that keeps it clear of the others."""
    xl, yl = ax.get_xlim(), ax.get_ylim()
    r = (xl[1] - xl[0]) * 0.045
    dirs = [(np.cos(t), np.sin(t)) for t in np.radians([60, 120, 0, 180, 30, 150, 300, 240, 330, 210, 90, 270])]
    taken = list(others)
    out = []
    for x, y in points:
        best, bscore = dirs[0], -1
        for dx, dy in dirs:
            px, py = x + dx * r, y + dy * r
            if not (xl[0] + r * 0.4 < px < xl[1] - r * 0.4 and yl[0] + r * 0.4 < py < yl[1] - r * 0.4):
                continue
            score = min([np.hypot(px - tx, py - ty) for tx, ty in taken] + [r * 10])
            if score > bscore:
                best, bscore = (dx, dy), score
        out.append((best[0] * r, best[1] * r))
        taken.append((x + best[0] * r, y + best[1] * r))
    return out


def profile_card(fig, left, top, width, n, title, subtitle, dist_km, alt, xmax, ymax, line1, line2, ymin=0):
    S.number_badge(fig, left, top, n) if n else None
    fig.text(left + (0.02 if n else 0), top, title, color=S.INK, fontsize=12.5 if len(title) < 22 else 11, fontweight='semibold', va='center')
    fig.text(left, top - 0.018, subtitle, color=S.MUTED, fontsize=9, va='center')
    ax = fig.add_axes([left, top - 0.083, width, 0.055])
    ax.set_facecolor(S.BG)
    ax.fill_between(dist_km, ymin, alt, color=S.CLIMB, alpha=0.3, lw=0)
    ax.plot(dist_km, alt, color=S.CLIMB, lw=1.6)
    ax.set_xlim(0, xmax); ax.set_ylim(ymin, ymax); ax.set_axis_off()
    fig.text(left, top - 0.097, line1, color=S.INK, fontsize=10.5, va='center', fontweight='medium')
    fig.text(left, top - 0.111, line2, color=S.MUTED, fontsize=9, va='center')


def month_strip(fig, acts, start, end, y_title, bottom, height, unit='km'):
    S.section(fig, y_title, 'YOUR YEAR, MONTH BY MONTH', 'kilometres per month  ·  number of activities above each bar')
    months, (y, m) = [], (start.year, start.month)
    while (y, m) <= (end.year, end.month):
        months.append((y, m)); y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    km = [sum(a.km for a in acts if a.date and (a.date.year, a.date.month) == ym) for ym in months]
    n = [sum(1 for a in acts if a.date and (a.date.year, a.date.month) == ym) for ym in months]
    top = max(km) or 1
    ax = fig.add_axes([0.05, bottom, 0.9, height])
    ax.set_facecolor(S.BG)
    ax.bar(range(len(months)), km, width=0.72, color=[S.HEAT(0.25 + 0.75 * k / top) for k in km])
    for i, (k, c) in enumerate(zip(km, n)):
        if c:
            ax.text(i, k + top * 0.04, str(c), color=S.INK, fontsize=10, ha='center', va='bottom', fontweight='medium')
    labels = []
    for i, (yy, mm) in enumerate(months):
        t = datetime(yy, mm, 1).strftime('%b')
        if i == 0 or mm == 1:
            t += f"\n'{str(yy)[2:]}"
        elif i == len(months) - 1 and end.day < 28:
            t += '\nso far'
        labels.append(t)
    ax.set_xticks(range(len(months))); ax.set_xticklabels(labels, color=S.MUTED, fontsize=9.5)
    ax.tick_params(length=0); ax.set_yticks([]); ax.set_ylim(0, top * 1.25)
    for s in ax.spines.values():
        s.set_visible(False)


def away_strip(fig, acts, labels, y_title, noun, max_maps=3):
    """Mini maps (same scale) for activities far from home."""
    picked = []
    for a in sorted(acts, key=lambda a: a.date or datetime.min, reverse=True):
        c = a.centroid
        if all(haversine_km(*c, *b.centroid) > 20 for b in picked):
            picked.append(a)
        if len(picked) == max_maps:
            break
    picked.sort(key=lambda a: a.date or datetime.min)
    more = len(acts) - len(picked)
    S.section(fig, y_title, f'AWAY {noun.upper()}S',
              ('all drawn at the same scale' + (f'  ·  plus {more} more' if more > 0 else '')))
    shapes = []
    for a in picked:
        pr = Proj(*a.centroid)
        P = pr.xy(a.track.lat, a.track.lon)
        shapes.append(P)
    w = 0.9 / max_maps - 0.04
    rat = (w * S.W) / (0.105 * S.H)
    hy = max(max((P[:, 1].max() - P[:, 1].min()) / 2, (P[:, 0].max() - P[:, 0].min()) / 2 / rat) for P in shapes) * 1.1 + 100
    for i, (a, P) in enumerate(zip(picked, shapes)):
        left = 0.05 + i * (0.9 / max_maps)
        place = labels.place_near(*a.centroid, max_km=30)
        title = place['name'] if place else fmt_latlon(*a.centroid)
        fig.text(left, y_title - 0.027, title, color=S.INK, fontsize=12.5, fontweight='semibold', va='center')
        fig.text(left, y_title - 0.045, f"{dmy(a.date)}  ·  {a.km:.1f} km  ·  {a.name[:28]}", color=S.MUTED, fontsize=9, va='center')
        ax = fig.add_axes([left, y_title - 0.16, w, 0.105])
        ax.set_facecolor(S.BG); ax.axis('off')
        c = (P.max(0) + P.min(0)) / 2
        ax.plot(P[:, 0], P[:, 1], color=S.TEAL, lw=5, alpha=0.15, solid_capstyle='round')
        ax.plot(P[:, 0], P[:, 1], color=S.TEAL, lw=1.6, solid_capstyle='round')
        ax.plot(*P[0], 'o', ms=4, color=S.INK)
        ax.set_xlim(c[0] - hy * rat, c[0] + hy * rat); ax.set_ylim(c[1] - hy, c[1] + hy)
