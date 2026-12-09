#!/usr/bin/env python3
"""
Cache version information for programming languages.
This script fetches and caches version information for various programming languages.
"""

import argparse
import json
import logging
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import DefaultDict, Dict, List, Optional, Set, Tuple, cast

from json2vars_setter import jsonc
from json2vars_setter.compat.policy import (
    CompatPolicy,
    CompatReport,
    filter_versions,
    pin_os,
)
from json2vars_setter.compat.query import CompatibilityIndex
from json2vars_setter.compat.runners import load_runner_labels, resolve_runner_labels
from json2vars_setter.version.core.platform import Platform
from json2vars_setter.version.core.utils import (
    JsonObject,
    VersionInfo,
    get_utc_now,
    release_to_json,
)
from json2vars_setter.version.registry import LANGUAGE_FETCHERS, get_version_fetcher

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("version_cache")

# Default paths
CACHE_DIR = Path(".github") / "json2vars-setter" / "cache"
DEFAULT_CACHE_FILE = CACHE_DIR / "version_cache.json"
DEFAULT_TEMPLATE_FILE = CACHE_DIR / "version_template.json"

# Default values for matrix.json
DEFAULT_OS = ["ubuntu-latest", "windows-latest", "macos-latest"]
DEFAULT_GHPAGES_BRANCH = "gh-pages"

# Supported languages, derived from the central registry so this feature stays
# in lock-step with matrix-update and the fetchers (single source of truth).
SUPPORTED_LANGUAGES = list(LANGUAGE_FETCHERS)


