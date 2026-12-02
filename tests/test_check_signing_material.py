from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from android_release_tools.check_signing_material import find_violations, run


ROOT = Path(__file__).resolve().parents[1]


class SigningMaterialCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        subprocess.run(
            ["git", "init", "--quiet", str(self.root)],
            check=True,
            capture_output=True,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _track(self, relative_path: str, content: bytes, *, force: bool = False) -> None:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        command = ["git", "-C", str(self.root), "add"]
        if force:
            command.append("--force")
        command.extend(["--", relative_path])
        subprocess.run(command, check=True, capture_output=True)

    def test_rejects_force_added_keystore(self) -> None:
        self._track(".gitignore", b"*.jks\n")
        self._track("release.jks", b"\xfe\xed\xfe\xed", force=True)

        violations = find_violations(self.root)

        self.assertEqual(1, len(violations))
        self.assertEqual("release.jks", str(violations[0].path))
        with redirect_stderr(StringIO()):
            self.assertEqual(1, run(self.root))

    def test_rejects_credentials_file_and_nonempty_value(self) -> None:
        self._track(
            "config/key.properties",
            b"storePassword=test-only-password\n",
        )
        self._track(
            "notes.txt",
            b'keystore/release_user="test-only-alias"\n',
        )

        violations = find_violations(self.root)

        self.assertEqual(
            {
                "config/key.properties",
                "notes.txt",
            },
            {str(violation.path) for violation in violations},
        )

    def test_rejects_private_key_header(self) -> None:
        self._track(
            "leak.pem",
            b"-----BEGIN PRIVATE KEY-----\nplaceholder-only\n",
        )

        violations = find_violations(self.root)

        self.assertEqual(1, len(violations))
        self.assertEqual("leak.pem", str(violations[0].path))
        self.assertIn("private-key", violations[0].reason)

    def test_allows_empty_example_and_secret_references(self) -> None:
        self._track(
            "signing.example.txt",
            (
                b'keystore/release=""\n'
                b'keystore/release_user=""\n'
                b'keystore/release_password=""\n'
            ),
        )
        self._track(
            "workflow.txt",
            (
                b'ANDROID_RELEASE_KEY_ALIAS="$ANDROID_RELEASE_KEY_ALIAS"\n'
                b"ANDROID_RELEASE_KEYSTORE_PASSWORD=<repository-secret>\n"
                b"ANDROID_RELEASE_KEY_PASSWORD=${{ secrets.ANDROID_RELEASE_KEY_PASSWORD }}\n"
            ),
        )

        self.assertEqual([], find_violations(self.root))
        with redirect_stdout(StringIO()):
            self.assertEqual(0, run(self.root))

    def test_does_not_treat_dollar_in_password_as_variable_reference(self) -> None:
        self._track(
            "notes.txt",
            b'ANDROID_RELEASE_KEYSTORE_PASSWORD="test$only"\n',
        )

        violations = find_violations(self.root)

        self.assertEqual(1, len(violations))
        self.assertEqual("notes.txt", str(violations[0].path))

    def test_allows_gradle_dsl_variable_and_env_references(self) -> None:
        self._track(
            "app/build.gradle.kts",
            (
                b"signingConfigs {\n"
                b'    create("release") {\n'
                b"        storeFile = file(releaseKeystorePath!!)\n"
                b"        storePassword = releaseKeystorePassword\n"
                b"        keyAlias = releaseKeyAlias\n"
                b"        keyPassword = releaseKeyPassword ?: releaseKeystorePassword\n"
                b"    }\n"
                b"}\n"
            ),
        )
        self._track(
            "app/build.gradle",
            (
                b"signingConfigs {\n"
                b"    release {\n"
                b'        storePassword = System.getenv("ANDROID_RELEASE_KEYSTORE_PASSWORD")\n'
                b'        keyAlias = findProperty("releaseKeyAlias")\n'
                b"    }\n"
                b"}\n"
            ),
        )

        self.assertEqual([], find_violations(self.root))

    def test_rejects_hardcoded_literals_in_gradle_dsl(self) -> None:
        self._track(
            "app/build.gradle.kts",
            (
                b"signingConfigs {\n"
                b'    create("release") {\n'
                b'        storeFile = file("release.jks")\n'
                b'        storePassword = "test-only-password"\n'
                b"    }\n"
                b"}\n"
            ),
        )

        violations = find_violations(self.root)

        self.assertEqual(1, len(violations))
        self.assertEqual("app/build.gradle.kts", str(violations[0].path))

    def test_isolated_cli_with_root_argument(self) -> None:
        self._track("README.md", b"# Example\n")
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "android_release_tools/check_signing_material.py",
                "--root",
                str(self.root),
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("SIGNING_MATERIAL_CHECK_OK\n", result.stdout)


if __name__ == "__main__":
    unittest.main()
