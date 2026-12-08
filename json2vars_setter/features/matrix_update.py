#!/usr/bin/env python3
"""
Dynamic update of matrix.json with latest or stable versions.
This script updates the matrix.json file with the requested version strategy without changing its structure.
"""

import argparse
import json
import logging
import os
import sys
from typing import Dict, List, Optional, cast

from json2vars_setter import jsonc
from json2vars_setter.compat.policy import (
    CompatPolicy,
    CompatReport,
    pin_os,
    substitute_versions,
)
from json2vars_setter.compat.query import CompatibilityIndex
from json2vars_setter.compat.runners import resolve_runner_labels
from json2vars_setter.version.core.utils import (
    JsonObject,
    ReleaseInfo,
    VersionInfo,
    release_to_json,
)
from json2vars_setter.version.registry import get_version_fetcher

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("matrix_update")

# Releases fetched per language when a compatibility policy is active, so an
# older installable release of the same line can stand in for stable / latest.
COMPAT_RECENT_COUNT = 20


class VersionStrategy:
    """Defines which versions to include in matrix"""

    STABLE: str = "stable"
    LATEST: str = "latest"
    BOTH: str = "both"

    @classmethod
    def is_valid(cls, strategy: str) -> bool:
        """Check if the strategy is valid"""
        return strategy in [cls.STABLE, cls.LATEST, cls.BOTH]


def get_versions_from_strategy(version_info: VersionInfo, strategy: str) -> List[str]:
    """
    Get versions based on the specified strategy

    Args:
        version_info: Version information object
        strategy: Version selection strategy (stable, latest, or both)

    Returns:
        List of version strings selected according to the strategy

    Raises:
        ValueError: If strategy is invalid
    """
    if not VersionStrategy.is_valid(strategy):
        raise ValueError(f"Invalid strategy: {strategy}")

    versions: List[str] = []

    if strategy == VersionStrategy.STABLE or strategy == VersionStrategy.BOTH:
        if version_info.stable:
            versions.append(version_info.stable)

    if strategy == VersionStrategy.LATEST or strategy == VersionStrategy.BOTH:
        if version_info.latest and version_info.latest not in versions:
            versions.append(version_info.latest)

    return versions


