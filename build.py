"""Build the finished site into _site/ from site/ and the saved figures.

Writes the figures into the HTML so search engines and link previews can read
them, adds a page for each police division, and adds a sitemap.
Standard library only. Usage: python build.py [--data site/data] [--out _site]
"""
import argparse
import csv
import hashlib
import datetime as dt
import json
import re
import shutil
from html import escape
from urllib.parse import quote
from pathlib import Path

import media

SITE_URL = "https://www.jamaicacrimestats.com"
ROOT = Path(__file__).resolve().parent
ALL = "All divisions"
# Visitor counts (Umami). Added to every page.
ANALYTICS = '<script defer src="https://umami-manul-37.pikapod.net/script.js" data-website-id="11547bc3-5bef-433d-9c24-33b720fcd529"></script>'
CENSUS = "https://statinja.gov.jm/PopCensus/Census2022/Population%20Change%20by%20Parish.aspx"
# key: (label, plural used in sentences)
CRIMES = {
    "murder": ("Murder", "murders"), "shooting": ("Shooting", "shootings"), "rape": ("Rape", "rapes"),
    "robbery": ("Robbery", "robberies"), "breakin": ("Break-in", "break-ins"),
}
LABELS = {"total": "All serious crimes", "injured": "People injured", **{k: v[0] for k, v in CRIMES.items()}}


def slug(name):
    """Must match slug() in site/app.js."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def num(n):
    return f"{n:,}"


def percent(now, before):
    """Change in percent to one decimal, halves away from zero. None if there is nothing to compare with."""
    d = now - before
    if not before:
        return None if d else 0.0
    return (1 if d > 0 else -1) * int(1000 * abs(d) / before + 0.5) / 10 if d else 0.0


def signed(p):
    if p is None:
        return "n/a"
    return ("+" if p > 0 else "−" if p < 0 else "") + f"{abs(p):.1f}%"


def tone(d):
    return ' class="jc-good"' if d < 0 else ' class="jc-bad"' if d > 0 else ""


def day(iso, year=False):
    d = dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}" + (f", {d.year}" if year else "")


def join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def compared(now, before, year):
    """'up 8.9% from 236 in the same period of 2025'"""
    if now == before:
        return f"the same number as in that period of {year}"
    p = percent(now, before)
    size = f" {abs(p):.1f}%" if p is not None else ""
    return f"{'up' if now > before else 'down'}{size} from {num(before)} in the same period of {year}"


class Data:
    def __init__(self, folder):
        folder = Path(folder)
        self.meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        with open(folder / "divisions.csv", encoding="utf-8") as f:
            self.rows = {r.pop("division"): {k: int(v) for k, v in r.items()} for r in csv.DictReader(f)}
        with open(folder / "murders.csv", encoding="utf-8") as f:
            self.murders = [(int(r["year"]), int(r["murders"])) for r in csv.DictReader(f)]
        self.names = list(self.rows)
        with open(folder / "population.csv", encoding="utf-8") as f:
            self.areas = [{"area": r["area"], "people": int(r["population"]), "members": r["divisions"].split("|")} for r in csv.DictReader(f)]
        listed = sorted(m for a in self.areas for m in a["members"])
        if listed != sorted(self.names):
            raise SystemExit(f"population.csv doesn't match the police divisions: {sorted(set(listed) ^ set(self.names))}")
        self.all = {k: sum(r[k] for r in self.rows.values()) for k in self.rows[self.names[0]]}
        self.prev, self.curr = self.meta["prev_year"], self.meta["curr_year"]
        self.period = f"{day(self.meta['period_start'])} to {day(self.meta['period_end'], True)}"

    def pair(self, name, crime):
        r = self.all if name == ALL else self.rows[name]
        return r[f"{crime}_curr"], r[f"{crime}_prev"]

    def rank(self, name, crime):
        mine = self.pair(name, crime)[0]
        return 1 + sum(self.pair(n, crime)[0] > mine for n in self.names)

    def rates(self, crime, when=0):
        """(area, rate per 100,000, count) for each census area and Jamaica, highest first. when: 0 this year, 1 last year."""
        out = [(a["area"], sum(self.pair(m, crime)[when] for m in a["members"]), a["people"]) for a in self.areas]
        out.append(("Jamaica", sum(o[1] for o in out), sum(o[2] for o in out)))
        return sorted(((n, 1e5 * c / p, c) for n, c, p in out), key=lambda o: -o[1])

    def signed(self, now, was):
        return signed(percent(now, was))

    def history(self):
        years = [m for m in self.murders if m[0] < self.curr]
        top, last = max(years, key=lambda m: m[1]), years[-1]
        lower = [y for y, n in years if y < last[0] and n <= last[1]]
        return {"peakYear": top[0], "peak": num(top[1]), "lastYear": last[0], "last": num(last[1]),
                "since": lower[-1] if lower else years[0][0]}


def head(title, description, path, base, image="/media/home.png", alt="Jamaica crime statistics, with a map of the parishes",
         image_version=None, jsonld=None, robots=None):
    url, t, d = f"{SITE_URL}{path}", escape(title), escape(description)
    img_url = f"{SITE_URL}{image}" + (f"?v={quote(str(image_version))}" if image_version else "")
    extra = f'\n<meta name="robots" content="{escape(robots)}">' if robots else ""
    canonical = f'\n<link rel="canonical" href="{url}">' if path is not None else ""
    og_url = f'\n<meta property="og:url" content="{url}">' if path is not None else ""
    ld = ""
    if jsonld:
        payload = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        ld = f'\n<script type="application/ld+json">{payload}</script>'
    return f"""<title>{t}</title>