class VersionCache:
    """Handles caching of version information"""

    def __init__(self, cache_file: Path) -> None:
        """
        Initialize with the cache file path

        Args:
            cache_file: Path to the cache file
        """
        self.cache_file = cache_file
        self.data: JsonObject = self._load_cache()
        self.version_count: int = self._get_version_count()
        self.new_versions_found: DefaultDict[str, int] = defaultdict(
            int
        )  # Number of newly found versions

    def _load_cache(self) -> JsonObject:
        """
        Load the cache file if it exists

        Returns:
            Cache data structure
        """
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r") as f:
                    data: JsonObject = json.load(f)
                return data
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"Could not load cache file: {e}")

        # Return empty cache structure if file doesn't exist or is invalid
        return {
            "metadata": {
                "last_updated": get_utc_now().isoformat(),
                "version": "1.1",
            },
            "languages": {},
        }

    def _languages(self) -> Dict[str, JsonObject]:
        """Return the (mutable) per-language section of the cache."""
        languages = self.data.setdefault("languages", {})
        return cast(Dict[str, JsonObject], languages)

    def _metadata(self) -> JsonObject:
        """Return the (mutable) metadata section of the cache."""
        metadata = self.data.setdefault("metadata", {})
        return cast(JsonObject, metadata)

    def _lang(self, language: str) -> JsonObject:
        """Return the (mutable) cache entry for a single language."""
        return self._languages().setdefault(language, {})

    def _get_version_count(self) -> int:
        """Get the number of versions obtained"""
        metadata = self.data.get("metadata")
        if isinstance(metadata, dict) and "version_count" in metadata:
            return cast(int, metadata["version_count"])
        return 0

    def save(self) -> None:
        """Save the cache to disk"""
        # Ensure cache directory exists
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(self.cache_file, "w") as f:
                json.dump(self.data, f, indent=4)
            logger.info(f"Cache saved to {self.cache_file}")
        except IOError as e:
            logger.error(f"Could not save cache: {e}")

    def is_update_needed(
        self, language: str, max_age_days: int = 1, requested_count: int = 0
    ) -> bool:
        """
        Check if the cached data for a language needs updating

        Args:
            language: The programming language to check
            max_age_days: Maximum age in days before cache is considered stale
            requested_count: Number of requested versions (if non-zero, compare with cached count)

        Returns:
            True if update is needed, False otherwise
        """
        # Update is needed if cache does not exist
        if "languages" not in self.data:
            logger.debug("Update needed because language cache does not exist")
            return True

        if language not in self._languages():
            logger.debug(f"{language}: Update needed because cache does not exist")
            return True

        # Update is needed if there is no cache for the language
        language_info = self._lang(language)
        if (
            not language_info
            or "recent_releases" not in language_info
            or not language_info["recent_releases"]
        ):
            logger.debug(
                f"{language}: Update needed because there is no release information"
            )
            return True

        # Update is needed if the number of requested versions is greater than the cached count
        if requested_count > 0:
            current_versions = len(
                cast(List[object], self._lang(language).get("recent_releases", []))
            )
            if current_versions < requested_count:
                logger.info(
                    f"{language}: Number of versions to fetch increased: {current_versions} → {requested_count}"
                )
                return True

        # Check the last update date
        last_updated = self._lang(language).get("last_updated")
        if not isinstance(last_updated, str):
            return True

        try:
            last_updated_dt = datetime.fromisoformat(last_updated)
            max_age = timedelta(days=max_age_days)
            is_stale = (get_utc_now() - last_updated_dt) > max_age
            if is_stale:
                logger.debug(
                    f"{language}: More than {max_age_days} days have passed since the last update"
                )
            return is_stale
        except (ValueError, TypeError):
            return True

    def merge_versions(
        self,
        language: str,
        version_info: VersionInfo,
        count: int = 0,
        incremental: bool = False,
    ) -> Tuple[bool, Set[str]]:
        """
        Update the cache for a language, optionally merging with existing data

        Args:
            language: The programming language to update
            version_info: The new version information to cache
            count: Number of versions obtained
            incremental: True if in incremental mode

        Returns:
            (Whether there were changes, Set of newly added versions)
        """
        lang_entry = self._lang(language)

        # Get the existing version list
        existing_versions: Set[str] = set()
        existing_releases: List[JsonObject] = []

        if incremental and "recent_releases" in lang_entry:
            existing_releases = cast(
                List[JsonObject], lang_entry.get("recent_releases", [])
            )
            for release in existing_releases:
                if isinstance(release, dict) and "version" in release:
                    existing_versions.add(str(release["version"]))

        # Serialize new release information
        new_releases: List[JsonObject] = [
            release_to_json(r) for r in version_info.recent_releases
        ]

        # Platform support changes over time (e.g. new OS builds), so refresh it on
        # releases already in the cache when the new data has it.
        fresh_platforms = {
            str(r["version"]): r["platforms"] for r in new_releases if "platforms" in r
        }
        for release in existing_releases:
            if (
                isinstance(release, dict)
                and str(release.get("version")) in fresh_platforms
            ):
                release["platforms"] = fresh_platforms[str(release["version"])]

        # Track newly added versions
        new_versions: Set[str] = set()
        for release in new_releases:
            if str(release["version"]) not in existing_versions:
                new_versions.add(str(release["version"]))

        # Merge existing and new releases in incremental mode
        if incremental:
            # Add new releases to existing releases
            merged_releases = existing_releases.copy()

            # Add only versions that do not exist in the existing releases to avoid duplicates
            for release in new_releases:
                if str(release["version"]) not in existing_versions:
                    merged_releases.append(release)

            # Sort by version (newest first) and keep the latest N releases
            if count > 0:
                merged_releases.sort(
                    key=lambda x: [
                        int(p) if p.isdigit() else p
                        for p in str(x["version"]).replace("-", ".").split(".")
                    ],
                    reverse=True,
                )
                merged_releases = merged_releases[:count]
        else:
            # Use only new releases if not in incremental mode
            merged_releases = new_releases

        # Update latest and stable information
        latest = version_info.latest
        stable = version_info.stable

        # Maintain existing latest/stable if available and not obtained from API
        if latest is None and "latest" in lang_entry:
            latest = cast(Optional[str], lang_entry["latest"])
            logger.debug(
                f"{language}: Maintained existing latest version as it was not obtained from API: {latest}"
            )

        if stable is None and "stable" in lang_entry:
            stable = cast(Optional[str], lang_entry["stable"])
            logger.debug(
                f"{language}: Maintained existing stable version as it was not obtained from API: {stable}"
            )

        # Update cache
        lang_entry.update(
            {
                "latest": latest,
                "stable": stable,
                "recent_releases": merged_releases,
                "last_updated": get_utc_now().isoformat(),
            }
        )

        # Update metadata
        metadata = self._metadata()
        metadata["last_updated"] = get_utc_now().isoformat()

        # Update count information
        if count > 0:
            current_count = cast(int, metadata.get("version_count", 0))
            if count > current_count:
                metadata["version_count"] = count
                logger.debug(f"Updated version count: {current_count} → {count}")

        # Save the number of newly added versions
        self.new_versions_found[language] = len(new_versions)

        return bool(new_versions), new_versions


