# Version Caching

The Version Cache Manager (`version_cache.py`) manages version information cache to optimize API usage and workflow performance.

## Overview

This component reduces external API calls by caching version information, making your workflows faster and more resilient. It's especially useful for frequently run workflows or environments with API rate limits.

## Component Overview

```mermaid
flowchart TD
    S(["json2vars-setter step"]):::start --> Q{{"use-cache = true<br/>(update-matrix off)"}}:::decision
    Q -->|yes| M{{"version_cache mode"}}:::decision
    M -->|"default"| D1["Refresh stale languages<br/>--max-age / --force<br/>--incremental"]:::api
    M -->|"--cache-only"| D1
    M -->|"--template-only"| T["Generate the template<br/>from the cache (no API)"]:::process
    D1 --> C[("version_cache.json")]:::file
    C -->|"default mode"| T
    T --> CP{{"--compat-policy"}}:::decision
    CP -->|"none (default)"| N["Keep --output-count versions"]:::process
    CP -->|"drop-versions / pin-os"| X["Drop non-installable versions<br/>or pin *-latest labels"]:::check
    X --> N
    N --> J[("matrix.json")]:::file
    J --> G["github_output"]:::process

    classDef start fill:#9c27b033,stroke:#9c27b0,stroke-width:2px
    classDef process fill:#43a04733,stroke:#43a047,stroke-width:2px
    classDef decision fill:#ff980033,stroke:#ff9800,stroke-width:2px
    classDef check fill:#00acc133,stroke:#00acc1,stroke-width:2px
    classDef file fill:#fbc02d33,stroke:#fbc02d,stroke-width:2px
    classDef api fill:#e91e6333,stroke:#e91e63,stroke-width:2px
    classDef output fill:#1e88e533,stroke:#1e88e5,stroke-width:2px
    classDef external fill:#78909c33,stroke:#78909c,stroke-width:2px
```

### Tips

!!! tip "`--languages`: specify languages"

    - Specify languages separated by **spaces**; if `all` is specified (the default), all target languages are retrieved.
    - Target languages: `python`, `nodejs`, `ruby`, `go`, `rust`, `php`, `dotnet`, `java`, `deno`, `bun`, `zig`, `elixir`, `dart`, `swift`, `julia`, `crystal`, `haskell`, `ocaml`, `kotlin`, `clang`, `gcc`, `flutter`

!!! tip "`--cache-file` / `--template-file` / `--existing-template`: specify a path"

    - If the file does not exist in the path, an error will occur, so please create it beforehand.

!!! tip "count vs output-count"

    - `--count` controls how many versions to retrieve and store in the cache
    - `--output-count` controls how many of these versions appear in the output template (matrix.json)
    - When `--output-count` is 0 or not specified, it automatically uses the value of `--count`
    - This allows you to cache many versions (e.g., `--count 10`) but limit how many appear in your matrix file (e.g., `--output-count 3`)
    - Example use case: Cache 10 recent versions for history but only use the 3 most recent in your CI/CD matrix

## Command Line Options

| Option | Description | Default |
|--------|-------------|---------|
| `--template-only` | Generate template from existing cache (`version_cache.json`) without API requests | None |
| `--force` | Force update regardless of existing cache | None |
| `--max-age N` | Update cache only after N days<br>Compares with `last_updated` value in existing cache | 1 day |
| `--incremental` | Add new versions to existing cache (build history) | None |
| `--languages` | Specify target languages<br>Separate multiple languages with spaces<br>Supported: python, nodejs, ruby, go, rust, php, dotnet, java, deno, bun, zig, elixir, dart, swift, julia, crystal, haskell, ocaml, kotlin, clang, gcc, flutter | all |
| `--count N` | Number of versions to fetch and cache per language | 10 |
| `--output-count N` | Number of versions to include in output template<br>When 0 or not specified, uses the value of `--count` | 0 |
| `--keep-existing` | Maintain information for non-specified languages | None |
| `--cache-file` | Path to cache file | Default path |
| `--template-file` | Path to output template file | Default path |
| `--existing-template` | Path to existing template to maintain structure | None |
| `--sort` | Version sort order (desc: newest first, asc: oldest first) | desc |
| `--compat-policy` | OS × version compatibility check for the template: `none`, `drop-versions` (drop versions not installable on every `os` label, before `--output-count`), `pin-os` (replace `*-latest` labels with a pinned label all versions install on). See [OS / Version Compatibility](os-compatibility.md) | none |
| `--cache-only` | Update cache only, don't generate template | None |
| `--verbose` | Output detailed logs | None |

