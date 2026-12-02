"""Generate build identity metadata files for Android CI exports."""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path


MAX_VERSION_CODE = 2_100_000_000
SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")
POSITIVE_INTEGER = re.compile(r"^[1-9][0-9]*$")
VALID_CHANNELS = ("production", "qa", "development")
VALID_FORMATS = ("ini", "dotenv", "json")


class BuildIdentityError(ValueError):
    """Raised when build identity metadata arguments are invalid."""


def _validate_product(product: str) -> str:
    if not product or any(ch in product for ch in ("\r", "\n", '"', "'")):
        raise BuildIdentityError(
            "product must be non-empty and free of quotes or line breaks"
        )
    return product


def _validate_version_name(version_name: str) -> str:
    if (
        not version_name
        or any(ch.isspace() for ch in version_name)
        or any(ch in version_name for ch in ('"', "'"))
    ):
        raise BuildIdentityError(
            "version_name must be non-empty and free of whitespace or quotes"
        )
    return version_name


def _validate_version_code(version_code: int | str) -> int:
    raw = str(version_code)
    if not POSITIVE_INTEGER.fullmatch(raw):
        raise BuildIdentityError(
            f"version_code must be a positive integer, got {version_code!r}"
        )
    parsed = int(raw)
    if parsed > MAX_VERSION_CODE:
        raise BuildIdentityError(
            f"version_code {parsed} exceeds {MAX_VERSION_CODE}"
        )
    return parsed


def render_build_identity(
    *,
    product: str,
    version_name: str,
    version_code: int | str,
    channel: str,
    source_sha: str,
    fmt: str = "ini",
) -> str:
    """Validate inputs and render build identity metadata in the requested format."""
    clean_product = _validate_product(product)
    clean_version_name = _validate_version_name(version_name)
    clean_version_code = _validate_version_code(version_code)
    if channel not in VALID_CHANNELS:
        raise BuildIdentityError(
            f"channel must be one of {', '.join(VALID_CHANNELS)}, got {channel!r}"
        )
    if not SHA_PATTERN.fullmatch(source_sha):
        raise BuildIdentityError(
            "source_sha must be an exact 40-character commit SHA"
        )
    clean_sha = source_sha.lower()

    if fmt == "ini":
        return (
            "[build]\n\n"
            f'product="{clean_product}"\n'
            f'version_name="{clean_version_name}"\n'
            f"version_code={clean_version_code}\n"
            f'channel="{channel}"\n'
            f'commit="{clean_sha}"\n'
        )
    if fmt == "dotenv":
        return (
            f"product={clean_product}\n"
            f"version_name={clean_version_name}\n"
            f"version_code={clean_version_code}\n"
            f"channel={channel}\n"
            f"source_sha={clean_sha}\n"
        )
    if fmt == "json":
        payload = {
            "product": clean_product,
            "version_name": clean_version_name,
            "version_code": clean_version_code,
            "channel": channel,
            "source_sha": clean_sha,
        }
        return json.dumps(payload, indent=2) + "\n"
    raise BuildIdentityError(
        f"format must be one of {', '.join(VALID_FORMATS)}, got {fmt!r}"
    )


def write_identity(
    *,
    product: str,
    version_name: str,
    version_code: int | str,
    channel: str,
    source_sha: str,
    output: Path,
    fmt: str = "ini",
) -> None:
    """Atomically write rendered build identity metadata to ``output``."""
    content = render_build_identity(
        product=product,
        version_name=version_name,
        version_code=version_code,
        channel=channel,
        source_sha=source_sha,
        fmt=fmt,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", dir=output.parent, text=True
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        Path(temporary_name).replace(output)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for writing build identity metadata."""
    parser = argparse.ArgumentParser(
        description="Generate build identity metadata for an Android package."
    )
    parser.add_argument("--product", required=True)
    parser.add_argument("--version-name", required=True)
    parser.add_argument("--version-code", required=True)
    parser.add_argument("--channel", required=True, choices=VALID_CHANNELS)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--format", dest="fmt", default="ini", choices=VALID_FORMATS)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        write_identity(
            product=arguments.product,
            version_name=arguments.version_name,
            version_code=arguments.version_code,
            channel=arguments.channel,
            source_sha=arguments.source_sha,
            output=arguments.output,
            fmt=arguments.fmt,
        )
    except (BuildIdentityError, OSError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
