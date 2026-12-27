"""Charts, division cards and logos for the media kit, as SVG.

build.py writes the SVG files and the media page. `python media.py` then turns them into
PNG files and makes the zip. That step needs Playwright and Chrome; nothing else here does.
"""
import base64
import re
import zipfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INK, MUTED, GREEN, GOLD, UP, DOWN, OLD = "#14241c", "#53655b", "#0c3527", "#f5bd2b", "#c8502a", "#23794c", "#a9b8ae"
PALE, SITE = "#b9cdc1", "jamaicacrimestats.com"
WORDS = ["none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
SOURCE = "Jamaica Constabulary Force"
BARS = '<path d="M3 13V8h2.6v5zm3.7 0V3h2.6v10zm3.7 0V6H13v7z" fill="#f5bd2b"/>'


def font_css():
    def face(name, file):
        data = base64.b64encode((ROOT / "site" / "fonts" / f"{file}.woff2").read_bytes()).decode()
        return f"@font-face{{font-family:{name};src:url(data:font/woff2;base64,{data}) format('woff2');font-weight:200 800}}"
    return face("Bricolage", "bricolage") + face("Atkinson", "atkinson")


def word(n):
    return WORDS[n] if n < len(WORDS) else str(n)


def text(x, y, s, size=25, fill=INK, anchor="start", weight=400, face="Atkinson"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" font-family="{face},system-ui,sans-serif">{escape(str(s))}</text>')


def rect(x, y, w, h, fill, r=3):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 1):.1f}" height="{h}" rx="{r}" fill="{fill}"/>'


def svg(w, h, body, label, background="#fff"):
    fill = f'<rect width="{w}" height="{h}" fill="{background}"/>' if background else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{escape(label)}">{fill}{body}</svg>')


def chart(title, sub, body, source=SOURCE):
    size = min(54, int(1472 / (len(title) * 0.5)))
    top = text(64, 92, title, size, weight=700, face="Bricolage") + text(64, 138, sub, 28, MUTED)
    foot = rect(0, 838, 1600, 62, GREEN, 0) + text(64, 878, f"Source: {source}", 24, "#dce8df") + text(1536, 878, SITE, 24, GOLD, "end", 700)
    return svg(1600, 900, top + body + foot, f"{title}. {sub}")


def sign(n):
    return f"{'+' if n > 0 else '−' if n < 0 else ''}{abs(n)}"


def change_chart(d, crime):
    rows = []
    for n in d.names:
        now, was = d.pair(n, crime)
        rows.append((now - was, n, now, was))
    rows.sort(key=lambda r: (-r[0], r[1]))
    low, high = min(0, min(r[0] for r in rows)), max(0, max(r[0] for r in rows))
    left, right = (430 if low else 330), 1330
    k = (right - left) / ((high - low) or 1)
    zero, step, out = left - low * k, 650 / len(rows), ""
    for i, (c, n, now, was) in enumerate(rows):
        y = 172 + step * i
        out += text(64, y + 25, n, 25, weight=700 if c > 0 else 400)
        out += rect(zero if c >= 0 else zero + c * k, y + 5, abs(c) * k, 24, UP if c > 0 else DOWN if c < 0 else OLD)
        out += text(zero + c * k + (10 if c >= 0 else -10), y + 25, sign(c), 25, anchor="start" if c >= 0 else "end", weight=700)
        out += text(1536, y + 25, f"{was} to {now}", 25, MUTED, "end")
    return out, sum(r[0] > 0 for r in rows), sum(r[0] < 0 for r in rows)


