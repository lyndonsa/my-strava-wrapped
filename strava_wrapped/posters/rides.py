"""Outdoor rides: heat map of every road, the big climbs, and any rides away from home."""
import numpy as np

from .. import style as S
from ..climbs import find, group, pick
from ..geo import Proj, find_home, split_home
from .common import away_strip, draw_places, month_strip, period_text, place_pins, profile_card, track_gain, dmy


def make(acts, labels, out_path, start, end):
    rides = [a for a in acts if a.kind == 'ride' and a.track is not None and len(a.track) > 20]
    if len(rides) < 3:
        return None
    home = labels.home or find_home(rides, 40)
    home_rides, away = split_home(rides, home, 80)
    proj = Proj(*home)
    tracks = [proj.xy(a.track.lat, a.track.lon) for a in home_rides]

    groups = pick(group(find(home_rides)), n=4 if away else 8)
    total_km = sum(a.km for a in rides)
    total_up = sum(track_gain(a) for a in rides)

    fig = S.new_poster()
    area = labels.area or 'home'
    S.header(fig, 'A YEAR ON THE BIKE', f'Every road ridden around {area}  ·  {period_text(start, end)}',
             [(f'{len(rides)}', 'outdoor rides'), (f'{total_km:,.0f}', 'kilometres'), (f'{total_up:,.0f}', 'metres climbed')])

    map_bottom = 0.40 if away else 0.33
    ax = fig.add_axes([0.03, map_bottom, 0.94, 0.875 - map_bottom])
    ax.set_facecolor(S.BG); ax.axis('off')
    norm, vmax = S.heat_layer(ax, tracks)
    S.fit_axes(ax, np.vstack(tracks), pad=1500)
    S.gradient_legend(fig, S.HEAT, norm, S.heat_ticks(vmax), 'times ridden', fmt='{:g}')
    if groups:
        fig.add_artist(S.matplotlib.lines.Line2D([0.62, 0.645], [0.899, 0.899], color=S.CLIMB, lw=3, transform=fig.transFigure))
        fig.text(0.655, 0.899, 'major climbs', color=S.MUTED, fontsize=10, va='center')
    draw_places(ax, proj, labels)

    summits = []
    for g in groups:
        b = g['best']
        P = proj.xy(b['lat'], b['lon'])
        ax.plot(P[:, 0], P[:, 1], color=S.CLIMB, lw=7, alpha=0.25, solid_capstyle='round', zorder=7)
        ax.plot(P[:, 0], P[:, 1], color=S.CLIMB, lw=2.6, solid_capstyle='round', zorder=8)
        summits.append(tuple(P[-1]))
    for k, ((x, y), (dx, dy)) in enumerate(zip(summits, place_pins(ax, summits)), 1):
        S.pin(ax, x, y, k, dx, dy)
    S.scale_bar(ax)

    if groups:
        S.section(fig, map_bottom - 0.025, 'THE BIG CLIMBS', 'profiles share one scale')
        xmax = max(g['best']['len'] for g in groups) / 1000 * 1.05
        ymax = max(g['best']['gain'] for g in groups) * 1.1
        cw = 0.9 / 4
        for k, g in enumerate(groups, 1):
            b = g['best']
            conf = labels.climb(b['end'], b['start'])
            if conf:
                title, sub = conf['name'], conf.get('subtitle', '')
            else:
                place = labels.place_near(*b['end'], max_km=4, landmarks=False)
                title = f"Near {place['name']}" if place else f'Climb {k}'
                sub = f"tops out at {b['top_alt']:,.0f} m"
            r, q = divmod(k - 1, 4)
            top = map_bottom - 0.05 - r * 0.135
            d = np.arange(len(b['alt'])) * 0.02
            times = f"ridden {g['count']}×" if g['count'] > 1 else f"ridden once, {dmy(b['act'].date)}"
            profile_card(fig, 0.05 + q * cw, top, cw - 0.03, k, title, sub, d, b['alt'] - b['alt'][0], xmax, ymax,
                         f"{b['len'] / 1000:.1f} km  ·  {b['gain']:.0f} m  ·  {b['grad']:.1f}%", times)
    else:
        month_strip(fig, rides, start, end, map_bottom - 0.025, map_bottom - 0.2, 0.13)

    if away:
        away_strip(fig, away, labels, 0.19, 'ride')
    S.footer(fig, 'Made with strava-wrapped  ·  climbs found automatically in your GPS tracks')
    return S.save(fig, out_path)