<meta name="description" content="{d}">{robots and extra or ""}{canonical}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Jamaica Crime Stats">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">{og_url}
<meta property="og:image" content="{escape(img_url)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{escape(alt)}">
<meta name="twitter:card" content="summary_large_image">{ld}"""


def icons(base):
    return f"""<link rel="icon" href="{base}favicon.ico" sizes="48x48">
<link rel="icon" href="{base}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{base}apple-touch-icon.png">
<link rel="manifest" href="{base}site.webmanifest">
<link rel="preload" href="{base}fonts/bricolage.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{base}fonts/atkinson.woff2" as="font" type="font/woff2" crossorigin>
{ANALYTICS}
<script defer src="{base}track.js"></script>"""


def partial(name, base):
    return (ROOT / "site" / f"_{name}.html").read_text(encoding="utf-8").replace("{base}", base or "./").strip()


def rate_rows(data, crime="total"):
    """Must match the 'rates' drawing in site/app.js."""
    rows = data.rates(crime)
    top = rows[0][1] or 1
    return "".join(
        f'<div class="{"island" if n == "Jamaica" else "few" if c < 10 else ""}"><span>{escape(n)}</span>'
        f'<i style="--w:{100 * r / top:.1f}%"></i><b>{r:.1f}</b><small>{num(c)} recorded</small></div>' for n, r, c in rows)


def rate_section(data, name):
    """How a division's area compares with the island, allowing for population."""
    area = next(a for a in data.areas if name in a["members"])
    label, alone = area["area"], len(area["members"]) == 1
    rows = ""
    for c in ["total", *CRIMES]:
        table = data.rates(c)
        mine, island = (next(r for r in table if r[0] == n) for n in (label, "Jamaica"))
        rank = 1 + sum(r[1] > mine[1] for r in table if r[0] != "Jamaica")
        few = " *" if mine[2] < 10 else ""
        rows += (f'<tr><th scope="row">{LABELS[c]}</th><td>{mine[1]:.1f}{few}</td><td>{island[1]:.1f}</td><td>{rank}</td></tr>')
        if c == "total":
            total, whole = mine, island
    diff = round(total[1], 1) - round(whole[1], 1)
    against = f"{'above' if diff > 0 else 'below'} the {whole[1]:.1f} for Jamaica as a whole" if diff else "the same as Jamaica as a whole"
    why = "" if alone else (f" Census figures are published by parish, not by police division, so this covers {'both' if len(area['members']) == 2 else 'all ' + str(len(area['members']))} "
                            f"{escape(label)} divisions together.")
    note = " * Fewer than 10 cases, so this rate can swing a lot." if "*" in rows else ""
    return f"""
<section class="jc-card" aria-labelledby="rate">
  <div>
    <h2 class="jc-h2" id="rate">{escape(label)} per 100,000 people</h2>
    <p class="jc-sub">Allowing for population, {escape(label)} recorded {total[1]:.1f} serious crimes per 100,000 people from {data.period}, {against}.{why}</p>
  </div>
  <div class="jc-scroll"><table class="jc-t jc-div"><thead><tr><th scope="col">Crime</th><th scope="col">{escape(label)}</th><th scope="col">Jamaica</th><th scope="col">Rank of {len(data.areas)}</th></tr></thead><tbody>{rows}</tbody></table></div>
  <p class="jc-sub">Rank 1 is the highest rate. Based on {num(area["people"])} residents in <a href="{CENSUS}">STATIN’s 2022 census</a>. Visitors and commuters aren’t counted as residents.{note}</p>
</section>
"""


