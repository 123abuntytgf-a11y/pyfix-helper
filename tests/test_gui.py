import unittest
from unittest.mock import patch

from pyfix.ai import parse_reply
from tests.test_ai import FIXED, SOURCE, answer
try:
    import tkinter as tk

    from pyfix.gui import App
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise unittest.SkipTest("Не установлен Tkinter.") from exc


class WindowTests(unittest.TestCase):
    def setUp(self):
        try:
            self.window = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.window.destroy)
        self.window.withdraw()
        self.app = App(self.window)
        self.window.update()

    def test_sample(self):
        self.assertIn('print(greet(user))', self.app.output.get())
        self.assertEqual(self.app.log.size(), 3)
        self.assertEqual(self.app.save_button["state"], "normal")

    def test_invalidate_after_edit(self):
        self.app.source.text.insert("end", "x =")
        self.window.update()
        self.assertEqual(self.app.output.get(), "")
        self.assertEqual(self.app.save_button["state"], "disabled")
        self.assertEqual(self.app.copy_button["state"], "disabled")

    def test_error_then_success(self):
        self.app.load("if x\n    bad =")
        self.window.update()
        self.assertEqual(self.app.output_title["text"], "Черновик")
        self.assertEqual(self.app.copy_button["state"], "disabled")
        self.app.source.text.insert("end", " 1")
        self.app.check()
        self.window.update()
        self.assertEqual(self.app.output.get(), "if x:\n    bad = 1")
        self.assertEqual(self.app.save_button["state"], "normal")

    def test_empty(self):
        self.app.load("")
        self.assertEqual(self.app.output.get(), "")
        self.assertEqual(self.app.copy_button["state"], "disabled")

    def test_no_request_without_confirmation(self):
        with patch("pyfix.gui.ReviewDialog") as dialog, patch("pyfix.gui.Review") as review:
            dialog.return_value.result = None
            self.app.ask_ai()
            review.assert_not_called()

    def start_review(self):
        self.app.load(SOURCE)
        with patch("pyfix.gui.ReviewDialog") as dialog, patch("pyfix.ai.Review.start"), patch.object(
            self.window, "after"
        ):
            dialog.return_value.result = "TypeError"
            self.app.ask_ai()
        return self.app.review

    def test_ai_preview(self):
        review = self.start_review()
        self.assertEqual(self.app.save_button["state"], "disabled")
        review.result = parse_reply(answer(), SOURCE)
        self.app.poll_review(review)
        self.assertEqual(self.app.output.get(), FIXED)
        self.assertEqual(self.app.source.get(), SOURCE)
        self.assertEqual(self.app.save_button["state"], "normal")

    def test_stale_review_ignored(self):
        review = self.start_review()
        self.app.source.text.insert("end", "\nprint(7)")
        self.window.update()
        self.assertTrue(review.cancelled.is_set())
        review.result = parse_reply(answer(), SOURCE)
        self.app.poll_review(review)
        self.assertEqual(self.app.output.get(), "")
        self.assertEqual(self.app.copy_button["state"], "disabled")

    def test_invalid_answer_blocks_export(self):
        review = self.start_review()
        review.result = parse_reply(answer("x ="), SOURCE)
        self.app.poll_review(review)
        self.assertEqual(self.app.output_title["text"], "Черновик")
        self.assertEqual(self.app.save_button["state"], "disabled")

    def test_error_falls_back_to_local(self):
        review = self.start_review()
        review.error = "Нет соединения"
        with patch("pyfix.gui.messagebox.showwarning") as warn:
            self.app.poll_review(review)
            warn.assert_called_once()
        self.assertEqual(self.app.output.get(), SOURCE)
        self.assertEqual(self.app.output_title["text"], "Результат")

    def test_cancel_keeps_local_check(self):
        review = self.start_review()
        self.app.ask_ai()
        self.assertTrue(review.cancelled.is_set())
        self.assertEqual(self.app.output.get(), SOURCE)
