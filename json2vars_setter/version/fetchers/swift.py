import re
from typing import Dict, FrozenSet, List, Optional, Set, Tuple, cast

import requests

from json2vars_setter.version.core.base import BaseVersionFetcher
from json2vars_setter.version.core.platform import (
    Platform,
    lookup_support,
    normalize_arch,
)
from json2vars_setter.version.core.utils import (
    JsonObject,
    ReleaseInfo,
    VersionInfo,
    get_utc_now,
    setup_logging,
)

# Swift release versions are not cleanly represented by the apple/swift GitHub tags
# (that repository is dominated by DEVELOPMENT-SNAPSHOT tags and the
# ``swift-X.Y.Z-RELEASE`` tags do not appear within the first pages of the tags
# listing). The official swift.org install API is the authoritative, clean source.
SWIFT_RELEASES_URL = "https://www.swift.org/api/v1/install/releases.json"

# Release names look like "6.3.2" or "6.2" (major.minor[.patch]); anything else
# (snapshots, etc.) is ignored.
_VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)?$")


_UBUNTU_RE = re.compile(r"^Ubuntu (\d+\.\d+)$")

# macOS toolchains ship with Xcode, not as swift.org downloads, so the API never
# lists macOS; treat every macOS runner as supported unless known otherwise.
_MACOS_SUPPORT = frozenset(
    {Platform(os="macos", arch="x64"), Platform(os="macos", arch="arm64")}
)


def parse_swift_platforms(data: object) -> Dict[str, FrozenSet[Platform]]:
    """
    Parse per-release platform support from the swift.org install API.

    - ``Linux`` entries named ``Ubuntu X.Y`` -> that Ubuntu release (other distros
      have no GitHub-hosted runner and are ignored)
    - ``Windows`` entries -> any Windows release
    - macOS -> always supported (Xcode toolchain, see ``_MACOS_SUPPORT``)

    Args:
        data: The decoded ``releases.json`` (a list of release entries)

    Returns:
        Mapping of release name (e.g. "6.2.1") to its supported platforms
    """
    support: Dict[str, FrozenSet[Platform]] = {}
    if not isinstance(data, list):
        return support
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        platforms: Set[Platform] = set(_MACOS_SUPPORT)
        items = entry.get("platforms")
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            archs = item.get("archs")
            arch_list = (
                [
                    a
                    for a in (normalize_arch(str(x)) for x in archs or [])
                    if a is not None
                ]
                if isinstance(archs, list)
                else []
            )
            kind = item.get("platform")
            ubuntu = _UBUNTU_RE.match(str(item.get("name", "")))
            for arch in arch_list:
                if kind == "Linux" and ubuntu:
                    platforms.add(Platform("linux", arch, ubuntu.group(1)))
                elif kind == "Windows":
                    platforms.add(Platform("windows", arch))
        support[str(entry["name"])] = frozenset(platforms)
    return support


def _version_key(version: str) -> Tuple[int, int, int]:
    """Return a numeric sort key for a major.minor[.patch] version string."""
    parts = [int(p) for p in version.split(".")]
    while len(parts) < 3:
        parts.append(0)
    return parts[0], parts[1], parts[2]


