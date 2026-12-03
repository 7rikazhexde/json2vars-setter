"""
GitHub-hosted runner label map: which OS release / architecture each label runs.

Source of truth is the label table in the actions/runner-images README, which also
tells us where each moving ``*-latest`` alias currently points (e.g.
``ubuntu-latest`` -> Ubuntu 26.04). The parsed map is cached with a TTL in the
version cache metadata (``metadata.runner_labels``); when the README can't be
fetched or parsed, the last cached map — or else the bundled static table — is
used, so a lookup never fails.
"""

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional, cast

import requests

from json2vars_setter.version.core.platform import Platform, normalize_arch
from json2vars_setter.version.core.utils import JsonObject, get_utc_now

logger = logging.getLogger(__name__)

RUNNER_IMAGES_README_URL = (
    "https://raw.githubusercontent.com/actions/runner-images/main/README.md"
)

# Bundled fallback, transcribed from the runner-images README (2026-12). Only used
# when neither a fresh fetch nor a cached copy is available.
STATIC_RUNNER_LABELS: Dict[str, Platform] = {
    "ubuntu-latest": Platform("linux", "x64", "26.04"),
    "ubuntu-26.04": Platform("linux", "x64", "26.04"),
    "ubuntu-26.04-arm": Platform("linux", "arm64", "26.04"),
    "ubuntu-24.04": Platform("linux", "x64", "24.04"),
    "ubuntu-24.04-arm": Platform("linux", "arm64", "24.04"),
    "ubuntu-22.04": Platform("linux", "x64", "22.04"),
    "ubuntu-22.04-arm": Platform("linux", "arm64", "22.04"),
    "macos-latest": Platform("macos", "arm64", "26"),
    "macos-26": Platform("macos", "arm64", "26"),
    "macos-26-xlarge": Platform("macos", "arm64", "26"),
    "macos-latest-large": Platform("macos", "x64", "26"),
    "macos-26-intel": Platform("macos", "x64", "26"),
    "macos-26-large": Platform("macos", "x64", "26"),
    "macos-15": Platform("macos", "arm64", "15"),
    "macos-15-xlarge": Platform("macos", "arm64", "15"),
    "macos-15-large": Platform("macos", "x64", "15"),
    "macos-15-intel": Platform("macos", "x64", "15"),
    "windows-latest": Platform("windows", "x64", "2025"),
    "windows-2025": Platform("windows", "x64", "2025"),
    "windows-2025-vs2026": Platform("windows", "x64", "2025"),
    "windows-2022": Platform("windows", "x64", "2022"),
    "windows-11-arm": Platform("windows", "arm64", "11"),
    "windows-11-vs2026-arm": Platform("windows", "arm64", "11"),
}

# "Image" column -> (OS family, OS release). Images that aren't a plain OS release
# (``Ubuntu Slim`` container, ``Xcode 27`` preview) are skipped.
_IMAGE_PATTERNS = [
    (re.compile(r"^Ubuntu (\d+\.\d+)\b"), "linux"),
    (re.compile(r"^macOS (\d+)\b"), "macos"),
    (re.compile(r"^Windows Server (\d{4})\b"), "windows"),
    (re.compile(r"^Windows (\d+)\b"), "windows"),
]
_LABEL_RE = re.compile(r"`([^`]+)`")


def _parse_image(cell: str) -> Optional[tuple[str, str]]:
    """Return (os family, os release) for an "Image" cell, or None."""
    name = re.split(r"<br\s*/?>", cell, maxsplit=1)[0].strip()
    for pattern, os_name in _IMAGE_PATTERNS:
        match = pattern.match(name)
        if match:
            return os_name, match.group(1)
    return None


