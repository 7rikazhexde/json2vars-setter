"""Read a real .jsonc file through every stage (parse, update-matrix, use-cache template)."""

import json
import shutil
from pathlib import Path
from typing import Dict

import pytest
from _pytest.monkeypatch import MonkeyPatch

from json2vars_setter import jsonc
from json2vars_setter.features import github_output
from json2vars_setter.features.matrix_update import load_json_file, save_json_file
from json2vars_setter.features.version_cache import generate_version_template
from json2vars_setter.version.core.utils import JsonObject

FIXTURE = Path(__file__).parent / "python_project_matrix.jsonc"
PLAIN = Path(__file__).parent / "python_project_matrix.json"
COMMENTS = (
    "// oldest supported",
    "/* Runner labels for the test matrix */",
    "// JSONC fixture",
)


@pytest.fixture
def matrix(tmp_path: Path) -> Path:
    """A writable copy of the .jsonc fixture"""
    path = tmp_path / "matrix.jsonc"
    shutil.copy(FIXTURE, path)
    return path


def test_fixture_matches_plain_json() -> None:
    """The .jsonc fixture holds the same data as the plain JSON fixture (+ one key)"""
    data = jsonc.loads(FIXTURE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert data.pop("docs_url") == "https://example.com/a//b/*not-a-comment*/"
    assert data == json.loads(PLAIN.read_text(encoding="utf-8"))


def test_parse_jsonc_file_sets_outputs(matrix: Path, monkeypatch: MonkeyPatch) -> None:
    """github_output.main reads the .jsonc file into the same outputs as plain JSON"""
    outputs: Dict[Path, str] = {}
    for source in (matrix, PLAIN):
        output_file = (
            source.with_suffix(".out")
            if source == matrix
            else matrix.parent / "plain.out"
        )
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        github_output.main([str(source)])
        outputs[source] = output_file.read_text(encoding="utf-8")

    jsonc_out = outputs[matrix]
    assert 'OS=["ubuntu-latest", "windows-latest", "macos-latest"]' in jsonc_out
    assert 'VERSIONS_PYTHON=["3.10", "3.11", "3.12", "3.13", "3.14"]' in jsonc_out
    assert "GHPAGES_BRANCH=gh-gapes" in jsonc_out
    # Every output of the plain fixture is produced identically from the .jsonc
    assert set(outputs[PLAIN].splitlines()) <= set(jsonc_out.splitlines())


def test_update_matrix_round_trip_keeps_comments(matrix: Path) -> None:
    """update-matrix's load/save keeps every comment and only changes the versions"""
    data = load_json_file(str(matrix))
    data["versions"] = {"python": ["3.13", "3.14"], "go": ["1.24"]}
    save_json_file(str(matrix), data)

    text = matrix.read_text(encoding="utf-8")
    # Comments outside the changed value survive...
    for comment in (*COMMENTS[1:], "/* trailing comma on the last member */"):
        assert comment in text
    # ...but a comment *inside* a replaced value goes with it (documented limit)
    assert COMMENTS[0] not in text
    assert load_json_file(str(matrix)) == data


def test_use_cache_template_keeps_comments(matrix: Path) -> None:
    """The use-cache template regenerated into the .jsonc file keeps its comments"""
    cache: JsonObject = {
        "languages": {
            "python": {
                "latest": "3.14.2",
                "stable": "3.13.9",
                "recent_releases": [
                    {"version": "3.14.2", "prerelease": False},
                    {"version": "3.13.9", "prerelease": False},
                ],
            }
        }
    }
    before = jsonc.loads(matrix.read_text(encoding="utf-8"))
    assert isinstance(before, dict)

    generate_version_template(cache, matrix, matrix, output_count=2)

    text = matrix.read_text(encoding="utf-8")
    assert "/* Runner labels for the test matrix */" in text
    result = jsonc.loads(text)
    assert isinstance(result, dict)
    assert result["os"] == before["os"]
    assert result["versions"] == {"python": ["3.14.2", "3.13.9"]}
    # A key the template does not manage is kept, not dropped
    assert result["docs_url"] == before["docs_url"]
