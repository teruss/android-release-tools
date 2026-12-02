from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from android_release_tools.write_build_identity import (
    BuildIdentityError,
    render_build_identity,
    write_identity,
)


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SHA = "0123456789ABCDEF0123456789abcdef01234567"
LOWER_SHA = EXAMPLE_SHA.lower()


class BuildIdentityTests(unittest.TestCase):
    def test_renders_ini_format(self) -> None:
        rendered = render_build_identity(
            product="ExampleApp",
            version_name="1.2.3",
            version_code=1042,
            channel="production",
            source_sha=EXAMPLE_SHA,
            fmt="ini",
        )
        self.assertEqual(
            (
                "[build]\n\n"
                'product="ExampleApp"\n'
                'version_name="1.2.3"\n'
                "version_code=1042\n"
                'channel="production"\n'
                f'commit="{LOWER_SHA}"\n'
            ),
            rendered,
        )

    def test_renders_dotenv_format(self) -> None:
        rendered = render_build_identity(
            product="ExampleApp",
            version_name="1.2.3",
            version_code=1042,
            channel="qa",
            source_sha=EXAMPLE_SHA,
            fmt="dotenv",
        )
        self.assertEqual(
            (
                "product=ExampleApp\n"
                "version_name=1.2.3\n"
                "version_code=1042\n"
                "channel=qa\n"
                f"source_sha={LOWER_SHA}\n"
            ),
            rendered,
        )

    def test_renders_json_format(self) -> None:
        rendered = render_build_identity(
            product="ExampleApp",
            version_name="1.2.3",
            version_code=1042,
            channel="development",
            source_sha=EXAMPLE_SHA,
            fmt="json",
        )
        self.assertTrue(rendered.endswith("\n"))
        self.assertEqual(
            {
                "product": "ExampleApp",
                "version_name": "1.2.3",
                "version_code": 1042,
                "channel": "development",
                "source_sha": LOWER_SHA,
            },
            json.loads(rendered),
        )

    def test_rejects_invalid_inputs(self) -> None:
        valid = {
            "product": "ExampleApp",
            "version_name": "1.0.0",
            "version_code": 1,
            "channel": "production",
            "source_sha": LOWER_SHA,
            "fmt": "ini",
        }
        invalid_cases = [
            {"product": ""},
            {"product": 'Bad"Name'},
            {"version_name": "1.0 beta"},
            {"version_code": 0},
            {"version_code": "abc"},
            {"channel": "preview"},
            {"source_sha": LOWER_SHA[:7]},
            {"fmt": "yaml"},
        ]
        for override in invalid_cases:
            with self.subTest(override=override):
                params = {**valid, **override}
                with self.assertRaises(BuildIdentityError):
                    render_build_identity(**params)

    def test_write_identity_creates_parent_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "BUILD_INFO.txt"
            write_identity(
                product="ExampleApp",
                version_name="1.0.0",
                version_code=1001,
                channel="qa",
                source_sha=LOWER_SHA,
                output=output,
                fmt="dotenv",
            )
            self.assertTrue(output.is_file())
            self.assertIn("version_code=1001\n", output.read_text(encoding="utf-8"))

    def test_isolated_cli_writes_dotenv_and_rejects_short_sha(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "BUILD_INFO.txt"
            ok = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "android_release_tools/write_build_identity.py",
                    "--product",
                    "ExampleApp",
                    "--version-name",
                    "1.0.0",
                    "--version-code",
                    "1042",
                    "--channel",
                    "qa",
                    "--source-sha",
                    EXAMPLE_SHA,
                    "--format",
                    "dotenv",
                    "--output",
                    str(output),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(0, ok.returncode, ok.stderr)
            self.assertIn(f"source_sha={LOWER_SHA}\n", output.read_text(encoding="utf-8"))

            bad_output = Path(directory) / "bad.txt"
            bad = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "android_release_tools/write_build_identity.py",
                    "--product",
                    "ExampleApp",
                    "--version-name",
                    "1.0.0",
                    "--version-code",
                    "1042",
                    "--channel",
                    "qa",
                    "--source-sha",
                    LOWER_SHA[:7],
                    "--output",
                    str(bad_output),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(2, bad.returncode)
            self.assertIn("exact 40-character commit SHA", bad.stderr)
            self.assertFalse(bad_output.exists())


if __name__ == "__main__":
    unittest.main()
