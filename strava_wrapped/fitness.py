"""A rough 'fitness age' from your best 5-minute cycling power.

Method
  1. Best 5-minute average power across all rides with a power meter / smart trainer.
  2. VO2max estimate = 16.6 + 8.87 x (5-min W/kg)  (5-minute time-trial equation, Sitko et al.).
     A later cross-validation found this reads ~6.6 ml/kg/min low on average, and a best 5 minutes
     from an ordinary ride is usually below a true all-out effort, so we report a range from the
     raw estimate up to +3.
  3. Compare against mean VO2max by age from the HUNT3 Fitness Study (Norway, NTNU CERG).
This is an estimate for fun, not a medical or lab measurement.
"""
import numpy as np

# HUNT3 mean VO2max (ml/kg/min) by age band midpoint
HUNT = {'male': [(25, 54), (35, 49), (45, 47), (55, 42), (65, 39), (75, 34)],
        'female': [(25, 43), (35, 40), (45, 38), (55, 34), (65, 31), (75, 27)]}


def best_power(track, window=300):
    t, p = track.t, track.power
    ok = np.isfinite(t) & np.isfinite(p)
    if ok.sum() < window / 2:
        return None
    t, p = t[ok], p[ok]
    sec = np.zeros(int(t[-1] - t[0]) + 1)
    sec[(t - t[0]).astype(int)] = p
    if len(sec) < window:
        return None
    cs = np.concatenate([[0], np.cumsum(sec)])
    return float((cs[window:] - cs[:-window]).max() / window)


def age_for(vo2, sex):
    pts = HUNT[sex]
    ages = np.array([a for a, _ in pts], float); vals = np.array([v for _, v in pts], float)
    # vals decrease with age; np.interp wants increasing x
    return float(np.interp(vo2, vals[::-1], ages[::-1], left=ages[-1], right=ages[0]))


def report(acts, weight, sex, age=None):
    bests = []
    for a in acts:
        if a.kind in ('ride', 'virtual') and a.track is not None:
            b = best_power(a.track)
            if b:
                bests.append((b, a))
    if not bests:
        return 'No power data found in your rides, so a fitness age can\'t be estimated from this export.'
    bests.sort(key=lambda x: -x[0])
    p5, act = bests[0]
    wkg = p5 / weight
    lo_v = 16.6 + 8.87 * wkg
    hi_v = lo_v + 3
    a_hi, a_lo = age_for(lo_v, sex), age_for(hi_v, sex)
    mid = age_for((lo_v + hi_v) / 2, sex)
    lines = [
        f'Best 5-minute power: {p5:.0f} W on {act.date:%d %b %Y} ("{act.name[:40]}")',
        f'That is {wkg:.2f} W/kg at {weight:g} kg',
        f'Estimated VO2max: about {lo_v:.0f}–{hi_v:.0f} ml/kg/min',
        f'Fitness age ({sex} norms, HUNT3): about {mid:.0f}  (range {a_lo:.0f}–{a_hi:.0f})',
    ]
    if age:
        diff = age - mid
        lines.append(f'Compared with your age of {age}: ' + (f'about {diff:.0f} years younger' if diff >= 1 else
                                                              f'about {-diff:.0f} years older' if diff <= -1 else 'about the same'))
    lines.append('A rough estimate for fun. A proper ramp/FTP test gives a much better number.')
    return '\n'.join(lines)
