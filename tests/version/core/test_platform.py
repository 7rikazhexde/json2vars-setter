from json2vars_setter.version.core.platform import (
    Platform,
    normalize_arch,
    platforms_from_json,
    platforms_to_json,
    supports,
)


def test_normalize_arch() -> None:
    """Upstream spellings map to x64 / arm64; unsupported ones to None"""
    assert normalize_arch("x86_64") == "x64"
    assert normalize_arch(" AMD64 ") == "x64"
    assert normalize_arch("aarch64") == "arm64"
    assert normalize_arch("arm64") == "arm64"
    assert normalize_arch("x86") is None
    assert normalize_arch("x64-freethreaded") is None


def test_matches() -> None:
    """OS + arch must match; os_version must match unless left open"""
    runner = Platform("linux", "x64", "24.04")
    assert Platform("linux", "x64", "24.04").matches(runner)
    assert Platform("linux", "x64").matches(runner)
    assert not Platform("linux", "x64", "26.04").matches(runner)
    assert not Platform("linux", "arm64", "24.04").matches(runner)
    assert not Platform("macos", "x64").matches(runner)


def test_json_round_trip() -> None:
    """Serialization is sorted and round-trips"""
    platforms = {
        Platform("windows", "x64"),
        Platform("linux", "x64", "26.04"),
        Platform("linux", "x64", "24.04"),
    }
    data = platforms_to_json(platforms)
    assert data[0] == {"os": "linux", "os_version": "24.04", "arch": "x64"}
    assert data[-1] == {"os": "windows", "os_version": None, "arch": "x64"}
    assert platforms_from_json(data) == frozenset(platforms)


def test_from_json_rejects_malformed() -> None:
    """Malformed entries are skipped; a non-list is unknown"""
    assert Platform.from_json("linux") is None
    assert Platform.from_json({"os": "solaris", "arch": "x64"}) is None
    assert Platform.from_json({"os": "linux", "arch": "ppc"}) is None
    assert Platform.from_json({"os": "linux", "arch": "x64", "os_version": 24}) is None
    assert platforms_from_json(None) is None
    assert platforms_from_json([{"os": "linux"}, "x"]) == frozenset()


def test_supports() -> None:
    """Tri-state: None for unknown support, else any-match"""
    runner = Platform("macos", "arm64", "26")
    assert supports(None, runner) is None
    assert supports(frozenset(), runner) is False
    assert supports(frozenset({Platform("macos", "arm64")}), runner) is True


def test_lookup_support() -> None:
    """Exact, partial-line union, numeric miss, and non-numeric specs"""
    from json2vars_setter.version.core.platform import lookup_support

    linux = frozenset({Platform("linux", "x64", "24.04")})
    windows = frozenset({Platform("windows", "x64")})
    table = {
        "3.13.18": linux,  # source-only security release: Linux builds only
        "3.13.17": linux | windows,
        "3.13.0rc1": frozenset({Platform("macos", "arm64")}),
        "6.2": windows,
    }
    assert lookup_support(table, "3.13.18") == linux
    assert lookup_support(table, " 3.13 ") == linux | windows
    assert lookup_support(table, "3") == linux | windows
    assert lookup_support(table, "6.2") == windows  # a release name wins
    assert lookup_support(table, "3.12") == frozenset()
    assert lookup_support(table, "3.x") is None
    assert lookup_support(table, ">=3.10") is None
