import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pyfix.ai import AIError, MAX_CHARS, Review, command, parse_reply

SOURCE = 'age = input("Возраст? ")\nprint(age + 1)'
FIXED = 'age = int(input("Возраст? "))\nprint(age + 1)'
DETAILS = "TypeError при сложении"


def answer(code=FIXED, line=1):
    return json.dumps({"code": code, "notes": [{"line": line, "text": "Исправлен тип."}]})


class ReplyTests(unittest.TestCase):
    def test_syntax_checked_without_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "should-not-exist"
            code = f"from pathlib import Path\nPath({str(marker)!r}).touch()"
            result = parse_reply(answer(code), SOURCE)
            self.assertTrue(result.ok)
            self.assertEqual(result.code, code)
            self.assertFalse(marker.exists())

    def test_invalid_python_remains_draft(self):
        draft = parse_reply(answer("if x\n    print(x)"), SOURCE)
        self.assertFalse(draft.ok)
        self.assertEqual(draft.error.line, 1)
        self.assertEqual(draft.code, "if x\n    print(x)")

    def test_unusable_answer(self):
        for raw in (
            "not JSON", "[]", "{}", answer(" "), answer("x\x00"), answer(line=0),
            answer(line=True), answer(line=3), '{"code":"pass","notes":[]}',
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(AIError):
                    parse_reply(raw, SOURCE)

    def test_input_limit_before_launch(self):
        for source in ("", "   ", "\0", "x" * MAX_CHARS):
            with self.assertRaises(AIError):
                Review(source, DETAILS)

    def test_restricted_command(self):
        args = command("codex")
        self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
        self.assertIn("--ignore-user-config", args)
        self.assertIn("--ephemeral", args)
        self.assertIn("shell_tool", args)
        self.assertEqual(args[-1], "-")


class ProcessTests(unittest.TestCase):
    def invoke(self, script):
        # Подменяем CLI локальной программой, без подключения к сети.
        review = Review(SOURCE, DETAILS)
        with patch("pyfix.ai.find_codex", return_value=sys.executable), patch(
            "pyfix.ai.command", return_value=[sys.executable, "-c", script]
        ):
            review.start()
            review.join(8)
            self.assertFalse(review.is_alive())
        return review

    def test_stdin_schema_and_reply(self):
        review = self.invoke(
            "import json, sys\n"
            "from pathlib import Path\n"
            "assert json.loads(Path('schema.json').read_text())['required'] == ['code', 'notes']\n"
            "data = json.loads(sys.stdin.buffer.read().decode().splitlines()[-1])\n"
            f"assert data['source'] == {SOURCE!r} and data['details'] == {DETAILS!r}\n"
            f"Path('reply.json').write_text({answer()!r}, encoding='utf-8')\n"
        )
        self.assertEqual(review.error, "")
        self.assertEqual(review.result.code, FIXED)

    def test_error_does_not_echo_stderr(self):
        review = self.invoke('import sys; sys.exit("401 private_data")')
        self.assertIsNone(review.result)
        self.assertIn("login", review.error)
        self.assertNotIn("private_data", review.error)

    def test_timeout(self):
        with patch("pyfix.ai.TIMEOUT", 0.1):
            review = self.invoke("import time; time.sleep(20)")
        self.assertIsNone(review.result)
        self.assertIn("вовремя", review.error)

    def test_cancel_before_start(self):
        review = Review(SOURCE, DETAILS)
        review.cancel()
        with patch("pyfix.ai.find_codex", return_value=sys.executable), patch.object(
            subprocess, "Popen"
        ) as process:
            review.run()
            process.assert_not_called()
        self.assertIsNone(review.result)

    def test_codex_missing(self):
        review = Review(SOURCE, DETAILS)
        with patch("pyfix.ai.find_codex", side_effect=AIError("Нужен Codex")):
            review.run()
        self.assertEqual(review.error, "Нужен Codex")
