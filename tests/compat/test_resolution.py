from typing import Dict, List, Optional

import pytest
from pytest_mock import MockerFixture

from json2vars_setter.compat.policy import CompatReport
from json2vars_setter.compat.query import CompatibilityIndex
from json2vars_setter.compat.resolution import (
    OsResolution,
    concrete_label,
    live_index,
    resolve_os,
)
from json2vars_setter.compat.runners import STATIC_RUNNER_LABELS
from json2vars_setter.features.github_output import OS_RESOLUTION_CHOICES
from json2vars_setter.version.core.platform import Platform

LABELS = dict(STATIC_RUNNER_LABELS)
EVERYWHERE = frozenset(
    {
        Platform("linux", "x64", "24.04"),
        Platform("linux", "x64", "26.04"),
        Platform("macos", "arm64"),
        Platform("windows", "x64"),
    }
)
NO_2604 = EVERYWHERE - {Platform("linux", "x64", "26.04")}


def _index(
    mocker: MockerFixture, support: Dict[str, Optional[frozenset[Platform]]]
) -> CompatibilityIndex:
    fetcher = mocker.Mock()
    fetcher.get_platform_support.side_effect = lambda v: support[v]
    mocker.patch(
        "json2vars_setter.compat.resolution.get_version_fetcher", return_value=fetcher
    )
    return live_index({"python": list(support)}, LABELS)


def test_choices_mirror_github_output() -> None:
    """github_output keeps an import-free copy of the choices"""
    assert OsResolution.CHOICES == OS_RESOLUTION_CHOICES


def test_live_index(mocker: MockerFixture) -> None:
    """Known / unknown / failing lookups; unregistered languages are skipped"""
    fetcher = mocker.Mock()

    def lookup(version: str) -> Optional[frozenset[Platform]]:
        if version == "boom":
            raise RuntimeError("down")
        return {"1.0": EVERYWHERE, "2.0": None}[version]

    fetcher.get_platform_support.side_effect = lookup
    get = mocker.patch(
        "json2vars_setter.compat.resolution.get_version_fetcher", return_value=fetcher
    )
    index = live_index({"python": ["1.0", "2.0", "boom"], "cobol": ["85"]}, LABELS)
    get.assert_called_once_with("python")
    assert index.is_supported("python", "1.0", "ubuntu-latest") is True
    assert index.is_supported("python", "2.0", "ubuntu-latest") is None
    assert index.is_supported("python", "boom", "ubuntu-latest") is None
    assert index.is_supported("cobol", "85", "ubuntu-latest") is None


def test_concrete_label() -> None:
    """Aliases resolve to the canonical pinned label; unknowns to None"""
    assert concrete_label(LABELS, "ubuntu-latest") == "ubuntu-26.04"
    assert concrete_label(LABELS, "macos-latest") == "macos-26"
    assert concrete_label(LABELS, "windows-latest") == "windows-2025"
    assert concrete_label(LABELS, "self-hosted") is None
    only_alias = {"ubuntu-latest": LABELS["ubuntu-latest"]}
    assert concrete_label(only_alias, "ubuntu-latest") is None


OS = ["ubuntu-latest", "windows-latest", "macos-latest", "self-hosted"]


@pytest.mark.parametrize(
    "mode, expected",
    [
        ("none", OS),
        ("fallback", ["ubuntu-24.04", "windows-latest", "macos-latest", "self-hosted"]),
        ("pin", ["ubuntu-24.04", "windows-2025", "macos-26", "self-hosted"]),
    ],
)
def test_resolve_os(mocker: MockerFixture, mode: str, expected: List[str]) -> None:
    """none passes through; fallback moves only what's needed; pin pins the rest"""
    index = _index(mocker, {"3.14.4": NO_2604, "3.14.6": EVERYWHERE})
    report = CompatReport()
    versions = {"python": ["3.14.4", "3.14.6"]}
    assert resolve_os(index, OS, versions, mode, report) == expected
    if mode == "none":
        assert report.lines == [] and report.notes == []
    else:
        assert report.lines == [
            "ubuntu-latest -> ubuntu-24.04: python 3.14.4 - no build for "
            "ubuntu-latest (Ubuntu 26.04 x64)"
        ]
    if mode == "pin":
        assert len(report.notes) == 2


def test_resolve_os_all_compatible(mocker: MockerFixture) -> None:
    """fallback keeps *-latest when everything installs; pin collapses duplicates"""
    index = _index(mocker, {"3.14.6": EVERYWHERE})
    versions = {"python": ["3.14.6"]}
    report = CompatReport()
    assert resolve_os(index, ["ubuntu-latest"], versions, "fallback", report) == [
        "ubuntu-latest"
    ]
    assert resolve_os(
        index, ["ubuntu-latest", "ubuntu-26.04"], versions, "pin", report
    ) == ["ubuntu-26.04"]
    assert report.lines == []
