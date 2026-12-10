"""Tests for the Telegram button flow: success is only shown after Gmail confirms the send,
failures offer a retry, and buttons cannot apply twice. Telegram and Gmail are mocked."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import applications as apps  # noqa: E402
import auto_apply  # noqa: E402

PROFILE = {"name": "Test Person", "email": "me@example.com", "cv_path": "/tmp/cv.pdf",
           "phone": "+000", "location": "City", "linkedin": "https://l", "portfolio": "https://p",
           "standard_answers": {"Start date": "Immediately"}}


class TestButtons(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)  # applications.py uses jobs.db in the working folder
        apps.create_tables()
        self.calls = []
        self.patches = [
            mock.patch.object(auto_apply, "telegram_config", return_value={"chat_id": 42}),
            mock.patch.object(auto_apply, "telegram",
                              side_effect=lambda method, **kw: self.calls.append((method, kw))),
            mock.patch.object(auto_apply, "send",
                              side_effect=lambda text, buttons=None:
                              self.calls.append(("send", {"text": text, "buttons": buttons}))),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def add(self, email):
        job = {"url": f"https://x/{email}", "title": "Data Analyst", "company": "Acme",
               "location": "Cairo"}
        return apps.add_proposal(job, {"reason": "ok"}, 90, "Dear team", email, "acme.com")

    def press(self, data):
        query = {"id": "q", "data": data,
                 "message": {"chat": {"id": 42}, "message_id": 7, "text": "proposal"}}
        return auto_apply.handle_callback(query, PROFILE)

    def texts(self):
        return [kw.get("text", "") for _, kw in self.calls]

    def test_email_success(self):
        app_id = self.add("jobs@acme.com")
        with mock.patch("gmail_apply.send_email", return_value=("m1", "t1")):
            self.assertEqual(self.press(f"apply:{app_id}"), "Sent")
        self.assertEqual(apps.get(app_id)["status"], "sent")
        self.assertTrue(any("تم التقديم بنجاح" in t for t in self.texts()))
        edits = [kw for method, kw in self.calls if method == "editMessageText"]
        self.assertEqual(edits[-1]["reply_markup"], {"inline_keyboard": []})
        # A second press does not send again
        with mock.patch("gmail_apply.send_email") as again:
            self.assertEqual(self.press(f"apply:{app_id}"), "Already sent")
            again.assert_not_called()

    def test_email_failure_offers_retry(self):
        app_id = self.add("jobs@acme.com")
        with mock.patch("gmail_apply.send_email", side_effect=RuntimeError("no network")):
            self.assertEqual(self.press(f"apply:{app_id}"), "Failed")
        self.assertEqual(apps.get(app_id)["status"], "proposed")
        self.assertFalse(any("تم التقديم بنجاح" in t for t in self.texts()))
        edits = [kw for method, kw in self.calls if method == "editMessageText"]
        self.assertIn("فشل الإرسال", edits[-1]["text"])
        buttons = edits[-1]["reply_markup"]["inline_keyboard"][0]
        self.assertEqual(buttons[0]["callback_data"], f"apply:{app_id}")

    def test_no_message_id_is_failure(self):
        app_id = self.add("jobs@acme.com")
        with mock.patch("gmail_apply.send_email", return_value=(None, None)):
            self.assertEqual(self.press(f"apply:{app_id}"), "Failed")
        self.assertEqual(apps.get(app_id)["status"], "proposed")

    def test_manual_then_applied(self):
        app_id = self.add(None)
        self.assertEqual(self.press(f"apply:{app_id}"), "Manual")
        self.assertEqual(apps.get(app_id)["status"], "manual")
        self.assertTrue(any("محتاج تقدّم بنفسك" in t for t in self.texts()))
        self.assertEqual(self.press(f"done:{app_id}"), "Saved as applied")
        self.assertEqual(apps.get(app_id)["status"], "applied")
        edits = [kw for method, kw in self.calls if method == "editMessageText"]
        self.assertTrue(edits[-1]["text"].startswith("✅ تم التقديم"))

    def test_other_chat_ignored(self):
        app_id = self.add(None)
        query = {"id": "q", "data": f"skip:{app_id}", "message": {"chat": {"id": 1}}}
        self.assertEqual(auto_apply.handle_callback(query, PROFILE), "ignored")
        self.assertEqual(apps.get(app_id)["status"], "proposed")

    def test_needs_you_digest_and_skip(self):
        app_id = self.add(None)
        auto_apply.send_needs_you([app_id], PROFILE)
        self.assertEqual(apps.get(app_id)["status"], "manual")
        self.assertTrue(self.texts()[0].startswith("📋"))
        self.assertEqual(self.press(f"skipm:{app_id}"), "Skipped")
        self.assertEqual(apps.get(app_id)["status"], "skipped")

    def test_status_lists_applied(self):
        app_id = self.add(None)
        apps.update(app_id, status="applied", applied_at=apps.now_iso())
        auto_apply.weekly()
        self.assertIn("✅ Applied:", self.texts()[-1])
        self.assertIn("Acme", self.texts()[-1])


if __name__ == "__main__":
    unittest.main()
