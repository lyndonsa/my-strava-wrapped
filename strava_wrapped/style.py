"""Shared look: colours, fonts and drawing helpers used by every poster."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib import font_manager
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, LogNorm

BG = '#0b1020'
INK = '#e8ecf4'
MUTED = '#8590a6'
FAINT = '#4c5670'
GRID = '#1a2340'
CLIMB = '#ff4f7b'
LABEL = '#c9b99a'
WATER = '#6fa8dc'
GOLD = '#ffd23f'
TEAL = '#2ed3c0'

HEAT = LinearSegmentedColormap.from_list('heat', ['#28406e', '#2f7fd6', '#2ed3c0', '#c6f05a', '#ffd23f', '#fff6d8'])
GAIN = LinearSegmentedColormap.from_list('gain', ['#2f7fd6', '#2ed3c0', '#c6f05a', '#ffd23f', '#fff6d8'])
ICE = LinearSegmentedColormap.from_list('ice', ['#3b2a8a', '#2f7fd6', '#2ed3c0', '#c6f05a', '#fff6d8'])

W, H = 12, 16.5   # poster size in inches; saved at 300 dpi -> 3600 x 4950 px
DPI = 300


def pick_font():
    have = {f.name for f in font_manager.fontManager.ttflist}
    for name in ('Fira Sans', 'Inter', 'Source Sans 3', 'Source Sans Pro', 'Helvetica Neue', 'Helvetica', 'Arial', 'DejaVu Sans'):
        if name in have:
            return name
    return 'sans-serif'


plt.rcParams['font.family'] = pick_font()
STROKE = [pe.withStroke(linewidth=3, foreground=BG)]


def new_poster():
    return plt.figure(figsize=(W, H), facecolor=BG)


def save(fig, path):
    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)
    return path


def header(fig, title, subtitle, stats, stats_x=0.62):
    fig.text(0.05, 0.955, title, color=INK, fontsize=34 if len(title) < 22 else 30, fontweight='bold', va='center')
    fig.text(0.05, 0.925, subtitle, color=MUTED, fontsize=13, va='center')
    for i, (v, l) in enumerate(stats):
        x = stats_x + i * (0.12 if len(stats) <= 3 else 0.13)
        fig.text(x, 0.958, v, color=INK, fontsize=22, fontweight='bold', va='center')
        fig.text(x, 0.932, l, color=MUTED, fontsize=10, va='center')


def gradient_legend(fig, cmap, norm, ticks, label, x=0.05, y=0.895, w=0.30, fmt='{:g}'):
    cax = fig.add_axes([x, y, w, 0.008])
    cax.imshow(np.linspace(0, 1, 256)[None, :], aspect='auto', cmap=cmap, extent=[0, 1, 0, 1])
    cax.set_axis_off()
    for v in ticks:
        fig.text(x + w * float(norm(v)), y - 0.013, fmt.format(v), color=MUTED, fontsize=9, ha='center', va='center')
    fig.text(x + w + 0.02, y + 0.004, label, color=MUTED, fontsize=10, va='center')


def section(fig, y, title, note=None):
    fig.text(0.05, y, title, color=INK, fontsize=15, fontweight='bold', va='center')
    if note:
        fig.text(0.95, y, note, color=MUTED, fontsize=9.5, ha='right', va='center', style='italic')


def footer(fig, text):
    fig.text(0.95, 0.008, text, color=FAINT, fontsize=8, ha='right')


def fit_axes(ax, pts, pad, fig_w=W, fig_h=H):
    """Set limits around pts (N x 2, metres) keeping 1:1 aspect for the axes' shape."""
    x0, y0 = pts.min(0) - pad
    x1, y1 = pts.max(0) + pad
    bb = ax.get_position()
    asp = (bb.height * fig_h) / (bb.width * fig_w)
    cx, cy, sx, sy = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, 1), max(y1 - y0, 1)
    if sy / sx < asp:
        sy = sx * asp
    else:
        sx = sy / asp
    ax.set_xlim(cx - sx / 2, cx + sx / 2)
    ax.set_ylim(cy - sy / 2, cy + sy / 2)
    return sx, sy


