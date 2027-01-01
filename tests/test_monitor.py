"""Verify extraction, history and update/recovery behavior with small report fixtures."""

import json
from pathlib import Path
import tempfile
import unittest

import pymupdf

from nj_pfo_education.monitor import build_pages
from nj_pfo_education.monitor_history import build_history
from nj_pfo_education.monitor_sources import (
    CATEGORIES, HISTORICAL_REPORTS, HUB, OLDER_INDEX, discover_reports, extract_report, fiscal_year,
)
from nj_pfo_education.monitor_store import connect, refresh


def source(year):
    short = f"{year % 100:02}{(year + 1) % 100:02}"
    return f"https://www.nj.gov/education/budget/ufb/{short}/reports/21/UFB{short[2:]}_4255.pdf"


def report(year, current_transport, *, first_category=None, duplicate=False, anticipated=False):
    """Produce clean test PDFs with the state table's heading and three amount columns."""
    with pymupdf.open() as document:
        page = document.new_page(width=1008, height=612)
        headings = (["MERCER              Advertised Appropriations              PRINCETON"] if anticipated
                    else ["Mercer                                            Princeton", "                    Advertised Appropriations"])
        column = "Anticipated" if anticipated else "Proposed"
        lines = headings + [
            "",
            f"{'':71}{fiscal_year(year - 2):>13}{fiscal_year(year - 1):>13}{fiscal_year(year):>13}",
            f"{'Description':62}{'Account':>9}{'Actual':>13}{'Revised':>13}{column:>13}",
        ]
        for index, category in enumerate(CATEGORIES):
            title = (first_category or category.source_label) if index == 0 else category.source_label
            proposed = current_transport if index == 0 else 10_000_000
            lines.append(f"{title:<62} {category.account}     900,000        920,000       {proposed:,}")
        if duplicate:
            lines.append(lines[-1])
        lines += ["", f"{fiscal_year(year)} User Friendly Budget Summary       Generated on July 14, {year}"]
        page.insert_text((20, 30), "\n".join(lines), fontsize=8, fontname="cour")
        return document.tobytes()


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "history.sqlite"
        self.reports = {2025: report(2025, 1_000_000), 2026: report(2026, 890_000)}

    def fetch(self, url):
        return next(value for year, value in self.reports.items() if source(year) == url)

    def run_refresh(self):
        return refresh(self.database, discover=lambda: {year: source(year) for year in self.reports}, fetch=self.fetch)

    def test_discovery_checks_district_and_all_fiscal_year_links(self):
        future_index = "/education/budget/ufb/2728/index.shtml"
        content = {
            HUB: f'<a href="{future_index}">2027-28</a>'.encode(),
            OLDER_INDEX: f'<a href="{source(2019)}">Princeton</a>'.encode(),
            "https://www.nj.gov" + future_index: (
                f'<a href="{source(2027).replace("4255", "2222")}">Another district</a>'
                f'<a href="{source(2027)}">Princeton</a>'
            ).encode(),
        }
        archived = {year: edition.replay for year, edition in HISTORICAL_REPORTS.items()}
        self.assertEqual(discover_reports(content.__getitem__), archived | {2019: source(2019), 2027: source(2027)})

    def test_real_pdf_parser_tracks_each_printed_stage_and_rejects_duplicates(self):
        extracted = extract_report(self.reports[2026], 2026)
        self.assertEqual(extracted["generated"], "2026-07-14")
        self.assertEqual(len(extracted["rows"]), 12)
        transportation = [row for row in extracted["rows"] if row["category"] == "transportation"]
        self.assertEqual([(row["year"], row["column"], row["page"], row["amount"]) for row in transportation],
                         [("2024-25", "Actual", 1, "900000"), ("2025-26", "Revised", 1, "920000"),
                          ("2026-27", "Proposed", 1, "890000")])
        with self.assertRaisesRegex(ValueError, "Repeated"):
            extract_report(report(2026, 890_000, duplicate=True), 2026)

    def test_new_duplicate_and_revised_report(self):
        self.assertEqual(self.run_refresh(), {"added": 2, "revised": 0, "unchanged": 0})
        self.assertEqual(self.run_refresh(), {"added": 0, "revised": 0, "unchanged": 2})
        self.reports[2027] = report(2027, 2_000_000)
        self.reports[2026] = report(2026, 1_100_000)
        self.assertEqual(self.run_refresh(), {"added": 1, "revised": 1, "unchanged": 1})
        history = build_history(self.database)
        self.assertEqual(history["latest"]["original_budget"], "2027-28")
        self.assertEqual(history["latest"]["actual"], "2025-26")
        revisions = [row for row in history["report_versions"] if row["start_year"] == 2026]
        self.assertEqual([row["version"] for row in revisions], [1, 2])
        self.assertNotEqual(revisions[0]["sha256"], revisions[1]["sha256"])
        with connect(self.database) as db:
            earlier = db.execute("SELECT metadata FROM report_versions WHERE start_year=2026 AND version=1").fetchone()[0]
        self.assertIn('"890000"', earlier)

    def test_failed_refresh_rolls_back_earlier_valid_insert(self):
        self.run_refresh()
        old = build_history(self.database)
        self.reports[2026] = report(2026, 2_000_000)
        self.reports[2027] = b"Bad PDF"
        with self.assertRaisesRegex(ValueError, "not a PDF"):
            self.run_refresh()
        current = build_history(self.database)
        self.assertEqual(old["coverage"], current["coverage"])
        self.assertEqual(old["report_versions"], current["report_versions"])
        self.assertEqual(old["update"]["last_success"], current["update"]["last_success"])
        self.assertEqual(current["update"]["last_attempt"]["status"], "failed")

    def test_both_directions_and_stage_specific_missingness(self):
        self.reports[2027] = report(2027, 990_000)
        self.run_refresh()
        history = build_history(self.database)
        comparisons = {item["year"]: item for item in history["comparisons"]
                       if item["category"] == "transportation" and item["stage"] == "original_budget"}
        self.assertEqual(comparisons["2026-27"]["delta"], "-110000")
        self.assertEqual(comparisons["2026-27"]["percent"], "-11.00")
        self.assertTrue(comparisons["2026-27"]["flagged"])
        self.assertEqual(comparisons["2026-27"]["direction"], "decrease")
        self.assertTrue(comparisons["2027-28"]["flagged"])
        self.assertEqual(comparisons["2027-28"]["flags_through_year"], {"increase": 1, "decrease": 1})
        self.assertEqual(comparisons["2025-26"]["state"], "missing")
        pending = next(row for row in history["coverage"] if row["year"] == "2026-27"
                       and row["category"] == "transportation" and row["stage"] == "actual")
        self.assertEqual(pending["state"], "missing")
        self.assertIsNone(pending["observation"])

    def test_archived_layout_preserves_anticipated_and_compares_label_alias(self):
        legacy = "Undist. Expend.-Student Transportation Serv."
        self.reports = {
            2017: report(2017, 1_000_000, first_category=legacy, anticipated=True),
            2018: report(2018, 1_150_000),
        }
        self.run_refresh()
        history = build_history(self.database)
        comparison = next(item for item in history["comparisons"] if item["stage"] == "original_budget"
                          and item["category"] == "transportation" and item["year"] == "2018-19")
        self.assertEqual(comparison["prior"]["column"], "Anticipated")
        self.assertEqual(comparison["prior"]["source_label"], legacy)
        self.assertEqual(comparison["state"], "comparable")
        self.assertEqual(comparison["delta"], "150000")
        self.assertTrue(comparison["flagged"])

    def test_reject_unverified_archival_payload(self):
        archive = HISTORICAL_REPORTS[2015]
        self.run_refresh()
        old = build_history(self.database)
        with self.assertRaisesRegex(ValueError, "Archived NJDOE PDF checksum changed"):
            refresh(self.database, discover=lambda: {2015: archive.replay},
                    fetch=lambda url: b"Invalid data from the replay")
        updated = build_history(self.database)
        self.assertEqual(old["report_versions"], updated["report_versions"])
        self.assertEqual(updated["update"]["last_attempt"]["status"], "failed")

    def test_build_pages_exports_verified_data_and_relative_assets(self):
        self.run_refresh()
        history = build_history(self.database)
        output = Path(self.directory.name) / "pages"
        assets = Path(__file__).resolve().parents[1] / "monitor"
        build_pages(history, assets, output)

        html = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn('<body data-mode="snapshot">', html)
        self.assertIn('href="./monitor.css"', html)
        self.assertIn('src="./monitor.js"', html)
        self.assertEqual({file.name for file in output.iterdir()},
                         {"index.html", "monitor.css", "monitor.js", "history.json", "coverage.csv", ".nojekyll"})
        public = json.loads((output / "history.json").read_text(encoding="utf-8"))
        self.assertEqual(public["comparisons"], history["comparisons"])
        self.assertEqual(public["coverage"], history["coverage"])
        self.assertEqual(public["update"], {"last_success": history["update"]["last_success"]})

    def test_zero_and_negative_are_review_states(self):
        for amount in (0, -4):
            with self.subTest(amount=amount):
                self.reports[2025] = report(2025, amount)
                self.run_refresh()
                history = build_history(self.database)
                match = next(item for item in history["comparisons"] if item["category"] == "transportation"
                             and item["stage"] == "original_budget" and item["year"] == "2026-27")
                self.assertEqual(match["state"], "review")
                self.assertFalse(match.get("flagged", False))

    def test_changed_category_definition_remains_a_review(self):
        self.reports[2026] = report(2026, 1_500_000, first_category="Transportation and other services")
        self.run_refresh()
        updated = build_history(self.database)
        match = next(item for item in updated["comparisons"] if item["category"] == "transportation"
                     and item["stage"] == "original_budget" and item["year"] == "2026-27")
        self.assertEqual(match["state"], "review")
        self.assertIn("description changed", match["note"])
        self.assertFalse(match.get("flagged", False))