def update_versions(
    languages: List[str],
    force: bool = False,
    max_age_days: int = 1,
    count: int = 10,
    cache_file: Optional[Path] = None,
    incremental: bool = False,
) -> JsonObject:
    """
    Update version information for specified languages

    Args:
        languages: List of languages to update
        force: Force update even if cache is fresh
        max_age_days: Maximum age of cache in days
        count: Number of versions to fetch per language
        cache_file: Optional custom cache file path
        incremental: Whether to merge with existing cache

    Returns:
        Dictionary with version information and update summary
    """
    if not cache_file:
        cache_file = DEFAULT_CACHE_FILE

    cache = VersionCache(cache_file)

    # Track changes for reporting
    updated_languages = set()
    unchanged_languages = set()
    skipped_languages = set()
    failed_languages = set()
    new_versions = defaultdict(set)
    rate_limit_reached = False

    for language in languages:
        try:
            logger.info(f"Processing {language}...")

            # Skip if cache is fresh and force is False
            if not force and not cache.is_update_needed(language, max_age_days, count):
                logger.info(f"Cache for {language} is up to date, skipping")
                unchanged_languages.add(language)
                continue

            # Skip after reaching rate limit
            if rate_limit_reached:
                logger.warning(f"Skipping {language} due to previous rate limit errors")
                skipped_languages.add(language)
                continue

            # Fetch new version info
            fetcher = get_version_fetcher(language)
            version_info = fetcher.fetch_versions(recent_count=count)
            # Record where each release is installable (no-op for fetchers
            # without an availability source; failures become "unknown").
            fetcher.annotate_platform_support(version_info.recent_releases)

            # Update cache with new info, possibly merging with existing data
            has_changes, new_version_set = cache.merge_versions(
                language, version_info, count, incremental
            )

            # Track version changes
            if has_changes:
                updated_languages.add(language)
                new_versions[language] = new_version_set
            else:
                unchanged_languages.add(language)

            # Report changes
            logger.info(
                f"Updated {language}: latest={version_info.latest}, stable={version_info.stable}"
            )
            if new_version_set:
                logger.info(
                    f"  Newly found versions: {', '.join(sorted(new_version_set, reverse=True))}"
                )

        except Exception as e:
            logger.error(f"Error updating {language}: {e}")
            failed_languages.add(language)

            # Check for rate limit errors
            if "rate limit exceeded" in str(e).lower():
                rate_limit_reached = True
                logger.warning(
                    "GitHub API rate limit reached. Consider using GITHUB_TOKEN environment variable."
                )

    # Save the cache
    cache.save()

    # Summary information
    result: JsonObject = {
        "updated": list(updated_languages),
        "unchanged": list(unchanged_languages),
        "skipped": list(skipped_languages),
        "failed": list(failed_languages),
        "new_versions_by_language": {
            lang: list(vers) for lang, vers in new_versions.items()
        },
        "cache_data": cache.data,
    }

    # Print summary
    logger.info("\n=== Summary ===")
    if updated_languages:
        logger.info(
            f"Updated ({len(updated_languages)}): {', '.join(updated_languages)}"
        )
    if unchanged_languages:
        logger.info(
            f"Unchanged ({len(unchanged_languages)}): {', '.join(unchanged_languages)}"
        )
    if skipped_languages:
        logger.info(
            f"Skipped due to rate limit ({len(skipped_languages)}): {', '.join(skipped_languages)}"
        )
    if failed_languages:
        logger.info(f"Failed ({len(failed_languages)}): {', '.join(failed_languages)}")

    if rate_limit_reached:
        logger.warning(
            "\nGitHub API rate limit was reached during processing. "
            "To increase limits, set the GITHUB_TOKEN environment variable:\n"
            "  export GITHUB_TOKEN=your_personal_access_token"
        )

    return result


