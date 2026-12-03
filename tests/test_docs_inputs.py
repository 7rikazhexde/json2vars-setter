"""Keep docs/reference/inputs.md in sync with the inputs declared in action.yml."""

import re
from pathlib import Path
from typing import Dict, List, Optional

import pytest

ROOT = Path(__file__).resolve().parent.parent
ACTION = ROOT / "action.yml"
INPUTS_DOC = ROOT / "docs" / "reference" / "inputs.md"


def _inputs() -> Dict[str, Optional[str]]:
    """Input name -> default (None if absent), read from action.yml's ``inputs:``."""
    inputs: Dict[str, Optional[str]] = {}
    in_inputs = False
    current: Optional[str] = None
    for line in ACTION.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\S", line):
            in_inputs = line.rstrip() == "inputs:"
            continue
        if not in_inputs:
            continue
        name = re.match(r"^  ([a-z][a-z0-9-]*):\s*$", line)
        if name:
            current = name.group(1)
            inputs[current] = None
            continue
        default = re.match(r"^    default:\s*'?([^'#]*?)'?\s*(#.*)?$", line)
        if default and current:
            inputs[current] = default.group(1)
    return inputs


def _table_rows() -> List[str]:
    """Table rows of the input sections (everything before ``## Outputs``)."""
    inputs_part = INPUTS_DOC.read_text(encoding="utf-8").split("\n## Outputs", 1)[0]
    return [line for line in inputs_part.splitlines() if line.startswith("| `")]


def test_action_inputs_are_parsed() -> None:
    inputs = _inputs()
    assert inputs["json-file"] == ".github/json2vars-setter/matrix.json"
    assert inputs["update-matrix"] == "false"  # default followed by a comment
    assert "update-strategy" in inputs and inputs["update-strategy"] is None


@pytest.mark.parametrize("name", sorted(_inputs()))
def test_every_input_is_documented_with_its_default(name: str) -> None:
    rows = [row for row in _table_rows() if f"`{name}`" in row]
    default = _inputs()[name]
    if not default:
        # inputs without a default (the per-language strategies) may be listed
        # outside the tables, e.g. under the `<lang>-strategy` row
        assert f"`{name}`" in INPUTS_DOC.read_text(encoding="utf-8"), (
            f"action.yml input '{name}' is missing from {INPUTS_DOC.name}"
        )
    else:
        assert rows, f"action.yml input '{name}' is missing from {INPUTS_DOC.name}"
        assert any(f"`{default}`" in row for row in rows), (
            f"'{name}' row in {INPUTS_DOC.name} does not show its default `{default}`"
        )


def test_no_unknown_inputs_are_documented() -> None:
    known = set(_inputs())
    documented = {
        match
        for row in _table_rows()
        for match in re.findall(r"`([a-z][a-z0-9-]*)`", row.split("|")[1])
        if match != "lang"
    }
    assert documented <= known, (
        f"documented but not in action.yml: {documented - known}"
    )
