from datetime import timedelta
from pathlib import Path
from typing import Optional
from unittest.mock import Mock

import pytest
import requests
from pytest_mock import MockerFixture

from json2vars_setter.compat import runners
from json2vars_setter.compat.runners import (
    RUNNER_IMAGES_README_URL,
    STATIC_RUNNER_LABELS,
    fetch_runner_labels,
    labels_from_json,
    labels_to_json,
    load_runner_labels,
    parse_runner_images_readme,
    resolve_runner_labels,
)
from json2vars_setter.version.core.platform import Platform
from json2vars_setter.version.core.utils import JsonObject, get_utc_now

README = """
# Available Images

| Image | Architecture | YAML Label | Included Software |
| --------------------|--------------|---------------------|------------------|
| Ubuntu 26.04<br>![Endpoint Badge](https://x/ubuntu26.json) | x64 | `ubuntu-latest` or `ubuntu-26.04` | [ubuntu-26.04] |
| Ubuntu 24.04 Arm64<br>![b](https://x) | arm64 | `ubuntu-24.04-arm` | [ubuntu-24.04-arm64] |
| Ubuntu Slim<br>![b](https://x) | x64 | `ubuntu-slim` | [ubuntu-slim] |
| Xcode 27<br>![b](https://x) | arm64 | `xcode-27` | [xcode-27] |
| macOS 26 Arm64<br>![b](https://x) | arm64 | `macos-latest`, `macos-26` or `macos-26-xlarge` | [m] |
| macOS 15<br>![b](https://x) | x64 | `macos-15-large`, or `macos-15-intel` | [m] |
| Windows Server 2025<br>![b](https://x) | x64 | `windows-latest`, `windows-2025` | [w] |
| Windows 11 Arm64 with Visual Studio 2026<br>![b](https://x) | arm64 | `windows-11-arm` | [w] |
| Weird OS | x64 | `weird` | [w] |
| Ubuntu 22.04 | sparc | `ubuntu-22.04-sparc` | [u] |
| short | row |

| Tool name | Installation strategy |
| Java      | all LTS versions |
"""


def _response(text: str = README) -> Mock:
    response = Mock()
    response.text = text
    response.raise_for_status.return_value = None
    return response


def test_parse_runner_images_readme() -> None:
    """Every label of an OS-release row is mapped; other rows are skipped"""
    labels = parse_runner_images_readme(README)
    assert labels == {
        "ubuntu-latest": Platform("linux", "x64", "26.04"),
        "ubuntu-26.04": Platform("linux", "x64", "26.04"),
        "ubuntu-24.04-arm": Platform("linux", "arm64", "24.04"),
        "macos-latest": Platform("macos", "arm64", "26"),
        "macos-26": Platform("macos", "arm64", "26"),
        "macos-26-xlarge": Platform("macos", "arm64", "26"),
        "macos-15-large": Platform("macos", "x64", "15"),
        "macos-15-intel": Platform("macos", "x64", "15"),
        "windows-latest": Platform("windows", "x64", "2025"),
        "windows-2025": Platform("windows", "x64", "2025"),
        "windows-11-arm": Platform("windows", "arm64", "11"),
    }


def test_static_table_aliases() -> None:
    """The bundled fallback resolves the moving *-latest aliases"""
    assert STATIC_RUNNER_LABELS["ubuntu-latest"] == STATIC_RUNNER_LABELS["ubuntu-26.04"]
    assert STATIC_RUNNER_LABELS["macos-latest"] == STATIC_RUNNER_LABELS["macos-26"]
    assert (
        STATIC_RUNNER_LABELS["windows-latest"] == STATIC_RUNNER_LABELS["windows-2025"]
    )


def test_fetch_runner_labels_success() -> None:
    """A fetched README is parsed"""
    session = Mock()
    session.get.return_value = _response()
    labels = fetch_runner_labels(session)
    assert labels is not None and "ubuntu-latest" in labels
    session.get.assert_called_once_with(RUNNER_IMAGES_README_URL, timeout=10)


def test_fetch_runner_labels_default_session(mocker: MockerFixture) -> None:
    """Without a session a new requests.Session is used"""
    get = mocker.patch.object(requests.Session, "get", return_value=_response())
    assert fetch_runner_labels() is not None
    get.assert_called_once()


def test_fetch_runner_labels_http_error() -> None:
    """Network errors yield None"""
    session = Mock()
    session.get.side_effect = requests.exceptions.ConnectionError("down")
    assert fetch_runner_labels(session) is None