## Common Usage Examples

### Template Creation

#### Generate template from existing cache without API calls

```bash
python json2vars_setter/features/version_cache.py --template-only
```

#### Update specific languages only (maintain other language information)

```bash
python json2vars_setter/features/version_cache.py --template-only --languages python --keep-existing
```

#### Fetch latest information from API and create template

```bash
python json2vars_setter/features/version_cache.py
```

#### Cache many versions but limit output to most recent ones

```bash
python json2vars_setter/features/version_cache.py --count 10 --output-count 3
```

#### Only include versions installable on every OS

```bash
# Python 3.14.4/3.14.5 have no Ubuntu 26.04 (ubuntu-latest) build: skip them
python -m json2vars_setter.features.version_cache --template-only --languages python --output-count 3 --compat-policy drop-versions

# Keep the versions, pin ubuntu-latest to a release they all install on instead
python -m json2vars_setter.features.version_cache --template-only --languages python --compat-policy pin-os
```

See [OS / Version Compatibility](os-compatibility.md) for how each policy decides.

### Cache Creation and Management

#### Force fetch latest information

```bash
python json2vars_setter/features/version_cache.py --force
```

#### Update only after a certain period (e.g., 7 days)

```bash
python json2vars_setter/features/version_cache.py --max-age 7
```

#### Accumulate version history (add new versions)

```bash
python json2vars_setter/features/version_cache.py --incremental --count 30
```

## Advanced Usage

### Custom File Specification

#### Output to specific file

##### Write support language version (all supported languages)

```bash
python json2vars_setter/features/version_cache.py --template-file ./your_project_matrix.json
```

##### Write specified support language version (python,nodejs)

```bash
python json2vars_setter/features/version_cache.py --lang python nodejs --template-file ./your_project_matrix.json
```

##### Write specified support language version (python)

```bash
python json2vars_setter/features/version_cache.py --lang python --template-file ./your_python_matrix.json
```

#### Maintain existing file structure

```bash
python json2vars_setter/features/version_cache.py --existing-template ./project_matrix.json --template-file ./updated_matrix.json
```

### Version Control Flexibility

#### Cache complete history but test only latest versions

```bash
python json2vars_setter/features/version_cache.py --count 15 --output-count 3
```

### CI/CD Integration

#### Scheduled job (cache update only)

```bash
python json2vars_setter/features/version_cache.py --max-age 7 --cache-only
```

#### Pre-build processing (template generation only)

```bash
python json2vars_setter/features/version_cache.py --template-only
```

## GitHub Actions Integration

In GitHub Actions, these options are mapped to action inputs:

```yaml
- name: Set variables with cached versions
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    use-cache: 'true'
    cache-languages: 'python,nodejs'
    cache-max-age: '7'
    cache-count: '10'
    output-count: '3'  # Cache 10 versions but only use 3 in matrix
    keep-existing: 'true'
    sort-order: 'desc'
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

Note that the version caching strategy (`use-cache: 'true'`) and dynamic update strategy (`update-matrix: 'true'`) cannot be used together as they represent different approaches to managing version information.

!!! tip "Did the template change?"
    The action's [`changed`](../reference/inputs.md#outputs) output is `'true'` when
    `use-cache` wrote a matrix JSON that differs from the original file (the cache file
    itself is not considered; `cache-only` never changes the JSON):

    ```yaml
    - if: steps.json2vars.outputs.changed == 'true'
      run: git add .github/json2vars-setter/matrix.json && git commit -m "Update matrix"
    ```

## How It Works

When you set `use-cache: 'true'`, the action performs these steps internally:

1. **Check Cache Freshness**: The manager checks if the cache is fresh based on `cache-max-age`
2. **Fetch Version Info**: If needed, it fetches new version information from APIs for the specified languages
3. **Update Cache**: It updates the cache file with the new information
4. **Generate Template**: It creates or updates the matrix JSON file based on the cached data, respecting version limits
    - If `output-count` is specified, only that many versions are included in the template
    - Otherwise, `cache-count` versions are included
5. **Parse JSON**: The matrix JSON file is processed by github_output.py
6. **Set Outputs**: The values from the JSON file are set as GitHub Actions outputs

```mermaid
---
config:
  sequence:
    width: 120
    actorMargin: 30
