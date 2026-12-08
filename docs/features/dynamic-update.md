# Dynamic Matrix Update

The Dynamic Matrix Updater (`matrix_update.py`) automatically updates your matrix configuration with the latest or stable language versions from official sources.

## Overview

This component eliminates the need for manual version updates in your testing matrices. It fetches language version information from official APIs and updates your matrix JSON file based on specified strategies, ensuring your CI/CD workflows always test against relevant language versions.

```mermaid
flowchart TD
    S(["json2vars-setter step"]):::start --> Q{{"update-matrix?"}}:::decision
    Q -->|false| G
    Q -->|true| R1["Read the JSON file<br/>default: .github/json2vars-setter/<br/>matrix.json"]:::process
    R1 --> R2["Fetch releases per language"]:::api
    R2 --> R3["Pick versions by strategy<br/>stable / latest / both"]:::process
    R3 --> CP{{"compat-policy"}}:::decision
    CP -->|"none (default)"| W
    CP -->|"drop-versions / pin-os"| C["Swap non-installable versions<br/>or pin *-latest labels"]:::check
    C --> W["Write the JSON<br/>(.bak backup; skipped with dry-run)"]:::file
    W --> G["github_output"]:::process
    G --> O["GitHub Actions outputs"]:::output

    classDef start fill:#9c27b033,stroke:#9c27b0,stroke-width:2px
    classDef process fill:#43a04733,stroke:#43a047,stroke-width:2px
    classDef decision fill:#ff980033,stroke:#ff9800,stroke-width:2px
    classDef check fill:#00acc133,stroke:#00acc1,stroke-width:2px
    classDef file fill:#fbc02d33,stroke:#fbc02d,stroke-width:2px
    classDef api fill:#e91e6333,stroke:#e91e63,stroke-width:2px
    classDef output fill:#1e88e533,stroke:#1e88e5,stroke-width:2px
    classDef external fill:#78909c33,stroke:#78909c,stroke-width:2px
```

## Features

### Update Strategies

The updater provides flexible version selection through three distinct strategies:

1. **`stable`**: Include only stable versions of the language
     - Ideal for production environments and critical workflows
     - Focuses on reliability and backward compatibility

2. **`latest`**: Include only the newest release (pre-releases are never selected)
     - Perfect for cutting-edge testing and forward compatibility checks
     - Ensures your code works with upcoming language releases

3. **`both`**: Include both stable and latest versions
     - Comprehensive coverage for both stability and future-proofing
     - Best for libraries and frameworks that need wide compatibility

### OS-Aware Version Selection

By default `stable` / `latest` are taken as-is from the version source, even if a
listed runner can't install them (e.g. a Python patch release with no build for the
Ubuntu release `ubuntu-latest` currently points to). Set `compat-policy` to make the
update OS-aware:

- `drop-versions`: swap a non-installable `stable` / `latest` for the newest older
  release of the same `major.minor` line that installs on every `os` label (or drop it)
- `pin-os`: keep the versions and replace a `*-latest` label with a pinned label they
  all install on (e.g. `ubuntu-latest` → `ubuntu-24.04`)

Changes are reported in the log and the job summary. See
[OS / Version Compatibility](os-compatibility.md).

### Configurable Per Language

One of the key advantages is the ability to specify different update strategies for each supported language, giving you fine-grained control over your testing matrix:

```yaml
- name: Set variables from dynamically updated JSON
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    python-strategy: 'stable'
    nodejs-strategy: 'latest'
    ruby-strategy: 'both'
```

### Dry Run Mode

Test your update strategies without modifying your JSON file using the dry-run option:

```yaml
- name: Test dynamic update without changing files
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    update-strategy: 'latest'
    dry-run: 'true'
```

This helps you verify your configuration and see what changes would be made before committing to them.

### Backup Creation

The updater automatically creates a backup of your original matrix file before making changes, providing an easy fallback if needed.

### Comments Are Kept (JSONC)

