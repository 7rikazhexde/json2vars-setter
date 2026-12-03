from pathlib import Path

from pytest_mock import MockerFixture

from json2vars_setter.compat import CompatibilityIndex, load_index
from json2vars_setter.compat.runners import STATIC_RUNNER_LABELS
from json2vars_setter.version.core.utils import JsonObject

CACHE: JsonObject = {
    "metadata": {},
    "languages": {
        "python": {
            "recent_releases": [
                "garbage",
                {
                    "version": "3.14.4",
                    "platforms": [
                        {"os": "linux", "os_version": "24.04", "arch": "x64"},
                        {"os": "macos", "os_version": None, "arch": "arm64"},
                        {"os": "windows", "os_version": None, "arch": "x64"},
                    ],
                },
                {"version": "3.14.6", "platforms": []},
                {"version": "3.13.9"},
            ]
        },
        "ruby": {"recent_releases": "not-a-list"},
        "go": "not-a-dict",
    },
}


def _index() -> CompatibilityIndex:
    return CompatibilityIndex(CACHE, dict(STATIC_RUNNER_LABELS))


def test_is_supported() -> None:
    """True / False from platform data; None when anything is unknown"""
    index = _index()
    assert index.is_supported("python", "3.14.4", "ubuntu-24.04") is True
    assert index.is_supported("python", "3.14.4", "ubuntu-latest") is False
    assert index.is_supported("python", "3.14.4", "macos-latest") is True
    assert index.is_supported("python", "3.14.4", "macos-15-intel") is False
    assert index.is_supported("python", "3.14.6", "ubuntu-24.04") is False
    assert index.is_supported("python", "3.13.9", "ubuntu-24.04") is None
    assert index.is_supported("python", "9.9.9", "ubuntu-24.04") is None
    assert index.is_supported("python", "3.14.4", "self-hosted") is None
    assert index.is_supported("ruby", "3.4.0", "ubuntu-24.04") is None
    assert index.is_supported("go", "1.25.0", "ubuntu-24.04") is None
    assert index.is_supported("rust", "1.0.0", "ubuntu-24.04") is None


def test_is_supported_without_languages_section() -> None:
    """A cache without a languages section is all-unknown"""
    index = CompatibilityIndex({}, dict(STATIC_RUNNER_LABELS))
    assert index.is_supported("python", "3.14.4", "ubuntu-24.04") is None


def test_compatible_labels() -> None:
    """Matching labels, sorted; unknown labels excluded; None when unknown"""
    index = _index()
    assert index.compatible_labels(
        "python", "3.14.4", ["ubuntu-latest", "ubuntu-24.04", "macos-latest", "x"]
    ) == ["macos-latest", "ubuntu-24.04"]
    every = index.compatible_labels("python", "3.14.4")
    assert every is not None
    assert "windows-latest" in every and "ubuntu-latest" not in every
    assert index.compatible_labels("python", "3.14.6") == []
    assert index.compatible_labels("python", "3.13.9") is None


def test_load_index(tmp_path: Path, mocker: MockerFixture) -> None:
    """load_index combines the cache file with the resolved runner labels"""
    cache_file = tmp_path / "cache.json"
    load = mocker.patch(
        "json2vars_setter.compat.query.load_runner_labels",
        return_value={"ubuntu-latest": STATIC_RUNNER_LABELS["ubuntu-24.04"]},
    )
    index = load_index(cache_file, max_age_days=2, fetch=False)
    load.assert_called_once_with(cache_file, max_age_days=2, fetch=False)
    assert index.runner_labels["ubuntu-latest"].os_version == "24.04"
    assert index.cache_data["languages"] == {}


def test_load_index_default_path(mocker: MockerFixture) -> None:
    """Without a path the action's default cache file is used"""
    from json2vars_setter.features.version_cache import DEFAULT_CACHE_FILE

    load = mocker.patch(
        "json2vars_setter.compat.query.load_runner_labels", return_value={}
    )
    cache_cls = mocker.patch("json2vars_setter.features.version_cache.VersionCache")
    load_index()
    load.assert_called_once_with(DEFAULT_CACHE_FILE, max_age_days=1, fetch=True)
    cache_cls.assert_called_once_with(DEFAULT_CACHE_FILE)
