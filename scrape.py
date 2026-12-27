"""Read the crime tables on the JCF statistics page and save them for the site.

Usage: python scrape.py [--html saved_page.html] [--out site/data] [--allow-mismatch]
Standard library only. Exits with an error, writing nothing, if the page looks wrong.
"""
import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

URL = "https://jcf.gov.jm/stats-2/"
# Column label on the police page (lower case, letters only) -> our name.
CRIMES = {
    "murder": "murder", "shooting": "shooting",
    "personsinjured": "injured", "personinjured": "injured",
    "rape": "rape", "robbery": "robbery", "breakin": "breakin",
    "grandtotal": "total",
}
ORDER = ["murder", "shooting", "injured", "rape", "robbery", "breakin", "total"]
IN_TOTAL = ["murder", "shooting", "rape", "robbery", "breakin"]


class PageError(Exception):
    """The page does not look the way we expect."""


def fetch(url=URL, tries=4):
    repo = os.environ.get("GITHUB_REPOSITORY")
    agent = "jamaica-crime-stats/1.0 (weekly" + (f"; +https://github.com/{repo}" if repo else "") + ")"
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except OSError as e:
            if attempt == tries - 1:
                raise PageError(f"Could not load {url}: {e}") from e
            time.sleep(15 * (attempt + 1))


def tables(page):
    """Every chart or table that the page's Visualizer plugin embeds as JSON."""
    out, dec = [], json.JSONDecoder()
    for m in re.finditer(r'"visualizer-\d+-\d+"\s*:\s*(?=\{)', page):
        try:
            obj, _ = dec.raw_decode(page, m.end())
        except ValueError:
            continue
        if obj.get("series") and obj.get("data"):
            out.append(([str(s.get("label", "")) for s in obj["series"]], obj["data"]))
    return out


def number(v):
    if v is None or v == "":
        return 0
    n = float(str(v).replace(",", ""))
    if n < 0 or n != int(n):
        raise PageError(f"Expected a count but found {v!r}")
    return int(n)


def period(page):
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    m = re.search(
        r"Serious Crimes Report for\s+([A-Za-z]+)\s+(\d{1,2})(?:,?\s+(\d{4}))?\s+to\s+([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})",
        text,
    )
    if not m:
        raise PageError("The report's date heading was not found")
    start_year, end_year = m[3] or m[6], m[6]
    try:
        start = dt.datetime.strptime(f"{m[1][:3]} {m[2]} {start_year}", "%b %d %Y").date()
        end = dt.datetime.strptime(f"{m[4][:3]} {m[5]} {end_year}", "%b %d %Y").date()
    except ValueError as e:
        raise PageError(f"Could not read the dates in {m[0]!r}") from e
    if start > end:
        raise PageError(f"The report start date ({start}) is after its end date ({end})")
    return start, end


def divisions(found):
    for labels, data in found:
        if labels[0].strip().lower() == "division":
            break
    else:
        raise PageError("The table of police divisions was not found")
    cols = {}
    for i, label in enumerate(labels):
        m = re.match(r"(.+?)\s*(\d{4})\W*$", label.strip())
        name = CRIMES.get(re.sub("[^a-z]", "", m[1].lower())) if m else None
        if name:
            cols[name, int(m[2])] = i
    years = sorted({y for _, y in cols})
    if len(years) != 2 or years[1] - years[0] != 1 or len(cols) != 2 * len(ORDER):
        raise PageError(f"Unexpected columns in the division table: {labels}")
    rows, printed = [], None
    for raw in data:
        rec = {"division": " ".join(str(raw[0] or "").split())}
        for (name, year), i in cols.items():
            rec[f"{name}_{'prev' if year == years[0] else 'curr'}"] = number(raw[i])
        if rec["division"].lower() == "grand total":
            printed = rec
        elif rec["division"]:
            rows.append(rec)
    if len(rows) < 15 or len({r["division"] for r in rows}) != len(rows):
        raise PageError(f"Expected about 19 different divisions, found {len(rows)}")
    if printed is None:
        raise PageError("The Grand Total row is missing")
    return years, rows, printed


def mismatches(rows, printed):
    """Places where the police table does not add up."""
    bad = []
    for when in ("prev", "curr"):
        for c in ORDER:
            s = sum(r[f"{c}_{when}"] for r in rows)
            if s != printed[f"{c}_{when}"]:
                bad.append(f"{c}_{when}: divisions add to {s}, page says {printed[f'{c}_{when}']}")
        for r in rows:
            s = sum(r[f"{c}_{when}"] for c in IN_TOTAL)
            if s != r[f"total_{when}"]:
                bad.append(f"{r['division']} total_{when}: crimes add to {s}, page says {r[f'total_{when}']}")
    return bad


def murders(found):
    """The fullest yearly table, and any disagreement about its last year."""
    options = []
    for labels, data in found:
        if [x.strip().lower() for x in labels[:2]] == ["year", "murder"]:
            options.append({int(str(r[0])[:4]): number(r[1]) for r in data})
    if not options:
        raise PageError("The yearly murder table was not found")
    best = max(options, key=lambda o: (max(o), len(o)))
    years = sorted(best)
    if len(years) < 60 or years != list(range(years[0], years[-1] + 1)):
        raise PageError("The yearly murder table has missing years")
    last = years[-1]
    others = sorted({o[last] for o in options if last in o} - {best[last]})
    return [(y, best[y]) for y in years], ({"year": last, "table": best[last], "chart": others[0]} if others else None)


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def run(page, out, allow_mismatch=False, today=None):
    out = Path(out)
    found = tables(page)
    start, end = period(page)
    years, rows, printed = divisions(found)
    if end.year != years[1]:
        raise PageError(f"The heading is for {end.year} but the table is for {years[1]}")
    problems = mismatches(rows, printed)
    meta_file = out / "meta.json"
    if meta_file.exists():
        saved = json.loads(meta_file.read_text())["period_end"]
        if end.isoformat() < saved:
            problems.append(f"The page's report ends {end}, before the saved one ({saved})")
    if problems and not allow_mismatch:
        raise PageError("The figures need a look before publishing:\n  " + "\n  ".join(problems))
    yearly, conflict = murders(found)

    (out / "history").mkdir(parents=True, exist_ok=True)
    header = ["division"] + [f"{c}_{w}" for c in ORDER for w in ("prev", "curr")]
    body = [[r[h] for h in header] for r in rows]
    named = ["division"] + [f"{c}_{y}" for c in ORDER for y in years]
    write_csv(out / "divisions.csv", header, body)
    write_csv(out / "history" / f"{end}.csv", named, body)
    write_csv(out / "murders.csv", ["year", "murders"], yearly)
    meta = {"source": URL, "period_start": start.isoformat(), "period_end": end.isoformat(),
            "prev_year": years[0], "curr_year": years[1], "checked": (today or dt.datetime.now(dt.timezone.utc).date()).isoformat(),
            "murder_conflict": conflict, "warnings": problems}
    meta_file.write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--html", help="read a saved page instead of the website")
    ap.add_argument("--out", default=str(Path(__file__).parent / "site" / "data"))
    ap.add_argument("--allow-mismatch", action="store_true", help="publish even if the police totals do not add up")
    a = ap.parse_args()
    try:
        page = Path(a.html).read_text(encoding="utf-8") if a.html else fetch()
        meta = run(page, a.out, a.allow_mismatch)
    except PageError as e:
        sys.exit(f"Nothing was updated. {e}")
    print(f"Saved the report to {meta['period_end']}.")
    for w in meta["warnings"]:
        print("Warning:", w)


if __name__ == "__main__":
    main()