def generate_version_template(
    cache_data: JsonObject,
    output_file: Path,
    existing_file: Optional[Path] = None,
    languages: Optional[List[str]] = None,
    keep_existing: bool = True,
    sort_order: str = "desc",  # 'desc' or 'asc'
    output_count: int = 0,  # 各言語の出力バージョン数 (0=無制限)
    compat_policy: str = CompatPolicy.NONE,
    runner_labels: Optional[Dict[str, Platform]] = None,
) -> None:
    """
    Generate a version template JSON file from the cache

    Args:
        cache_data: Cache data
        output_file: Path to write the template file
        existing_file: Path to an existing template file to maintain structure from
        languages: Optional list of languages to include (default: all cached languages)
        keep_existing: Maintain existing version information for languages not in cache
        sort_order: Version sort order - 'desc' (newest first) or 'asc' (oldest first)
        output_count: Max number of versions per language to include in output (0=unlimited)
        compat_policy: OS x version compatibility policy (see compat/policy.py),
            applied before ``output_count``
        runner_labels: Runner label map for the policy (default: the map cached in
            ``cache_data``, else the bundled static table; no network access)
    """
    # Start with default template
    template: JsonObject = {
        "os": DEFAULT_OS,
        "versions": {},
        "ghpages_branch": DEFAULT_GHPAGES_BRANCH,
    }
    # The "versions" section maps each language to its list of versions.
    template_versions = cast(Dict[str, List[str]], template["versions"])

    # Load existing template if available
    existing_data: JsonObject = {}
    # Save the order of languages
    existing_language_order: List[str] = []

    if existing_file and existing_file.exists():
        try:
            with open(existing_file, "r", encoding="utf-8") as f:
                # JSONC: comments and trailing commas are accepted
                existing_data = cast(JsonObject, jsonc.loads(f.read()))

            # Preserve existing os and ghpages_branch if present
            if "os" in existing_data:
                template["os"] = existing_data["os"]
            if "ghpages_branch" in existing_data:
                template["ghpages_branch"] = existing_data["ghpages_branch"]
            # Keep any other top-level key the user added (it used to be dropped,
            # which also cost a JSONC file all its comments on rewrite)
            for key, value in existing_data.items():
                if key not in template:
                    template[key] = value

            # Save the order of languages in the existing template
            if "versions" in existing_data:
                existing_language_order = list(
                    cast(Dict[str, List[str]], existing_data["versions"]).keys()
                )

            logger.info(f"Maintained structure from existing file: {existing_file}")
        except (json.JSONDecodeError, IOError) as e:
            logger.warning(f"Could not load existing file: {e}")

    # Determine version sort order
    reverse_sort = sort_order.lower() == "desc"

    # OS x version compatibility check (no-op for the default "none" policy)
    index: Optional[CompatibilityIndex] = None
    report = CompatReport()
    os_labels = [str(label) for label in cast(List[object], template["os"])]
    if compat_policy != CompatPolicy.NONE:
        index = CompatibilityIndex(
            cache_data,
            runner_labels or resolve_runner_labels(cache_data, fetch=False),
        )

    # Create a temporary dictionary to store language information
    temp_versions: Dict[str, List[str]] = {}

    # First, copy existing versions if keep_existing is True
    if keep_existing and "versions" in existing_data:
        existing_versions_map = cast(
            Dict[str, List[str]], existing_data.get("versions", {})
        )
        for lang, version_list in existing_versions_map.items():
            # Only copy if not in specified languages (those will be updated from cache)
            if languages is None or lang not in languages:
                temp_versions[lang] = version_list
                logger.info(
                    f"Maintained existing {lang} versions ({len(version_list)} versions)"
                )

    # Now process languages from cache
    cache_languages = cast(Dict[str, JsonObject], cache_data.get("languages", {}))
    for language, info in cache_languages.items():
        # Skip if languages is specified and this language is not in the list
        if languages and language not in languages:
            continue

        if info.get("recent_releases"):
            # Extract versions from recent releases, excluding prereleases
            version_items: List[str] = []
            recent_releases = cast(List[JsonObject], info.get("recent_releases", []))
            for release in recent_releases:
                if (
                    isinstance(release, dict)
                    and "version" in release
                    and not release.get("prerelease", False)
                ):
                    # Ensure version isn't already in the list
                    version = str(release["version"])
                    if version not in version_items:
                        version_items.append(version)

            # Add stable and latest versions at the beginning
            stable = info.get("stable")
            if stable and str(stable) not in version_items:
                version_items.insert(0, str(stable))
            latest = info.get("latest")
            if latest:
                if latest != stable:
                    if str(latest) not in version_items:
                        version_items.insert(0, str(latest))

            # Sort supporting semantic versioning
            sorted_versions = sorted(
                list(set(version_items)),
                # True for descending, False for ascending
                reverse=reverse_sort,
                key=lambda v: [
                    int(p) if p.isdigit() else p for p in v.replace("-", ".").split(".")
                ],
            )

            # Drop versions that can't be installed on every OS, before limiting
            if index is not None and compat_policy == CompatPolicy.DROP_VERSIONS:
                sorted_versions = filter_versions(
                    index, language, sorted_versions, os_labels, report, output_count
                )

            # Limit to output_count if specified
            if output_count > 0 and len(sorted_versions) > output_count:
                logger.info(
                    f"Limiting {language} versions from {len(sorted_versions)} to {output_count}"
                )
                sorted_versions = sorted_versions[:output_count]

            temp_versions[language] = sorted_versions

            logger.info(
                f"Added {language} versions to template ({len(sorted_versions)} versions, {sort_order} order)"
            )
        elif language not in temp_versions:
            # Only set empty list if not already in temp_versions
            temp_versions[language] = []
            logger.warning(f"No versions found for {language}")

    # Replace *-latest labels some version can't be installed on
    if index is not None and compat_policy == CompatPolicy.PIN_OS:
        template["os"] = pin_os(index, os_labels, temp_versions, report)
    if index is not None:
        report.write_summary()

    # Add to the final template according to the order of languages
    # First, maintain the existing order
    for lang in existing_language_order:
        if lang in temp_versions:
            template_versions[lang] = temp_versions[lang]
            # Remove as it has been processed
            del temp_versions[lang]

    # Add remaining new languages
    for lang, version_list in temp_versions.items():
        template_versions[lang] = version_list

    # Write template to file
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # Keep JSONC comments of an existing file: only the changed values are rewritten
    original = output_file.read_text(encoding="utf-8") if output_file.exists() else None
    json_content, dropped = jsonc.render(template, original)
    if dropped:
        logger.warning(
            f"{output_file}: comments could not be kept for this change "
            "(a key was removed); the file was rewritten as plain JSON"
        )

    # Write to file
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(json_content)

    logger.info(f"Version template written to {output_file}")


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the version-cache command"""
    parser = argparse.ArgumentParser(
        description="""
