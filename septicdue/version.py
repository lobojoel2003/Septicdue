"""Version and build information.

The release version lives in ``septicdue.__version__``. CI stamps the build
number and commit into the container image through environment variables, so
a running instance can always say exactly which build it is.
"""

import os
from dataclasses import asdict, dataclass

from septicdue import __version__


@dataclass(frozen=True)
class BuildInfo:
    version: str
    build_number: str
    git_sha: str
    build_date: str

    @property
    def short_sha(self) -> str:
        return self.git_sha[:7]

    @property
    def label(self) -> str:
        """Human label such as ``v1.0.0 · build 42 · 1a2b3c4``."""
        parts = [f"v{self.version}"]
        if self.build_number and self.build_number != "dev":
            parts.append(f"build {self.build_number}")
        if self.short_sha:
            parts.append(self.short_sha)
        return " · ".join(parts)

    @property
    def full_version(self) -> str:
        """SemVer string with build metadata, e.g. ``1.0.0+42.1a2b3c4``."""
        meta = [p for p in (self.build_number, self.short_sha) if p and p != "dev"]
        return f"{self.version}+{'.'.join(meta)}" if meta else self.version

    def as_dict(self) -> dict:
        data = asdict(self)
        data["full_version"] = self.full_version
        return data


def get_build_info() -> BuildInfo:
    return BuildInfo(
        version=__version__,
        build_number=os.environ.get("SEPTICDUE_BUILD_NUMBER", "dev"),
        git_sha=os.environ.get("SEPTICDUE_GIT_SHA", ""),
        build_date=os.environ.get("SEPTICDUE_BUILD_DATE", ""),
    )
