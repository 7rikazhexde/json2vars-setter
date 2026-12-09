import json
import logging
import os
import sys
from typing import Dict, List, Optional, Tuple

from json2vars_setter import jsonc


def set_github_output(outputs: Dict[str, str], debug: bool) -> None:
    """
    Set multiple GitHub Actions output variables by appending them to the GITHUB_OUTPUT file at once.

    Args:
        outputs: Dictionary of output variables to set.
        debug: If True, print debug information to standard output.

    Returns:
        None
    """
    github_output = os.getenv("GITHUB_OUTPUT")
    if github_output is None:
        print("GITHUB_OUTPUT is not set. Unable to set output.")
        sys.exit(1)

    # Write all outputs to GITHUB_OUTPUT at once
    with open(github_output, "a") as fh:
        for name, value in outputs.items():
            fh.write(f"{name}={value}\n")
        fh.flush()

    if debug:
        print(f"Debug: Written to GITHUB_OUTPUT -> {outputs}")


def parse_json(data: object, prefix: str = "", debug: bool = False) -> Dict[str, str]:
    """
    Recursively parse JSON data and collect GitHub Actions outputs.

    Args:
        data: The JSON data to be parsed.
        prefix: Prefix to add to the variable names (used for nested dictionaries).
        debug: If True, print debug information to standard output.

    Returns:
        A dictionary of parsed output variables.
    """
    outputs = {}
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                if debug:
                    print(f"Debug: Parsing nested value for key '{key}'")
                outputs.update(parse_json(value, prefix + key.upper() + "_", debug))
            else:
                outputs[f"{prefix}{key.upper()}"] = str(value)
                if debug:
                    print(f"Debug: Parsed key='{prefix}{key.upper()}' value='{value}'")
    elif isinstance(data, list):
        list_values = json.dumps(data)
        outputs[prefix[:-1]] = list_values  # Remove trailing underscore
        if debug:
            print(f"Debug: Parsed list '{prefix[:-1]}' value='{list_values}'")
        for index, item in enumerate(data):
            if isinstance(item, dict):
                outputs.update(parse_json(item, prefix + f"{index}_", debug))
            else:
                outputs[f"{prefix}{index}"] = str(item)
                if debug:
                    print(f"Debug: Parsed list item '{prefix}{index}' value='{item}'")
    else:
        raise TypeError("Unsupported data type encountered. Expected dict or list.")

    return outputs


def print_output_summary(data: object) -> None:
    """Print a concise, matrix-proportional summary of the parsed outputs.

    Only the keys actually present in the JSON are shown. For a matrix that lists
    Python and Node.js, just those (plus ``os`` / ``ghpages_branch``) are printed,
    rather than every supported language — so the log stays proportional to the
    matrix as the set of supported languages grows.

    Args:
        data: The original JSON data (before flattening).
    """
    if not isinstance(data, dict):
        return

    print("Outputs summary:")
    for key, value in data.items():
        if key == "versions" and isinstance(value, dict):
            for language, versions in value.items():
                print(f"  {language} versions: {json.dumps(versions)}")
        elif isinstance(value, (list, dict)):
            print(f"  {key}: {json.dumps(value)}")
        else:
            print(f"  {key}: {value}")


class _FloatLiteral(str):
    """A JSON float kept as its literal text (``3.10`` stays ``"3.10"``)."""


def numeric_version_warnings(text: str) -> List[str]:
    """
    Find versions written as unquoted JSON numbers in ``versions.*`` lists.

    ``[3.10, 3.12]`` is read by every JSON parser as ``[3.1, 3.12]``, so the
    output (and the setup action) silently gets ``3.1``. Integers (``20``) are
    exact and left alone. The output values themselves are not changed.

    Args:
        text: The raw JSON text

    Returns:
        One ASCII message per numeric version (empty when all are strings)
    """
    try:
        data = jsonc.loads(text, parse_float=_FloatLiteral)
    except ValueError:
        return []
    versions = data.get("versions") if isinstance(data, dict) else None
    if not isinstance(versions, dict):
        return []
    messages: List[str] = []
    for language, values in versions.items():
        if not isinstance(values, list):
            continue
        for value in values:
            if not isinstance(value, _FloatLiteral):
                continue
            parsed = json.dumps(float(value))
            if parsed != value:
                messages.append(
                    f"versions.{language}: {value} is a number, not a string, and "
                    f'is read as {parsed}. Quote it: "{value}"'
                )
            else:
                messages.append(
                    f"versions.{language}: {value} is a number, not a string. Quote "
                    f'it ("{value}") - e.g. an unquoted 3.10 would be read as 3.1'
                )
    return messages


SUMMARY_FLAG = "--summary"
SUMMARY_TITLE = "json2vars-setter: outputs"
SUMMARY_MAX_VALUE = 200


def _summary_rows(data: object) -> List[Tuple[str, str]]:
    """``(output name, value)`` pairs for the job summary, one per top-level key
    (one level of nesting is expanded, e.g. ``versions_python``)."""
    if not isinstance(data, dict):
        return []
    rows: List[Tuple[str, str]] = []
    for key, value in data.items():
        if isinstance(value, dict):
            for sub_key, sub_value in value.items():
                rows.append((f"{key}_{sub_key}".lower(), _summary_value(sub_value)))
        else:
            rows.append((str(key).lower(), _summary_value(value)))
    return rows


