from pathlib import Path
from typing import List

import pytest

from json2vars_setter.compat.policy import (
    CompatPolicy,
    CompatReport,
    describe_label,
    filter_versions,
    incompatible_labels,
    pin_candidates,
    pin_os,
    substitute_versions,
    version_key,
)
from json2vars_setter.compat.query import CompatibilityIndex
from json2vars_setter.compat.runners import STATIC_RUNNER_LABELS
from json2vars_setter.version.core.utils import JsonObject

U24: JsonObject = {"os": "linux", "os_version": "24.04", "arch": "x64"}
U26: JsonObject = {"os": "linux", "os_version": "26.04", "arch": "x64"}
MAC: JsonObject = {"os": "macos", "os_version": None, "arch": "arm64"}
WIN: JsonObject = {"os": "windows", "os_version": None, "arch": "x64"}


def _release(version: str, *platforms: JsonObject) -> JsonObject:
    return {"version": version, "platforms": list(platforms)}


CACHE: JsonObject = {
    "languages": {
        "python": {
            "recent_releases": [
                _release("3.14.6", U24, U26, MAC, WIN),
                _release("3.14.5", U24, MAC, WIN),
                _release("3.14.4", U24, MAC, WIN),
                _release("3.13.9", U24, U26, MAC, WIN),
                _release("3.12.1"),
                {"version": "3.11.0"},
            ]
        }
    }
}
OS = ["ubuntu-latest", "windows-latest", "macos-latest"]


@pytest.fixture
def index() -> CompatibilityIndex:
    return CompatibilityIndex(CACHE, dict(STATIC_RUNNER_LABELS))


def test_policy_choices() -> None:
    """CLI choices list every policy, none first"""
    assert CompatPolicy.CHOICES == ("none", "drop-versions", "pin-os")


def test_version_key() -> None:
    """Numeric parts sort numerically; text parts don't crash"""
    assert version_key("3.14.10") > version_key("3.14.9")
    assert sorted(["1.0-rc", "1.0.1", "1.0"], key=version_key) == [
        "1.0",
        "1.0.1",
        "1.0-rc",
    ]


def test_describe_label(index: CompatibilityIndex) -> None:
    """Known labels show the OS they currently run"""
    assert describe_label(index, "ubuntu-latest") == "ubuntu-latest (Ubuntu 26.04 x64)"
    assert describe_label(index, "self-hosted") == "self-hosted"


def test_incompatible_labels(index: CompatibilityIndex) -> None:
    """Failing labels, empty when installable, None when unknown everywhere"""
    assert incompatible_labels(index, "python", "3.14.5", OS) == ["ubuntu-latest"]
    assert incompatible_labels(index, "python", "3.14.6", OS) == []
    assert incompatible_labels(index, "python", "3.11.0", OS) is None
    assert incompatible_labels(index, "python", "3.14.5", ["self-hosted"]) is None


def test_report_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Changes are appended to the job summary; nothing is written when empty"""
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    CompatReport().write_summary()
    assert not summary.exists()

    report = CompatReport()
    report.add("python 3.14.5: dropped")
    report.write_summary("Title")
    assert summary.read_text() == "### Title\n\n- python 3.14.5: dropped\n\n"


def test_report_summary_outside_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without GITHUB_STEP_SUMMARY the report is only logged"""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    report = CompatReport()
    report.add("x")
    report.write_summary()
    assert report.lines == ["x"]


def test_filter_versions(index: CompatibilityIndex) -> None:
    """Incompatible versions are dropped and reported; unknown ones kept"""
    report = CompatReport()
    kept = filter_versions(
        index, "python", ["3.14.6", "3.14.5", "3.11.0", "3.13.9"], OS, report
    )
    assert kept == ["3.14.6", "3.11.0", "3.13.9"]
    assert report.lines == [
        "python 3.14.5: dropped - no build for ubuntu-latest (Ubuntu 26.04 x64)"
    ]


