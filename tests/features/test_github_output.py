import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

import pytest
from _pytest.monkeypatch import MonkeyPatch
from pytest_mock import MockerFixture

from json2vars_setter.features.github_output import (
    main,
    numeric_version_warnings,
    parse_json,
    print_output_summary,
    set_github_output,
    write_output_summary,
)
from json2vars_setter.version.core.utils import JsonObject

MATRIX_JSON_PATH = "./tests/python_project_matrix.json"


def _expected_from_json(data: object, prefix: str = "") -> Dict[str, str]:
    """Derive the expected parse_json output from raw data.

    Mirrors parse_json's flattening rules independently so that
    test_parse_project_matrix_json stays self-maintaining: adding a version to
    python_project_matrix.json requires no manual edit here.
    Algorithm correctness (key naming, list serialisation, etc.) is covered by
    test_parse_json_nested_list and test_parse_json_scalar_list_with_debug.
    """
    result: Dict[str, str] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            child_prefix = prefix + key.upper() + "_"
            if isinstance(value, (dict, list)):
                result.update(_expected_from_json(value, child_prefix))
            else:
                result[prefix + key.upper()] = str(value)
    elif isinstance(data, list):
        result[prefix[:-1]] = json.dumps(data)
        for i, item in enumerate(data):
            if isinstance(item, dict):
                result.update(_expected_from_json(item, f"{prefix}{i}_"))
            else:
                result[f"{prefix}{i}"] = str(item)
    return result


# --- Test case for parse_json() ---


def test_parse_project_matrix_json() -> None:
    """parse_json on python_project_matrix.json matches the expected flattened structure.

    Expected outputs are derived from the JSON file itself via _expected_from_json,
    so this test stays green when versions are added to the fixture without any
    manual update.
    """
    with open(MATRIX_JSON_PATH, "r") as f:
        data = json.load(f)

    expected_outputs = _expected_from_json(data)
    outputs = parse_json(data)
    assert outputs == expected_outputs


def test_empty_json() -> None:
    """Test empty JSON data with parse_json"""
    data: JsonObject = {}
    expected_outputs: Dict[str, str] = {}
    outputs = parse_json(data)
    assert outputs == expected_outputs


def test_invalid_data_type() -> None:
    """Test exceptions when invalid data types are passed"""
    data: object = "invalid_type"
    with pytest.raises(TypeError):
        parse_json(data)


def test_parse_json_nested_list() -> None:
    """Test JSON data in nested list structure with parse_json"""
    data = [{"key": "value"}]
    expected_outputs = {"": '[{"key": "value"}]', "0_KEY": "value"}

    outputs = parse_json(data, debug=False)
    assert outputs == expected_outputs


def test_parse_json_scalar_list_with_debug(capsys: pytest.CaptureFixture[str]) -> None:
    """Test a top-level scalar list with debug enabled.

    Covers the debug-print branches for both the serialized list and each
    individual scalar item.
    """
    data = ["a", "b"]
    expected_outputs = {"": '["a", "b"]', "0": "a", "1": "b"}

    outputs = parse_json(data, debug=True)
    assert outputs == expected_outputs

    captured = capsys.readouterr()
    assert "Debug: Parsed list '' value='[\"a\", \"b\"]'" in captured.out
    assert "Debug: Parsed list item '0' value='a'" in captured.out
    assert "Debug: Parsed list item '1' value='b'" in captured.out


# --- Test case for print_output_summary() ---


