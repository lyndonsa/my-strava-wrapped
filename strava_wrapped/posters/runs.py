"""Runs: street-level heat map, a month-by-month strip and mini maps of runs away from home."""
import numpy as np

from .. import style as S
from ..geo import Proj, find_home, split_home
from .common import away_strip, draw_places, month_strip, period_text


def make(acts, labels, out_path, start, end):
    runs_all = [a for a in acts if a.kind == 'run']
    runs = [a for a in runs_all if a.track is not None and len(a.track) > 20]
    if len(runs) < 3:
        return None
    home = labels.home or find_home(runs, 15)
    home_runs, away = split_home(runs, home, 25)
    proj = Proj(*home)
    tracks = [proj.xy(a.track.lat, a.track.lon) for a in home_runs]
    total_km = sum(a.km for a in runs_all)

    fig = S.new_poster()
    area = labels.area or 'home'
    S.header(fig, 'A YEAR ON FOOT', f'Every run around {area}  ·  {period_text(start, end)}',
             [(f'{len(runs_all)}', 'runs'), (f'{total_km:,.0f}', 'kilometres'), (f'{total_km / len(runs_all):.1f}', 'km per run')])

    map_bottom = 0.385 if away else 0.24
    ax = fig.add_axes([0.03, map_bottom, 0.94, 0.875 - map_bottom])
    ax.set_facecolor(S.BG); ax.axis('off')
    norm, vmax = S.heat_layer(ax, tracks, cell=15.0, glow=1.6, base_lw=0.7, gain_lw=1.6, max_jump=100)
    S.fit_axes(ax, np.vstack(tracks), pad=250)
    S.gradient_legend(fig, S.HEAT, norm, S.heat_ticks(vmax), 'times run')
    draw_places(ax, proj, labels)
    S.scale_bar(ax)

    if away:
        month_strip(fig, runs_all, start, end, 0.355, 0.215, 0.115)
        away_strip(fig, away, labels, 0.172, 'run')
    else:
        month_strip(fig, runs_all, start, end, 0.21, 0.05, 0.13)
    S.footer(fig, 'Made with strava-wrapped')
    return S.save(fig, out_path)