def test_fetch_runner_labels_no_table() -> None:
    """A README without the table yields None"""
    session = Mock()
    session.get.return_value = _response("# nothing here")
    assert fetch_runner_labels(session) is None


def test_labels_json_round_trip() -> None:
    """Label maps serialize sorted and round-trip; junk is dropped"""
    data = labels_to_json(STATIC_RUNNER_LABELS)
    assert list(data) == sorted(STATIC_RUNNER_LABELS)
    assert labels_from_json(data) == STATIC_RUNNER_LABELS
    assert labels_from_json(None) is None
    assert labels_from_json({"x": "bad"}) is None


def _cache(fetched_at: Optional[str], labels: JsonObject) -> JsonObject:
    entry: JsonObject = {"labels": labels}
    if fetched_at is not None:
        entry["fetched_at"] = fetched_at
    return {"metadata": {"runner_labels": entry}, "languages": {}}


CACHED: JsonObject = {
    "ubuntu-latest": {"os": "linux", "os_version": "24.04", "arch": "x64"}
}


def test_resolve_uses_fresh_cache() -> None:
    """A fresh cached map is returned without fetching"""
    session = Mock()
    data = _cache(get_utc_now().isoformat(), CACHED)
    labels = resolve_runner_labels(data, session=session)
    assert labels["ubuntu-latest"].os_version == "24.04"
    session.get.assert_not_called()


@pytest.mark.parametrize(
    "fetched_at",
    [None, "not-a-date", (get_utc_now() - timedelta(days=3)).isoformat()],
)
def test_resolve_refetches_stale_cache(fetched_at: Optional[str]) -> None:
    """Missing / invalid / expired timestamps trigger a fetch stored in metadata"""
    session = Mock()
    session.get.return_value = _response()
    data = _cache(fetched_at, CACHED)
    labels = resolve_runner_labels(data, session=session)
    assert labels["ubuntu-latest"].os_version == "26.04"
    metadata = data["metadata"]
    assert isinstance(metadata, dict)
    stored = metadata["runner_labels"]
    assert stored["source"] == RUNNER_IMAGES_README_URL
    assert stored["labels"]["ubuntu-latest"]["os_version"] == "26.04"


def test_resolve_force_and_missing_metadata() -> None:
    """force refetches; a non-dict metadata section is replaced"""
    session = Mock()
    session.get.return_value = _response()
    data: JsonObject = {"metadata": "broken"}
    labels = resolve_runner_labels(data, force=True, session=session)
    assert "macos-latest" in labels
    assert isinstance(data["metadata"], dict)


def test_resolve_falls_back_to_stale_cache() -> None:
    """A failed fetch keeps the stale cached map"""
    session = Mock()
    session.get.side_effect = requests.exceptions.Timeout("slow")
    data = _cache(None, CACHED)
    labels = resolve_runner_labels(data, session=session)
    assert labels["ubuntu-latest"].os_version == "24.04"


def test_resolve_falls_back_to_static() -> None:
    """No cache and no network -> the bundled static table"""
    labels = resolve_runner_labels({}, fetch=False)
    assert labels == STATIC_RUNNER_LABELS
    assert labels is not STATIC_RUNNER_LABELS


def test_load_runner_labels_saves_only_on_refresh(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    """The cache file is written when the map was refreshed, not otherwise"""
    cache_file = tmp_path / "cache.json"
    mocker.patch.object(
        runners, "fetch_runner_labels", return_value=dict(STATIC_RUNNER_LABELS)
    )
    labels = load_runner_labels(cache_file)
    assert labels == STATIC_RUNNER_LABELS
    assert '"runner_labels"' in cache_file.read_text()

    mtime = cache_file.stat().st_mtime_ns
    assert load_runner_labels(cache_file) == STATIC_RUNNER_LABELS
    assert cache_file.stat().st_mtime_ns == mtime


def test_load_runner_labels_default_path(mocker: MockerFixture) -> None:
    """Without a path the action's default cache file is used"""
    cache_cls = mocker.patch("json2vars_setter.features.version_cache.VersionCache")
    cache_cls.return_value.data = {}
    assert load_runner_labels(fetch=False) == STATIC_RUNNER_LABELS
    from json2vars_setter.features.version_cache import DEFAULT_CACHE_FILE

    cache_cls.assert_called_once_with(DEFAULT_CACHE_FILE)
    cache_cls.return_value.save.assert_not_called()
