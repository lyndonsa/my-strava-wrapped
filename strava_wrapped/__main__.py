"""strava-wrapped: turn a Strava bulk export into year-in-review posters.

  python -m strava_wrapped export_12345.zip
  python -m strava_wrapped export_12345.zip --labels my_labels.json --out posters
  python -m strava_wrapped export_12345.zip --fitness --weight 80 --sex male --age 45
"""
import argparse
import os
import sys
from datetime import datetime, timedelta

from .fitness import report
from .labels import Labels
from .posters import rides, runs, snow, virtual
from .readers import Export


def main(argv=None):
    ap = argparse.ArgumentParser(prog='strava-wrapped', description='Year-in-review posters from a Strava bulk export.')
    ap.add_argument('export', help='Strava export .zip (or the unzipped folder)')
    ap.add_argument('--out', default='wrapped', help='output folder (default: wrapped)')
    ap.add_argument('--labels', help='optional JSON file with towns, peaks, lakes, climb names and ski resorts')
    ap.add_argument('--end', help='last day to include, YYYY-MM-DD (default: today)')
    ap.add_argument('--days', type=int, default=365, help='how many days back to include (default: 365)')
    ap.add_argument('--only', nargs='+', choices=['rides', 'runs', 'virtual', 'snow'], help='make only these posters')
    ap.add_argument('--fitness', action='store_true', help='print a rough fitness age from your best 5-minute power')
    ap.add_argument('--weight', type=float, help='body weight in kg (needed for --fitness)')
    ap.add_argument('--sex', choices=['male', 'female'], help='which reference norms to use for --fitness')
    ap.add_argument('--age', type=int, help='your age, to compare with --fitness')
    args = ap.parse_args(argv)

    end = datetime.strptime(args.end, '%Y-%m-%d') + timedelta(days=1) - timedelta(seconds=1) if args.end else datetime.now()
    start = end - timedelta(days=args.days)
    labels = Labels.load(args.labels)

    print(f'Reading {args.export} ...')
    exp = Export(args.export)
    acts = exp.activities()
    wanted = {'ride', 'run', 'virtual', 'snow'}
    for a in acts:
        if a.kind in wanted:
            exp.load_track(a)
    dated = [a for a in acts if a.date]
    year = [a for a in dated if start <= a.date <= end]
    kinds = {k: sum(1 for a in year if a.kind == k) for k in sorted(wanted)}
    print(f'{len(acts)} activities in the export; {len(year)} between {start:%d %b %Y} and {end:%d %b %Y}: {kinds}')

    if args.fitness:
        if not (args.weight and args.sex):
            sys.exit('--fitness needs --weight and --sex')
        print('\n' + report(year, args.weight, args.sex, args.age) + '\n')
        if not args.only:
            return

    os.makedirs(args.out, exist_ok=True)
    jobs = {
        'rides': lambda: rides.make(year, labels, os.path.join(args.out, 'A Year on the Bike.png'), start, end),
        'runs': lambda: runs.make(year, labels, os.path.join(args.out, 'A Year on Foot.png'), start, end),
        'virtual': lambda: virtual.make(year, labels, os.path.join(args.out, 'A Year on the Trainer.png'), start, end),
        # ski trips are rare, so this one looks at the whole export, not just the last year
        'snow': lambda: snow.make(dated, labels, os.path.join(args.out, 'Trips to the Mountains.png')),
    }
    for name in args.only or jobs:
        try:
            path = jobs[name]()
        except Exception as e:  # keep going so one odd poster doesn't stop the rest
            print(f'  {name}: failed ({type(e).__name__}: {e})')
            continue
        print(f'  {name}: ' + (f'saved {path}' if path else 'not enough activities, skipped'))


if __name__ == '__main__':
    main()
