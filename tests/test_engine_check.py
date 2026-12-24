"""Exercise the checker in disposable repositories containing only fixtures."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

FIXTURE = b"#coding:l1\nraise RuntimeError('caf\xe9')\n"


class EngineCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.engine = self.root / "main.py"
        self.script = self.root / "tools" / "check_engine.py"
        self.script.parent.mkdir()
        shutil.copyfile(
            Path(__file__).resolve().parents[1] / "tools/check_engine.py", self.script
        )
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.engine.write_bytes(FIXTURE)
        self.git("add", "main.py")
        self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        )

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def check(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(self.script), *args],
            cwd=self.script.parent,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_exact_budget_reports_real_object_without_running_source(self):
        output = self.check("--limit", str(len(FIXTURE)))
        self.assertIn(self.git("rev-parse", "HEAD:main.py"), output)
        self.assertIn("0 bytes remaining", output)

    def test_over_budget_and_invalid_limit(self):
        output = self.check("--limit", str(len(FIXTURE) - 1), expected=1)
        self.assertIn("exceeds budget by 1", output)
        self.assertIn("positive", self.check("--limit", "0", expected=2))

    def test_byte_changes_of_same_length_and_newlines_are_detected(self):
        self.engine.write_bytes(FIXTURE.replace(b"caf", b"tea"))
        self.assertIn("bytes differ", self.check(expected=1))
        self.engine.write_bytes(FIXTURE.replace(b"\n", b"\r\n"))
        self.assertIn("size differs", self.check(expected=1))

    def test_staging_selects_a_new_reference(self):
        self.engine.write_bytes(FIXTURE + b"# staged\n")
        self.git("add", "main.py")
        self.assertIn("size differs", self.check(expected=1))
        self.assertIn(self.git("rev-parse", ":main.py"), self.check("--staged"))

    def test_matching_git_bytes_still_require_encoding_and_syntax(self):
        self.engine.write_bytes(b"# coding: utf-8\npass\n")
        self.git("add", "main.py")
        self.assertIn("Latin-1", self.check("--staged", expected=1))
        self.engine.write_bytes(b"# coding: latin-1\nif\n")
        self.git("add", "main.py")
        self.assertIn("syntax", self.check("--staged", expected=1))


if __name__ == "__main__":
    unittest.main()