---
sequenceDiagram
    participant WF as Workflow
    participant VC as version_cache
    participant API as Version APIs
    participant C as cache JSON
    participant JS as matrix.json

    WF->>VC: use-cache: 'true'
    alt stale or --force
        VC->>API: fetch releases + platforms
        API-->>VC: versions
        VC->>C: update
    else fresh / --template-only
        VC->>C: read
    end
    VC->>JS: write template
    Note over WF,JS: github_output then sets the outputs
```

## Best Practices

- **Use `use-cache: 'true'` with `cache-max-age`** to avoid unnecessary API calls while keeping versions updated
- **Use template-only mode** (`template-only: 'true'`) for quick template generation from existing cache
- **Use incremental mode** (`cache-incremental: 'true'`) with `cache-count` to build comprehensive version history
- **Use `keep-existing: 'true'`** when updating only specific languages to maintain existing configuration
- **Use `output-count`** to limit the number of versions in your matrix while maintaining a larger history in cache
- **Set up a scheduled job** for cache maintenance and a separate job for template generation
- **Never use `use-cache: 'true'` and `update-matrix: 'true'` together** as they are mutually exclusive approaches
- **Comment your template freely**: a JSONC template (`//`, `/* */`, trailing commas) keeps its comments when it is regenerated, and top-level keys the template doesn't manage are kept too — see [Comments in the Matrix File](json-to-variables.md#comments-in-the-matrix-file-jsonc)

## GitHub API Authentication

When fetching version information from GitHub APIs, you might encounter rate limits, especially in CI/CD environments where many workflows run frequently.

!!! tip "Avoiding API Rate Limits"
    To increase your API rate limits, add the `GITHUB_TOKEN` as an environment variable:

    ```yaml
    - name: Set variables with cached versions
      id: json2vars
      uses: 7rikazhexde/json2vars-setter@v2.2.0
      with:
        json-file: .github/json2vars-setter/sample/matrix.json
        use-cache: 'true'
        cache-languages: 'python,nodejs'
      env:
        GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    ```

    This allows the action to authenticate with GitHub, significantly increasing your API rate limits.

!!! warning "API Rate Limit Issues"
    If you encounter `API rate limit exceeded` errors, refer to the [Troubleshooting Guide](../examples/troubleshooting.md#api-rate-limit-exceeded) for more detailed solutions.

## Common Issues and Solutions

| Issue | Solution |
|-------|----------|
| API rate limits | Use GitHub authentication by setting up the `GITHUB_TOKEN` environment variable |
| Missing versions | Increase the `cache-count` value to fetch more versions |
| Too many versions in matrix | Use `output-count` to limit matrix versions while keeping more in cache |
| Incorrect sort order | Explicitly set `sort-order: 'asc'` or `sort-order: 'desc'` as needed |
| Cache not updating | Use `force-cache-update: 'true'` to force an update |
| Empty template | Check that the cache file exists or use `force-cache-update: 'true'` to create it |

## Next Steps

- Learn how to [dynamically update](dynamic-update.md) your matrix configurations
- See [basic examples](../examples/basic.md) for simple cache usage patterns
- Review the [command options](../reference/options.md) reference for all available options
