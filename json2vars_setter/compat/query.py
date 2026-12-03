"""
Compatibility query API: the single entry point for OS-aware decisions.

Combines the per-release ``platforms`` stored in the version cache with the runner
label map, and answers with a tri-state result:

- ``True``  — the version has a build for the runner's OS release / arch
- ``False`` — the availability source lists the version, but not for that runner
- ``None``  — unknown (no platform data for the language / version, or an
  unrecognized runner label); callers must treat unknown as "keep"
"""

from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Optional

from json2vars_setter.compat.runners import load_runner_labels
from json2vars_setter.version.core.platform import (
    Platform,
    platforms_from_json,
    supports,
)
from json2vars_setter.version.core.utils import JsonObject


class CompatibilityIndex:
    """Answers "is ``language`` ``version`` installable on runner ``label``?"."""

    def __init__(
        self, cache_data: JsonObject, runner_labels: Dict[str, Platform]
    ) -> None:
        """
        Args:
            cache_data: The version cache structure (``VersionCache.data``)
            runner_labels: Runner label -> platform map (see ``compat.runners``)
        """
        self.cache_data = cache_data
        self.runner_labels = runner_labels

    def platform_support(
        self, language: str, version: str
    ) -> Optional[FrozenSet[Platform]]:
        """Cached platform set of one release; None if unknown."""
        languages = self.cache_data.get("languages")
        entry = languages.get(language) if isinstance(languages, dict) else None
        releases = entry.get("recent_releases") if isinstance(entry, dict) else None
        for release in releases if isinstance(releases, list) else []:
            if isinstance(release, dict) and str(release.get("version")) == version:
                return platforms_from_json(release.get("platforms"))
        return None

    def is_supported(
        self, language: str, version: str, runner_label: str
    ) -> Optional[bool]:
        """
        Check one (language, version, runner label) combination.

        Returns:
            True / False, or None when unknown
        """
        runner = self.runner_labels.get(runner_label)
        if runner is None:
            return None
        return supports(self.platform_support(language, version), runner)

    def compatible_labels(
        self, language: str, version: str, labels: Optional[Iterable[str]] = None
    ) -> Optional[List[str]]:
        """
        Runner labels (default: every known label) ``version`` is installable on.

        Returns:
            Sorted matching labels, or None when the version's support is unknown.
            Labels missing from the runner map are never included.
        """
        support = self.platform_support(language, version)
        if support is None:
            return None
        candidates = self.runner_labels if labels is None else labels
        return sorted(
            label
            for label in candidates
            if label in self.runner_labels
            and supports(support, self.runner_labels[label])
        )


def load_index(
    cache_file: Optional[Path] = None,
    max_age_days: int = 1,
    fetch: bool = True,
) -> CompatibilityIndex:
    """
    Build a :class:`CompatibilityIndex` from the version cache file.

    Args:
        cache_file: Version cache path (default: the action's version cache)
        max_age_days: TTL of the cached runner label map
        fetch: Allow refreshing the runner label map over the network
    """
    # Imported here: the feature module imports the fetcher registry at load time.
    from json2vars_setter.features.version_cache import (
        DEFAULT_CACHE_FILE,
        VersionCache,
    )

    path = cache_file or DEFAULT_CACHE_FILE
    labels = load_runner_labels(path, max_age_days=max_age_days, fetch=fetch)
    return CompatibilityIndex(VersionCache(path).data, labels)
