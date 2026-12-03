"""
Platform model shared by the per-language support data and the runner label map.

A :class:`Platform` describes either

- a **runner**: what a GitHub-hosted runner label provides, e.g. ``ubuntu-24.04`` is
  ``Platform("linux", "x64", "24.04")`` (``os_version`` is always set), or
- a **support entry**: where a language version can be installed, e.g. a Python
  build for Ubuntu 24.04 x64. ``os_version=None`` means "any version of that OS"
  (setup-python's macOS / Windows builds are not tied to one OS release).

``support.matches(runner)`` answers "does this support entry cover that runner?".
"""

import re
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Optional

from json2vars_setter.version.core.utils import JsonObject

OS_FAMILIES = ("linux", "macos", "windows")
ARCHITECTURES = ("x64", "arm64")

# Architecture spellings used by upstream data sources, normalized to ARCHITECTURES.
_ARCH_ALIASES = {
    "x64": "x64",
    "x86_64": "x64",
    "amd64": "x64",
    "arm64": "arm64",
    "aarch64": "arm64",
}


def normalize_arch(arch: str) -> Optional[str]:
    """Normalize an upstream architecture name (``x86_64``, ``aarch64``, ...).

    Returns:
        ``"x64"`` / ``"arm64"``, or ``None`` for architectures runners don't offer
        (e.g. ``x86``) or variants that aren't the default build
        (e.g. ``x64-freethreaded``).
    """
    return _ARCH_ALIASES.get(arch.strip().lower())


@dataclass(frozen=True)
class Platform:
    """An OS family / architecture, optionally pinned to one OS release."""

    os: str
    arch: str
    os_version: Optional[str] = None

    def matches(self, runner: "Platform") -> bool:
        """Return True if this support entry covers ``runner``.

        OS family and architecture must be equal; the OS version must be equal
        unless this entry leaves it open (``os_version is None``).
        """
        return (
            self.os == runner.os
            and self.arch == runner.arch
            and (self.os_version is None or self.os_version == runner.os_version)
        )

    def to_json(self) -> JsonObject:
        """Serialize for the version cache."""
        return {"os": self.os, "os_version": self.os_version, "arch": self.arch}

    @classmethod
    def from_json(cls, data: object) -> Optional["Platform"]:
        """Deserialize a cache entry; malformed entries yield ``None``."""
        if not isinstance(data, dict):
            return None
        os_name, arch, os_version = (
            data.get("os"),
            data.get("arch"),
            data.get("os_version"),
        )
        if os_name not in OS_FAMILIES or arch not in ARCHITECTURES:
            return None
        if os_version is not None and not isinstance(os_version, str):
            return None
        return cls(os=str(os_name), arch=str(arch), os_version=os_version)


def platforms_to_json(platforms: Iterable[Platform]) -> List[JsonObject]:
    """Serialize a set of platforms in a stable (sorted) order."""
    ordered = sorted(platforms, key=lambda p: (p.os, p.os_version or "", p.arch))
    return [p.to_json() for p in ordered]


def platforms_from_json(data: object) -> Optional[FrozenSet[Platform]]:
    """Deserialize a cached ``platforms`` list.

    Returns:
        The platform set, or ``None`` (unknown) when ``data`` is missing / not a list.
        Individual malformed entries are skipped.
    """
    if not isinstance(data, list):
        return None
    parsed = (Platform.from_json(item) for item in data)
    return frozenset(p for p in parsed if p is not None)


def supports(
    support: Optional[FrozenSet[Platform]], runner: Platform
) -> Optional[bool]:
    """Return whether a support set covers ``runner`` (``None`` = unknown)."""
    if support is None:
        return None
    return any(entry.matches(runner) for entry in support)


_NUMERIC_VERSION_RE = re.compile(r"^\d+(\.\d+)*$")


def lookup_support(
    table: Dict[str, FrozenSet[Platform]], version: str
) -> Optional[FrozenSet[Platform]]:
    """
    Look up a version spec in a per-release support table, like setup actions do.

    - exact release (``"3.14.4"``) -> that release's platforms
    - partial version (``"3.13"``) -> every platform *some* stable release of that
      line (``3.13.N``) has a build for: setup actions pick, per runner, the newest
      release with a build for that runner (e.g. a source-only security release
      like Python 3.13.18 is Linux-only, so Windows gets 3.13.17)
    - a numeric spec matching nothing -> empty set (no build anywhere)
    - anything else (``"3.x"``, ``">=3.10"``, ``"pypy3.10"``) -> None (unknown)
    """
    spec = version.strip()
    if spec in table:
        return table[spec]
    if not _NUMERIC_VERSION_RE.match(spec):
        return None
    line = re.compile(re.escape(spec) + r"(\.\d+)+$")
    matches = [v for v in table if line.match(v)]
    if not matches:
        return frozenset()
    return frozenset().union(*(table[v] for v in matches))
