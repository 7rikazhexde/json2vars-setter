"""
Runtime resolution of ``*-latest`` runner labels in the action's ``os`` output.

``os-resolution`` complements ``compat-policy``: the policy makes the JSON correct
when it is *generated*; resolution handles a ``*-latest`` alias that moves to a new OS
release *afterwards*, without a PR. It only changes the label strings in the ``os``
output — the JSON file itself is never modified.

- ``none``     — pass ``os`` through unchanged (default)
- ``fallback`` — keep ``*-latest`` while every listed version installs on it;
  otherwise output the newest pinned label of the same OS / arch that supports
  them all (same rule as ``compat-policy: pin-os``)
- ``pin``      — output the concrete label each ``*-latest`` alias currently points
  to (``ubuntu-latest`` -> ``ubuntu-26.04``) for reproducibility, falling back to an
  older pinned label like ``fallback`` when that one can't install a version

Availability is looked up live per version (no version cache needed). Anything
unknown — languages without an availability source, non-numeric version specs,
self-hosted / custom labels — passes through unchanged.
"""

from typing import Dict, List, Optional, Sequence, Tuple

from json2vars_setter.compat.policy import CompatReport, pin_os
from json2vars_setter.compat.query import CompatibilityIndex
from json2vars_setter.version.core.platform import Platform, platforms_to_json
from json2vars_setter.version.core.utils import JsonObject
from json2vars_setter.version.registry import LANGUAGE_FETCHERS, get_version_fetcher

SUMMARY_TITLE = "json2vars-setter: runner label resolution"


class OsResolution:
    """Valid values of ``--os-resolution`` / the ``os-resolution`` input."""

    NONE: str = "none"
    FALLBACK: str = "fallback"
    PIN: str = "pin"
    CHOICES: Tuple[str, ...] = (NONE, FALLBACK, PIN)


def live_index(
    versions_by_language: Dict[str, List[str]], runner_labels: Dict[str, Platform]
) -> CompatibilityIndex:
    """
    Build a :class:`CompatibilityIndex` by asking each language's fetcher directly.

    Only fetchers with an availability source make a request (the default hook
    returns unknown without network access). A failing lookup is unknown.
    """
    languages: Dict[str, JsonObject] = {}
    for language, versions in versions_by_language.items():
        if language not in LANGUAGE_FETCHERS:
            continue
        fetcher = get_version_fetcher(language)
        releases: List[JsonObject] = []
        for version in versions:
            entry: JsonObject = {"version": version}
            try:
                support = fetcher.get_platform_support(version)
            except Exception:
                support = None
            if support is not None:
                entry["platforms"] = platforms_to_json(support)
            releases.append(entry)
        languages[language] = {"recent_releases": releases}
    return CompatibilityIndex({"languages": languages}, runner_labels)


def concrete_label(labels: Dict[str, Platform], alias: str) -> Optional[str]:
    """The canonical pinned label an alias points to (``ubuntu-latest`` -> ``ubuntu-26.04``)."""
    target = labels.get(alias)
    if target is None:
        return None
    same = [
        label
        for label, platform in labels.items()
        if platform == target and "latest" not in label
    ]
    return min(same, key=lambda label: (len(label), label)) if same else None


def resolve_os(
    index: CompatibilityIndex,
    os_labels: Sequence[str],
    versions_by_language: Dict[str, List[str]],
    mode: str,
    report: CompatReport,
) -> List[str]:
    """
    Resolve the ``os`` list according to ``mode`` (see module docstring).

    Returns:
        The resolved labels (order kept, duplicates collapsed)
    """
    if mode == OsResolution.NONE:
        return list(os_labels)
    # Move a *-latest label some version can't install on to an older pinned
    # release (shared by both modes).
    resolved = pin_os(index, os_labels, versions_by_language, report)
    if mode != OsResolution.PIN:
        return resolved
    # pin: every remaining alias becomes the concrete label it points to today.
    pinned: List[str] = []
    for label in resolved:
        concrete = (
            concrete_label(index.runner_labels, label)
            if label.endswith("-latest")
            else None
        )
        if concrete is not None:
            report.note(
                f"{label} -> {concrete}: pinned to the release it points to now"
            )
            label = concrete
        if label not in pinned:
            pinned.append(label)
    return pinned
