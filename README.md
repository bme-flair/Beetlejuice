# Beetlejuice Brightness Tracker

A small web app that collects daily brightness data for Betelgeuse, also known as Alpha Orionis. The AAVSO identifier used by the fetcher is `alf Ori`.

## Data source

The first version uses AAVSO data loaded through the VSX/AAVSO delimited endpoint used by the AAVSO static light-curve page. The fetcher requests observations for `alf Ori`, keeps visual and V-band rows, stores the raw parsed observations, and builds a daily summary from the selected summary band.

AAVSO data URL pattern used by the script:

```text
https://vsx.aavso.org/index.php?view=api.delim&ident=alf+Ori&fromjd=...&tojd=...&delimiter=%40%40%40
```

## Data files

- `data/observations.json` - raw parsed observations plus metadata.
- `data/observations.csv` - spreadsheet-friendly copy of the raw parsed observations.
- `data/daily_brightness.json` - one daily summary row per UTC date.
- `data/brightness_plot.svg` - static graph generated with R and ggplot2.

The daily summary currently uses median `Vis` magnitude for each date, because Betelgeuse has many visual observations. In astronomy, lower magnitude values mean the star is brighter.

## Updating the data

The GitHub Action in `.github/workflows/update-data.yml` runs daily, on changes to the fetcher on main, or manually from the Actions tab. It fetches a rolling 10-year window of observations, regenerates the JSON/CSV files and both SVG graphs, and commits any changes.

After a temporary network or gateway failure, the fetcher retries once after 10 seconds. If VSX remains unavailable, the daily update can extend an existing archive with recent Visual and Johnson V observations from [AAVSO photometry search](https://apps.aavso.org/v2/data/search/photometry/). The search rounds Julian dates and omits observation IDs. These rows have `provisional: true` in `observations.json` and are replaced when VSX returns. The fallback starts the day after the last confirmed date and rechecks the latest provisional day on subsequent runs. Late reports for earlier dates are picked up when VSX recovers.

The fallback requires a complete single page of results. An unusable response fails the update before any files are written. Initial imports and explicit Julian date ranges require VSX. Run the offline tests with `python -m unittest discover -s tests`.

To run the data fetch locally:

```bash
python scripts/fetch_aavso.py --lookback-days 3650 --target "alf Ori" --requested-bands "Vis,V" --summary-band "Vis"
```

To regenerate the graph locally, install `ggplot2` and `svglite` in R and run:

```bash
Rscript scripts/plot_brightness.R data/observations.csv data/brightness_plot.svg Vis
```

The Python fetcher uses only the Python standard library. The graph script requires R, `ggplot2`, and `svglite`.

## Viewing the app locally

Run a simple local web server from the repository root:

```bash
python -m http.server 8000
```

Then open:

```text
http://localhost:8000/
```

## Notes

Betelgeuse has seasonal visibility gaps, so the app may not receive a new observation every calendar day. The fetcher keeps historical data and recomputes the daily summary from all stored observations.

