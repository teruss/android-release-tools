# android-release-tools

Lightweight, zero-dependency Python 3.11+ utilities for Android CI and release workflows.

> **Note:** Maintained primarily for shared use across personal Android repositories; breaking changes may occur without notice.

## Included Tools

All tools use only the Python standard library and support isolated execution (`python3 -I`).

### 1. `android_version_code.py`

Assigns a monotonically increasing Android `versionCode` from a CI run number (`offset + run_number`), ensuring it exceeds a published floor, stays within Google Play's maximum (`2,100,000,000`), and never downgrades when an optional manual override is supplied.

```bash
python3 -I android_release_tools/android_version_code.py \
  --run-number 138 \
  --floor 1 \
  --offset 1000
```

### 2. `check_signing_material.py`

Scans tracked and unignored repository files (`git ls-files`) for accidentally committed Android keystores, credential property files, private-key blocks, or hardcoded signing passwords/aliases. Supports Gradle DSL (`.gradle` / `.gradle.kts`) variable and environment references while still flagging hardcoded string literals.

```bash
python3 -I android_release_tools/check_signing_material.py
```

### 3. `write_build_identity.py`

Atomically writes build metadata (`product`, `version_name`, `version_code`, `channel`, exact 40-character `source_sha`) in `ini`, `dotenv`, or `json` format.

```bash
python3 -I android_release_tools/write_build_identity.py \
  --product "ExampleApp" \
  --version-name "1.0.0" \
  --version-code 1138 \
  --channel production \
  --source-sha 0123456789abcdef0123456789abcdef01234567 \
  --format dotenv \
  --output dist/BUILD_INFO.txt
```

## Using as a Git Submodule

Add this repository as a submodule in your Android project:

```bash
git submodule add https://github.com/teruss/android-release-tools.git tools/android-release-tools
```

In GitHub Actions, check out with `submodules: true`:

```yaml
- uses: actions/checkout@v4
  with:
    submodules: true
    persist-credentials: false

- name: Check for tracked Android signing material
  run: python3 -I tools/android-release-tools/android_release_tools/check_signing_material.py
```

## Running Tests

Requires Python 3.11+ with no third-party packages:

```bash
python3 -m unittest discover -s tests -v
python3 -I android_release_tools/check_signing_material.py
```

## License

[MIT](LICENSE)
