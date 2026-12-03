"""
Compatibility policies applied when a matrix JSON is generated or updated.

``compat-policy`` decides what happens to an OS x version combination that the
availability data says cannot be installed:

- ``none``          — current behavior, nothing is checked (default)
- ``drop-versions`` — keep ``os``; drop (template generation) or substitute
  (dynamic update) versions that are not installable on every listed label
- ``pin-os``        — keep the versions; replace a moving ``*-latest`` label with the
  newest pinned label of the same OS / arch on which every version is installable

Unknown availability (no data for the language / version, unrecognized label) never
removes anything: those versions are kept and a warning is logged. Every dropped
version or replaced label is reported in the log and, on GitHub Actions, in the job
summary (``$GITHUB_STEP_SUMMARY``). Report messages are ASCII-only so they log
safely on Windows consoles (cp1252).
"""

import logging
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

from json2vars_setter.compat.query import CompatibilityIndex
from json2vars_setter.version.core.platform import Platform

logger = logging.getLogger("compat")

SUMMARY_TITLE = "json2vars-setter: OS / version compatibility"

_OS_NAMES = {"linux": "Ubuntu", "macos": "macOS", "windows": "Windows"}


class CompatPolicy:
    """Valid values of ``--compat-policy`` / the ``compat-policy`` input."""

    NONE: str = "none"
    DROP_VERSIONS: str = "drop-versions"
    PIN_OS: str = "pin-os"
    CHOICES: Tuple[str, ...] = (NONE, DROP_VERSIONS, PIN_OS)


def version_key(version: str) -> List[Tuple[int, Union[int, str]]]:
    """Numeric-aware sort key ("3.14.10" > "3.14.9"); safe for mixed parts."""
    return [
        (0, int(part)) if part.isdigit() else (1, part)
        for part in re.split(r"[.\-]", version)
    ]


@dataclass
class CompatReport:
    """Collects every dropped version / replaced label with its reason."""

    lines: List[str] = field(default_factory=list)
    # Informational changes that aren't a compatibility problem (e.g. an alias
    # pinned on request); summarized but not warned about.
    notes: List[str] = field(default_factory=list)

    def add(self, message: str) -> None:
        """Record one change made because of a compatibility problem (warning)."""
        self.lines.append(message)
        logger.warning(message)

    def note(self, message: str) -> None:
        """Record an informational change."""
        self.notes.append(message)
        logger.info(message)

    def write_summary(self, title: str = SUMMARY_TITLE) -> None:
        """Append the collected changes to the GitHub Actions job summary."""
        if not self.lines and not self.notes:
            logger.info("compat: every OS x version combination is installable")
            return
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary_path:
            return
        body = "".join(f"- {line}\n" for line in [*self.lines, *self.notes])
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write(f"### {title}\n\n{body}\n")


def describe_label(index: CompatibilityIndex, label: str) -> str:
    """``ubuntu-latest (Ubuntu 26.04 x64)``; the bare label if unknown."""
    platform = index.runner_labels.get(label)
    if platform is None:
        return label
    return f"{label} ({_OS_NAMES[platform.os]} {platform.os_version} {platform.arch})"


def incompatible_labels(
    index: CompatibilityIndex, language: str, version: str, os_labels: Sequence[str]
) -> Optional[List[str]]:
    """
    Labels ``version`` is known NOT to be installable on.

    Returns:
        The failing labels (empty = installable everywhere known), or None when
        availability is unknown for every label
    """
    results = {
        label: index.is_supported(language, version, label) for label in os_labels
    }
    if all(result is None for result in results.values()):
        return None
    return [label for label, result in results.items() if result is False]


def _reason(index: CompatibilityIndex, labels: Iterable[str]) -> str:
    return "no build for " + ", ".join(describe_label(index, label) for label in labels)


def _warn_unknown(language: str, versions: List[str]) -> None:
    if versions:
        logger.warning(
            "%s: platform availability unknown for %s; kept as-is",
            language,
            ", ".join(versions),
        )