def areas(data):
    """The list of divisions on the home page, with their totals."""
    items = ""
    for n in sorted(data.names):
        now, was = data.pair(n, "total")
        items += (f'<li><a href="divisions/{slug(n)}/"><span>{escape(n)}</span><b>{num(now)}</b>'
                  f'<small{tone(now - was)}>{signed(percent(now, was))}</small></a></li>')
    return f'<ul class="areas">{items}</ul>'


def links(names, base, skip=None):
    items = "".join(f'<li><a href="{base}divisions/{slug(n)}/">{escape(n)}</a></li>' for n in names if n != skip)
    return f'<ul class="jc-links">{items}</ul>'


def stale_note(data):
    """Return a plain-text note when the latest JCF report is more than 14 days older than the last check."""
    checked = dt.date.fromisoformat(data.meta["checked"])
    ended = dt.date.fromisoformat(data.meta["period_end"])
    days = (checked - ended).days
    if days > 14:
        return (f"The latest report from the police page ends {day(data.meta['period_end'], True)} "
                f"({days} days before our last check on {day(data.meta['checked'], True)}). "
                "We will update as soon as the JCF publishes newer figures.")
    return ""


def home(data, html):
    total, before = data.pair(ALL, "total")
    m_now, m_before = data.pair(ALL, "murder")
    title = f"Jamaica Crime Statistics {data.curr}: Murders and Crime by Division"
    desc = (f"{num(total)} serious crimes and {num(m_now)} murders in Jamaica from {data.period}. "
            f"Compare all {len(data.names)} police divisions with {data.prev}.")
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "name": "Jamaica Crime Stats",
                "url": f"{SITE_URL}/",
                "description": desc,
            },
            {
                "@type": "Dataset",
                "name": f"Jamaica Serious Crime Statistics ({data.curr})",
                "description": desc,
                "url": f"{SITE_URL}/",
                "temporalCoverage": f"{data.meta['period_start']}/{data.meta['period_end']}",
                "dateModified": data.meta["checked"],
                "spatialCoverage": {"@type": "Place", "name": "Jamaica"},
                "creator": {"@type": "Organization", "name": "Jamaica Constabulary Force", "url": "https://jcf.gov.jm/"},
                "publisher": {"@type": "Organization", "name": "Jamaica Crime Stats", "url": f"{SITE_URL}/"},
                "isAccessibleForFree": True,
                "distribution": [
                    {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{SITE_URL}/data/divisions.csv"},
                    {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{SITE_URL}/data/rates.csv"},
                    {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{SITE_URL}/data/murders.csv"},
                ],
            },
        ],
    }
    html = html.replace("<!--head-->", head(title, desc, "/", "", "/media/home.png", image_version=data.meta["period_end"], jsonld=jsonld))
    html = html.replace("<!--icons-->", icons(""))
    html = html.replace("<!--divisions-->", areas(data))
    html = html.replace('<div class="rates" data-draw="rates"></div>', f'<div class="rates" data-draw="rates">{rate_rows(data)}</div>')
    html = html.replace("<!--options-->", "".join(f'<option value="{slug(n)}">{escape(n)}</option>' for n in sorted(data.names)))
    html = html.replace("<!--header-->", partial("header", "")).replace("<!--footer-->", partial("footer", ""))

    hist, c = data.history(), data.meta["murder_conflict"]
    diffs = [data.pair(n, "total")[0] - data.pair(n, "total")[1] for n in data.names]
    counts = {"fewer": sum(d < 0 for d in diffs), "more": sum(d > 0 for d in diffs), "same": diffs.count(0)}

    def cell(a):
        now, was = data.pair(ALL, a["data-c"])
        if a["data-f"] == "dir":
            if now == was:
                return "unchanged"
            p = percent(now, was)
            word = "down" if now < was else "up"
            return f"{word} {abs(p):.1f}%" if p is not None else word
        return num(now if a["data-f"] == "curr" else was)

    simple = {
        "prev": lambda a: data.prev, "curr": lambda a: data.curr, "period": lambda a: data.period,
        "end": lambda a: day(data.meta["period_end"]), "checked": lambda a: day(data.meta["checked"], True),
        "count": lambda a: len(data.names), "crimename": lambda a: LABELS["total"], "cell": cell,
        "sum": lambda a: counts[a["data-f"]], "hist": lambda a: hist[a["data-f"]],
    }

    def fill(m):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', m[1]))
        f = simple.get(a["data-draw"])
        return f"{m[1]}{f(a)}{m[4]}" if f else m[0]

    html = re.sub(r'(<(\w+)\b[^>]*\bdata-draw="[\w]+"[^>]*>)([^<]*)(</\2>)', fill, html)

    def card(m):
        now, was = data.pair(ALL, m[2])
        out = m[0].replace('<b data-draw="kpi">—</b>', f'<b data-draw="kpi">{num(now)}</b>')
        return out.replace('<small data-draw="kchg">—</small>',
                           f'<small data-draw="kchg"><span{tone(now - was)}>{signed(percent(now, was))}</span> from <span>{num(was)}</span></small>')

    html = re.sub(r'(<button[^>]*data-crime="(\w+)".*?</button>)', card, html, flags=re.S)
    if c:
        note = (f"The police page gives two figures for murders in {c['year']}: {num(c['table'])} in its table and "
                f"{num(c['chart'])} in its chart. This page uses the table.")
        html = html.replace('<div data-draw="conflictbox" hidden>', '<div data-draw="conflictbox">')
        html = html.replace('<dd data-draw="conflict"></dd>', f'<dd data-draw="conflict">{note}</dd>')
    stale = stale_note(data)
    if stale:
        html = html.replace('<div data-draw="stalebox" hidden>', '<div data-draw="stalebox">')
        html = html.replace('<dd data-draw="stale"></dd>', f'<dd data-draw="stale">{escape(stale)}</dd>')
    return html


def summary(data, name):
    """Plain sentences about one division."""
    total, before = data.pair(name, "total")
    out = [f"Police recorded <b>{num(total)}</b> serious crimes in the {escape(name)} division from {data.period}, "
           f"{compared(total, before, data.prev)}."]
    now, was = data.pair(name, "murder")
    out.append(f"Murders {'rose' if now > was else 'fell'} from {was} to {now}." if now != was
               else f"There were {now or 'no'} murders in both periods." if now != 1 else "There was 1 murder in each period.")
    moves = {c: data.pair(name, c)[0] - data.pair(name, c)[1] for c in CRIMES}

    def biggest(sign, word):
        best = max(sign * d for d in moves.values())
        if best <= 0:
            return None
        who = [c for c, d in moves.items() if sign * d == best]
        if who == ["murder"]:
            return f"That was the biggest {word} in number of any serious crime."
        if len(who) == 1:
            now, was = data.pair(name, who[0])
            return f"The biggest {word} in number was in {CRIMES[who[0]][1]}, from {was} to {now}."
        return f"The biggest {word}s in number were in " + join(
            [f"{CRIMES[c][1]} ({data.pair(name, c)[1]} to {data.pair(name, c)[0]})" for c in who]) + "."

    return " ".join(out + [s for s in sorted(filter(None, (biggest(1, "rise"), biggest(-1, "fall"))), key=lambda s: not s.startswith("That"))])


def family(data, name):
    """Divisions that share a parish name, such as St. Catherine North and South."""
    stem = re.sub(r" (North|South|East|West|Central|Eastern|Western)$", "", name)
    return stem, [n for n in data.names if n != stem and n.startswith(stem + " ")]


def division(data, name):
    base, path = "../../", f"/divisions/{slug(name)}/"
    total, before = data.pair(name, "total")
    murders = data.pair(name, "murder")
    n = escape(name)
    title = f"{name} Crime Statistics {data.curr}: Murders, Shootings, Robberies"
    desc = (f"{name} division, {data.period}: serious crimes went from {num(before)} to {num(total)} and murders from "
            f"{murders[1]} to {murders[0]}, compared with the same period of {data.prev}.")

    order = [*CRIMES, "injured"]
    top = max(max(data.pair(name, c)) for c in order) or 1
    bars, rows = "", ""
    for c in order:
        now, was = data.pair(name, c)
        bars += (f'<div><dt>{LABELS[c]}</dt>'
                 f'<dd><i class="jc-old" style="width:{82 * was / top:.1f}%"></i>{num(was)}</dd>'
                 f'<dd><i class="jc-new" style="width:{82 * now / top:.1f}%"></i>{num(now)}</dd></div>')
    for c in ["total", *order]:
        now, was = data.pair(name, c)
        d = now - was
        rows += (f"<tr><th scope=\"row\">{LABELS[c]}</th><td>{num(was)}</td><td>{num(now)}</td>"
                 f"<td{tone(d)}>{'+' if d > 0 else '−' if d < 0 else ''}{num(abs(d))}</td>"
                 f"<td{tone(d)}>{signed(percent(now, was))}</td><td>{data.rank(name, c)}</td></tr>")

    stem, kin = family(data, name)
    together = ""
    if len(kin) > 1:
        now, was = (sum(data.pair(k, "total")[i] for k in kin) for i in (0, 1))
        m_now, m_was = (sum(data.pair(k, "murder")[i] for k in kin) for i in (0, 1))
        others = join([f'<a href="{base}divisions/{slug(k)}/">{escape(k)}</a>' for k in kin if k != name])
        together = f"""
<section aria-labelledby="kin">
  <h2 class="jc-h2" id="kin">All {escape(stem)} divisions together</h2>
  <p class="jc-sub">The police list {len(kin)} {escape(stem)} divisions; see also {others}. Together they recorded {num(now)} serious crimes, {compared(now, was, data.prev)}. Murders went from {m_was} to {m_now}.</p>
</section>
"""
    move = "" if total == before else f" ({signed(percent(total, before))} on {data.prev})" if before else ""
    plain_summary = (
        f"{name}: {num(total)} serious crimes from {data.period}{move}. "
        f"Murders: {murders[0]}, against {murders[1]} in the same period of {data.prev}. {SITE_URL}{path}"
    )
    share = "https://wa.me/?text=" + quote(plain_summary)
    jsonld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "All Jamaica", "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": name, "item": f"{SITE_URL}{path}"},
        ],
    }
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0c3527">
{head(title, desc, path, base, f"/media/divisions/{slug(name)}.png", f"{name} serious crime figures", image_version=data.meta["period_end"], jsonld=jsonld)}
{icons(base)}
<link rel="stylesheet" href="{base}style.css">
<script src="{base}copy.js" defer></script>
</head>
<body>
{partial("header", base)}
<main id="main">
<header class="hero small"><div class="wrap"><div class="hero-text">
  <p class="jc-crumb"><a href="{base}">All Jamaica</a> › {n}</p>
  <h1>{n} crime statistics, {data.curr} against {data.prev}</h1>
  <p class="hero-lead">{summary(data, name)}</p>
  <p class="share"><a class="wa" href="{escape(share)}" target="_blank" rel="noopener">Share on WhatsApp</a><button type="button" class="get copy-link" data-copy="{escape(plain_summary)}">Copy summary</button><a class="get" href="{base}media/divisions/{slug(name)}.png" download="{slug(name)}-crime-figures.png">Download as an image</a></p>
  <p class="source">Source: <a href="{data.meta['source']}">Jamaica Constabulary Force</a>. Figures can change as investigations continue.</p>