def scale_bar(ax, north=True):
    xl, yl = ax.get_xlim(), ax.get_ylim()
    span = xl[1] - xl[0]
    for L in (100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000):
        if L > span / 8:
            break
    x = xl[1] - span * 0.05 - L
    y = yl[0] + (yl[1] - yl[0]) * 0.03
    ax.plot([x, x + L], [y, y], color=MUTED, lw=1.5, zorder=9)
    ax.text(x + L / 2, y + (yl[1] - yl[0]) * 0.008, f'{L // 1000} km' if L >= 1000 else f'{L} m',
            color=MUTED, ha='center', va='bottom', fontsize=9, zorder=9)
    if north:
        nx = x + L + span * 0.02
        ax.annotate('N', xy=(nx, y + (yl[1] - yl[0]) * 0.035), xytext=(nx, y), color=MUTED, ha='center', fontsize=9,
                    arrowprops=dict(arrowstyle='-|>', color=MUTED, lw=1.2), zorder=9)


def label(ax, x, y, text, color=LABEL, size=9, ha='left', va='center', **kw):
    return ax.text(x, y, text, color=color, fontsize=size, ha=ha, va=va, zorder=8, path_effects=STROKE, **kw)


def heat_layer(ax, tracks_xy, cell=30.0, glow=1.0, base_lw=0.55, gain_lw=1.1, max_jump=200):
    """Draw tracks coloured by how many distinct activities pass each grid cell. Returns (norm, vmax)."""
    counts = {}
    for P in tracks_xy:
        seg = np.hypot(*np.diff(P, axis=0).T)
        d = np.concatenate([[0], np.cumsum(seg)])
        g = np.arange(0, d[-1], cell / 2.5)
        P2 = np.c_[np.interp(g, d, P[:, 0]), np.interp(g, d, P[:, 1])]
        c = np.unique(np.floor(P2 / cell).astype(np.int64), axis=0)
        cells = set()
        for cx, cy in c:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    cells.add((cx + dx, cy + dy))
        for k in cells:
            counts[k] = counts.get(k, 0) + 1
    segs, vals = [], []
    for P in tracks_xy:
        seg = np.hypot(*np.diff(P, axis=0).T)
        mids = np.floor((P[1:] + P[:-1]) / 2 / cell).astype(np.int64)
        for i in range(len(seg)):
            if 0.3 < seg[i] < max_jump:
                segs.append(P[i:i + 2]); vals.append(counts.get((mids[i, 0], mids[i, 1]), 1))
    vals = np.array(vals, float)
    order = np.argsort(vals, kind='stable')
    segs = [segs[i] for i in order]; vals = vals[order]
    vmax = max(float(np.percentile(vals, 99.5)) if len(vals) else 1, 4)
    norm = LogNorm(vmin=1, vmax=vmax)
    nv = norm(np.clip(vals, 1, vmax))
    cols = HEAT(nv)
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=5.5 * glow, alpha=0.06, capstyle='round', zorder=1))
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=2.4 * glow, alpha=0.18, capstyle='round', zorder=2))
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=base_lw + gain_lw * nv, alpha=0.95, capstyle='round', zorder=3))
    return norm, vmax


def heat_ticks(vmax):
    top = int(round(vmax))
    ticks = [t for t in (1, 2, 3, 5, 10, 20, 50) if t < top * 0.8]
    return ticks[:3] + [top]


def pin(ax, x, y, n, dx, dy, color=CLIMB):
    ax.annotate('', xy=(x, y), xytext=(x + dx, y + dy), arrowprops=dict(arrowstyle='-', color=color, lw=1), zorder=9)
    ax.text(x + dx, y + dy, str(n), ha='center', va='center', fontsize=11, fontweight='bold', color=BG, zorder=10,
            bbox=dict(boxstyle='circle,pad=0.32', fc=color, ec='none'))


def number_badge(fig, x, y, n, color=CLIMB):
    fig.text(x, y, str(n), ha='center', va='center', fontsize=10, fontweight='bold', color=BG,
             bbox=dict(boxstyle='circle,pad=0.3', fc=color, ec='none'))
