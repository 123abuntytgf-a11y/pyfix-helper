import tempfile
import unittest
from pathlib import Path

from pyfix import fix


class RepairTests(unittest.TestCase):
    def assert_repair(self, source, expected):
        result = fix(source)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.code, expected)
        self.assertTrue(result.changes)
        self.assertEqual(fix(expected).changes, ())
        compile(result.code, "<test>", "exec")

    def test_multiple_changes(self):
        result = fix('if x = 5\n    pritn("да")')
        self.assertTrue(result.ok)
        self.assertEqual(result.code, 'if x == 5:\n    print("да")')
        self.assertEqual([note.line for note in result.changes], [1, 1, 2])

    def test_colon_before_comment(self):
        self.assert_repair(
            'def greet(name="я #1")  # текст\n    return name\n',
            'def greet(name="я #1"):  # текст\n    return name\n',
        )

    def test_single_line_body(self):
        self.assert_repair('if true\nprnt("есть")', 'if True:\n    print("есть")')

    def test_nested_indentation(self):
        self.assert_repair(
            'def f():\n    if done:\n    return 1',
            'def f():\n    if done:\n        return 1',
        )

    def test_keyword_argument(self):
        self.assert_repair(
            'if check(x=1) = true:\n    pass', 'if check(x=1) == True:\n    pass',
        )

    def test_windows_line_endings(self):
        self.assert_repair("while x = 4\r\n    pass\r\n", "while x == 4:\r\n    pass\r\n")

    def test_print_statement(self):
        self.assert_repair('print "привет"  # мир', 'print("привет")  # мир')

    def test_missing_closer(self):
        self.assert_repair('print("тест"  # )', 'print("тест")  # )')
        self.assert_repair('a = {"a": [1, 2]', 'a = {"a": [1, 2]}')

    def test_mismatch(self):
        self.assert_repair('s = ["мир", 2)', 's = ["мир", 2]')

    def test_unicode_and_multiple_names(self):
        self.assert_repair(
            'значения = ["мир", true, false, null, lne("чай")]',
            'значения = ["мир", True, False, None, len("чай")]',
        )

    def test_valid_program_unchanged(self):
        for source in (
            '', '# prnit(true)', 'x = "if a = 1: притн"  # prnt(null)',
            'def prnt(s):\n    return s\nprnt("!")',
            'from custom import prnt\nprnt("!")',
            'def f(true):\n    return true', 'obj.prnt("x")',
            'from custom import *\nprnt("!")', 'print = 5\nprnt("!")',
            'if check(x=True):\n    valid = True\n',
            'x = "строка"\nprint(x)\n', 'x = """\nif x = true\n    prnt(3)\n"""',
        ):
            with self.subTest(source=source):
                result = fix(source)
                self.assertTrue(result.ok)
                self.assertEqual(result.code, source)
                self.assertEqual(result.changes, ())

    def test_no_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "ran"
            result = fix(f"from pathlib import Path\nPath({str(marker)!r}).touch()\npritn(1)")
            self.assertTrue(result.ok)
            self.assertFalse(marker.exists())

    def test_partial_result_flagged(self):
        result = fix("if x\n    a =\n")
        self.assertFalse(result.ok)
        self.assertEqual(result.error.line, 2)
        self.assertEqual(result.code, "if x:\n    a =\n")
        self.assertEqual(len(result.changes), 1)

    def test_ambiguous_code(self):
        for source in (
            "print(\n    1,\n    2", "if True:\nprint(1)\nprint(2)",
            "return 2", "if x:", 'name = "hello', "\x00", "x =",
        ):
            with self.subTest(source=source):
                result = fix(source)
                self.assertFalse(result.ok)
                self.assertEqual(result.code, source)
                self.assertTrue(result.error.text)

    def test_no_logic_claim(self):
        source = "answer = 1 / 0"
        self.assertEqual(fix(source).code, source)
        self.assertEqual(fix(source).changes, ())