</div></div></header>
<div class="wrap jc">
<div class="jc-two">
<section class="jc-card" aria-labelledby="table">
  <div>
    <h2 class="jc-h2" id="table">{n} by type of crime</h2>
    <p class="jc-sub">{data.period}, against the same period of {data.prev}. Rank 1 is the division with the most out of {len(data.names)}. Percentages swing widely where counts are small.</p>
  </div>
  <div class="jc-scroll"><table class="jc-t jc-div"><thead><tr><th scope="col">Crime</th><th scope="col">{data.prev}</th><th scope="col">{data.curr}</th><th scope="col">Change</th><th scope="col">%</th><th scope="col">Rank</th></tr></thead><tbody>{rows}</tbody></table></div>
  <p class="jc-sub">“People injured” counts shooting victims and isn’t part of the serious crimes total. These are counts, so divisions with more residents will usually rank higher.</p>
</section>
<section class="jc-card" aria-labelledby="chart">
  <h2 class="jc-h2" id="chart">Side by side</h2>
  <span class="jc-key"><span><i class="jc-old"></i>{data.prev}</span><span><i class="jc-new"></i>{data.curr}</span></span>
  <dl class="jc-bars">{bars}</dl>
</section>
</div>{rate_section(data, name)}{together}
<section aria-labelledby="more">
  <h2 class="jc-h2" id="more">Other divisions</h2>
  {links(data.names, base, name)}
  <p class="jc-sub" style="margin-top:14px"><a href="{base}">Compare all divisions on the interactive page</a></p>
