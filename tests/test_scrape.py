import csv
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import scrape  # noqa: E402

PAGE = (ROOT / "tests" / "fixtures" / "page.html").read_text(encoding="utf-8")


class ScrapeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def go(self, page=PAGE, **kw):
        return scrape.run(page, self.out, today=dt.date(2026, 12, 23), **kw)

    def rows(self, name):
        with open(self.out / name, encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_reads_the_page(self):
        meta = self.go()
        self.assertEqual((meta["period_start"], meta["period_end"]), ("2026-01-01", "2026-12-19"))
        self.assertEqual((meta["prev_year"], meta["curr_year"]), (2025, 2026))
        self.assertEqual(meta["murder_conflict"], {"year": 2025, "table": 675, "chart": 673})
        rows = self.rows("divisions.csv")
        self.assertEqual(len(rows), 19)
        self.assertEqual(sum(int(r["total_curr"]) for r in rows), 2732)
        self.assertEqual(sum(int(r["murder_prev"]) for r in rows), 652)
        self.assertEqual(len(self.rows("murders.csv")), 64)
        self.assertEqual(self.rows("history/2026-12-19.csv")[0]["murder_2026"], "29")

    def test_new_year(self):
        self.go()
        page = PAGE.replace("December 19, 2026", "January 9, 2027").replace("period for 2025", "period for 2026")
        for a, b in ((" 2026\"", " 2027\""), (" 2025\"", " 2026\""), (" 2025`", " 2026`")):
            page = page.replace(a, b)
        meta = self.go(page)
        self.assertEqual((meta["prev_year"], meta["curr_year"], meta["period_end"]), (2026, 2027, "2027-01-09"))

    def test_bad_sum_writes_nothing(self):
        page = PAGE.replace('["Westmoreland",39,', '["Westmoreland",40,')
        with self.assertRaisesRegex(scrape.PageError, "murder_prev"):
            self.go(page)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertTrue(self.go(page, allow_mismatch=True)["warnings"])

    def test_missing_pieces_fail(self):
        for a, b in (("Serious Crimes Report", "Report"), ('"Division"', '"Area"'), ('"Rape 2026"', '"Other 2026"'),
                     ('"YEAR"', '"Y"'), ("visualizer-5842", "gone-5842")):
            with self.subTest(a), self.assertRaises(scrape.PageError):
                self.go(PAGE.replace(a, b).replace('"Year"', '"Y"') if a == '"YEAR"' else PAGE.replace(a, b))

    def test_older_report_fails(self):
        self.go()
        with self.assertRaisesRegex(scrape.PageError, "before the saved one"):
            self.go(PAGE.replace("December 19", "December 12"))

    def test_cross_year_and_bad_range(self):
        start, end = scrape.period("Serious Crimes Report for December 28, 2026 to January 3, 2027")
        self.assertEqual((start, end), (dt.date(2026, 12, 28), dt.date(2027, 1, 3)))
        with self.assertRaisesRegex(scrape.PageError, "after its end date"):
            scrape.period("Serious Crimes Report for December 28 to January 3, 2027")


if __name__ == "__main__":
    unittest.main()
