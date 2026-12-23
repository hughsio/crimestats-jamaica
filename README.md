# Jamaica serious crimes explorer

A public website that shows the serious crime figures published by the
[Jamaica Constabulary Force](https://jcf.gov.jm/stats-2/). GitHub reads the
police page every Wednesday and republishes the site. This is an unofficial
project, not run or endorsed by the JCF.

## Turn it on

1. Put these files in a **public** GitHub repository, on a branch named `main`.
   Make sure the `.github` folder goes up too: it holds the weekly job.
2. In the repository, open **Settings > Pages** and set **Source** to
   **GitHub Actions**.
3. Open **Actions > Update and publish** and choose **Run workflow**.

The site's address is shown on that run and under Settings > Pages. It is
usually `https://YOUR-NAME.github.io/REPOSITORY-NAME/`.

## When an update fails

The scraper checks the page before saving anything: the dates, the columns, the
number of divisions, and that the figures add up to the police's own totals. If
a check fails, the site keeps its last good figures and the run shows the reason.

- **The totals don't add up.** Compare with the police page. If the error is
  theirs and you still want to publish, run the workflow with
  "Publish even if the police totals don't add up" ticked.
- **Something wasn't found.** The police page has probably changed, and
  `scrape.py` needs updating.
- **The page could not be loaded.** Run it again later.

## What's here

| Path | What it is |
| --- | --- |
| `scrape.py` | Reads the police page. Needs only Python 3. |
| `build.py` | Writes the finished site to `_site/`: the figures in the HTML, a page per division, and the sitemap. The site's address is set at the top. |
| `site/` | The website's source: plain HTML, CSS and JavaScript. |
| `site/data/divisions.csv` | Latest report. `curr` is this year to date, `prev` the same period last year. |
| `site/data/murders.csv` | Murders per year since 1962. |
| `site/data/population.csv` | Residents by parish from STATIN's 2022 census, and the police divisions in each. Edit it when newer figures come out or a division changes. |
| `site/data/history/` | One file per report, named by its end date. |
| `tests/` | Tests, run on a saved sample of the page's tables. |
| `.github/workflows/update.yml` | The weekly job. Change `cron` to change the day (times are UTC). |

## Try it on your computer

```sh
python3 scrape.py                          # fetch the latest figures
python3 -m unittest discover -s tests      # run the tests
python3 build.py                           # build the site into _site
python3 -m http.server -d _site 8000       # then open http://localhost:8000
```

## About the figures

Rates divide the year-to-date count by residents in the 2022 census. Kingston and
St. Andrew are combined because police divisions cross the parish line. Figures
can change as investigations continue. Charts use [D3](https://d3js.org), included under its ISC licence.

The parish map uses boundaries from [Natural Earth](https://www.naturalearthdata.com)
(public domain). The fonts, Bricolage Grotesque and Atkinson Hyperlegible Next,
are under the licences in `site/fonts/LICENSE.txt`.

`site/_header.html` and `site/_footer.html` are shared by every page.
