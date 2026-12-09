"""Tests for JSONC reading and comment-preserving writing (json2vars_setter.jsonc)."""

import json
from typing import Dict

import pytest

from json2vars_setter import jsonc

SOURCE = """{
    // OS legs
    "os": ["ubuntu-latest", "windows-latest"], /* keep windows */
    "versions": {
        "python": [
            "3.12", // oldest supported
            "3.13",
        ],
        "nodejs": ["20"] // LTS
    },
    "url": "http://x//y /* not a comment */ \\"quoted\\"",
}
"""


def test_strip_keeps_offsets_and_strings() -> None:
    """Comments / trailing commas become spaces; strings are untouched"""
    stripped = jsonc.strip_comments(SOURCE)
    assert len(stripped) == len(SOURCE)
    assert stripped.count("\n") == SOURCE.count("\n")
    assert "//" not in stripped.replace("http://x//y", "")
    assert '"http://x//y /* not a comment */ \\"quoted\\""' in stripped
    assert json.loads(stripped)["versions"]["python"] == ["3.12", "3.13"]


def test_strip_unterminated_block_comment() -> None:
    """An unterminated /* comment runs to the end of the text"""
    assert jsonc.strip_comments('{"a": 1} /* open\nend').strip() == '{"a": 1}'


def test_loads_and_is_plain() -> None:
    """JSONC parses; plain JSON is recognized; kwargs pass through"""
    assert jsonc.loads(SOURCE)["os"] == ["ubuntu-latest", "windows-latest"]  # type: ignore[index]
    assert jsonc.loads("[1.5]", parse_float=str) == ["1.5"]
    assert jsonc.is_plain('{"a": [1, 2]}')
    assert not jsonc.is_plain(SOURCE)
    with pytest.raises(json.JSONDecodeError):
        jsonc.loads('{"a": }')


def test_dumps_single_trailing_newline() -> None:
    """Same format the tools always wrote"""
    assert jsonc.dumps({"a": [1]}) == '{\n    "a": [\n        1\n    ]\n}\n'


def test_render_plain_or_missing_file() -> None:
    """No original / plain JSON: serialized as before, nothing dropped"""
    data: Dict[str, object] = {"os": ["ubuntu-latest"]}
    assert jsonc.render(data, None) == (jsonc.dumps(data), False)
    assert jsonc.render(data, '{"os": []}') == (jsonc.dumps(data), False)


def _updated() -> Dict[str, object]:
    data = jsonc.loads(SOURCE)
    assert isinstance(data, dict)
    data["versions"]["python"] = ["3.13", "3.14"]
    data["versions"]["go"] = ["1.24"]
    return data


def test_render_keeps_comments() -> None:
    """Only changed values are replaced; new keys are inserted; comments survive"""
    data = _updated()
    text, dropped = jsonc.render(data, SOURCE)
    assert not dropped
    assert jsonc.loads(text) == data
    for comment in ("// OS legs", "/* keep windows */", "// LTS"):
        assert comment in text
    assert (
        '"nodejs": ["20"], // LTS\n        "go": [\n            "1.24"\n        ]'
        in text
    )
    assert '"os": ["ubuntu-latest", "windows-latest"], /* keep windows */' in text


def test_render_unchanged_is_identical() -> None:
    """Nothing changed: the original text is returned as-is"""
    data = jsonc.loads(SOURCE)
    assert isinstance(data, dict)
    assert jsonc.render(data, SOURCE) == (SOURCE, False)


def test_render_adds_after_existing_trailing_comma() -> None:
    """A trailing comma after the last member is reused, not doubled"""
    source = '{\n    "a": 1, // note\n}\n'
    text, dropped = jsonc.render({"a": 1, "b": 2}, source)
    assert not dropped
    assert text == '{\n    "a": 1, // note\n    "b": 2\n}\n'


def test_render_replaces_last_member_and_adds() -> None:
    """The last member can change and get a sibling in the same write"""
    source = '{\n    // c\n    "a": [1]\n}'
    text, _ = jsonc.render({"a": [2], "b": "x"}, source)
    assert jsonc.loads(text) == {"a": [2], "b": "x"}
    assert text.startswith("{\n    // c\n")


@pytest.mark.parametrize(
    "source, data",
    [
        # a key was removed
        ('{"a": 1, "b": 2 /* c */}', {"a": 1}),
        # nested object lost a key
        ('{"v": {"a": 1, "b": 2}} // c', {"v": {"a": 1}}),
        # empty object: nowhere to anchor an insertion
        ("{} // c", {"a": 1}),
        # top level is not an object
        ("[1] // c", {"a": 1}),
        # not parseable at all
        ('{"a": } // c', {"a": 1}),
    ],
)
def test_render_falls_back_when_not_spliceable(
    source: str, data: Dict[str, object]
) -> None:
    """Unsupported changes are re-serialized and reported as dropped comments"""
    assert jsonc.render(data, source) == (jsonc.dumps(data), True)


def test_render_nested_object_replaced_by_scalar() -> None:
    """A nested object replaced by a non-object value is spliced as a whole"""
    text, dropped = jsonc.render({"v": [1]}, '{"v": {"a": 1}} // c')
    assert not dropped
    assert jsonc.loads(text) == {"v": [1]}


@pytest.mark.parametrize("source", ['{"a" 1} // c', '{"a": 1 "b": 2} // c'])
def test_parse_object_errors(source: str) -> None:
    """Malformed members are reported to the caller"""
    with pytest.raises(ValueError):
        jsonc._parse_object(jsonc.strip_comments(source), 0)
