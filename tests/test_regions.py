"""Tests for regions.normalize_region and the source parsers. Run with:  pytest -q"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from regions import normalize_region  # noqa: E402
from sources import _merge, himalayas_job, jobicy_job, load_jooble_key  # noqa: E402


class TestNormalizeRegion(unittest.TestCase):
    def check(self, cases):
        for location, expected in cases:
            with self.subTest(location=location):
                self.assertEqual(normalize_region(location), expected)

    def test_target_countries(self):
        self.check([
            ("Dubai", "UAE"),
            ("Abu Dhabi, United Arab Emirates", "UAE"),
            ("UAE", "UAE"),
            ("Cairo, Egypt", "Egypt"),
            ("Qesm 2nd New Cairo", "Egypt"),
            ("Larnaca, Cyprus", "Cyprus"),
            ("Nicosia", "Cyprus"),
        ])

    def test_wider_regions(self):
        self.check([
            ("EMEA", "EMEA"),
            ("Europe", "Europe"),
            ("Amsterdam", "Europe"),
            ("Irvine, CA", "North America"),
            ("Mississauga, ON", "North America"),
            ("Riyadh, Saudi Arabia", "Gulf (other)"),
        ])

    def test_remote_and_lists(self):
        self.check([
            ("Anywhere", "Worldwide"),
            ("Worldwide", "Worldwide"),
            ("EMEA,  LATAM,  Canada,  USA", "Multi-region"),
            ("Multi-country (129 countries)", "Multi-region"),
            ("Germany, Spain, UK", "Europe"),
        ])

    def test_bad_values(self):
        self.check([
            ("", "Unknown"),
            (None, "Unknown"),
            ("Not specified", "Unknown"),
            ("6 school alumni", "Unknown"),
            ("CA$19-CA$20 / hour", "Unknown"),
        ])

    def test_codes_only_at_the_end(self):
        # "on" and "ca" inside a normal location must not mean North America
        self.assertEqual(normalize_region("Remote on Europe hours"), "Europe")


class TestSourceParsers(unittest.TestCase):
    def test_himalayas_long_country_list_is_summarized(self):
        raw = {"title": "Data Analyst", "locationRestrictions": [f"C{i}" for i in range(20)],
               "applicationLink": "https://x/1", "pubDate": 1795109524, "seniority": ["Entry-level"],
               "minSalary": 40000, "maxSalary": 60000, "currency": "USD", "salaryPeriod": "annual"}
        job = himalayas_job(raw, "AE")
        self.assertEqual(job["candidate_required_location"], "Multi-country (20 countries)")
        self.assertEqual(job["search_country"], "AE")
        self.assertEqual(job["experience"], "Entry-level")
        self.assertIn("40000-60000", job["salary"])
        self.assertTrue(job["publication_date"].startswith("2026-"))

    def test_himalayas_no_restrictions_means_anywhere(self):
        job = himalayas_job({"title": "x", "guid": "https://x/2"}, "EG")
        self.assertEqual(job["candidate_required_location"], "Anywhere")
        self.assertEqual(job["url"], "https://x/2")

    def test_jobicy_lists_are_joined(self):
        job = jobicy_job({"jobTitle": "x", "url": "u", "jobType": ["Full-Time", "Contract"],
                          "jobIndustry": ["Data Science"]}, "CY")
        self.assertEqual(job["job_type"], "Full-Time, Contract")
        self.assertEqual(job["category"], "Data Science")

    def test_merge_keeps_every_search_country(self):
        jobs = {}
        _merge(jobs, {"url": "u", "search_country": "AE"})
        _merge(jobs, {"url": "u", "search_country": "EG"})
        _merge(jobs, {"url": "u", "search_country": "AE"})
        self.assertEqual(jobs["u"]["search_country"], "AE,EG")

    def test_jooble_without_key_is_skipped(self):
        # No jooble_config.json is committed, so the key is None in a fresh checkout
        if not os.path.exists(os.path.join(os.path.dirname(__file__), "..", "jooble_config.json")):
            self.assertIsNone(load_jooble_key())


if __name__ == "__main__":
    unittest.main()
