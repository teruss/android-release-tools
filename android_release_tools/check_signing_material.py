#!/usr/bin/env python3
"""Scan tracked and unignored repository files for Android signing material."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


FORBIDDEN_KEYSTORE_SUFFIXES = {
    ".jceks",
    ".jks",
    ".keystore",
    ".p12",
    ".pfx",
    ".pkcs12",
}
FORBIDDEN_CREDENTIAL_FILENAMES = {
    "export_credentials.cfg",
    "export_credentials.local.txt",
    "export_credentials.txt",
    "key.properties",
    "keystore.properties",
    "signing.properties",
}
SIGNING_ASSIGNMENT = re.compile(
    r"""
    ^\s*
    (?P<key>
        keystore/(?:debug|release)(?:_user|_password)?
        |
        (?:keyAlias|keyPassword|storeFile|storePassword)
        |
        (?:export\s+)?ANDROID_[A-Z0-9_]*(?:KEY|KEYSTORE)[A-Z0-9_]*
    )
    \s*=\s*(?P<value>.*?)\s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)
GRADLE_SIGNING_KEYS = {"keyalias", "keypassword", "storefile", "storepassword"}
GRADLE_SAFE_EXPRESSION = re.compile(
    r"""
    ^(?:
        [A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*(?:\?\?|!!)?
            (?:\s*\?:\s*[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*(?:!!)?)?
        |
        file\(\s*[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*(?:!!)?\s*\)
        |
        (?:System\.getenv|providers\.environmentVariable|(?:project\.)?findProperty)
            \(\s*["'][A-Za-z0-9_.-]+["']\s*\)
    )$
    """,
    re.VERBOSE,
)
PRIVATE_KEY_HEADER = re.compile(
    r"^\s*-----BEGIN (?:EC |ENCRYPTED |OPENSSH |RSA )?PRIVATE KEY-----\s*$"
)
SAFE_REFERENCE = re.compile(
    r"""
    ^(?:
        \$[A-Z_][A-Z0-9_]*
        |
        \$\{[A-Z_][A-Z0-9_]*\}
        |
        \$env:[A-Z_][A-Z0-9_]*
        |
        %[A-Z_][A-Z0-9_]*%
        |
        \$\{\{\s*secrets\.[A-Z_][A-Z0-9_]*\s*\}\}
    )$
    """,
    re.IGNORECASE | re.VERBOSE,
)
SAFE_PLACEHOLDERS = {"CHANGE_ME", "EXAMPLE", "REPLACE_ME"}


class SigningMaterialCheckError(RuntimeError):
    """Raised when repository file discovery fails."""


@dataclass(frozen=True, order=True)
class Violation:
    """Represents a detected signing-material violation in a repository file."""

    path: PurePosixPath
    reason: str


def list_candidate_files(root: Path) -> list[PurePosixPath]:
    """List tracked and unignored files under ``root`` via git ls-files."""
    result = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip()
        raise SigningMaterialCheckError(
            f"git ls-files failed with exit code {result.returncode}: {message}"
        )

    return sorted(
        {
            PurePosixPath(os.fsdecode(raw_path))
            for raw_path in result.stdout.split(b"\0")
            if raw_path
        }
    )


def _is_gradle_file(path: PurePosixPath) -> bool:
    lower_name = path.name.lower()
    return lower_name.endswith(".gradle") or lower_name.endswith(".gradle.kts")


def _has_credential_value(
    raw_value: str, *, path: PurePosixPath | None = None, key: str = ""
) -> bool:
    value = raw_value.strip()
    if (
        path is not None
        and _is_gradle_file(path)
        and key.lower() in GRADLE_SIGNING_KEYS
        and GRADLE_SAFE_EXPRESSION.fullmatch(value)
    ):
        return False

    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1].strip()

    if not value or value.upper() in SAFE_PLACEHOLDERS:
        return False
    if value.startswith("<") and value.endswith(">"):
        return False
    if SAFE_REFERENCE.fullmatch(value):
        return False
    return True


def _text_violations(path: PurePosixPath, content: str) -> list[Violation]:
    violations: list[Violation] = []
    for line in content.splitlines():
        if PRIVATE_KEY_HEADER.match(line):
            violations.append(Violation(path, "contains a private-key block"))
            break

        assignment = SIGNING_ASSIGNMENT.match(line)
        if assignment and _has_credential_value(
            assignment.group("value"),
            path=path,
            key=assignment.group("key"),
        ):
            violations.append(
                Violation(path, "contains a non-empty Android signing value")
            )
            break
    return violations


def find_violations(root: Path) -> list[Violation]:
    """Return sorted signing-material violations found under ``root``."""
    violations: list[Violation] = []
    for relative_path in list_candidate_files(root):
        absolute_path = root.joinpath(*relative_path.parts)
        if not absolute_path.is_file():
            continue

        lower_name = relative_path.name.lower()
        suffix = PurePosixPath(lower_name).suffix

        if suffix in FORBIDDEN_KEYSTORE_SUFFIXES:
            violations.append(Violation(relative_path, "is a tracked keystore"))
            continue
        if lower_name in FORBIDDEN_CREDENTIAL_FILENAMES:
            violations.append(
                Violation(relative_path, "is a tracked signing-credentials file")
            )
            continue

        raw_content = absolute_path.read_bytes()
        if b"\0" in raw_content:
            continue
        try:
            content = raw_content.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        violations.extend(_text_violations(relative_path, content))

    return sorted(set(violations))


def run(root: Path) -> int:
    """Run the signing-material check against ``root`` and return an exit code."""
    violations = find_violations(root.resolve())
    if violations:
        print("ERROR: tracked Android signing material detected:", file=sys.stderr)
        for violation in violations:
            print(f"  {violation.path}: {violation.reason}", file=sys.stderr)
        return 1

    print("SIGNING_MATERIAL_CHECK_OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for checking tracked Android signing material."""
    parser = argparse.ArgumentParser(
        description="Check repository files for tracked Android signing material."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Repository root directory to scan (defaults to current working directory).",
    )
    arguments = parser.parse_args(argv)
    try:
        return run(arguments.root)
    except SigningMaterialCheckError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
