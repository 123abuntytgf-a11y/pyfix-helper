import unittest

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