def test_filter_versions_limit(index: CompatibilityIndex) -> None:
    """With a limit, versions past it are neither checked nor reported"""
    report = CompatReport()
    kept = filter_versions(
        index, "python", ["3.14.6", "3.13.9", "3.14.5"], OS, report, limit=2
    )
    assert kept == ["3.14.6", "3.13.9"]
    assert report.lines == []


def test_substitute_versions(index: CompatibilityIndex) -> None:
    """Swap for the newest older installable release of the same line, else drop"""
    candidates = ["3.14.6", "3.14.5", "3.14.4", "3.13.9", "3.12.1", "3.11.0"]
    lax = CompatibilityIndex(
        {
            "languages": {
                "python": {
                    "recent_releases": [
                        _release("3.14.5", U24),
                        _release("3.14.3", U24, U26, MAC, WIN),
                        _release("3.13.9", U24),
                    ]
                }
            }
        },
        dict(STATIC_RUNNER_LABELS),
    )
    report = CompatReport()
    result = substitute_versions(
        lax,
        "python",
        ["3.14.5", "3.13.9", "3.11.0"],
        [*candidates, "3.14.3"],
        OS,
        report,
    )
    assert result == ["3.14.3", "3.11.0"]
    assert report.lines[0].startswith(
        "python 3.14.5 -> 3.14.3: 3.14.5 has no build for"
    )
    assert report.lines[1].startswith("python 3.13.9: dropped - no build for")
    assert report.lines[1].endswith("no installable 3.13.x release was found")
    # ASCII-only so the report logs safely on Windows (cp1252) consoles
    assert all(line.isascii() for line in report.lines)


def test_substitute_versions_keeps_compatible_once(index: CompatibilityIndex) -> None:
    """Installable versions are kept and duplicates collapse"""
    report = CompatReport()
    result = substitute_versions(
        index, "python", ["3.14.6", "3.14.6"], ["3.14.6"], OS, report
    )
    assert result == ["3.14.6"]
    assert report.lines == []


def test_pin_candidates() -> None:
    """Same OS / arch, other release, canonical label, newest first"""
    labels = dict(STATIC_RUNNER_LABELS)
    assert pin_candidates(labels, labels["ubuntu-latest"]) == [
        "ubuntu-24.04",
        "ubuntu-22.04",
    ]
    assert pin_candidates(labels, labels["macos-latest"]) == ["macos-15"]
    assert pin_candidates(labels, labels["windows-latest"]) == ["windows-2022"]


def test_pin_os(index: CompatibilityIndex) -> None:
    """*-latest is pinned when needed; others kept with a report; no duplicates"""
    report = CompatReport()
    result = pin_os(
        index,
        ["ubuntu-latest", "ubuntu-24.04", "windows-latest", "macos-latest"],
        {"python": ["3.14.6", "3.14.5"]},
        report,
    )
    assert result == ["ubuntu-24.04", "windows-latest", "macos-latest"]
    assert report.lines == [
        "ubuntu-latest -> ubuntu-24.04: python 3.14.5 - no build for "
        "ubuntu-latest (Ubuntu 26.04 x64)"
    ]


def test_pin_os_no_candidate(index: CompatibilityIndex) -> None:
    """Without an installable pinned label, or for pinned labels, keep + report"""
    report = CompatReport()
    versions: dict[str, List[str]] = {"python": ["3.14.5"]}
    no_pin = CompatibilityIndex(
        CACHE, {"ubuntu-latest": STATIC_RUNNER_LABELS["ubuntu-latest"]}
    )
    assert pin_os(no_pin, ["ubuntu-latest"], versions, report) == ["ubuntu-latest"]
    assert pin_os(index, ["ubuntu-26.04"], versions, report) == ["ubuntu-26.04"]
    assert len(report.lines) == 2
    assert all("no pinned label supports them all" in line for line in report.lines)


def test_report_notes_in_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Notes alone still produce a summary, after the warnings"""
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    report = CompatReport()
    report.note("macos-latest -> macos-26: pinned")
    report.write_summary("T")
    assert summary.read_text() == "### T\n\n- macos-latest -> macos-26: pinned\n\n"
