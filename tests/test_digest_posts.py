"""Tests for the daily 'needs you' message and the LinkedIn post drafts (Telegram mocked)."""

import os
import re
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import applications as apps  # noqa: E402
import auto_apply  # noqa: E402
import linkedin_posts as lp  # noqa: E402
from manual_steps import kind_of  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        apps.create_tables()
        self.sent = []
        self.patches = [
            mock.patch.object(auto_apply, "telegram_config", return_value={"chat_id": 42}),
            mock.patch.object(auto_apply, "telegram",
                              side_effect=lambda m, **kw: self.sent.append((m, kw)) or
                              {"message_id": 1}),
            mock.patch.object(auto_apply, "send",
                              side_effect=lambda t, b=None: self.sent.append(("send", {"text": t}))
                              or {"message_id": 1}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        os.chdir(self.old)
        self.tmp.cleanup()

    def add(self, url):
        job = {"url": url, "title": f"Data Analyst {url}", "company": "Acme", "location": "Cairo"}
        return apps.add_proposal(job, {"reason": "ok"}, 90, "letter", None, "")


class TestDigest(Base):
    def test_kinds(self):
        self.assertEqual(kind_of("https://jobs.workable.com/view/x"), "captcha")
        self.assertEqual(kind_of("https://www.linkedin.com/jobs/view/1"), "linkedin")

    def test_header_counts(self):
        apps_list = [{"job_url": "https://jobs.workable.com/a"},
                     {"job_url": "https://www.linkedin.com/jobs/view/2"}]
        header = auto_apply.needs_you_header(apps_list)
        self.assertTrue(header.startswith("🔴 محتاج تدخلك: 2 وظايف"))
        self.assertIn("CAPTCHA", header)
        self.assertIn("6 دقيقة", header)

    def test_digest_sends_queued_and_pins(self):
        ids = [self.add("https://jobs.workable.com/a"), self.add("https://jobs.workable.com/b")]
        for i in ids:
            apps.update(i, status="queued")
        profile = {"name": "A B", "email": "e", "phone": "p", "location": "l",
                   "linkedin": "li", "portfolio": "po", "cv_path": "/cv.pdf"}
        with mock.patch.object(auto_apply, "load_profile", return_value=profile):
            self.assertEqual(sorted(auto_apply.daily_digest()), sorted(ids))
        self.assertTrue(any(m == "pinChatMessage" for m, _ in self.sent))
        self.assertEqual({apps.get(i)["status"] for i in ids}, {"manual"})

    def test_reminder_only_when_nothing_done(self):
        ids = [self.add("u1"), self.add("u2")]
        for i in ids:
            apps.update(i, status="manual")
        self.assertTrue(auto_apply.evening_reminder(ids))
        apps.update(ids[0], status="applied")
        self.assertFalse(auto_apply.evening_reminder(ids))


class TestPosts(Base):
    def test_detect_group_once(self):
        update = {"my_chat_member": {"chat": {"id": -100, "type": "group"}}}
        self.assertEqual(lp.detect_group(update), -100)
        self.assertIsNone(lp.detect_group(update))
        self.assertIsNone(lp.detect_group({"message": {"chat": {"id": 5, "type": "private"}}}))

    def test_findings_use_only_known_numbers(self):
        allowed = {"100,000", "62.4", "9.3", "97", "7,043", "42.7", "2.8", "78.3", "0.842",
                   "1,334", "1,247", "55.4", "28.7", "40.4", "95", "1,000", "75", "1", "2"}
        links = {"portfolio": "https://p", "github": "https://g"}
        with mock.patch.object(lp, "_profile_links", return_value=links):
            for i in range(len(lp.FINDINGS)):
                text = lp.finding_post(i)
                for number in re.findall(r"\d[\d,.]*\d|\d", text):
                    self.assertIn(number, allowed, f"{number} in post {i}")
                self.assertNotIn("power bi", text.lower())
                self.assertLessEqual(text.count("#"), 3)

    def test_take_validation(self):
        self.assertFalse(lp.take_is_valid("It grew 50% last year and that matters a lot to me now."))
        self.assertTrue(lp.take_is_valid("This matters because analysts spend most of their "
                                         "time checking data quality before any model."))

    def test_first_post_held_until_group(self):
        local = datetime(2026, 12, 14, 10, 0)  # Monday
        with mock.patch.object(lp, "send_draft", return_value=True) as draft, \
                mock.patch.object(lp, "_profile_links",
                                  return_value={"portfolio": "p", "github": "g"}):
            lp.posts_tick(local)
            draft.assert_not_called()
            apps.set_state("posts_chat_id", -100)
            lp.posts_tick(local)
            self.assertIn("Olist", draft.call_args[0][0][0])
            lp.posts_tick(local)  # same day: nothing more
            self.assertEqual(draft.call_count, 1)
            next_day = datetime(2026, 12, 15, 21, 0)  # after the random time window
            with mock.patch.object(lp, "next_draft", return_value="tip"):
                lp.posts_tick(next_day)
                lp.posts_tick(next_day)
            self.assertEqual(draft.call_count, 2)


if __name__ == "__main__":
    unittest.main()
