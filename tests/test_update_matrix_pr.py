"""Keep the update-matrix-pr reusable workflow wired to every action strategy input."""

import re
from pathlib import Path
from typing import Set

ROOT = Path(__file__).resolve().parent.parent
ACTION = ROOT / "action.yml"
WORKFLOW = ROOT / ".github" / "workflows" / "update-matrix-pr.yml"


def _action_language_strategies() -> Set[str]:
    """``<lang>`` of every ``<lang>-strategy`` input in action.yml."""
    names = re.findall(
        r"^  ([a-z]+)-strategy:\s*$", ACTION.read_text(encoding="utf-8"), re.M
    )
    return {name for name in names if name != "update"}


def test_every_language_strategy_is_passed_through() -> None:
    """Each language strategy comes from the `strategies` JSON input, by name."""
    text = WORKFLOW.read_text(encoding="utf-8")
    wired = re.findall(
        r"^\s+([a-z]+)-strategy: \$\{\{ fromJSON\(inputs\.strategies\)\.([a-z]+) \|\| '' \}\}$",
        text,
        re.M,
    )
    assert all(key == lang for key, lang in wired)
    assert {lang for lang, _ in wired} == _action_language_strategies()
