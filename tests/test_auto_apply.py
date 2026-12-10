"""Unit tests for the application rules: job policy, cover letter checks, email finding,
reply classification and the applications table. No network and no personal files."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import applications as apps  # noqa: E402
import cover_letter as cl  # noqa: E402
from apply_policy import evaluate, location_decision, title_points, years_required  # noqa: E402
from reply_rules import classify_reply, domain_of, find_apply_email  # noqa: E402

EXAMPLE_PROFILE = os.path.join(os.path.dirname(__file__), "..", "applicant_profile.example.json")


class TestTitles(unittest.TestCase):
    def test_target_roles(self):
        self.assertGreater(title_points("Junior Data Analyst"), 90)
        self.assertGreater(title_points("BI Analyst"), 0)
        self.assertGreater(title_points("Reporting Analyst (Power BI)"), 0)

    def test_senior_and_unrelated(self):
        self.assertEqual(title_points("Senior Data Analyst"), 0)
        self.assertEqual(title_points("Data Analytics Manager"), 0)
        self.assertEqual(title_points("Sales Representative"), 0)


class TestYears(unittest.TestCase):
    def test_ranges_use_minimum(self):
        self.assertEqual(years_required("2-4 years of experience"), 2)
        self.assertEqual(years_required("at least 5+ years"), 5)
        self.assertIsNone(years_required("fresh graduates welcome"))


class TestLocation(unittest.TestCase):
    def test_home_countries(self):
        self.assertTrue(location_decision("Cairo, Egypt")[0])
        self.assertTrue(location_decision("Limassol, Cyprus")[0])

    def test_remote(self):
        self.assertTrue(location_decision("Remote - Worldwide")[0])
        self.assertTrue(location_decision("Remote, EMEA")[0])
        self.assertFalse(location_decision("Remote - USA only")[0])

    def test_onsite_abroad_needs_sponsorship(self):
        self.assertFalse(location_decision("Berlin, Germany", "Great team.")[0])
        self.assertTrue(location_decision("Berlin, Germany", "We offer visa sponsorship.")[0])
        self.assertFalse(location_decision("Berlin, Germany",
                                           "We do not sponsor visa sponsorship.")[0])

    def test_evaluate_rejects_long_experience(self):
        job = {"title": "Data Analyst", "location": "Cairo, Egypt",
               "description": "Requires 6 years of experience."}
        self.assertFalse(evaluate(job)["ok"])


class TestMissingRequirements(unittest.TestCase):
    def test_greek_and_licence(self):
        from apply_policy import missing_requirement
        self.assertEqual(missing_requirement("Fluency in Greek and English is required."),
                         "Requires Greek")
        self.assertEqual(missing_requirement("A valid driving licence is a must."),
                         "Requires a driving licence")
        self.assertIsNone(missing_requirement("Our Greek office in Athens is growing."))
        self.assertIsNone(missing_requirement("SQL and Python."))


class TestCoverLetter(unittest.TestCase):
    def setUp(self):
        with open(EXAMPLE_PROFILE, encoding="utf-8") as file:
            self.profile = json.load(file)
        self.job = {"title": "Junior Data Analyst", "company": "Acme",
                    "description": "We need SQL, Python and Power BI dashboards for KPI reports."}

    def test_letter_passes_checks(self):
        letter = cl.build_letter(self.profile, self.job)
        self.assertEqual(cl.check_letter(letter, self.profile, self.job), [])
        self.assertIn("Acme", letter)

    def test_unknown_number_is_caught(self):
        letter = cl.build_letter(self.profile, self.job, "I love how Acme grew 300% last year.")
        self.assertTrue(any("300" in p for p in cl.check_letter(letter, self.profile, self.job)))

    def test_hook_validation(self):
        self.assertFalse(cl.hook_is_valid("I have 5 years of experience in SQL and Python."))
        self.assertTrue(cl.hook_is_valid(
            "Acme's focus on clear reporting for its retail teams is what draws me to this role."))

    def test_projects_follow_job_text(self):
        job = {"title": "Churn Analyst", "description": "customer churn and retention models"}
        self.assertEqual(cl.pick_projects(self.profile, job)[0]["name"], "Telco Customer Churn")


class TestReplyRules(unittest.TestCase):
    def test_find_apply_email(self):
        text = "To apply, send your CV to careers@acme.com. Privacy: privacy@acme.com"
        self.assertEqual(find_apply_email(text), "careers@acme.com")
        self.assertIsNone(find_apply_email("Contact support@acme.com for help."))

    def test_domain(self):
        self.assertEqual(domain_of("https://www.acme.com/jobs"), "acme.com")
        self.assertEqual(domain_of("hr@acme.io"), "acme.io")
        self.assertEqual(domain_of("https://apply.workable.com/acme"), "")

    def test_classify(self):
        self.assertEqual(classify_reply("Interview invitation", "Are you free on Monday?"),
                         "interview")
        self.assertEqual(classify_reply("Your application", "Unfortunately we decided..."),
                         "rejected")
        self.assertEqual(classify_reply("Thanks", "We have received your application."),
                         "received")
        self.assertEqual(classify_reply("Quick question", "Please share your notice period."),
                         "info")


class TestApplicationsTable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        apps.create_tables(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_flow(self):
        job = {"url": "https://x/1", "title": "Data Analyst", "company": "Acme",
               "location": "Cairo"}
        app_id = apps.add_proposal(job, {"reason": "ok"}, 90, "letter", None, "", self.db)
        self.assertTrue(apps.already_known("https://x/other", "data analyst", "ACME", self.db))
        self.assertEqual(apps.proposed_today(self.db), 1)
        apps.update(app_id, self.db, status="sent")
        self.assertEqual(apps.get(app_id, self.db)["status"], "sent")
        self.assertEqual(apps.summary(7, self.db), {"sent": 1})

    def test_state(self):
        apps.set_state("offset", 5, self.db)
        apps.set_state("offset", 6, self.db)
        self.assertEqual(apps.get_state("offset", db=self.db), "6")


if __name__ == "__main__":
    unittest.main()
