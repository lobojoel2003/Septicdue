#!/usr/bin/env python3
"""Bump the release version and roll the CHANGELOG.

    python scripts/bump_version.py patch      # 1.0.0 -> 1.0.1
    python scripts/bump_version.py minor      # 1.0.0 -> 1.1.0
    python scripts/bump_version.py major      # 1.0.0 -> 2.0.0
    python scripts/bump_version.py 1.2.0-rc.1 # explicit

It rewrites ``septicdue/__init__.py`` and turns the ``[Unreleased]`` section of
CHANGELOG.md into a dated release section. Commit, then tag ``vX.Y.Z`` and push
the tag: the Release workflow does the rest.
"""

import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = ROOT / "septicdue" / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"
REPO = "https://github.com/lobojoel2003/Septicdue"
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?$")


def current() -> str:
    match = re.search(r'__version__ = "([^"]+)"', INIT.read_text())
    if not match:
        sys.exit("Could not find __version__")
    return match.group(1)


def bump(version: str, part: str) -> str:
    if SEMVER.match(part):
        return part
    major, minor, patch = (int(x) for x in SEMVER.match(version).groups())
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    sys.exit(f"Unknown bump '{part}'. Use major, minor, patch or an explicit X.Y.Z.")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    old = current()
    new = bump(old, sys.argv[1])
    INIT.write_text(INIT.read_text().replace(f'"{old}"', f'"{new}"'))

    text = CHANGELOG.read_text()
    today = datetime.date.today().isoformat()
    if "## [Unreleased]" not in text:
        sys.exit("CHANGELOG.md needs an '## [Unreleased]' section.")
    text = text.replace("## [Unreleased]", f"## [Unreleased]\n\n## [{new}] - {today}", 1)
    text = re.sub(
        r"^\[Unreleased\]: .*$",
        f"[Unreleased]: {REPO}/compare/v{new}...HEAD\n[{new}]: {REPO}/compare/v{old}...v{new}",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    CHANGELOG.write_text(text)
    print(f"{old} -> {new}")
    print(
        f"Next: git commit -am 'Release v{new}' && git tag -a v{new} -m 'v{new}' "
        "&& git push --follow-tags"
    )


if __name__ == "__main__":
    main()