</section>
</div>
</main>
{partial("footer", base)}
</body>
</html>
"""


def media_page(data, made):
    base, kit = "../", "jamaica-crime-stats-media-kit.zip"
    now, was = data.pair(ALL, "total")
    m_now, m_was = data.pair(ALL, "murder")
    cards = ""
    for name, title, sub, _ in made:
        link = f"{SITE_URL}/media/{name}.png"
        code = f'<a href="{SITE_URL}"><img src="{link}" alt="{title}" style="max-width:100%"></a>'
        cards += f"""<figure id="{name}">
  <img src="{name}.png" width="1600" height="900" style="max-width:100%;height:auto" loading="lazy" alt="{escape(title)}. {escape(sub)}">
  <figcaption><h3>{escape(title)}</h3>
  <p class="acts"><a href="{name}.png" download>Download PNG</a><a href="{name}.svg" download>SVG</a><button type="button" data-copy="{escape(code)}">Copy embed code</button></p></figcaption>
</figure>
"""
    marks = "".join(f"""<figure class="{'dark' if n == 'logo-on-dark' else ''}"><img src="{n}.png" alt="{label}" loading="lazy"><figcaption>{label}
  <span class="acts"><a href="{n}.png" download>PNG</a><a href="{n}.svg" download>SVG</a></span></figcaption></figure>"""
                    for n, label in (("logo-on-light", "Logo for light backgrounds"), ("logo-on-dark", "Logo for dark backgrounds"), ("logo-mark", "Icon")))
    each = "".join(f'<li><a href="divisions/{slug(n)}.png" download="{slug(n)}-crime-figures.png">'
                   f'<img src="divisions/{slug(n)}.png" width="1200" height="630" style="max-width:100%;height:auto" loading="lazy" alt="{escape(n)} serious crime figures"><span>{escape(n)}</span></a></li>' for n in sorted(data.names))
    credit = "Source: Jamaica Constabulary Force, via jamaicacrimestats.com"
    about = ("Jamaica Crime Stats (jamaicacrimestats.com) is a free, independent website that makes the Jamaica Constabulary Force’s "
             "published crime figures easy to explore, compare and share. It covers all 19 police divisions and checks for new figures every week.")
    jsonld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": "Media kit", "item": f"{SITE_URL}/media/"},
        ],
    }
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0c3527">
{head("Media Kit: Jamaica Crime Charts, Data and Logos", "Free charts, division images, data and logos for reporters, researchers and community groups. Redrawn when new police figures are published.", "/media/", base, "/media/home.png", image_version=data.meta["period_end"], jsonld=jsonld)}
{icons(base)}
<link rel="stylesheet" href="{base}style.css">
<script src="{base}copy.js" defer></script>
</head>
<body>
{partial("header", base)}
<main id="main">
<header class="hero small"><div class="wrap"><div class="hero-text">
  <p class="jc-crumb"><a href="{base}">Home</a> › Media kit</p>
  <h1>Charts and data for your story</h1>
  <p class="hero-lead">Free for news, research and community work. Everything here is redrawn when new police figures come out. The current figures cover {data.period}.</p>
  <p class="share"><a class="wa" href="{kit}" download>Download everything (ZIP)</a></p>
</div></div></header>
<div class="wrap jc">
<section aria-labelledby="facts">
  <h2 class="big" id="facts">Quick facts</h2>
  <ul class="facts">
    <li>Police recorded <b>{num(now)}</b> serious crimes in Jamaica from {data.period}, {compared(now, was, data.prev)}.</li>
    <li>Murders went from <b>{num(m_was)}</b> to <b>{num(m_now)}</b>.</li>
    <li>These are crimes recorded by police for the year so far. They don’t show what caused a change.</li>
  </ul>
</section>
<section aria-labelledby="charts">
  <h2 class="big" id="charts">Charts</h2>
  <p class="lead">Download a copy to keep this week’s figures. Embedded charts update by themselves.</p>
  <div class="kit">{cards}</div>
</section>
<section aria-labelledby="cards">
  <h2 class="big" id="cards">One image for each division</h2>
  <p class="lead">Sized for social media and WhatsApp. Tap one to download it.</p>
  <ul class="kit-divs">{each}</ul>
</section>
<section aria-labelledby="data">
  <h2 class="big" id="data">Data</h2>
  <p class="downloads"><a href="{base}data/divisions.csv" download>Division figures (CSV)</a><a href="{base}data/rates.csv" download>Rates per 100,000 (CSV)</a><a href="{base}data/murders.csv" download>Murders by year (CSV)</a><a href="{base}data/trends.csv" download>Weekly snapshots (CSV)</a></p>
</section>
<section aria-labelledby="credit">
  <h2 class="big" id="credit">How to credit us</h2>
  <div class="copybox"><p>{credit}</p><button type="button" data-copy="{credit}">Copy credit</button></div>
  <p class="lead">For charts that show rates, also credit STATIN’s 2022 census. Please don’t crop out the source or change the figures.</p>
  <h3 class="jc-h2">About the site, in two sentences</h3>
  <div class="copybox"><p>{about}</p><button type="button" data-copy="{about}">Copy text</button></div>
</section>
<section aria-labelledby="logos">
  <h2 class="big" id="logos">Logos</h2>
  <div class="logos">{marks}</div>
</section>
<section aria-labelledby="ask">
  <h2 class="big" id="ask">Need something else?</h2>
  <p class="lead">For another chart, a different size or a question about the figures, email <a href="mailto:hi@jamaicacrimestats.com?subject=Media%20request">hi@jamaicacrimestats.com</a>.</p>
</section>
</div>
</main>
{partial("footer", base)}
</body>
</html>
"""


