"""Unit tests for the rule-based scoring in job_matcher.py.

Run with:  python -m unittest discover -s tests
They use no network, no database and no personal files.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import job_matcher as jm  # noqa: E402


class TestCleanHtml(unittest.TestCase):
    def test_strips_tags(self):
        self.assertEqual(jm.clean_html("<p>Python <b>SQL</b></p>"), "Python SQL")

    def test_empty(self):
        self.assertEqual(jm.clean_html(None), "")
        self.assertEqual(jm.clean_html(""), "")


class TestExtractSkills(unittest.TestCase):
    def test_finds_aliases(self):
        skills = jm.extract_skills("Experience with machine learning and deep learning")
        self.assertIn("Machine Learning", skills)
        self.assertIn("Deep Learning", skills)

    def test_word_boundaries(self):
        # "ml" must not match inside "html"
        self.assertNotIn("Machine Learning", jm.extract_skills("html and css"))

    def test_none(self):
        self.assertEqual(jm.extract_skills(None), [])


class TestSkillScore(unittest.TestCase):
    def test_no_job_skills(self):
        self.assertEqual(jm.calculate_skill_score(["Python"], []), 0)

    def test_full_match(self):
        self.assertEqual(jm.calculate_skill_score(["Python"], ["Python"]), 100)

    def test_partial_match_between_0_and_100(self):
        score = jm.calculate_skill_score(["Python"], ["Python", "Machine Learning"])
        self.assertGreater(score, 0)
        self.assertLess(score, 100)


class TestRoleScore(unittest.TestCase):
    def test_alias_match(self):
        self.assertEqual(jm.calculate_role_score(["Data Analyst"], "Senior BI Analyst"), 100)

    def test_unrelated(self):
        self.assertEqual(jm.calculate_role_score(["Data Analyst"], "Sales Manager"), 0)


class TestSeniorityScore(unittest.TestCase):
    def test_senior(self):
        self.assertEqual(jm.calculate_seniority_score("Senior ML Engineer"), 0)

    def test_junior(self):
        self.assertEqual(jm.calculate_seniority_score("Junior Data Analyst"), 100)

    def test_neutral(self):
        self.assertEqual(jm.calculate_seniority_score("Data Analyst"), 50)

    def test_whole_words_only(self):
        # "intern" inside "International" and "lead" inside "Leadership" must not count
        self.assertEqual(jm.calculate_seniority_score("International Sales Analyst"), 50)
        self.assertEqual(jm.calculate_seniority_score("Internal Data Analyst"), 50)
        self.assertEqual(jm.calculate_seniority_score("Data Analyst Leadership Program"), 50)

    def test_multi_word_keywords(self):
        self.assertEqual(jm.calculate_seniority_score("Team Lead, Data"), 0)
        self.assertEqual(jm.calculate_seniority_score("Entry Level Data Analyst"), 100)


class TestLocationScore(unittest.TestCase):
    def test_preferred(self):
        self.assertEqual(jm.calculate_location_score("Limassol, Cyprus"), 100)
        self.assertEqual(jm.calculate_location_score("Cairo, Egypt"), 90)
        self.assertEqual(jm.calculate_location_score("Dubai"), 90)

    def test_restricted(self):
        self.assertEqual(jm.calculate_location_score("Remote - USA"), 0)

    def test_remote_and_unknown(self):
        self.assertEqual(jm.calculate_location_score("Remote"), 70)
        self.assertEqual(jm.calculate_location_score("Berlin"), 30)


class TestExperienceScore(unittest.TestCase):
    def test_entry_level(self):
        self.assertEqual(jm.calculate_experience_score("Entry level role"), 100)

    def test_years(self):
        self.assertEqual(jm.calculate_experience_score("1 year of experience"), 100)
        self.assertEqual(jm.calculate_experience_score("2+ years"), 85)
        self.assertEqual(jm.calculate_experience_score("3 years"), 65)
        self.assertEqual(jm.calculate_experience_score("5 years"), 30)
        self.assertEqual(jm.calculate_experience_score("7 years"), 0)

    def test_not_stated(self):
        self.assertEqual(jm.calculate_experience_score("Great team"), 50)


if __name__ == "__main__":
    unittest.main()
