# Strava Wrapped

Turn your Strava bulk export into a set of year-in-review posters, all on your own computer.

| Poster | What's on it |
|---|---|
| **A Year on the Bike** | Every road you rode in the last 12 months as a heat map (brighter = ridden more), with the big climbs picked out automatically and given profile cards. Rides far from home get small maps of their own. |
| **A Year on Foot** | A street-level heat map of your runs, a month-by-month bar chart, and mini maps of runs away from home. |
| **A Year on the Trainer** | Virtual rides (Rouvy, Zwift and so on) on a world grid, a close-up of your busiest region, any stage series you rode (for example Rouvy's *Alpine Panorama*), and the biggest climbs. |
| **Trips to the Mountains** | Your last three ski or snowboard trips, with the runs coloured by altitude and stats for each day. |

There's also a rough **fitness age** estimate, worked out from your best 5-minute power.

## 👉 Easiest: use the website

**https://lyndonsa.github.io/my-strava-wrapped/**

Drop your export zip on the page and your posters appear a minute or two later, ready to download. It runs Python in your browser with [Pyodide](https://pyodide.org), so your data never leaves your computer. A laptop or desktop works best.

The rest of this README is for running it from the command line.

Posters are 3600 × 4950 px PNGs, which is big enough to print at about A3. Any poster you don't have enough activities for is skipped.

---

## 1. Get your Strava export

1. On the Strava **website** (it can't be done in the app), go to **Settings → My Account → Download or Delete Your Account → Get Started**.
2. Under *Download Request*, click **Request Your Archive**.
3. Strava emails you a link, usually within a few hours. Download the `export_XXXXXXXX.zip`. You don't need to unzip it.

> Tip: the tool reads dates from `activities.csv`. If your Strava language isn't English and dates come out missing, it falls back to the timestamps inside each activity file. That usually works, but switching Strava to English before requesting the export is the safest option.

## 2. Install

You need **Python 3.9 or newer**.

```bash
git clone https://github.com/lyndonsa/my-strava-wrapped.git
cd my-strava-wrapped
python -m pip install -r requirements.txt
```

The only dependencies are `numpy` and `matplotlib`.

## 3. Make your posters

```bash
python -m strava_wrapped ~/Downloads/export_12345678.zip
```

The posters land in a `wrapped/` folder. Some useful options:

```bash
# put the posters somewhere else
python -m strava_wrapped export.zip --out my-posters

# a calendar year instead of the last 12 months
python -m strava_wrapped export.zip --end 2025-12-31 --days 365

# only some posters
python -m strava_wrapped export.zip --only rides runs

# add town, peak and climb names (see below)
python -m strava_wrapped export.zip --labels my-labels.json

# fitness age from your best 5-minute power (needs a power meter or smart trainer)
python -m strava_wrapped export.zip --fitness --weight 80 --sex male --age 45
```

If you installed the package with `pip install .`, you can type `strava-wrapped` instead of `python -m strava_wrapped`.

## 4. Optional: name your towns, hills and climbs

Without a labels file, everything still works. Climbs show up as *Climb 1, Climb 2…*, and away runs and ski resorts are labelled with their coordinates. To add names, copy [`examples/south-lakes-labels.json`](examples/south-lakes-labels.json), edit it for your area, and pass it with `--labels`. Every section is optional:

| Section | Used for |
|---|---|
| `area` | The subtitle, e.g. "Every road ridden around **Kendal and the South Lakes**" |
| `home` | `[lat, lon]` to force where "home" is. Normally it's found automatically as the place you start most often. |
| `places` | Towns, drawn as dots with caps labels. They also name away runs and rides within 30 km. |
| `landmarks` | Like places, but only shown on zoomed-in maps such as your running map. |
| `peaks` | Triangles with name and height. |
| `water` | Lakes and rivers, as spaced blue italic text. Set `rotation` to run the name along the lake. |
| `climbs` | Names for climbs. Set `lat`/`lon` to the **summit**. If two climbs share a summit, add `"start": [lat, lon]` to tell them apart. |
| `resorts` | Names for ski trips, matched within 25 km. |

Every label can take `"side": "left" | "right" | "above" | "below"` to move its text if it clashes with something.

To get coordinates, right-click a spot in Google Maps and the first item in the menu is `lat, lon`. Click it to copy.

## How it works

- **Reading:** activities come straight from the zip. That covers `activities.csv` plus FIT, GPX and TCX files, gzipped or not, with no extra parsing libraries.
- **Heat map:** each track is laid onto a 30 m grid (15 m for runs), and each road is coloured by how many *different* activities passed that way.
- **Climbs:** altitude is despiked, resampled every 20 m and smoothed. A climb is any stretch gaining at least 50 m at 3.5% or more. Flat lead-ins are trimmed off, repeats of the same climb are grouped together, and the most impressive (gain × gradient) are picked. Tracks with obviously broken altitude are ignored.
- **Fitness age:** your best 5-minute power is turned into a VO2max estimate (Sitko et al. 5-minute equation, nudged up because it reads low and everyday efforts aren't all-out), then compared with the average VO2max by age in Norway's HUNT3 Fitness Study. It's for fun, not a lab test.

## The website (GitHub Pages)

`index.html` and `web/worker.js` form the website. The worker loads Pyodide with NumPy and Matplotlib from jsDelivr, fetches the `strava_wrapped/` Python files from this same site, unpacks only `activities.csv` and `activities/` from the visitor's zip (exports can be several GB because of photos), and runs the same `main()` the command line uses. To host your own copy, go to **Settings → Pages**, choose **Deploy from a branch**, then **main** and **/ (root)**.

Why not log in with Strava instead of uploading a file? Strava's API needs a secret key for login, which can't be kept safe on a static site. Its rate limits (a few hundred requests per 15 minutes) also make fetching a whole year of GPS tracks slow. The export works for everyone and keeps everything private.

## Limits

- There are no background maps. Your routes draw the map, and the world grid on the trainer poster has no coastlines.
- Climbs depend on your device's altitude. Phones and some watches are noisy, so expect the occasional odd one.
- Heart rate isn't used.

## Privacy

Everything runs locally and nothing is uploaded. Your export holds personal data, including where you live, so **don't commit it or your posters to a public repo**. The `.gitignore` already ignores `export_*.zip`, `export_*/` and `wrapped/`.

## Licence

MIT. See [LICENSE](LICENSE).