def _summary_value(value: object) -> str:
    text = json.dumps(value) if isinstance(value, (list, dict)) else str(value)
    if len(text) > SUMMARY_MAX_VALUE:
        text = text[: SUMMARY_MAX_VALUE - 3] + "..."
    return text.replace("|", "\\|").replace("`", "'")


def write_output_summary(data: object, json_file: str) -> None:
    """
    Append a table of the outputs to the GitHub Actions job summary.

    Does nothing outside GitHub Actions (``GITHUB_STEP_SUMMARY`` unset) or when
    the JSON has no keys. Long values are truncated in the table only.

    Args:
        data: The parsed JSON (after ``os-resolution``)
        json_file: Path of the JSON file, shown in the heading
    """
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    rows = _summary_rows(data)
    if not summary_path or not rows:
        return
    body = "".join(f"| `{name}` | `{value}` |\n" for name, value in rows)
    with open(summary_path, "a", encoding="utf-8") as summary:
        summary.write(
            f"### {SUMMARY_TITLE}\n\n"
            f"From `{os.path.basename(json_file)}`\n\n"
            f"| Output | Value |\n|---|---|\n{body}\n"
        )


OS_RESOLUTION_FLAG = "--os-resolution"
# Mirrors compat.resolution.OsResolution.CHOICES (kept here so plain parsing doesn't
# import the fetchers; a test asserts the two stay equal).
OS_RESOLUTION_CHOICES = ("none", "fallback", "pin")


def resolve_os_output(data: object, mode: str) -> object:
    """
    Apply ``os-resolution`` to the ``os`` list (the JSON file is not modified).

    Never raises: if anything goes wrong (network, unexpected data), the data is
    returned unchanged and a workflow warning is printed, so the step can't fail
    because of resolution.

    Args:
        data: The parsed JSON
        mode: ``none`` / ``fallback`` / ``pin`` (see ``compat/resolution.py``)

    Returns:
        The data, with ``os`` replaced by the resolved labels when applicable
    """
    if mode == "none" or not isinstance(data, dict):
        return data
    os_value = data.get("os")
    if not isinstance(os_value, list) or not all(isinstance(x, str) for x in os_value):
        return data
    versions = data.get("versions")
    versions_by_language = {
        str(language): [str(v) for v in values]
        for language, values in (versions.items() if isinstance(versions, dict) else [])
        if isinstance(values, list)
    }

    # Imported lazily: plain parsing must not load the fetchers / network stack.
    from json2vars_setter.compat.policy import CompatReport
    from json2vars_setter.compat.resolution import (
        SUMMARY_TITLE,
        live_index,
        resolve_os,
    )
    from json2vars_setter.compat.runners import resolve_runner_labels

    # The report is printed below as workflow annotations; don't also let the
    # compat logger fall through to Python's last-resort stderr handler.
    compat_logger = logging.getLogger("compat")
    if not compat_logger.handlers:
        compat_logger.addHandler(logging.NullHandler())

    report = CompatReport()
    try:
        index = live_index(versions_by_language, resolve_runner_labels({}))
        resolved = resolve_os(index, os_value, versions_by_language, mode, report)
    except Exception as error:
        print(
            "::warning title=os-resolution::Could not resolve runner labels "
            f"({error}); os passed through unchanged"
        )
        return data
    for line in report.lines:
        print(f"::warning title=os-resolution::{line}")
    for note in report.notes:
        print(f"os-resolution: {note}")
    report.write_summary(SUMMARY_TITLE)
    return {**data, "os": resolved}


def main(argv: Optional[List[str]] = None) -> None:
    """Read a JSON file and write its contents to GITHUB_OUTPUT.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``). The first element is
            the JSON file path; ``--debug`` enables debug output;
            ``--os-resolution none|fallback|pin`` resolves ``*-latest`` labels in
            the ``os`` output (see ``compat/resolution.py``); ``--summary``
            appends a table of the outputs to the job summary.
    """
    args = sys.argv[1:] if argv is None else argv

    # Retrieve the JSON file path and optional flags from command line arguments
    json_file = args[0]
    debug = "--debug" in args
    mode = "none"
    if OS_RESOLUTION_FLAG in args:
        position = args.index(OS_RESOLUTION_FLAG) + 1
        mode = args[position] if position < len(args) else ""
        if mode not in OS_RESOLUTION_CHOICES:
            print(
                f"{OS_RESOLUTION_FLAG} must be one of: {', '.join(OS_RESOLUTION_CHOICES)}"
            )
            sys.exit(2)

    # Load the JSON data from the file
    with open(json_file, "r", encoding="utf-8") as f:
        text = f.read()
    # JSONC: comments and trailing commas are accepted
    data = jsonc.loads(text)

    # Warn about versions written as numbers (3.10 would silently become 3.1)
    for message in numeric_version_warnings(text):
        print(f"::warning title=json2vars-setter::{message}")

    # Resolve *-latest runner labels in the os output if requested
    data = resolve_os_output(data, mode)

    # Parse the JSON data and write to GITHUB_OUTPUT
    collected_outputs = parse_json(data, debug=debug)
    set_github_output(collected_outputs, debug=debug)

    # Print a concise summary that scales with the matrix (only the keys present
    # in the JSON), replacing the former static per-language debug echo block.
    print_output_summary(data)

    # Show the outputs in the job summary (the action's `summary` input)
    if SUMMARY_FLAG in args:
        write_output_summary(data, json_file)


if __name__ == "__main__":
    main()
