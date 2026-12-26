import re
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
import scrape  # noqa: E402

PAGE = (ROOT / "tests" / "fixtures" / "page.html").read_text(encoding="utf-8")


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name)
        scrape.run(PAGE, root / "data")
        shutil.copy(ROOT / "site" / "data" / "population.csv", root / "data")
        cls.out = root / "out"
        cls.paths = build.build(root / "data", cls.out)

    def text(self, path):
        html = (self.out / path / "index.html").read_text(encoding="utf-8")
        return html, " ".join(re.sub(r"<[^>]+>", "", html).split())

    def test_home_has_figures(self):
        html, text = self.text("")
        self.assertIn("Police recorded 2,732 serious crimes across the island from January 1 to December 19, 2026, down 21.6% from 3,483", text)
        self.assertIn("<title>Jamaica Crime Statistics 2026: Murders and Crime by Division</title>", html)
        self.assertIn("The 675 in 2025 were the fewest since 1993", text)
        self.assertNotIn("<!--", html)

    def test_division_pages(self):
        self.assertEqual(len(self.paths), 21)
        html, text = self.text("divisions/st-james")
        self.assertIn("257 serious crimes in the St. James division", text)
        self.assertIn("up 8.9% from 236", text)
        self.assertIn("Murders rose from 53 to 59.", text)
        self.assertIn("break-ins, from 42 to 72", text)
        self.assertIn("St. Catherine divisions together", self.text("divisions/st-catherine-north")[1])

    def test_links_resolve_and_titles_differ(self):
        titles = set()
        for p in self.paths:
            html, _ = self.text(p.strip("/"))
            titles.add(re.search("<title>(.*?)</title>", html)[1])
            for href in re.findall(r'(?:href|src)="(?!https?:|data:|mailto:|tel:|#)([^"#?]+)', html):
                target = (self.out / p.strip("/") / href).resolve()
                if target.parts[-2:-1] in (('media',), ('divisions',)) and target.suffix in ('.png', '.zip'):
                    # media.py makes these from the SVG files after the build.
                    self.assertTrue(target.suffix == '.zip' or target.with_suffix('.svg').exists(), (p, href))
                    continue
                self.assertTrue((target / "index.html").exists() if target.is_dir() else target.exists(), (p, href))
        self.assertEqual(len(titles), 21)

    def test_contact_and_footer_on_every_page(self):
        for p in self.paths:
            html, _ = self.text(p.strip("/"))
            for part in ("mailto:hi@jamaicacrimestats.com", "https://jcf.gov.jm/", "https://jis.gov.jm/", "https://www.jdfweb.com/"):
                self.assertIn(part, html)
            self.assertNotIn("{base}", html)

    def test_map_parishes_cover_every_division(self):
        html, _ = self.text("")
        parishes = re.findall(r'data-parish="([^"]+)"', html)
        self.assertEqual(len(parishes), 14)
        data = build.Data(Path(self.tmp.name) / "data")
        for name in data.names:
            self.assertEqual(sum(name == p or name.startswith(p + " ") for p in parishes), 1, name)

    def test_rates(self):
        data = build.Data(Path(self.tmp.name) / "data")
        # STATIN prints a total of 2,774,538, one more than its own parish figures add up to.
        self.assertEqual(sum(a["people"] for a in data.areas), 2774537)
        rates = {n: (round(r, 1), c) for n, r, c in data.rates("murder")}
        self.assertEqual(rates["Jamaica"], (17.6, 487))
        self.assertEqual(rates["St. James"], (31.3, 59))
        self.assertEqual(rates["Kingston & St. Andrew"][1], 154)
        self.assertIn("both St. Catherine divisions together", self.text("divisions/st-catherine-north")[1])
        self.assertTrue((self.out / "data" / "rates.csv").exists())

    def test_media_kit(self):
        files = {f.stem for f in (self.out / "media").glob("*.svg")}
        self.assertEqual(len(files), 9)
        self.assertEqual(len(list((self.out / "media" / "divisions").glob("*.svg"))), 19)
        for f in (self.out / "media").rglob("*.svg"):
            ET.parse(f)
        self.assertIn("Murders fell in 15 police divisions and rose in 3", self.text("media")[1])
        self.assertIn("/media/divisions/st-james.png", self.text("divisions/st-james")[0])

    def test_styles_and_scripts_are_stamped(self):
        for p in self.paths:
            html, _ = self.text(p.strip("/"))
            self.assertRegex(html, r'style\.css\?v=[0-9a-f]{8}"')
            self.assertNotRegex(html, r'(style\.css|app\.js|copy\.js|track\.js|d3\.min\.js)"')

    def test_visitor_counts_on_every_page(self):
        for p in self.paths:
            html, _ = self.text(p.strip("/"))
            self.assertEqual(html.count(build.ANALYTICS), 1, p)
            self.assertIn("track.js", html)
            self.assertIn("#privacy", html)

    def test_sitemap(self):
        locs = [e.text for e in ET.parse(self.out / "sitemap.xml").iter() if e.tag.endswith("loc")]
        self.assertEqual(locs, [build.SITE_URL + p for p in self.paths])

    def test_nothing_last_year(self):
        self.assertIsNone(build.percent(2, 0))
        self.assertEqual(build.percent(11, 16), -31.3)
        self.assertEqual(build.compared(2, 0, 2026), "up from 0 in the same period of 2026")


if __name__ == "__main__":
    unittest.main()