def test_print_output_summary_is_matrix_proportional(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The summary lists only the languages present in the matrix, not all of them."""
    data = {
        "os": ["ubuntu-latest", "macos-latest"],
        "versions": {"python": ["3.13"], "nodejs": ["20"]},
        "ghpages_branch": "gh-pages",
    }
    print_output_summary(data)

    out = capsys.readouterr().out
    assert "Outputs summary:" in out
    assert '  os: ["ubuntu-latest", "macos-latest"]' in out
    assert '  python versions: ["3.13"]' in out
    assert '  nodejs versions: ["20"]' in out
    assert "  ghpages_branch: gh-pages" in out
    # Languages absent from the matrix must not appear in the log.
    assert "ruby" not in out
    assert "go versions" not in out


def test_print_output_summary_ignores_non_dict(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A non-dict top-level payload prints nothing (no summary)."""
    print_output_summary(["a", "b"])
    assert capsys.readouterr().out == ""


def test_main_prints_matrix_proportional_summary(
    monkeypatch: MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running main() prints the proportional summary for the matrix's languages."""
    output_file = tmp_path / "GITHUB_OUTPUT"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

    main([MATRIX_JSON_PATH])

    out = capsys.readouterr().out
    assert "Outputs summary:" in out
    assert "python versions:" in out
    # python_project_matrix.json carries no Kotlin entry, so it must not be logged.
    assert "kotlin" not in out


# --- Test case for set_github_output() ---


def test_set_github_output(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    """Test if output is written correctly using set_github_output"""
    output_file = tmp_path / "GITHUB_OUTPUT"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

    outputs = {"TEST_OUTPUT": "test_value"}
    set_github_output(outputs, debug=True)

    with open(output_file, "r") as f:
        lines = f.readlines()

    assert "TEST_OUTPUT=test_value\n" in lines


def test_github_output_not_set(monkeypatch: MonkeyPatch) -> None:
    """Test if sys.exit(1) occurs when GITHUB_OUTPUT is not set"""
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        set_github_output({"TEST_OUTPUT": "test"}, debug=False)
    assert excinfo.value.code == 1


def test_set_github_output_without_debug(
    monkeypatch: MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that debug messages are not output when debug=False"""
    github_output_file = tmp_path / "GITHUB_OUTPUT"
    monkeypatch.setenv("GITHUB_OUTPUT", str(github_output_file))

    outputs = {"TEST_OUTPUT": "test_value"}
    set_github_output(outputs, debug=False)

    captured = capsys.readouterr()
    assert captured.out == ""


# --- Test cases with sub-processes ---


def test_main_execution_with_project_matrix_json(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    """Test executing a script in a sub-process using matrix.json"""
    github_output_file = tmp_path / "GITHUB_OUTPUT"
    monkeypatch.setenv("GITHUB_OUTPUT", str(github_output_file))

    # Run it the way action.yml does (python -m), with the interpreter running
    # the tests: a bare "python" is missing on macOS unless a venv is on PATH,
    # and running the file by path cannot import the json2vars_setter package.
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "json2vars_setter.features.github_output",
            MATRIX_JSON_PATH,
            "--debug",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "Written to GITHUB_OUTPUT" in result.stdout


def test_windows_path_handling(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    """Test handling of Windows-style paths"""
    # Normalize path using platform-specific separator
    output_file = os.path.normpath(os.path.join(str(tmp_path), "GITHUB_OUTPUT"))

    # Create the directory if it doesn't exist
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    # Create empty file
    with open(output_file, "w") as f:
        pass

    monkeypatch.setenv("GITHUB_OUTPUT", output_file)

    # Test with Windows-specific data
    test_data = {
        "PATH": os.path.normpath("C:/Program Files/Python"),
        "NESTED": {"SUB_PATH": os.path.normpath("D:/data/test")},
    }

    outputs = parse_json(test_data, debug=True)
    set_github_output(outputs, debug=True)

    with open(output_file, "r") as f:
        content = f.read()

    expected_path = os.path.normpath("C:/Program Files/Python")
    expected_sub_path = os.path.normpath("D:/data/test")

    assert f"PATH={expected_path}\n" in content
    assert f"NESTED_SUB_PATH={expected_sub_path}\n" in content


# Windows特有のテストをプラットフォームに関係なく実行するために修正
# @pytest.mark.skipif(platform.system() != "Windows", reason="Windows-specific test")
def test_windows_environment_vars(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    """Test Windows-specific environment variable handling"""
    # モックするためにWindows固有の部分を一般化
    output_file = os.path.normpath(os.path.join(str(tmp_path), "GITHUB_OUTPUT"))

    # Create the directory if it doesn't exist
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    # Create empty file
    with open(output_file, "w") as f:
        pass

    monkeypatch.setenv("GITHUB_OUTPUT", output_file)
    monkeypatch.setenv("TEMP", str(tmp_path))

    # プラットフォームに依存しない方法でテストデータを作成
    temp_path = "%TEMP%/test"
    mixed_path = "C:/Program Files/Python"

    if platform.system() != "Windows":
        # Windowsでない場合でも正規化を行う
        temp_path = temp_path.replace("\\", "/")
        mixed_path = mixed_path.replace("\\", "/")

    test_data = {
        "WINDOWS_VAR": os.path.normpath(temp_path),
        "MIXED_PATH": os.path.normpath(mixed_path),
    }

    outputs = parse_json(test_data)
    set_github_output(outputs, debug=False)

    with open(output_file, "r") as f:
        content = f.read()

    expected_temp_path = os.path.normpath(temp_path)
    expected_mixed_path = os.path.normpath(mixed_path)

    assert f"WINDOWS_VAR={expected_temp_path}\n" in content
    assert f"MIXED_PATH={expected_mixed_path}\n" in content


def test_empty_file_handling(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    """Test handling of empty files"""
    output_file = os.path.normpath(os.path.join(str(tmp_path), "GITHUB_OUTPUT"))

    # Create the directory if it doesn't exist
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    # Create empty file
    with open(output_file, "w") as f:
        pass

    monkeypatch.setenv("GITHUB_OUTPUT", output_file)

    outputs = {"TEST": "value"}
    set_github_output(outputs, debug=False)

    with open(output_file, "r") as f:
        content = f.read()

    assert "TEST=value\n" in content


MATRIX: JsonObject = {
    "os": ["ubuntu-latest", "macos-latest"],
    "versions": {"python": ["3.14.4"], "notes": "not-a-list"},
}


@pytest.mark.parametrize(
    "data",
    [
        ["not", "a", "dict"],
        {"os": "ubuntu-latest"},
        {"os": ["ubuntu-latest", 1]},
    ],
)
def test_resolve_os_output_passthrough(data: object) -> None:
    """Non-matrix data and none mode are returned untouched"""
    from json2vars_setter.features.github_output import resolve_os_output

    assert resolve_os_output(data, "fallback") is data
    assert resolve_os_output(MATRIX, "none") is MATRIX


def test_resolve_os_output_reports(
    mocker: MockerFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    """Problems become ::warning annotations, notes plain lines; JSON not mutated"""
    from json2vars_setter.compat.policy import CompatReport
    from json2vars_setter.features.github_output import resolve_os_output

    labels = mocker.patch(
        "json2vars_setter.compat.runners.resolve_runner_labels", return_value={}
    )
    index = mocker.patch("json2vars_setter.compat.resolution.live_index")

    def fake_resolve(
        idx: object,
        os_labels: List[str],
        versions: Dict[str, List[str]],
        mode: str,
        report: CompatReport,
    ) -> List[str]:
        assert versions == {"python": ["3.14.4"]}
        report.add("ubuntu-latest -> ubuntu-24.04: python 3.14.4 - no build")
        report.note("macos-latest -> macos-26: pinned")
        return ["ubuntu-24.04", "macos-26"]

    mocker.patch(
        "json2vars_setter.compat.resolution.resolve_os", side_effect=fake_resolve
    )
    summary = mocker.patch.object(CompatReport, "write_summary")

    result = resolve_os_output(MATRIX, "pin")

    assert isinstance(result, dict)
    assert result["os"] == ["ubuntu-24.04", "macos-26"]
    assert MATRIX["os"] == ["ubuntu-latest", "macos-latest"]
    out = capsys.readouterr().out
    assert "::warning title=os-resolution::ubuntu-latest -> ubuntu-24.04" in out
    assert "os-resolution: macos-latest -> macos-26: pinned" in out
    labels.assert_called_once_with({})
    index.assert_called_once()
    summary.assert_called_once()


def test_resolve_os_output_never_fails(
    mocker: MockerFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    """Any error passes os through unchanged with a warning"""
    from json2vars_setter.features.github_output import resolve_os_output

    mocker.patch(
        "json2vars_setter.compat.runners.resolve_runner_labels",
        side_effect=RuntimeError("offline"),
    )
    assert resolve_os_output(MATRIX, "fallback") is MATRIX
    assert "os passed through unchanged" in capsys.readouterr().out


def test_main_os_resolution_flag(
    tmp_path: Path, monkeypatch: MonkeyPatch, mocker: MockerFixture
) -> None:
    """--os-resolution is validated and its resolved os is written to the output"""
    from json2vars_setter.features import github_output

    json_file = tmp_path / "matrix.json"
    json_file.write_text(json.dumps(MATRIX))
    out_file = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out_file))
    resolve = mocker.patch.object(
        github_output,
        "resolve_os_output",
        side_effect=lambda data, mode: {**data, "os": ["ubuntu-24.04"]},
    )
    github_output.main([str(json_file), "--os-resolution", "fallback"])
    resolve.assert_called_once()
    assert resolve.call_args.args[1] == "fallback"
    assert 'OS=["ubuntu-24.04"]' in out_file.read_text()

    for bad in (["--os-resolution", "sometimes"], ["--os-resolution"]):
        with pytest.raises(SystemExit) as excinfo:
            github_output.main([str(json_file), *bad])
        assert excinfo.value.code == 2


# --- numeric versions (3.10 -> 3.1) ---


def test_numeric_version_warnings_lossy_and_plain() -> None:
    text = (
        '{"versions": {"python": [3.10, 3.12, "3.13"], "nodejs": [20], "go": [1.20]}}'
    )
    messages = numeric_version_warnings(text)
    assert len(messages) == 3
    assert (
        'versions.python: 3.10 is a number, not a string, and is read as 3.1. Quote it: "3.10"'
        in messages
    )
    assert any(
        m.startswith("versions.python: 3.12 is a number")
        and "would be read as 3.1" in m
        for m in messages
    )
    assert any(
        m.startswith("versions.go: 1.20") and "read as 1.2" in m for m in messages
    )
    assert all(m.isascii() for m in messages)


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[1.5]",
        '{"os": ["ubuntu-latest"]}',
        '{"versions": ["3.10"]}',
        '{"versions": {"python": "3.10"}}',
        '{"versions": {"python": ["3.10", "3.12"]}}',
    ],
)
def test_numeric_version_warnings_none(text: str) -> None:
    assert numeric_version_warnings(text) == []


def test_main_warns_about_numeric_versions(
    monkeypatch: MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    matrix = tmp_path / "matrix.json"
    matrix.write_text('{"os": ["ubuntu-latest"], "versions": {"python": [3.10]}}')
    output_file = tmp_path / "GITHUB_OUTPUT"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

    main([str(matrix)])

    out = capsys.readouterr().out
    assert "::warning title=json2vars-setter::versions.python: 3.10" in out
    # The output itself is unchanged (warning only)
    assert "VERSIONS_PYTHON_0=3.1\n" in output_file.read_text()


# --- job summary (--summary) ---


def test_write_output_summary_table(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    data = {
        "os": ["ubuntu-latest"],
        "versions": {"python": ["3.13", "3.14"]},
        "deep": {"a": {"b": 1}},
        "note": "a|b `x`",
        "long": ["x" * 300],
    }
    write_output_summary(data, "/some/dir/matrix.json")
    text = summary.read_text()
    assert "### json2vars-setter: outputs" in text
    assert "From `matrix.json`" in text
    assert '| `os` | `["ubuntu-latest"]` |' in text
    assert '| `versions_python` | `["3.13", "3.14"]` |' in text
    assert '| `deep_a` | `{"b": 1}` |' in text
    assert "| `note` | `a\\|b 'x'` |" in text
    long_row = next(line for line in text.splitlines() if line.startswith("| `long`"))
    assert long_row.endswith("...` |") and len(long_row) < 260


@pytest.mark.parametrize("data", [{}, ["not", "a", "dict"]])
def test_write_output_summary_skips_empty(
    monkeypatch: MonkeyPatch, tmp_path: Path, data: object
) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    write_output_summary(data, "matrix.json")
    assert not summary.exists()


def test_write_output_summary_outside_actions(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.chdir(tmp_path)
    write_output_summary({"os": ["ubuntu-latest"]}, "matrix.json")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("flag, expected", [(True, True), (False, False)])
def test_main_summary_flag(
    monkeypatch: MonkeyPatch, tmp_path: Path, flag: bool, expected: bool
) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "GITHUB_OUTPUT"))
    main([MATRIX_JSON_PATH, *(["--summary"] if flag else [])])
    assert summary.exists() is expected


def test_main_accepts_jsonc(
    monkeypatch: MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Comments and trailing commas in the matrix file are accepted (JSONC)."""
    output_file = tmp_path / "GITHUB_OUTPUT"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
    matrix = tmp_path / "matrix.jsonc"
    matrix.write_text(
        '{\n  // runners\n  "os": ["ubuntu-latest"],\n'
        '  "versions": {"python": ["3.13", 3.10,], /* why */},\n}\n',
        encoding="utf-8",
    )

    main([str(matrix)])

    written = output_file.read_text(encoding="utf-8")
    assert 'OS=["ubuntu-latest"]' in written
    # the unquoted-number warning still works on JSONC
    assert "versions.python: 3.10 is a number" in capsys.readouterr().out