class SwiftVersionFetcher(BaseVersionFetcher):
    """Fetches Swift version information from the swift.org install API"""

    def __init__(self) -> None:
        """Initialize the fetcher.

        The base class wires up a requests session; the github owner/repo are
        unused because this fetcher overrides ``fetch_versions`` and talks to the
        swift.org install API rather than the GitHub tags endpoint.
        """
        super().__init__("apple", "swift")
        # Raw releases.json, kept so platform support needs no second request.
        self._releases_data: Optional[object] = None
        self._platform_support: Optional[Dict[str, FrozenSet[Platform]]] = None
        self._platform_failed = False

    def _is_stable_tag(self, tag: JsonObject) -> bool:
        """Not used: SwiftVersionFetcher uses the swift.org API, not GitHub tags."""
        raise NotImplementedError(
            "SwiftVersionFetcher uses the swift.org API, not tags"
        )

    def _parse_version_from_tag(self, tag: JsonObject) -> ReleaseInfo:
        """Not used: SwiftVersionFetcher uses the swift.org API, not GitHub tags."""
        raise NotImplementedError(
            "SwiftVersionFetcher uses the swift.org API, not tags"
        )

    def _load_releases(self) -> object:
        """Fetch ``releases.json`` once per fetcher instance."""
        if self._releases_data is None:
            response = self.session.get(SWIFT_RELEASES_URL, timeout=10)
            response.raise_for_status()
            self._releases_data = response.json()
        return self._releases_data

    def get_platform_support(self, version: str) -> Optional[FrozenSet[Platform]]:
        """
        Platforms swift.org publishes a ``version`` toolchain for (plus macOS).

        Partial specs ("6.2") that aren't a release name themselves cover every
        platform some release of that line has; a numeric version missing from the API has no
        toolchain anywhere (empty set); non-numeric specs and an unreachable API
        are unknown (None).
        """
        if self._platform_support is None and not self._platform_failed:
            try:
                self._platform_support = parse_swift_platforms(self._load_releases())
            except (requests.exceptions.RequestException, ValueError) as error:
                self.logger.warning("Could not load swift.org releases: %s", error)
                self._platform_failed = True
        if self._platform_support is None:
            return None
        return lookup_support(self._platform_support, version)

    def _list_release_versions(self) -> List[str]:
        """
        List every stable Swift release version from the swift.org install API.

        Returns:
            Version strings (e.g. ["6.3.2", "6.3.1", ...]), newest first
        """
        data = cast(List[JsonObject], self._load_releases())

        versions = [
            name
            for entry in data
            if _VERSION_RE.match(name := str(entry.get("name", "")))
        ]

        versions.sort(key=_version_key, reverse=True)
        return versions

    def _select_latest_stable(self, versions: List[str]) -> Tuple[str, str]:
        """
        Pick the latest version and a stable version from a newest-first list.

        - latest: the most recent version
        - stable: the newest release of the previous minor of latest (falls back
          to latest when no previous-minor release is available)

        Args:
            versions: Versions, newest first

        Returns:
            Tuple of (latest, stable)

        Raises:
            ValueError: If the list is empty
        """
        if not versions:
            raise ValueError("No releases available")

        latest = versions[0]
        major, minor, _patch = _version_key(latest)
        prev_minor = minor - 1

        for version in versions:
            v_major, v_minor, _v_patch = _version_key(version)
            if v_major == major and v_minor == prev_minor:
                self.logger.info(f"Using {version} as stable vs latest {latest}")
                return latest, version

        self.logger.info(
            f"No suitable stable version found, using latest {latest} as stable"
        )
        return latest, latest

    def fetch_versions(self, recent_count: int = 5) -> VersionInfo:
        """
        Fetch Swift version information from the swift.org install API

        Args:
            recent_count: Number of recent stable releases to include

        Returns:
            VersionInfo object containing version information
        """
        try:
            versions = self._list_release_versions()
            if not versions:
                return VersionInfo(details={"error": "No releases found"})

            latest, stable = self._select_latest_stable(versions)

            recent_releases = [
                ReleaseInfo(version=v, prerelease=False)
                for v in versions[:recent_count]
            ]

            return VersionInfo(
                latest=latest,
                stable=stable,
                recent_releases=recent_releases,
                details={
                    "fetch_time": get_utc_now().isoformat(),
                    "source": "swift.org:install/releases",
                    "latest": latest,
                    "stable": stable,
                },
            )
        except Exception as error:
            self.logger.error("Error fetching versions: %s", str(error), exc_info=True)
            return VersionInfo(
                details={"error": str(error), "error_type": type(error).__name__}
            )


if __name__ == "__main__":
    import argparse
    import json

    # Parse command line arguments
    parser = argparse.ArgumentParser(description="Fetch Swift version information")
    parser.add_argument(
        "--count", type=int, default=5, help="Number of versions to fetch"
    )
    parser.add_argument(
        "--verbose", "-v", action="count", default=0, help="Increase verbosity"
    )
    args = parser.parse_args()

    # Set up logging
    logger = setup_logging(args.verbose)

    # Display header in verbose mode
    if args.verbose > 0:
        print("\n=== Fetching Swift Versions (swift.org) ===")

    # Main processing
    fetcher = SwiftVersionFetcher()
    versions = fetcher.fetch_versions(recent_count=args.count)

    # Output results
    print(
        json.dumps(
            {
                "latest": versions.latest,
                "stable": versions.stable,
                "recent_releases": [vars(r) for r in versions.recent_releases],
                "details": versions.details,
            },
            indent=2,
        )
    )