A matrix file with `//` / `/* */` comments or trailing commas (JSONC, e.g. `matrix.jsonc`)
is updated **in place**: only the version lists that changed are rewritten and new
languages are inserted, so your comments stay. See
[Comments in the Matrix File](json-to-variables.md#comments-in-the-matrix-file-jsonc)
for the two limits.

## Usage Examples

### Basic Example

```yaml
name: Use Dynamic Matrix Update

jobs:
  build_and_test:
    runs-on: ubuntu-latest
    outputs:
      os: ${{ steps.json2vars.outputs.os }}
      versions_python: ${{ steps.json2vars.outputs.versions_python }}
    steps:
      - name: Checkout repository
        uses: actions/checkout@v7.0.1

      - name: Set variables with dynamic update
        id: json2vars
        uses: 7rikazhexde/json2vars-setter@v2.2.0
        with:
          json-file: .github/json2vars-setter/sample/matrix.json
          update-matrix: 'true'
          update-strategy: 'latest'

      # Use the outputs directly
      - name: Display matrix info
        run: |
          echo "OS: ${{ steps.json2vars.outputs.os }}"
          echo "Python versions: ${{ steps.json2vars.outputs.versions_python }}"
```

### Language-Specific Strategies

You can mix and match update strategies for different languages:

```yaml
- name: Set variables with mixed update strategies
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    python-strategy: 'stable'
    nodejs-strategy: 'latest'
    go-strategy: 'both'
```

`update-strategy` sets a default for **every** language, and a `<lang>-strategy`
overrides it for that language:

```yaml
- name: Stable everywhere, but test Python with both
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    update-strategy: 'stable'   # every language
    python-strategy: 'both'     # overrides update-strategy for Python
```

### Periodic Updates with Scheduled Workflows

Create a scheduled workflow to keep your matrix up-to-date automatically:

```yaml
name: Update Matrix Weekly

on:
  schedule:
    - cron: '0 0 * * 0'  # Run every Sunday at midnight

jobs:
  update_matrix:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v7.0.1

      - name: Update matrix.json
        id: json2vars
        uses: 7rikazhexde/json2vars-setter@v2.2.0
        with:
          json-file: .github/json2vars-setter/matrix.json
          update-matrix: 'true'
          update-strategy: 'stable'
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}

      # `changed` is 'true' only when the JSON file was actually modified
      - name: Commit changes
        if: steps.json2vars.outputs.changed == 'true'
        run: |
          git config --local user.email "actions@github.com"
          git config --local user.name "GitHub Actions"
          git add .github/json2vars-setter/matrix.json
          git commit -m "Update testing matrix with latest stable versions"
          git push
```

The [`changed`](../reference/inputs.md#outputs) output is `'true'` only when the update
actually modified the JSON (never with `dry-run`), so later steps can be skipped when
nothing changed.

### Open a Pull Request Automatically

Pushing straight to the default branch skips your tests and is often blocked by branch
protection. The **`update-matrix-pr.yml` reusable workflow** in this repository does
the update and the pull request for you — no git code in your workflow:

```yaml
name: Update test matrix

on:
  schedule:
    - cron: '0 3 * * 1'   # every Monday
  workflow_dispatch:

jobs:
  update-matrix:
    uses: 7rikazhexde/json2vars-setter/.github/workflows/update-matrix-pr.yml@v2.2.0
    with:
      json-file: .github/json2vars-setter/matrix.json
      strategies: '{"python": "stable", "nodejs": "both"}'
    permissions:
      contents: write        # push the update branch
      pull-requests: write   # open / update the pull request
```

- Only the languages in `strategies` are updated (`update-strategy` applies one
  strategy to every supported language instead).
- A PR is opened — or the existing one updated, on the fixed `branch` — **only when the
  JSON changed**; the diff is also written to the job summary. `dry-run: true` shows
  the diff without opening a PR.
- Enable **Settings → Actions → General → "Allow GitHub Actions to create and approve
  pull requests"**. A PR opened with `GITHUB_TOKEN` does not trigger other workflows;
  pass a PAT as the `token` secret if your tests must run on it.

All inputs (`compat-policy`, `branch`, `base`, `title`, `commit-message`, `labels`) and
outputs (`changed`, `pull-request-number`, `pull-request-url`) are listed in the
[Update Matrix PR showcase](https://github.com/7rikazhexde/json2vars-setter/tree/main/examples/showcase/update-matrix-pr),
which also runs weekly in this repository.

## Input Parameters

The Dynamic Matrix Updater accepts the following inputs:

| Input | Description | Required | Default |
|-------|-------------|----------|---------|
| `json-file` | Path to the JSON file | Yes | - |
| `update-matrix` | Whether to update the matrix | No | `'false'` |
| `update-strategy` | Default strategy for all languages; a `<lang>-strategy` overrides it | No | - |
| `python-strategy` | Strategy for Python versions | No | - |
| `nodejs-strategy` | Strategy for Node.js versions | No | - |
| `ruby-strategy` | Strategy for Ruby versions | No | - |
| `go-strategy` | Strategy for Go versions | No | - |
| `rust-strategy` | Strategy for Rust versions | No | - |
| `php-strategy` | Strategy for PHP versions | No | - |
| `dotnet-strategy` | Strategy for .NET (C#) versions | No | - |
| `java-strategy` | Strategy for Java versions | No | - |
| `deno-strategy` | Strategy for Deno versions | No | - |
| `bun-strategy` | Strategy for Bun versions | No | - |
| `zig-strategy` | Strategy for Zig versions | No | - |
| `elixir-strategy` | Strategy for Elixir versions | No | - |
| `dart-strategy` | Strategy for Dart versions | No | - |
| `swift-strategy` | Strategy for Swift versions | No | - |
| `julia-strategy` | Strategy for Julia versions | No | - |
| `crystal-strategy` | Strategy for Crystal versions | No | - |
| `haskell-strategy` | Strategy for Haskell (GHC) versions | No | - |
| `ocaml-strategy` | Strategy for OCaml versions | No | - |
| `kotlin-strategy` | Strategy for Kotlin versions | No | - |
| `clang-strategy` | Strategy for Clang/LLVM versions | No | - |
| `gcc-strategy` | Strategy for GCC versions | No | - |
| `flutter-strategy` | Strategy for Flutter versions | No | - |
| `dry-run` | Run without updating the file | No | `'false'` |
| `compat-policy` | OS × version compatibility check: `none`, `drop-versions`, `pin-os` ([details](os-compatibility.md)) | No | `'none'` |

## How It Works

When you set `update-matrix: 'true'`, the action performs these steps internally:

1. **Load Existing Configuration**: The specified JSON file is loaded to retain its structure
2. **Fetch Version Information**: For each language with a specified strategy, it contacts the official API
3. **Apply Update Strategy**: Versions are filtered based on the specified strategy for each language
4. **Create a Backup**: Before making changes, a backup of the original file is created (unless in dry-run mode)
5. **Update the Matrix**: The JSON file is updated with the new version information
6. **Parse JSON**: The updated JSON file is processed by github_output.py
7. **Set Outputs**: The values from the JSON file are set as GitHub Actions outputs

```mermaid
---
config:
  sequence:
    width: 120
    actorMargin: 30
---
sequenceDiagram
    participant WF as Workflow
    participant MU as matrix_update
    participant API as Version APIs
    participant JS as matrix.json

    WF->>MU: update-matrix: 'true'
    MU->>JS: read
    loop each language
        MU->>API: fetch releases
        API-->>MU: versions
        MU->>MU: pick by strategy
    end
    opt compat-policy is not none
        MU->>API: platform availability
        MU->>MU: swap versions / pin os
    end
    opt not dry-run
        MU->>JS: backup (.bak) + write
    end
    Note over WF,JS: github_output then sets the outputs
```

## Supported Languages

The Dynamic Matrix Updater currently supports:

- **Python**: Fetches from Python releases via GitHub API
- **Node.js**: Fetches from Node.js releases via GitHub API
- **Ruby**: Fetches from Ruby releases via GitHub API
- **Go**: Fetches from Go releases via GitHub API
- **Rust**: Fetches from Rust releases via GitHub API
- **PHP**: Fetches from PHP releases via GitHub API
- **.NET (C#)**: Fetches from .NET SDK releases via GitHub API
- **Java**: Fetches from the Adoptium API (latest feature release / latest LTS)
- **Deno**: Fetches from Deno releases via GitHub API
- **Bun**: Fetches from Bun releases via GitHub API
- **Zig**: Fetches from Zig releases via GitHub API
- **Elixir**: Fetches from Elixir releases via GitHub API
- **Dart**: Fetches from the Dart SDK release archive
- **Swift**: Fetches from the swift.org install API
- **Julia**: Fetches from Julia releases via GitHub API
- **Crystal**: Fetches from Crystal releases via GitHub API
- **Haskell**: Fetches from GHC releases via GitHub API
- **OCaml**: Fetches from OCaml releases via GitHub API
- **Kotlin**: Fetches from Kotlin releases via GitHub API (JetBrains/kotlin)
- **Clang**: Fetches from LLVM releases via GitHub API (llvm/llvm-project)
- **GCC**: Fetches from GCC releases via GitHub API (gcc-mirror/gcc)
- **Flutter**: Fetches from the official Flutter release manifest (stable channel)

## Best Practices

- **Use `dry-run: 'true'`** to test your update strategy before implementing it
- **Create a scheduled workflow** to update your matrix on a regular basis (weekly or monthly)
- **For critical workflows**, use the `stable` strategy to avoid potential issues with latest releases
- **For bleeding-edge testing**, use the `latest` strategy
- **For libraries and frameworks**, use the `both` strategy to ensure wide compatibility
- **Set up automated commits** after updates to keep your repository in sync
- **Consider combining with version caching** for larger projects to optimize API usage (

!!! note

    do not use both `update-matrix: 'true'` and `use-cache: 'true'` together; they are separate strategies

## Common Issues and Solutions

| Issue | Solution |
|-------|----------|
| API rate limits | Use GitHub authentication by setting up the `GITHUB_TOKEN` environment variable |
| No versions found | Check your JSON structure - versions should be under `versions.<language>` |
| Errors parsing JSON | Ensure your JSON file is valid and has the expected structure |
| Unexpected version changes | Use `dry-run: 'true'` to preview changes before applying them |

## Next Steps

- Learn how to [version caching](version-caching.md) your matrix configurations
- See [basic examples](../examples/basic.md) of complete workflow configurations
- Review the [command options](../reference/options.md) reference for all available options
