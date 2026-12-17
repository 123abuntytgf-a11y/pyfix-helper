import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "проверка.py"
        self.destination = self.source.with_name("готово.py")

    def cli(self, *args, data=""):
        return subprocess.run(
            [sys.executable, "-m", "pyfix", *args], input=data, encoding="utf-8",
            capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

    def test_stdin(self):
        run = self.cli("-", data='pritn("да")')
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout, 'print("да")')
        self.assertIn("Строка 1", run.stderr)

    def test_new_file(self):
        self.source.write_bytes(b"if x = 1\r\n    prnt(x)\r\n")
        run = self.cli(self.source, "-o", self.destination)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.destination.read_bytes(), b"if x == 1:\r\n    print(x)\r\n")
        self.assertEqual(self.source.read_bytes(), b"if x = 1\r\n    prnt(x)\r\n")

    def test_refuse_overwrite(self):
        self.source.write_text("prnt(1)", encoding="utf-8")
        run = self.cli(self.source, "-o", self.source)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(self.source.read_text(encoding="utf-8"), "prnt(1)")

    def test_no_partial_output(self):
        self.source.write_text("if x\n    y =", encoding="utf-8")
        run = self.cli(self.source, "-o", self.destination)
        self.assertEqual(run.returncode, 1)
        self.assertIn("Строка 2", run.stderr)
        self.assertEqual(run.stdout, "")
        self.assertFalse(self.destination.exists())

    def test_bad_encoding(self):
        self.source.write_bytes(b"\xff")
        run = self.cli(self.source, "-o", self.destination)
        self.assertEqual(run.returncode, 2)
        self.assertIn("UTF-8", run.stderr)
        self.assertFalse(self.destination.exists())
