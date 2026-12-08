"""Ski and snowboard trips: one row per trip with runs coloured by altitude."""
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize

from .. import style as S
from ..geo import Proj, fmt_latlon, haversine_km
from .common import dmy


def trips_from(acts, gap_days=4, far_km=150):
    acts = sorted(acts, key=lambda a: a.date)
    trips = []
    for a in acts:
        if trips:
            last = trips[-1][-1]
            if (a.date - last.date).days <= gap_days and haversine_km(*a.centroid, *last.centroid) < far_km:
                trips[-1].append(a); continue
        trips.append([a])
    return trips


def _smooth(a, k=6):
    return np.convolve(np.pad(a, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')


def _draw(ax, acts, proj, norm):
    runs, cols, pts = [], [], []
    for a in acts:
        t = a.track
        ok = np.isfinite(t.alt)
        if ok.sum() < 10:
            continue
        P = proj.xy(t.lat[ok], t.lon[ok]); A = t.alt[ok]; up = np.r_[np.diff(_smooth(A)) > 0.15, False]
        seg = np.hypot(*np.diff(P, axis=0).T)
        pts.append(P)
        for i in range(len(seg)):
            if seg[i] < 150 and not up[i]:
                runs.append(P[i:i + 2]); cols.append(S.ICE(norm(A[i])))
    ax.add_collection(LineCollection(runs, colors=cols, linewidths=4.5, alpha=0.08, capstyle='round', zorder=3))
    ax.add_collection(LineCollection(runs, colors=cols, linewidths=1.0, alpha=0.95, capstyle='round', zorder=4))
    return np.vstack(pts) if pts else None


def _stats(acts):
    days = sorted({a.date.date() for a in acts})
    per, top = {}, 0
    for a in acts:
        A = a.track.alt[np.isfinite(a.track.alt)]
        d = -np.diff(_smooth(A)); v = float(d[d > 0].sum())
        per[a.date.date()] = per.get(a.date.date(), 0) + v
        top = max(top, float(A.max()))
    return days, sum(per.values()), top, sum(a.km for a in acts), per


def make(acts, labels, out_path, max_trips=3):
    snow = [a for a in acts if a.kind == 'snow' and a.track is not None and a.track.has_alt and a.date]
    if len(snow) < 2:
        return None
    trips = trips_from(snow)[-max_trips:][::-1]   # most recent first
    lo = min(float(np.nanmin(a.track.alt)) for a in snow); hi = max(float(np.nanmax(a.track.alt)) for a in snow)
    lo, hi = np.floor(lo / 200) * 200, np.ceil(hi / 200) * 200
    norm = Normalize(lo, hi)
    years = sorted({a.date.year for t in trips for a in t})

    fig = S.new_poster()
    n = len(trips)
    words = {1: 'ONE TRIP', 2: 'TWO TRIPS', 3: 'THREE TRIPS'}[n]
    S.header(fig, f'{words} TO THE MOUNTAINS', f"Every run from your Strava ski and snowboard days  ·  {years[0]}"
             + (f' – {years[-1]}' if len(years) > 1 else ''), [])
    S.gradient_legend(fig, S.ICE, norm, np.linspace(lo, hi, 4).round(-2), 'altitude on the way down', w=0.32, fmt='{:,.0f} m')

    rowh = 0.83 / max(n, 1) if n < 3 else 0.28
    for r, trip in enumerate(trips):
        top = 0.855 - r * rowh
        lat0, lon0 = np.median([a.centroid[0] for a in trip]), np.median([a.centroid[1] for a in trip])
        main = [a for a in trip if haversine_km(*a.centroid, lat0, lon0) < 15]
        side = [a for a in trip if a not in main]
        ax = fig.add_axes([0.03, top - rowh + 0.01, 0.6, rowh - 0.02]); ax.set_facecolor(S.BG); ax.axis('off')
        P = _draw(ax, main, Proj(lat0, lon0), norm)
        if P is not None:
            S.fit_axes(ax, P, pad=300); S.scale_bar(ax, north=False)
        if side:
            sl = side[0].centroid
            ia = fig.add_axes([0.44, top - 0.1, 0.17, 0.09]); ia.set_facecolor('#0f1630')
            for s in ia.spines.values():
                s.set_color('#2a3558')
            ia.set_xticks([]); ia.set_yticks([])
            same = [a for a in side if haversine_km(*a.centroid, *sl) < 15]
            Ps = _draw(ia, same, Proj(*sl), norm)
            if Ps is not None:
                S.fit_axes(ia, Ps, pad=200)
            res = labels.resort_near(*sl)
            ia.text(0.04, 0.07, f"{res['name'] if res else fmt_latlon(*sl)} · {dmy(same[0].date)[:-5]}", transform=ia.transAxes,
                    color=S.LABEL, fontsize=8, va='bottom')
        days, vert, topalt, km, per = _stats(trip)
        res = labels.resort_near(lat0, lon0)
        kinds = sorted({a.raw_type for a in trip})
        L = 0.66
        fig.text(L, top - 0.01, res['name'] if res else fmt_latlon(lat0, lon0), color=S.INK, fontsize=17, fontweight='bold', va='top')
        sub = res.get('subtitle', '') if res else ''
        fig.text(L, top - 0.038, sub or ' & '.join(kinds), color=S.MUTED, fontsize=10, va='top')
        fig.text(L, top - 0.056, f"{days[0]:%B %Y}", color=S.MUTED, fontsize=10, va='top')
        for i, (v, l) in enumerate([(f'{len(days)}', 'days'), (f'{vert:,.0f} m', 'descended'),
                                    (f'{topalt:,.0f} m', 'highest point'), (f'{km:,.0f} km', 'on Strava')]):
            cx = L + (i % 2) * 0.15; cy = top - 0.095 - (i // 2) * 0.045
            fig.text(cx, cy, v, color=S.INK, fontsize=16, fontweight='bold', va='center')
            fig.text(cx, cy - 0.017, l, color=S.MUTED, fontsize=9, va='center')
        ba = fig.add_axes([L, top - rowh + 0.025, 0.29, 0.06]); ba.set_facecolor(S.BG)
        ds = sorted(per); vs = [per[d] for d in ds]; vmax = max(max(per.values()) for per in [_stats(t)[4] for t in trips])
        ba.bar(range(len(ds)), vs, width=0.65, color=[S.ICE(0.35 + 0.6 * v / vmax) for v in vs])
        for i, v in enumerate(vs):
            ba.text(i, v + vmax * 0.02, f'{v / 1000:.1f}k', color=S.INK, fontsize=8, ha='center', va='bottom')
        ba.set_ylim(0, vmax * 1.15); ba.set_xticks(range(len(ds)))
        ba.set_xticklabels([f'{d.day} {d:%b}' for d in ds], color=S.MUTED, fontsize=8)
        ba.tick_params(length=0); ba.set_yticks([])
        for s in ba.spines.values():
            s.set_visible(False)
        fig.text(L, top - rowh + 0.093, 'metres descended each day', color=S.MUTED, fontsize=8.5, va='center', style='italic')
        if r < n - 1:
            fig.add_artist(S.matplotlib.lines.Line2D([0.05, 0.95], [top - rowh, top - rowh], color=S.GRID, lw=1, transform=fig.transFigure))
    S.footer(fig, 'Made with strava-wrapped  ·  metres descended from smoothed watch altitude')
    return S.save(fig, out_path)
