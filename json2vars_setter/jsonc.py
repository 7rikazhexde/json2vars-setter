"""
JSONC support for the matrix JSON: ``//`` and ``/* */`` comments and trailing commas.

Reading strips comments and trailing commas (outside strings) and hands the result to
the standard ``json`` module. Every removed character becomes a space (newlines are
kept), so offsets, line and column numbers in the stripped text match the original.

Writing back (``update-matrix`` / the ``use-cache`` template) keeps the comments:
:func:`render` splices only the values that changed into the original text and inserts
new keys, instead of re-serializing the whole document. Plain JSON (no comments, no
trailing commas) is serialized exactly as before.
"""

import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

INDENT = 4

_DECODER = json.JSONDecoder()


def strip_comments(text: str) -> str:
    """
    Blank out comments and trailing commas outside strings, keeping every offset.

    Args:
        text: JSONC (or plain JSON) text

    Returns:
        Text of the same length that the ``json`` module can parse
    """
    chars = list(text)
    i, n = 0, len(text)
    in_string = False
    while i < n:
        c = text[i]
        if in_string:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_string = False
            i += 1
        elif c == '"':
            in_string = True
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                chars[i] = " "
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            for j in range(i, end):
                if chars[j] != "\n":
                    chars[j] = " "
            i = end
        else:
            i += 1
    _blank_trailing_commas(chars)
    return "".join(chars)


def _blank_trailing_commas(chars: List[str]) -> None:
    """Replace each ``,`` followed only by whitespace and ``]`` / ``}`` (in place)."""
    in_string = False
    i = 0
    while i < len(chars):
        c = chars[i]
        if in_string:
            if c == "\\":
                i += 2
                continue
            in_string = c != '"'
        elif c == '"':
            in_string = True
        elif c == ",":
            j = i + 1
            while j < len(chars) and chars[j].isspace():
                j += 1
            if j < len(chars) and chars[j] in "]}":
                chars[i] = " "
        i += 1


def is_plain(text: str) -> bool:
    """True when ``text`` has no comments or trailing commas (plain JSON)."""
    return strip_comments(text) == text


def loads(text: str, **kwargs: object) -> object:
    """``json.loads`` that also accepts JSONC; keyword arguments are passed through."""
    return json.loads(strip_comments(text), **kwargs)  # type: ignore[arg-type]


def dumps(data: object) -> str:
    """Serialize like the tools always have: 4-space indent, one trailing newline."""
    content = json.dumps(data, indent=INDENT)
    return content if content.endswith("\n") else content + "\n"


def render(data: Dict[str, object], original: Optional[str]) -> Tuple[str, bool]:
    """
    Text to write for ``data``, keeping the comments of ``original`` when it has any.

    Args:
        data: The new document
        original: The file's current text (None if it doesn't exist yet)

    Returns:
        ``(text, comments_dropped)``; ``comments_dropped`` is True only when the
        original had comments but the change could not be spliced in (e.g. a key was
        removed), so the document was re-serialized without them
    """
    if original is None or is_plain(original):
        return dumps(data), False
    preserved = _splice(original, data)
    if preserved is None:
        return dumps(data), True
    return preserved, False


@dataclass
class _Member:
    key_start: int
    value_start: int
    value_end: int
    node: Optional["_Object"] = None


@dataclass
class _Object:
    members: Dict[str, _Member] = field(default_factory=dict)


def _skip_ws(s: str, i: int) -> int:
    while i < len(s) and s[i].isspace():
        i += 1
    return i


def _parse_object(s: str, i: int) -> Tuple[_Object, int]:
    """Parse the object starting at ``s[i] == '{'``; returns it and the end offset."""
    obj = _Object()
    i = _skip_ws(s, i + 1)
    if s[i] == "}":
        return obj, i + 1
    while True:
        key_start = i
        key, i = _DECODER.raw_decode(s, i)
        i = _skip_ws(s, i)
        if s[i] != ":":
            raise ValueError(f"expected ':' at offset {i}")
        value_start = _skip_ws(s, i + 1)
        node: Optional[_Object] = None
        if s[value_start] == "{":
            node, i = _parse_object(s, value_start)
        else:
            _, i = _DECODER.raw_decode(s, value_start)
        obj.members[str(key)] = _Member(key_start, value_start, i, node)
        i = _skip_ws(s, i)
        if s[i] == ",":
            i = _skip_ws(s, i + 1)
            continue
        if s[i] == "}":
            return obj, i + 1
        raise ValueError(f"expected ',' or '}}' at offset {i}")


def _line_indent(text: str, offset: int) -> str:
    """Leading whitespace of the line containing ``offset``."""
    start = text.rfind("\n", 0, offset) + 1
    end = start
    while end < len(text) and text[end] in " \t":
        end += 1
    return text[start:end]


def _format(value: object, indent: str) -> str:
    """``value`` as indented JSON whose continuation lines start at ``indent``."""
    return json.dumps(value, indent=INDENT).replace("\n", "\n" + indent)


Edit = Tuple[int, int, str]


def _diff(
    original: str,
    node: _Object,
    old: Dict[str, object],
    new: Dict[str, object],
    edits: List[Edit],
) -> bool:
    """Collect the edits turning ``old`` into ``new``; False if not spliceable."""
    if set(old) - set(new) or not node.members:
        return False
    last = max(node.members.values(), key=lambda m: m.value_end)
    for key, value in new.items():
        member = node.members.get(key)
        if member is None:
            continue
        before = old[key]
        if before == value:
            continue
        if member.node is not None and isinstance(value, dict):
            if not _diff(original, member.node, before, value, edits):  # type: ignore[arg-type]
                return False
            continue
        indent = _line_indent(original, member.key_start)
        edits.append((member.value_start, member.value_end, _format(value, indent)))
    added = [key for key in new if key not in old]
    if added:
        indent = _line_indent(original, last.key_start)
        line_end = original.find("\n", last.value_end)
        line_end = len(original) if line_end == -1 else line_end
        after = original[last.value_end : line_end].lstrip()
        if not after.startswith(","):
            edits.append((last.value_end, last.value_end, ","))
        text = "".join(
            f"\n{indent}{json.dumps(key)}: {_format(new[key], indent)},"
            for key in added
        )
        edits.append((line_end, line_end, text[:-1]))
    return True


def _splice(original: str, data: Dict[str, object]) -> Optional[str]:
    """``original`` with only the changed values of ``data`` replaced, or None."""
    s = strip_comments(original)
    try:
        old = json.loads(s)
        start = _skip_ws(s, 0)
        if not isinstance(old, dict) or s[start] != "{":
            return None
        root, _ = _parse_object(s, start)
    except (ValueError, IndexError):
        return None
    edits: List[Edit] = []
    if not _diff(original, root, old, data, edits):
        return None
    result = original
    # Apply from the end so earlier offsets stay valid; at the same offset the edit
    # collected later goes first, so it ends up after the earlier one (",", then the
    # inserted members when the last value ends its line).
    ordered = sorted(enumerate(edits), key=lambda e: (e[1][0], e[0]), reverse=True)
    for _, (begin, end, replacement) in ordered:
        result = result[:begin] + replacement + result[end:]
    return result