Cache version information for programming languages.

This tool fetches version information from GitHub for various programming languages
and caches it locally for use in CI/CD workflows or other automation tasks.

About GitHub API usage:
  • Set the GITHUB_TOKEN environment variable to avoid API rate limits
  • Use --template-only option to generate templates from existing cache without API calls

About files:
  • Cache file: Internal data store containing detailed version information (input)
  • Template file: Simple JSON format used by json2vars-setter (output)

Common usage patterns:

1. Basic updates:
  # Update all languages with default settings
  python -m json2vars_setter.features.version_cache

2. Efficient API usage:
  # Update only when cache is older than 7 days
  python -m json2vars_setter.features.version_cache --max-age 7

  # Generate template only from existing cache (no API calls)
  python -m json2vars_setter.features.version_cache --template-only

3. Language-specific updates:
  # Update only Python and Node.js
  python -m json2vars_setter.features.version_cache --languages python nodejs

  # Update only Python information in existing template (preserve other data)
  python -m json2vars_setter.features.version_cache --template-only --languages python --keep-existing

4. Advanced version management:
  # Add new versions while preserving existing cache
  python -m json2vars_setter.features.version_cache --incremental

  # Accumulate up to 30 versions per language incrementally
  python -m json2vars_setter.features.version_cache --incremental --count 30

5. CI/CD workflow usage:
  # Separate cache updates and template generation
  python -m json2vars_setter.features.version_cache --cache-only  # Periodic background job
  python -m json2vars_setter.features.version_cache --template-only  # Pre-build step

