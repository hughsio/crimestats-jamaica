# Jamaica Crime Stats

**[www.jamaicacrimestats.com](https://www.jamaicacrimestats.com)** makes Jamaica's
official crime figures easy to explore, compare and share.

[![Update and publish](https://github.com/hughsio/crimestats-jamaica/actions/workflows/update.yml/badge.svg)](https://github.com/hughsio/crimestats-jamaica/actions/workflows/update.yml)

![The home page: a map of Jamaica shaded by serious crimes per 100,000 people, with St. James selected](docs/screenshot.png)

The Jamaica Constabulary Force (JCF) publishes serious crime figures in one wide
table that is hard to read on a phone. This project reads that table every week
and turns it into a site where anyone can look up their own area.

It is an independent project. It isn't run or endorsed by the JCF or the
Government of Jamaica.

## What you can do on the site

- See murders, shootings, rapes, robberies and break-ins for the year so far,
  against the same period last year.
- Tap a parish on the map, or open a page for any of the 19 police divisions.
- Compare areas fairly, using rates per 100,000 people.
- Follow murders per year back to 1962.
- Share a division's figures on WhatsApp, or download the data as CSV.

## Where the data comes from

| Data | Source | Updated |
| --- | --- | --- |
| Serious crimes by police division | [JCF statistics page](https://jcf.gov.jm/stats-2/) | Checked every Wednesday |
| Murders per year since 1962 | The same page | Checked every Wednesday |
| Residents by parish | [STATIN 2022 census](https://statinja.gov.jm/PopCensus/Census2022/Population%20Change%20by%20Parish.aspx) | By hand, when STATIN publishes new figures |
| Parish boundaries on the map | [Natural Earth](https://www.naturalearthdata.com) (public domain) | Fixed |

### Read the figures with care

- **Only recorded crimes are included**, and the police can revise them.
- **Figures cover the year so far.** Don't compare the rates with full-year rates
  for other places.
- **Rates count residents only.** Areas with many visitors or commuters can look
  worse than they are.
- **Kingston and St. Andrew share one rate**, because police divisions cross the
  parish line and STATIN's census table combines them.
- **Rates based on fewer than 10 cases are flagged**, as they can swing a lot.
- **The JCF page gives two totals for murders in 2025**: 675 in its table and 673
  in its chart. This project uses the table.

### Use the data

These files are always current:

- [`divisions.csv`](https://www.jamaicacrimestats.com/data/divisions.csv): counts by division. `curr` is this year so far and `prev` is the same period last year.
- [`rates.csv`](https://www.jamaicacrimestats.com/data/rates.csv): rates per 100,000 people by area
- [`murders.csv`](https://www.jamaicacrimestats.com/data/murders.csv): murders per year

Each police report is also kept in [`site/data/history`](site/data/history), named
by the date it ends. Please credit the Jamaica Constabulary Force for crime
figures and STATIN for population.

## How it works

```mermaid
flowchart LR
  A[JCF statistics page] -->|scrape.py| B[Checks]
  B -->|pass| C[site/data]
  B -->|fail| D[Stop and keep the last good figures]
  C -->|build.py| E[Finished pages]
  E --> F[GitHub Pages]
```

[`update.yml`](.github/workflows/update.yml) runs every Wednesday at 8:17 am in
Jamaica. It tests the code, reads the police page, saves the figures, builds the
site and publishes it. A push to `main` rebuilds and publishes the site without
reading the police page.

Before saving anything, the scraper checks the report's dates, the columns, the
number of divisions, and that every figure adds up to the police's own totals.

| Path | What it is |
| --- | --- |
| `scrape.py` | Reads and checks the police page |
| `build.py` | Writes the finished site: figures in the HTML, division pages, rates and sitemap |
| `site/` | The site's source: HTML, CSS and JavaScript |
| `site/data/` | The saved figures |
| `tests/` | Tests, using a saved sample of the police page's tables |

The Python code uses only the standard library. Charts use [D3](https://d3js.org),
which is included.

## Run it on your computer

You need Python 3.

```sh
git clone https://github.com/hughsio/crimestats-jamaica.git
cd crimestats-jamaica
python3 -m unittest discover -s tests      # run the tests
python3 build.py                           # build the site into _site
python3 -m http.server -d _site 8000       # open http://localhost:8000
```

To fetch the latest figures first, run `python3 scrape.py`.

## When an update fails

The site stays online with its last good figures. Open the failed run under
**Actions** to see the reason.

| Message | What to do |
| --- | --- |
| The figures need a look before publishing | Compare them with the police page. If the mistake is theirs and you still want to publish, run the workflow with "Publish even if the police totals don't add up" ticked. |
| Something was not found, or unexpected columns | The police page has probably changed. Update `scrape.py`. |
| Could not load the page | Run the workflow again later. |
| `population.csv` doesn't match the police divisions | A division was added or renamed. Update `site/data/population.csv`. |

## Roadmap

Plans, not promises. The order may change with what people ask for.

### Done

- [x] Weekly updates with checks
- [x] A page for each police division
- [x] Parish map and area finder
- [x] Rates per 100,000 people
- [x] Open data downloads

### Next

- [ ] **Weekly trends.** Show whether an area is improving, once enough reports are saved.
- [ ] **Media kit.** Charts that reporters can embed or download, with the source built in.
- [ ] **Privacy-friendly visitor counts**, to learn which pages help people.

### Later

- [ ] **Area updates** by email or a WhatsApp Channel
- [ ] **Full-year murder rates since 1962**, using yearly population figures
- [ ] **Context pages** on states of emergency, regional comparisons and research on what reduces crime
- [ ] **Rates for single police divisions**, if official populations become available

### Not planned

- **Naming victims or suspects**
- **Crime reports or tips.** Those belong with the police: call 119, or Crime Stop on 311.
- **Safety scores or predictions.** The data can't support them.

## Help out

Corrections and ideas are welcome.

- **Found a wrong figure?** [Open an issue](https://github.com/hughsio/crimestats-jamaica/issues) or email [hi@jamaicacrimestats.com](mailto:hi@jamaicacrimestats.com) with the area, the crime and what the police page shows.
- **Want to change the code?** Open an issue first for anything large, and run the tests before you send a pull request.

## Credits

- Crime figures: Jamaica Constabulary Force
- Population: Statistical Institute of Jamaica (STATIN)
- Charts: [D3](https://d3js.org), under its [ISC licence](site/vendor/d3-LICENSE.txt)
- Fonts: Bricolage Grotesque and Atkinson Hyperlegible Next, under [their licences](site/fonts/LICENSE.txt)