def load_json_file(file_path: str) -> JsonObject:
    """
    Load a JSON file

    Args:
        file_path: Path to the JSON file

    Returns:
        Parsed JSON data as dictionary

    Raises:
        SystemExit: If file cannot be loaded
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            # JSONC: comments and trailing commas are accepted
            data = cast(JsonObject, jsonc.loads(f.read()))
            return data
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logger.error(f"Error loading JSON file: {e}")
        sys.exit(1)


def save_json_file(file_path: str, data: JsonObject) -> None:
    """
    Save a dictionary to a JSON file, ensuring it ends with a newline

    Args:
        file_path: Path where to save the JSON file
        data: Dictionary to save

    Raises:
        SystemExit: If file cannot be saved
    """
    try:
        # Keep JSONC comments: only the changed values are rewritten
        original: Optional[str] = None
        if os.path.exists(file_path):
            with open(file_path, "r", encoding="utf-8") as f:
                original = f.read()
        json_content, dropped = jsonc.render(data, original)
        if dropped:
            logger.warning(
                f"{file_path}: comments could not be kept for this change "
                "(a key was removed); the file was rewritten as plain JSON"
            )

        # Write to file
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(json_content)

        logger.info(f"Successfully saved to {file_path}")
    except (IOError, TypeError) as e:
        logger.error(f"Error saving JSON file: {e}")
        sys.exit(1)


def update_matrix_json(
    json_file: str,
    language_strategies: Dict[str, str],
    dry_run: bool = False,
    compat_policy: str = CompatPolicy.NONE,
) -> None:
    """
    Update JSON file with latest versions based on specified strategies.

    Args:
        json_file: Path to the JSON file to update
        language_strategies: Dict mapping languages to version strategies
        dry_run: If True, don't write to file, just print what would be done
        compat_policy: OS x version compatibility policy (see compat/policy.py).
            ``drop-versions`` replaces a stable / latest version that is not
            installable on every ``os`` label with the newest installable release of
            the same major.minor line (or drops it); ``pin-os`` replaces ``*-latest``
            labels instead.

    Returns:
        None

    Raises:
        SystemExit: If file operations fail
        ValueError: If unsupported languages or strategies are specified
    """
    logger.info(f"Updating {json_file} with strategies: {language_strategies}")

    # Load existing JSON
    matrix_data = load_json_file(json_file)

    # Ensure versions key exists
    if "versions" not in matrix_data:
        matrix_data["versions"] = {}
    # The "versions" section maps each language to its list of versions.
    versions_section = cast(Dict[str, List[str]], matrix_data["versions"])

    # Backup original file
    if not dry_run:
        backup_file = f"{json_file}.bak"
        try:
            with open(json_file, "r") as src, open(backup_file, "w") as dst:
                dst.write(src.read())
            logger.info(f"Created backup at {backup_file}")
        except IOError as e:
            logger.warning(f"Could not create backup: {e}")

    # Keep track of changes
    changes: Dict[str, JsonObject] = {}

    # OS x version compatibility (no-op for the default "none" policy)
    index: Optional[CompatibilityIndex] = None
    report = CompatReport()
    index_languages: Dict[str, JsonObject] = {}
    raw_os = matrix_data.get("os")
    os_labels = [str(label) for label in raw_os] if isinstance(raw_os, list) else []
    if compat_policy != CompatPolicy.NONE:
        index = CompatibilityIndex(
            {"languages": index_languages}, resolve_runner_labels({}, fetch=True)
        )

    # Update each language
    for language, strategy in language_strategies.items():
        try:
            logger.info(f"Processing {language} with strategy: {strategy}")

            # Fetch version info
            fetcher = get_version_fetcher(language)
            if index is None:
                version_info = fetcher.fetch_versions()
            else:
                version_info = fetcher.fetch_versions(recent_count=COMPAT_RECENT_COUNT)

            # Get versions based on strategy
            versions = get_versions_from_strategy(version_info, strategy)

            if index is not None:
                releases = list(version_info.recent_releases)
                known = {r.version for r in releases}
                releases += [ReleaseInfo(v) for v in versions if v not in known]
                fetcher.annotate_platform_support(releases)
                index_languages[language] = {
                    "recent_releases": [release_to_json(r) for r in releases]
                }
                if compat_policy == CompatPolicy.DROP_VERSIONS:
                    versions = substitute_versions(
                        index,
                        language,
                        versions,
                        [r.version for r in releases],
                        os_labels,
                        report,
                    )

            if not versions:
                logger.warning(f"No {strategy} versions found for {language}")
                continue

            # Create change log
            changes[language] = {
                "strategy": strategy,
                "versions": versions,
                "latest": version_info.latest or "",
                "stable": version_info.stable or "",
            }

            # Overwrite existing versions with new ones
            if language not in versions_section:
                versions_section[language] = []

            # Replace entirely with new versions (no appending)
            logger.info(f"Replacing {language} versions with: {versions}")
            versions_section[language] = versions

        except Exception as e:
            logger.error(f"Error updating {language} versions: {e}")
            logger.error("Full traceback:", exc_info=True)

    # Replace *-latest labels some selected version can't be installed on
    if index is not None:
        if compat_policy == CompatPolicy.PIN_OS:
            matrix_data["os"] = pin_os(
                index,
                os_labels,
                {
                    language: cast(List[str], info["versions"])
                    for language, info in changes.items()
                },
                report,
            )
        report.write_summary()

    # Write updated JSON back to file
    if not dry_run:
        save_json_file(json_file, matrix_data)
        logger.info(f"Successfully updated {json_file}")
    else:
        logger.info("Dry run - would have written:")
        logger.info(json.dumps(matrix_data, indent=4))

    # Log changes
    logger.info("Changes summary:")
    for language, info in changes.items():
        logger.info(f"- {language} ({info['strategy']}):")
        logger.info(f"  - Latest: {info['latest']}")
        logger.info(f"  - Stable: {info['stable']}")
        logger.info(f"  - Set to: {', '.join(cast(List[str], info['versions']))}")


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the update-matrix command"""
    parser = argparse.ArgumentParser(
        description="""
Dynamically update matrix.json with latest or stable versions.

This script updates the matrix.json file with the requested version strategy
without changing its structure.

Examples:
  # Update all languages to latest versions with default JSON file
  python -m json2vars_setter.features.matrix_update --all latest

  # Update specific languages with custom JSON file
  python -m json2vars_setter.features.matrix_update --json-file custom_matrix.json --python stable --nodejs latest

  # Dry run with all languages and custom JSON file
  python -m json2vars_setter.features.matrix_update --json-file ./matrix.json --all both --dry-run

  # Verbose output with specific languages and default JSON file
  python -m json2vars_setter.features.matrix_update --ruby stable --go latest -v
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--json-file",
        default=os.path.join(".github", "json2vars-setter", "matrix.json"),
        help="Path to the JSON file to update (default: .github/json2vars-setter/matrix.json)",
    )
    parser.add_argument(
        "--python",
        choices=["stable", "latest", "both"],
        help="Strategy for Python versions",
    )
    parser.add_argument(
        "--nodejs",
        choices=["stable", "latest", "both"],
        help="Strategy for Node.js versions",
    )
    parser.add_argument(
        "--ruby",
        choices=["stable", "latest", "both"],
        help="Strategy for Ruby versions",
    )
    parser.add_argument(
        "--go", choices=["stable", "latest", "both"], help="Strategy for Go versions"
    )
    parser.add_argument(
        "--rust",
        choices=["stable", "latest", "both"],
        help="Strategy for Rust versions",
    )
    parser.add_argument(
        "--php",
        choices=["stable", "latest", "both"],
        help="Strategy for PHP versions",
    )
    parser.add_argument(
        "--dotnet",
        choices=["stable", "latest", "both"],
        help="Strategy for .NET (C#) versions",
    )
    parser.add_argument(
        "--java",
        choices=["stable", "latest", "both"],
        help="Strategy for Java versions",
    )
    parser.add_argument(
        "--deno",
        choices=["stable", "latest", "both"],
        help="Strategy for Deno versions",
    )
    parser.add_argument(
        "--bun",
        choices=["stable", "latest", "both"],
        help="Strategy for Bun versions",
    )
    parser.add_argument(
        "--zig",
        choices=["stable", "latest", "both"],
        help="Strategy for Zig versions",
    )
    parser.add_argument(
        "--elixir",
        choices=["stable", "latest", "both"],
        help="Strategy for Elixir versions",
    )
    parser.add_argument(
        "--dart",
        choices=["stable", "latest", "both"],
        help="Strategy for Dart versions",
    )
    parser.add_argument(
        "--swift",
        choices=["stable", "latest", "both"],
        help="Strategy for Swift versions",
    )
    parser.add_argument(
        "--julia",
        choices=["stable", "latest", "both"],
        help="Strategy for Julia versions",
    )
    parser.add_argument(
        "--crystal",
        choices=["stable", "latest", "both"],
        help="Strategy for Crystal versions",
    )
    parser.add_argument(
        "--haskell",
        choices=["stable", "latest", "both"],
        help="Strategy for Haskell (GHC) versions",
    )
    parser.add_argument(
        "--ocaml",
        choices=["stable", "latest", "both"],
        help="Strategy for OCaml versions",
    )
    parser.add_argument(
        "--kotlin",
        choices=["stable", "latest", "both"],
        help="Strategy for Kotlin versions",
    )
    parser.add_argument(
        "--clang",
        choices=["stable", "latest", "both"],
        help="Strategy for Clang/LLVM versions",
    )
    parser.add_argument(
        "--gcc",
        choices=["stable", "latest", "both"],
        help="Strategy for GCC versions",
    )
    parser.add_argument(
        "--flutter",
        choices=["stable", "latest", "both"],
        help="Strategy for Flutter versions",
    )
    parser.add_argument(
        "--all",
        choices=["stable", "latest", "both"],
        help="Default strategy for every language; a per-language flag (e.g. --python) overrides it",
    )
    parser.add_argument(
        "--compat-policy",
        choices=list(CompatPolicy.CHOICES),
        default=CompatPolicy.NONE,
        help=(
            "OS x version compatibility check - none: no check (default), "
            "drop-versions: swap a stable/latest version not installable on every OS "
            "for the newest installable release of its line (or drop it), pin-os: "
            "replace *-latest labels with a pinned label all versions install on"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Don't write to file, just print what would be done",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable verbose logging"
    )

    return parser


def main(argv: Optional[List[str]] = None) -> None:
    """Parse arguments and update the matrix JSON file"""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Set log level based on verbosity
    if args.verbose:
        logger.setLevel(logging.DEBUG)

    # Apply --all to all languages if specified
    if args.all:
        args.python = args.python or args.all
        args.nodejs = args.nodejs or args.all
        args.ruby = args.ruby or args.all
        args.go = args.go or args.all
        args.rust = args.rust or args.all
        args.php = args.php or args.all
        args.dotnet = args.dotnet or args.all
        args.java = args.java or args.all
        args.deno = args.deno or args.all
        args.bun = args.bun or args.all
        args.zig = args.zig or args.all
        args.elixir = args.elixir or args.all
        args.dart = args.dart or args.all
        args.swift = args.swift or args.all
        args.julia = args.julia or args.all
        args.crystal = args.crystal or args.all
        args.haskell = args.haskell or args.all
        args.ocaml = args.ocaml or args.all
        args.kotlin = args.kotlin or args.all
        args.clang = args.clang or args.all
        args.gcc = args.gcc or args.all
        args.flutter = args.flutter or args.all

    # Collect language strategies
    language_strategies: Dict[str, str] = {}
    if args.python:
        language_strategies["python"] = args.python
    if args.nodejs:
        language_strategies["nodejs"] = args.nodejs
    if args.ruby:
        language_strategies["ruby"] = args.ruby
    if args.go:
        language_strategies["go"] = args.go
    if args.rust:
        language_strategies["rust"] = args.rust
    if args.php:
        language_strategies["php"] = args.php
    if args.dotnet:
        language_strategies["dotnet"] = args.dotnet
    if args.java:
        language_strategies["java"] = args.java
    if args.deno:
        language_strategies["deno"] = args.deno
    if args.bun:
        language_strategies["bun"] = args.bun
    if args.zig:
        language_strategies["zig"] = args.zig
    if args.elixir:
        language_strategies["elixir"] = args.elixir
    if args.dart:
        language_strategies["dart"] = args.dart
    if args.swift:
        language_strategies["swift"] = args.swift
    if args.julia:
        language_strategies["julia"] = args.julia
    if args.crystal:
        language_strategies["crystal"] = args.crystal
    if args.haskell:
        language_strategies["haskell"] = args.haskell
    if args.ocaml:
        language_strategies["ocaml"] = args.ocaml
    if args.kotlin:
        language_strategies["kotlin"] = args.kotlin
    if args.clang:
        language_strategies["clang"] = args.clang
    if args.gcc:
        language_strategies["gcc"] = args.gcc
    if args.flutter:
        language_strategies["flutter"] = args.flutter

    if not language_strategies:
        parser.error("At least one language strategy must be specified")

    # Update the JSON file
    update_matrix_json(
        args.json_file, language_strategies, args.dry_run, args.compat_policy
    )


if __name__ == "__main__":
    main()