Detailed examples:
  # Force update Python and Node.js with 20 versions each
  python -m json2vars_setter.features.version_cache --languages python nodejs --force --count 20

  # Generate template with versions in ascending order (oldest first)
  python -m json2vars_setter.features.version_cache --sort asc

  # Update only Python version info in an existing project template
  python -m json2vars_setter.features.version_cache --template-only --languages python --existing-template .github/json2vars-setter/python_project_matrix.json --template-file .github/json2vars-setter/python_project_matrix.json --keep-existing
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--languages",
        nargs="+",
        choices=[*SUPPORTED_LANGUAGES, "all"],
        default=["all"],
        help="Languages to update (default: all supported languages)",
    )
    parser.add_argument(
        "--force", action="store_true", help="Force update even if cache is fresh"
    )
    parser.add_argument(
        "--max-age",
        type=int,
        default=1,
        help="Maximum age of cache in days before update (default: 1)",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=10,
        help="Number of versions to fetch per language (default: 10)",
    )
    parser.add_argument(
        "--output-count",
        type=int,
        default=0,
        help="Number of versions to include in output template (default: 0, uses count value if not specified)",
    )
    parser.add_argument(
        "--cache-file",
        type=Path,
        default=DEFAULT_CACHE_FILE,
        help=f"Custom cache file path (default: {DEFAULT_CACHE_FILE})",
    )
    parser.add_argument(
        "--template-file",
        type=Path,
        default=DEFAULT_TEMPLATE_FILE,
        help=f"Path to write the template file (default: {DEFAULT_TEMPLATE_FILE})",
    )
    parser.add_argument(
        "--existing-template",
        type=Path,
        help="Path to an existing template file to maintain structure from",
    )
    parser.add_argument(
        "--cache-only",
        action="store_true",
        help="Only update the cache, do not generate the template",
    )
    parser.add_argument(
        "--template-only",
        action="store_true",
        help="Only generate the template from existing cache (no API requests)",
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Add only new versions without replacing existing cache",
    )
    parser.add_argument(
        "--keep-existing",
        action="store_true",
        help="Maintain existing version information when generating template",
    )
    parser.add_argument(
        "--sort",
        choices=["asc", "desc"],
        default="desc",
        help="Version sort order - desc: newest first (default), asc: oldest first",
    )
    parser.add_argument(
        "--compat-policy",
        choices=list(CompatPolicy.CHOICES),
        default=CompatPolicy.NONE,
        help=(
            "OS x version compatibility check for the generated template - "
            "none: no check (default), drop-versions: drop versions not installable "
            "on every OS, pin-os: replace *-latest labels with a pinned label all "
            "versions install on"
        ),
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable verbose logging"
    )

    return parser


def main(argv: Optional[List[str]] = None) -> None:
    """Parse arguments and update the version cache"""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Set log level based on verbosity
    if args.verbose:
        logger.setLevel(logging.DEBUG)

    # Check for cache file existence
    if not args.template_only and not args.cache_file.exists():
        logger.warning(
            f"Cache file {args.cache_file} does not exist. Creating a new one."
        )
        # Force update if no cache exists
        force = True
    else:
        force = args.force

    # Expand "all" to all supported languages
    if "all" in args.languages:
        languages: List[str] = list(SUPPORTED_LANGUAGES)
    else:
        languages = args.languages

    # If output_count is not specified, use the same value as count
    output_count = args.output_count if args.output_count > 0 else args.count

    # Skip cache update in template-only mode
    cache_data: Optional[JsonObject] = None
    if not args.template_only:
        # Update versions
        result = update_versions(
            languages,
            force=force,
            max_age_days=args.max_age,
            count=args.count,
            cache_file=args.cache_file,
            incremental=args.incremental,
        )
        cache_data = cast(JsonObject, result["cache_data"])
    else:
        logger.info("Template-only mode: Skipping cache update")
        # Load existing cache for template generation
        cache = VersionCache(args.cache_file)
        cache_data = cache.data

    # Skip template generation in cache-only mode
    if not args.cache_only and cache_data:
        # Compatibility policy: resolve the runner label map (refreshing the cached
        # copy when the cache itself is being updated; template-only mode stays
        # offline and uses the cached / bundled map).
        runner_labels: Optional[Dict[str, Platform]] = None
        if args.compat_policy != CompatPolicy.NONE:
            runner_labels = (
                resolve_runner_labels(cache_data, fetch=False)
                if args.template_only
                else load_runner_labels(args.cache_file, max_age_days=args.max_age)
            )
        # Generate template file
        generate_version_template(
            cache_data,
            args.template_file,
            args.existing_template or args.template_file,
            languages
            if not args.template_only or "all" not in args.languages
            else None,
            args.keep_existing,
            args.sort,
            output_count,
            compat_policy=args.compat_policy,
            runner_labels=runner_labels,
        )
    elif args.cache_only:
        logger.info("Cache-only mode: Skipping template generation")

    logger.info("Processing completed")


if __name__ == "__main__":
    main()
