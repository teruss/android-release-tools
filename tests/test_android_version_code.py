from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from android_release_tools.android_version_code import (
    MAX_VERSION_CODE,
    RUN_NUMBER_OFFSET,
    VersionCodeError,
    assign_version_code,
)


ROOT = Path(__file__).resolve().parents[1]


class AssignVersionCodeTests(unittest.TestCase):
    def test_run_number_is_offset(self) -> None:
        code = assign_version_code("138", floor=9)
        self.assertEqual(RUN_NUMBER_OFFSET + 138, code.value)
        self.assertEqual("run_number", code.source)

    def test_custom_offset_is_applied(self) -> None:
        code = assign_version_code("5", floor=1, offset=2000)
        self.assertEqual(2005, code.value)
        self.assertEqual(2005, code.assigned)

    def test_codes_increase_strictly_with_run_number(self) -> None:
        values = [assign_version_code(str(run), floor=9).value for run in range(1, 300)]
        self.assertEqual(values, sorted(set(values)))

    def test_rejects_code_not_above_floor(self) -> None:
        with self.assertRaisesRegex(VersionCodeError, "floor"):
            assign_version_code("1", floor=RUN_NUMBER_OFFSET + 1)
        with self.assertRaisesRegex(VersionCodeError, "floor"):
            assign_version_code("5", floor=RUN_NUMBER_OFFSET + 5)

    def test_rejects_non_positive_floor_or_negative_offset(self) -> None:
        with self.assertRaises(VersionCodeError):
            assign_version_code("1", floor=0)
        with self.assertRaises(VersionCodeError):
            assign_version_code("1", floor=1, offset=-1)

    def test_rejects_invalid_run_numbers(self) -> None:
        for run_number in ("", "0", "-1", "01", "1.5", "abc", " 7"):
            with self.subTest(run_number=run_number):
                with self.assertRaises(VersionCodeError):
                    assign_version_code(run_number, floor=9)

    def test_rejects_codes_play_cannot_accept(self) -> None:
        with self.assertRaises(VersionCodeError):
            assign_version_code(str(MAX_VERSION_CODE), floor=9)
        with self.assertRaises(VersionCodeError):
            assign_version_code("1", floor=9, override=str(MAX_VERSION_CODE + 1))

    def test_override_equal_or_higher_is_used(self) -> None:
        assigned = RUN_NUMBER_OFFSET + 40
        same = assign_version_code("40", floor=9, override=str(assigned))
        self.assertEqual((assigned, "override"), (same.value, same.source))
        higher = assign_version_code("40", floor=9, override=str(assigned + 5))
        self.assertEqual(assigned + 5, higher.value)
        self.assertEqual(assigned, higher.assigned)

    def test_override_lower_than_assigned_fails(self) -> None:
        with self.assertRaisesRegex(VersionCodeError, "downgrade"):
            assign_version_code("40", floor=9, override=str(RUN_NUMBER_OFFSET + 39))
        with self.assertRaisesRegex(VersionCodeError, "downgrade"):
            assign_version_code("40", floor=9, override="9")

    def test_rejects_invalid_overrides(self) -> None:
        for override in ("0", "-5", "01", "x", "10.0"):
            with self.subTest(override=override):
                with self.assertRaises(VersionCodeError):
                    assign_version_code("40", floor=9, override=override)


class VersionCodeCliTests(unittest.TestCase):
    def run_cli(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-I",
                "android_release_tools/android_version_code.py",
                *arguments,
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

    def test_isolated_cli_prints_assigned_code(self) -> None:
        result = self.run_cli("--run-number", "138", "--floor", "1")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(f"{RUN_NUMBER_OFFSET + 138}\n", result.stdout)
        self.assertEqual("", result.stderr)

    def test_isolated_cli_warns_on_higher_override(self) -> None:
        result = self.run_cli("--run-number", "2", "--override", "5000")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("5000\n", result.stdout)
        self.assertIn("::warning::", result.stderr)

    def test_isolated_cli_rejects_lower_override(self) -> None:
        result = self.run_cli("--run-number", "138", "--override", "9")
        self.assertNotEqual(0, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertIn("downgrade", result.stderr)


if __name__ == "__main__":
    unittest.main()