def not_found(data):
    base = "/"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0c3527">
{head("Page not found — Jamaica Crime Stats", "That page could not be found. Browse Jamaica's crime statistics by police division.", None, base, "/media/home.png", image_version=data.meta["period_end"], robots="noindex")}
{icons(base)}
<link rel="stylesheet" href="{base}style.css">
</head>
<body>
{partial("header", base)}
<main id="main">
<header class="hero small"><div class="wrap"><div class="hero-text">
  <h1>Page not found</h1>
  <p class="hero-lead">That link may be old or mistyped. You can head back to the home page or choose a police division below.</p>
  <p class="share"><a class="wa" href="{base}">Back to all Jamaica</a></p>
</div></div></header>
<div class="wrap jc">
<section aria-labelledby="divisions-list">
  <h2 class="jc-h2" id="divisions-list">Police divisions</h2>
  {links(data.names, base)}
</section>
</div>
</main>
{partial("footer", base)}
</body>
</html>
"""


def write_trends(data_dir, out):
    """Combine saved weekly history CSV snapshots into one tidy trends.csv file."""
    history_dir = Path(data_dir) / "history"
    files = sorted(history_dir.glob("*.csv")) if history_dir.exists() else []
    order = ["murder", "shooting", "injured", "rape", "robbery", "breakin", "total"]
    with open(Path(out) / "data" / "trends.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["period_end", "division", *order])
        for snap in files:
            m = re.match(r"(\d{4}-\d{2}-\d{2})\.csv$", snap.name)
            if not m:
                continue
            period_end, year = m[1], m[1][:4]
            with open(snap, encoding="utf-8") as sf:
                for row in csv.DictReader(sf):
                    w.writerow([period_end, row["division"], *(row[f"{c}_{year}"] for c in order)])


def stamp(out):
    """Add a short code to each style and script address, so browsers fetch the new file whenever it changes."""
    codes = {n: hashlib.sha256((out / n).read_bytes()).hexdigest()[:8] for n in ("style.css", "app.js", "copy.js", "track.js")}
    for page in out.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        for name, code in codes.items():
            html = re.sub(rf'((?:href|src)="(?:(?:\.\./)*|/){re.escape(name)})"', rf'\1?v={code}"', html)
        page.write_text(html, encoding="utf-8")


def build(data_dir=ROOT / "site" / "data", out=ROOT / "_site"):
    out, source = Path(out), ROOT / "site"
    template = (source / "index.html").read_text(encoding="utf-8")
    data = Data(data_dir)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(source, out, ignore=shutil.ignore_patterns("_*.html"))
    if Path(data_dir).resolve() != (source / "data").resolve():
        shutil.rmtree(out / "data")
        shutil.copytree(data_dir, out / "data")
    with open(out / "data" / "rates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["area", "population_2022", "crime", f"count_{data.prev}", f"count_{data.curr}", f"rate_{data.prev}", f"rate_{data.curr}"])
        people = {a["area"]: a["people"] for a in data.areas}
        people["Jamaica"] = sum(people.values())
        for crime in ["total", *CRIMES]:
            was = {n: (r, c) for n, r, c in data.rates(crime, 1)}
            for n, r, c in data.rates(crime):
                w.writerow([n, people[n], crime, was[n][1], c, f"{was[n][0]:.1f}", f"{r:.1f}"])
    write_trends(data_dir, out)
    (out / "index.html").write_text(home(data, template), encoding="utf-8")
    paths = ["/"]
    for name in data.names:
        folder = out / "divisions" / slug(name)
        folder.mkdir(parents=True)
        (folder / "index.html").write_text(division(data, name), encoding="utf-8")
        paths.append(f"/divisions/{slug(name)}/")
    made = media.write(data, out, CRIMES, compared, slug)
    (out / "media" / "index.html").write_text(media_page(data, made), encoding="utf-8")
    paths.append("/media/")
    (out / "404.html").write_text(not_found(data), encoding="utf-8")
    urls = "".join(f"  <url><loc>{SITE_URL}{p}</loc><lastmod>{data.meta['checked']}</lastmod></url>\n" for p in paths)
    (out / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    stamp(out)
    return paths


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default=ROOT / "site" / "data")
    ap.add_argument("--out", default=ROOT / "_site")
    a = ap.parse_args()
    print(f"Built {len(build(a.data, a.out))} pages.")
