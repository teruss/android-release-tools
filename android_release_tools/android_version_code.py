"""Assign the Android versionCode for one CI package build.

Rule: ``versionCode = offset + run_number`` where ``run_number`` is the CI
run number (for example ``GITHUB_RUN_NUMBER``). Every build on the same
counter gets a strictly increasing code, keeping newer packages installable
over older ones and satisfying Google Play's monotonic versionCode rule.

A manual override is accepted only when it is at least the assigned code, so an
override can skip ahead but never reintroduce a downgrade.
"""

from __future__ import annotations

import argparse
import sys
import re
from dataclasses import dataclass


RUN_NUMBER_OFFSET = 1000
# Highest versionCode Google Play accepts.
MAX_VERSION_CODE = 2_100_000_000
POSITIVE_INTEGER = re.compile(r"^[1-9][0-9]*$")


class VersionCodeError(ValueError):
    """Raised when versionCode inputs violate monotonic or Play bounds."""


@dataclass(frozen=True)
class VersionCode:
    """Resolved Android versionCode and its provenance."""

    value: int
    assigned: int
    source: str


def _positive(value: str, field: str) -> int:
    if not POSITIVE_INTEGER.fullmatch(value):
        raise VersionCodeError(f"{field} must be a positive integer, got {value!r}")
    return int(value)


def assign_version_code(
    run_number: str,
    floor: int = 1,
    override: str = "",
    offset: int = RUN_NUMBER_OFFSET,
) -> VersionCode:
    """Compute and validate an Android versionCode from a CI run number."""
    if offset < 0:
        raise VersionCodeError("The version-code offset must be non-negative")
    if floor <= 0:
        raise VersionCodeError("The version-code floor must be positive")
    assigned = offset + _positive(run_number, "run_number")
    if assigned <= floor:
        raise VersionCodeError(
            f"Assigned versionCode {assigned} does not exceed the published "
            f"floor {floor}; raise offset"
        )
    if assigned > MAX_VERSION_CODE:
        raise VersionCodeError(
            f"Assigned versionCode {assigned} exceeds {MAX_VERSION_CODE}"
        )
    if not override:
        return VersionCode(value=assigned, assigned=assigned, source="run_number")

    requested = _positive(override, "version_code override")
    if requested < assigned:
        raise VersionCodeError(
            f"version_code override {requested} is lower than the assigned "
            f"versionCode {assigned}; an older code would be refused as a "
            "downgrade by devices and Google Play"
        )
    if requested > MAX_VERSION_CODE:
        raise VersionCodeError(
            f"version_code override {requested} exceeds {MAX_VERSION_CODE}"
        )
    return VersionCode(value=requested, assigned=assigned, source="override")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for assigning an Android versionCode."""
    parser = argparse.ArgumentParser(
        description="Assign the Android versionCode for a CI package build."
    )
    parser.add_argument("--run-number", required=True)
    parser.add_argument("--floor", type=int, default=1)
    parser.add_argument("--offset", type=int, default=RUN_NUMBER_OFFSET)
    parser.add_argument("--override", default="")
    arguments = parser.parse_args(argv)
    try:
        code = assign_version_code(
            arguments.run_number,
            floor=arguments.floor,
            override=arguments.override,
            offset=arguments.offset,
        )
    except VersionCodeError as error:
        parser.error(str(error))
    if code.source == "override" and code.value > code.assigned:
        print(
            f"::warning::versionCode override {code.value} is above the assigned "
            f"{code.assigned}; later automatic builds stay lower until the run "
            "number catches up.",
            file=sys.stderr,
        )
    print(code.value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