def parse_runner_images_readme(text: str) -> Dict[str, Platform]:
    """
    Parse the label table of the actions/runner-images README.

    Rows look like
    ``| Ubuntu 26.04<br>![badge](...) | x64 | `ubuntu-latest` or `ubuntu-26.04` | ... |``.

    Args:
        text: README markdown

    Returns:
        Mapping of runner label to the platform it runs (empty if no table found)
    """
    labels: Dict[str, Platform] = {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        image = _parse_image(cells[0])
        arch = normalize_arch(cells[1])
        if image is None or arch is None:
            continue
        os_name, os_version = image
        for label in _LABEL_RE.findall(cells[2]):
            labels[label.strip()] = Platform(os_name, arch, os_version)
    return labels


def fetch_runner_labels(
    session: Optional[requests.Session] = None,
) -> Optional[Dict[str, Platform]]:
    """
    Fetch and parse the current runner label table.

    Returns:
        The label map, or None if the README is unreachable or has no table
    """
    http = session or requests.Session()
    try:
        response = http.get(RUNNER_IMAGES_README_URL, timeout=10)
        response.raise_for_status()
    except requests.exceptions.RequestException as error:
        logger.warning("Could not fetch runner-images README: %s", error)
        return None
    labels = parse_runner_images_readme(response.text)
    if not labels:
        logger.warning("No runner label table found in runner-images README")
        return None
    return labels


def labels_to_json(labels: Dict[str, Platform]) -> JsonObject:
    """Serialize a label map (sorted by label) for the cache."""
    return {label: labels[label].to_json() for label in sorted(labels)}


def labels_from_json(data: object) -> Optional[Dict[str, Platform]]:
    """Deserialize a cached label map; None if missing or nothing valid."""
    if not isinstance(data, dict):
        return None
    labels: Dict[str, Platform] = {}
    for label, value in data.items():
        platform = Platform.from_json(value)
        if platform is not None:
            labels[str(label)] = platform
    return labels or None


def _cached_entry(cache_data: JsonObject) -> JsonObject:
    metadata = cache_data.get("metadata")
    entry = metadata.get("runner_labels") if isinstance(metadata, dict) else None
    return cast(JsonObject, entry) if isinstance(entry, dict) else {}


def _is_fresh(entry: JsonObject, max_age_days: int) -> bool:
    fetched_at = entry.get("fetched_at")
    if not isinstance(fetched_at, str):
        return False
    try:
        fetched = datetime.fromisoformat(fetched_at)
    except ValueError:
        return False
    return get_utc_now() - fetched < timedelta(days=max_age_days)


def resolve_runner_labels(
    cache_data: JsonObject,
    max_age_days: int = 1,
    force: bool = False,
    fetch: bool = True,
    session: Optional[requests.Session] = None,
) -> Dict[str, Platform]:
    """
    Return the runner label map, refreshing ``cache_data`` in place when stale.

    Order: fresh cached map -> newly fetched map (written into
    ``cache_data["metadata"]["runner_labels"]``) -> stale cached map -> static table.

    Args:
        cache_data: The version cache structure (``VersionCache.data``)
        max_age_days: TTL of the cached map
        force: Refetch even if the cached map is fresh
        fetch: Allow network access (False = cache or static only)
        session: Optional requests session

    Returns:
        Mapping of runner label to platform
    """
    entry = _cached_entry(cache_data)
    cached = labels_from_json(entry.get("labels"))

    if cached and not force and _is_fresh(entry, max_age_days):
        return cached

    if fetch:
        fetched = fetch_runner_labels(session)
        if fetched:
            metadata = cache_data.get("metadata")
            if not isinstance(metadata, dict):
                metadata = cache_data["metadata"] = {}
            metadata["runner_labels"] = {
                "fetched_at": get_utc_now().isoformat(),
                "source": RUNNER_IMAGES_README_URL,
                "labels": labels_to_json(fetched),
            }
            return fetched

    if cached:
        logger.info("Using cached runner labels (may be stale)")
        return cached
    logger.info("Using bundled static runner label table")
    return dict(STATIC_RUNNER_LABELS)


def load_runner_labels(
    cache_file: Optional[Path] = None,
    max_age_days: int = 1,
    force: bool = False,
    fetch: bool = True,
) -> Dict[str, Platform]:
    """
    Load the runner label map through the version cache file.

    Reads ``cache_file`` (default: the action's version cache), refreshes the
    cached map if stale, and saves the file when it was refreshed.
    """
    # Imported here: the feature module imports the fetcher registry at load time.
    from json2vars_setter.features.version_cache import (
        DEFAULT_CACHE_FILE,
        VersionCache,
    )

    cache = VersionCache(cache_file or DEFAULT_CACHE_FILE)
    before = _cached_entry(cache.data).get("fetched_at")
    labels = resolve_runner_labels(cache.data, max_age_days, force, fetch)
    if _cached_entry(cache.data).get("fetched_at") != before:
        cache.save()
    return labels