def filter_versions(
    index: CompatibilityIndex,
    language: str,
    versions: Sequence[str],
    os_labels: Sequence[str],
    report: CompatReport,
    limit: int = 0,
) -> List[str]:
    """
    Drop versions not installable on every label (``drop-versions``).

    With ``limit`` > 0, stop once that many versions are kept, so versions that
    would be cut by the output count anyway are neither checked nor reported.
    """
    kept: List[str] = []
    unknown: List[str] = []
    for version in versions:
        if 0 < limit <= len(kept):
            break
        bad = incompatible_labels(index, language, version, os_labels)
        if bad:
            report.add(f"{language} {version}: dropped - {_reason(index, bad)}")
            continue
        if bad is None:
            unknown.append(version)
        kept.append(version)
    _warn_unknown(language, unknown)
    return kept


def substitute_versions(
    index: CompatibilityIndex,
    language: str,
    versions: Sequence[str],
    candidates: Iterable[str],
    os_labels: Sequence[str],
    report: CompatReport,
) -> List[str]:
    """
    Replace each non-installable version with the newest older release of the same
    ``major.minor`` line that is known to be installable on every label
    (``drop-versions`` for dynamic ``stable`` / ``latest``); drop it if none exists.
    """
    ordered = sorted(set(candidates), key=version_key, reverse=True)
    result: List[str] = []
    unknown: List[str] = []
    for target in versions:
        bad = incompatible_labels(index, language, target, os_labels)
        chosen: Optional[str] = target
        if bad is None:
            unknown.append(target)
        elif bad:
            line = target.split(".")[:2]
            chosen = next(
                (
                    candidate
                    for candidate in ordered
                    if candidate.split(".")[:2] == line
                    and version_key(candidate) < version_key(target)
                    and incompatible_labels(index, language, candidate, os_labels) == []
                ),
                None,
            )
            if chosen is None:
                report.add(
                    f"{language} {target}: dropped - {_reason(index, bad)}, and no "
                    f"installable {'.'.join(line)}.x release was found"
                )
            else:
                report.add(
                    f"{language} {target} -> {chosen}: {target} has "
                    f"{_reason(index, bad)}"
                )
        if chosen is not None and chosen not in result:
            result.append(chosen)
    _warn_unknown(language, unknown)
    return result


def _blockers(
    index: CompatibilityIndex, label: str, versions_by_language: Dict[str, List[str]]
) -> List[str]:
    """``"<lang> <version>"`` entries known NOT to be installable on ``label``."""
    return [
        f"{language} {version}"
        for language, versions in versions_by_language.items()
        for version in versions
        if index.is_supported(language, version, label) is False
    ]


def _os_version_key(platform: Platform) -> List[int]:
    return [int(p) for p in re.findall(r"\d+", platform.os_version or "")]


def pin_candidates(labels: Dict[str, Platform], alias: Platform) -> List[str]:
    """
    Pinned labels of the alias's OS family / arch on another OS release, newest
    first; the shortest (canonical) label per release, e.g. ``macos-15`` rather
    than ``macos-15-xlarge``.
    """
    best: Dict[Optional[str], str] = {}
    for label, platform in labels.items():
        if (
            "latest" in label
            or platform.os != alias.os
            or platform.arch != alias.arch
            or platform.os_version == alias.os_version
        ):
            continue
        current = best.get(platform.os_version)
        if current is None or (len(label), label) < (len(current), current):
            best[platform.os_version] = label
    return sorted(
        best.values(), key=lambda label: _os_version_key(labels[label]), reverse=True
    )


def pin_os(
    index: CompatibilityIndex,
    os_labels: Sequence[str],
    versions_by_language: Dict[str, List[str]],
    report: CompatReport,
) -> List[str]:
    """Replace ``*-latest`` labels some version can't be installed on (``pin-os``)."""
    result: List[str] = []
    for label in os_labels:
        chosen = label
        blockers = _blockers(index, label, versions_by_language)
        if blockers:
            alias = index.runner_labels.get(label)
            candidates = (
                pin_candidates(index.runner_labels, alias)
                if alias is not None and label.endswith("-latest")
                else []
            )
            pinned = next(
                (
                    c
                    for c in candidates
                    if not _blockers(index, c, versions_by_language)
                ),
                None,
            )
            if pinned is not None:
                chosen = pinned
                report.add(
                    f"{label} -> {pinned}: {', '.join(blockers)} - "
                    f"{_reason(index, [label])}"
                )
            else:
                report.add(
                    f"{label}: kept - {', '.join(blockers)}: "
                    f"{_reason(index, [label])}, and no pinned label supports them all"
                )
        if chosen not in result:
            result.append(chosen)
    return result