def history_chart(d):
    years = [m for m in d.murders if m[0] < d.curr]
    now, first, last = d.pair("All divisions", "murder")[0], years[0], years[-1]
    peak = max(years, key=lambda m: m[1])
    top = max(peak[1], now) * 1.07

    def x(y):
        return 130 + (y - first[0]) / (d.curr - first[0]) * 1370

    def y(n):
        return 790 - n / top * 580

    out = "".join(f'<line x1="130" x2="1500" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#dfe7e1" stroke-width="2"/>'
                  + text(112, y(v) + 9, f"{v:,}", 24, MUTED, "end") for v in range(0, int(top), 500))
    out += "".join(text(x(v), 824, v, 24, MUTED, "middle") for v in range(-(-first[0] // 10) * 10, d.curr - 2, 10))
    out += (f'<polyline fill="none" stroke="{GREEN}" stroke-width="5" stroke-linejoin="round" points="'
            + " ".join(f"{x(a):.1f},{y(b):.1f}" for a, b in years) + '"/>')
    out += (f'<line x1="{x(last[0]):.1f}" y1="{y(last[1]):.1f}" x2="{x(d.curr):.1f}" y2="{y(now):.1f}" '
            f'stroke="{GREEN}" stroke-width="4" stroke-dasharray="7 6"/>')

    def dot(a, b, fill=GOLD):
        return f'<circle cx="{x(a):.1f}" cy="{y(b):.1f}" r="9" fill="{fill}" stroke="{GREEN}" stroke-width="4"/>'

    out += dot(*first) + text(x(first[0]), y(first[1]) - 22, f"{first[1]} in {first[0]}", 26, weight=700)
    out += dot(*peak) + text(x(peak[0]), y(peak[1]) - 22, f"{peak[1]:,} in {peak[0]}", 26, anchor="middle", weight=700)
    out += dot(*last) + text(x(last[0]) - 20, y(last[1]) + 6, f"{last[1]:,} in {last[0]}", 26, anchor="end", weight=700)
    below = now > last[1] * 0.25 and y(now) + 42 < 780
    out += dot(d.curr, now, "#fff") + text(x(d.curr) + (-14 if below else 40), y(now) + (42 if below else -24), f"{now:,} in {d.curr} so far", 26, anchor="end", weight=700)
    if d.curr - last[0] > 1:
        mx, my = (x(last[0]) + x(d.curr)) / 2, (y(last[1]) + y(now)) / 2
        out += text(mx, my - 18, f"No {last[0] + 1} full-year total yet", 22, MUTED, anchor="middle")
    return out


def rate_chart(d, crime):
    rows = d.rates(crime)
    most, top, out = max(c for n, _, c in rows if n != "Jamaica") or 1, rows[0][1] or 1, ""
    label = "Serious crimes" if crime == "total" else "Murders"
    out += text(360, 196, f"{label} recorded", 28, weight=700) + text(980, 196, f"{label} per 100,000 people", 28, weight=700)
    for i, (n, r, c) in enumerate(rows):
        y, isle = 212 + 43.5 * i, n == "Jamaica"
        colour, ink, weight = (UP, UP, 700) if isle else (GREEN, INK, 400)
        out += text(64, y + 29, n, 25, ink, weight=weight)
        out += text(360, y + 29, f"{c:,} in total", 25, UP, weight=700) if isle else (
            rect(360, y + 7, c / most * 460, 29, colour) + text(360 + c / most * 460 + 12, y + 30, f"{c:,}", 25, weight=700))
        out += rect(980, y + 7, r / top * 460, 29, colour) + text(980 + r / top * 460 + 12, y + 30, f"{r:.1f}", 25, ink, weight=700)
    return out


def crime_bars(d, name, crimes):
    out = rect(64, 176, 26, 26, OLD) + text(102, 198, d.prev, 26, MUTED) + rect(190, 176, 26, 26, GREEN) + text(228, 198, d.curr, 26, MUTED)
    top = max(max(d.pair(name, c)) for c in crimes) or 1
    for i, (c, (_, plural)) in enumerate(crimes.items()):
        (now, was), y = d.pair(name, c), 226 + 120 * i
        out += text(64, y + 56, plural[0].upper() + plural[1:], 32, weight=700)
        for v, dy, fill, ink, w in ((was, 8, OLD, MUTED, 400), (now, 52, GREEN, INK, 700)):
            out += rect(270, y + dy, v / top * 960, 38, fill) + text(270 + v / top * 960 + 14, y + dy + 29, f"{v:,}", 28, ink, weight=w)
        out += text(1536, y + 62, d.signed(now, was), 38, DOWN if now < was else UP if now > was else MUTED, "end", 700)
    return out


def charts(d, crimes):
    """[(file name, title, description, svg)]"""
    per = f"{d.period}, against the same period of {d.prev}"
    now, was = d.pair("All divisions", "total")
    out = []

    def add(name, title, sub, body, source=SOURCE):
        out.append((name, title, sub, chart(title, sub, body, source)))

    add("serious-crimes-by-type", f"Serious crimes in Jamaica: {was:,} {'down' if now < was else 'up'} to {now:,}" if now != was
        else f"Serious crimes in Jamaica: unchanged at {now:,}", per, crime_bars(d, "All divisions", crimes))
    add("murders-since-1962", "Murders in Jamaica each year since 1962", f"{d.curr} covers {d.period.rsplit(',', 1)[0]}, not a full year", history_chart(d))
    for crime, name, plural in (("murder", "murders-by-division", "Murders"), ("breakin", "break-ins-by-division", "Break-ins")):
        body, up, down = change_chart(d, crime)
        down, up = (word(down), word(up)) if max(down, up) < 10 else (down, up)
        add(name, f"{plural} fell in {down} police divisions and rose in {up}", f"Change in {plural.lower()}, {per}", body)
    both = f"{SOURCE}; STATIN 2022 census"
    add("serious-crime-rates", "Serious crime by area, allowing for population", f"{d.period}. Kingston & St. Andrew are combined.", rate_chart(d, "total"), both)
    add("murder-rates", "Murders by area, allowing for population", f"{d.period}. Kingston & St. Andrew are combined.", rate_chart(d, "murder"), both)
    return out


def parishes():
    page = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    return re.findall(r'data-parish="([^"]+)"[^>]*><path d="([^"]+)"', page)


def card(d, name, crimes, compared):
    """1200 x 630 share image for one division."""
    now, was = d.pair(name, "total")
    size = 84 if len(name) < 15 else 68
    shapes = "".join(f'<path d="{p}" fill="{GOLD if name == n or name.startswith(n + " ") else "#2b5e4b"}" stroke="{GREEN}" stroke-width="2"/>' for n, p in parishes())
    body = f'<g transform="translate(618 132) scale(.66)">{shapes}</g>'
    body += text(60, 118, name, size, "#f3f7ef", weight=700, face="Bricolage")
    body += text(60, 262, f"{now:,}", 128, GOLD, weight=700, face="Bricolage")
    body += text(62, 312, "serious crimes", 34, "#f3f7ef", weight=600) + text(62, 354, compared, 28, PALE)
    for i, (c, (_, plural)) in enumerate(crimes.items()):
        x, (a, b) = 60 + 220 * i, d.pair(name, c)
        body += f'<line x1="{x}" x2="{x + 190}" y1="404" y2="404" stroke="#3f7460" stroke-width="2"/>'
        body += text(x, 440, plural[0].upper() + plural[1:], 25, PALE) + text(x, 498, a, 52, "#f3f7ef", weight=700, face="Bricolage")
        body += text(x, 532, f"{b} in {d.prev}", 23, PALE)
    body += text(60, 592, f"{d.period.rsplit(',', 1)[0]} of each year. Source: JCF", 24, PALE) + text(1140, 592, SITE, 26, GOLD, "end", 700)
    return svg(1200, 630, body, f"{name}: {now:,} serious crimes, {compared}", GREEN)


def home_card(d, compared):
    """1200 x 630 share image for the home page, with live island-wide figures."""
    now, was = d.pair("All divisions", "total")
    m_now, m_was = d.pair("All divisions", "murder")
    shapes = "".join(f'<path d="{p}" fill="#2b5e4b" stroke="{GREEN}" stroke-width="2"/>' for _, p in parishes())
    body = f'<g transform="translate(612 150) scale(.68)">{shapes}</g>'
    body += text(60, 108, "Jamaica crime statistics", 68, "#f3f7ef", weight=700, face="Bricolage")
    body += text(60, 260, f"{now:,}", 130, GOLD, weight=700, face="Bricolage")
    body += text(62, 314, "serious crimes", 34, "#f3f7ef", weight=600)
    body += text(62, 358, compared, 28, PALE)
    body += f'<line x1="60" x2="540" y1="406" y2="406" stroke="#3f7460" stroke-width="2"/>'
    body += text(60, 448, "Murders", 26, PALE)
    body += text(60, 506, f"{m_now:,}", 56, "#f3f7ef", weight=700, face="Bricolage")
    body += text(240, 498, f"from {m_was:,} in {d.prev}", 26, PALE)
    body += text(60, 592, f"{d.period}. Source: JCF", 24, PALE) + text(1140, 592, SITE, 26, GOLD, "end", 700)
    return svg(1200, 630, body, f"Jamaica crime statistics: {now:,} serious crimes, {compared}", GREEN)


def logos():
    mark = f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="{GREEN}"/>{BARS}</svg>'

    def wide(ink, background):
        body = (f'<g transform="translate(40 40) scale(10)"><rect width="16" height="16" rx="3" fill="{GREEN}"/>{BARS}</g>'
                + text(236, 144, "Jamaica Crime Stats", 86, ink, weight=700, face="Bricolage"))
        return svg(1130, 240, body, "Jamaica Crime Stats", background)

    return {"logo-mark": mark, "logo-on-light": wide(INK, None), "logo-on-dark": wide("#f3f7ef", GREEN)}


def write(d, out, crimes, compared, slug):
    """Write every SVG. Returns the charts for the media page."""
    folder = Path(out) / "media"
    (folder / "divisions").mkdir(parents=True, exist_ok=True)
    made = charts(d, crimes)
    for name, _, _, s in made:
        (folder / f"{name}.svg").write_text(s, encoding="utf-8")
    for name, s in logos().items():
        (folder / f"{name}.svg").write_text(s, encoding="utf-8")
    all_now, all_was = d.pair("All divisions", "total")
    all_line = f"the same as in that period of {d.prev}" if all_now == all_was else f"{'down' if all_now < all_was else 'up'} from {all_was:,} in the same period of {d.prev}"
    (folder / "home.svg").write_text(home_card(d, all_line), encoding="utf-8")
    for n in d.names:
        now, was = d.pair(n, "total")
        line = f"the same as in that period of {d.prev}" if now == was else f"{'down' if now < was else 'up'} from {was:,} in the same period of {d.prev}"
        (folder / "divisions" / f"{slug(n)}.svg").write_text(card(d, n, crimes, line), encoding="utf-8")
    return made


def make_png(out=ROOT / "_site"):
    from playwright.sync_api import sync_playwright
    folder = Path(out) / "media"
    files = sorted(folder.rglob("*.svg"))
    fonts = font_css()
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome")
        except Exception:
            browser = p.chromium.launch()
        page = browser.new_page()
        for f in files:
            s = f.read_text(encoding="utf-8")
            w, h = (int(v) for v in re.search(r'width="(\d+)" height="(\d+)"', s).groups())
            page.set_viewport_size({"width": w, "height": h})
            page.set_content(f'<!doctype html><html><head><style>{fonts}body{{margin:0;background:transparent}}</style></head><body>{s}</body></html>')
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(60)
            page.screenshot(path=str(f.with_suffix(".png")), omit_background=True)
        browser.close()
    note = ("Jamaica Crime Stats media kit\nhttps://www.jamaicacrimestats.com/media/\n\n"
            "Free to use with this credit: Source: Jamaica Constabulary Force, via jamaicacrimestats.com\n"
            "For charts of rates, also credit STATIN for the 2022 census population.\n\n"
            "Charts cover the year so far and are redrawn when new police figures are published.\n"
            "Questions: hi@jamaicacrimestats.com\n")
    with zipfile.ZipFile(folder / "jamaica-crime-stats-media-kit.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("READ ME.txt", note)
        for f in files:
            if f.name == "home.svg":
                z.write(f.with_suffix(".png"), "charts/home-overview.png")
                z.write(f, "charts/home-overview.svg")
                continue
            sub = "divisions" if f.parent.name == "divisions" else "logos" if f.name.startswith("logo") else "charts"
            z.write(f.with_suffix(".png"), f"{sub}/{f.stem}.png")
            if sub != "divisions":
                z.write(f, f"{sub}/{f.name}")
        for f in sorted((Path(out) / "data").glob("*.csv")):
            z.write(f, f"data/{f.name}")
    print(f"Made {len(files)} images and the zip.")


if __name__ == "__main__":
    make_png()
