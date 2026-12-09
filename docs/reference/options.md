# Command Options Reference

This page provides a comprehensive reference for all configuration options available in the JSON to Variables Setter action.
For a one-line-per-input summary with defaults, see [Action Inputs](inputs.md).

## Input Parameters

### Basic Settings

| Parameter | Description | Required | Default | Notes |
|-----------|-------------|:--------:|:-------:|-------|
| `json-file` | Path to the JSON file | ✓ | `.github/json2vars-setter/matrix.json` | The JSON file containing matrix configuration |
| `summary` | Show the outputs as a table in the job summary | ✗ | `true` | `'false'` turns it off; long values are truncated in the table only |

### Dynamic Update Options

| Parameter | Description | Required | Default | Notes |
|-----------|-------------|:--------:|:-------:|-------|
| `update-matrix` | Whether to dynamically update the matrix before parsing | ✗ | `false` | Enables the dynamic update feature |
| `update-strategy` | Default update strategy for all languages | ✗ | - | Valid values: `stable`, `latest`, `both`. A `<lang>-strategy` overrides it for that language |
| `python-strategy` | Update strategy for Python versions | ✗ | - | Same valid values as `update-strategy` |
| `nodejs-strategy` | Update strategy for Node.js versions | ✗ | - | Same valid values as `update-strategy` |
| `ruby-strategy` | Update strategy for Ruby versions | ✗ | - | Same valid values as `update-strategy` |
| `go-strategy` | Update strategy for Go versions | ✗ | - | Same valid values as `update-strategy` |
| `rust-strategy` | Update strategy for Rust versions | ✗ | - | Same valid values as `update-strategy` |
| `php-strategy` | Update strategy for PHP versions | ✗ | - | Same valid values as `update-strategy` |
| `dotnet-strategy` | Update strategy for .NET (C#) versions | ✗ | - | Same valid values as `update-strategy` |
| `java-strategy` | Update strategy for Java versions | ✗ | - | Same valid values as `update-strategy` |
| `deno-strategy` | Update strategy for Deno versions | ✗ | - | Same valid values as `update-strategy` |
| `bun-strategy` | Update strategy for Bun versions | ✗ | - | Same valid values as `update-strategy` |
| `zig-strategy` | Update strategy for Zig versions | ✗ | - | Same valid values as `update-strategy` |
| `elixir-strategy` | Update strategy for Elixir versions | ✗ | - | Same valid values as `update-strategy` |
| `dart-strategy` | Update strategy for Dart versions | ✗ | - | Same valid values as `update-strategy` |
| `swift-strategy` | Update strategy for Swift versions | ✗ | - | Same valid values as `update-strategy` |
| `julia-strategy` | Update strategy for Julia versions | ✗ | - | Same valid values as `update-strategy` |
| `crystal-strategy` | Update strategy for Crystal versions | ✗ | - | Same valid values as `update-strategy` |
| `haskell-strategy` | Update strategy for Haskell (GHC) versions | ✗ | - | Same valid values as `update-strategy` |
| `ocaml-strategy` | Update strategy for OCaml versions | ✗ | - | Same valid values as `update-strategy` |
| `kotlin-strategy` | Update strategy for Kotlin versions | ✗ | - | Same valid values as `update-strategy` |
| `clang-strategy` | Update strategy for Clang/LLVM versions | ✗ | - | Same valid values as `update-strategy` |
| `gcc-strategy` | Update strategy for GCC versions | ✗ | - | Same valid values as `update-strategy` |
| `flutter-strategy` | Update strategy for Flutter versions | ✗ | - | Same valid values as `update-strategy` |
| `dry-run` | Run in dry-run mode without updating the JSON file | ✗ | `false` | For testing update strategies |

### Cache Version Options

| Parameter | Description | Required | Default | Notes |
|-----------|-------------|:--------:|:-------:|-------|
| `use-cache` | Whether to use cached version information | ✗ | `false` | Enables the version caching feature |
| `cache-languages` | Languages to include in cache operations | ✗ | `all` | Comma-separated list (e.g., `python,nodejs`) |
| `force-cache-update` | Force cache update even if it is fresh | ✗ | `false` | Bypasses freshness checks |
| `cache-max-age` | Maximum age of cache in days before update | ✗ | `1` | How old the cache can be before refresh |
| `cache-count` | Number of versions to fetch per language | ✗ | `10` | Controls how many versions to retrieve and store in cache |
| `output-count` | Number of versions to include in output template | ✗ | `0` | When 0 or not specified, uses the value of `cache-count`. Allows caching many versions but limiting how many appear in matrix.json |
| `cache-incremental` | Add only new versions without replacing existing cache | ✗ | `false` | Build a version history over time |
| `cache-file` | Custom cache file path | ✗ | `.github/json2vars-setter/cache/version_cache.json` | Where to store cache data |
| `template-only` | Only generate template from existing cache (no API calls) | ✗ | `false` | Skip updating cache, just use existing data |
| `cache-only` | Only update the cache, do not generate the template | ✗ | `false` | Update cache but don't modify JSON file |
| `keep-existing` | Maintain existing version information when generating template | ✗ | `true` | Preserves information for unspecified languages |
| `sort-order` | Version sort order | ✗ | `desc` | Valid values: `desc` (newest first), `asc` (oldest first) |

### OS / Version Compatibility

| Parameter | Description | Required | Default | Notes |
|-----------|-------------|:--------:|:-------:|-------|
| `compat-policy` | OS × version compatibility check when the matrix is generated (`use-cache`) or updated (`update-matrix`) | ✗ | `none` | Valid values: `none`, `drop-versions`, `pin-os`. Changes are listed in the job summary. See [OS / Version Compatibility](../features/os-compatibility.md) |
| `os-resolution` | Resolve `*-latest` labels in the `os` output at run time (the JSON file is not modified) | ✗ | `none` | Valid values: `none`, `fallback`, `pin`. Never fails the step. See [Runtime resolution](../features/os-compatibility.md#runtime-resolution-os-resolution) |

## Output Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `changed` | `'true'` when `update-matrix` / `use-cache` modified the JSON file, else `'false'` | `'true'` |
| `os` | List of operating systems | `["ubuntu-latest", "windows-latest", "macos-latest"]` |
| `versions_python` | List of Python versions | `["3.10", "3.11", "3.12"]` |
| `versions_ruby` | List of Ruby versions | `["3.0", "3.1", "3.2"]` |
| `versions_nodejs` | List of Node.js versions | `["16", "18", "20"]` |
| `versions_go` | List of Go versions | `["1.19", "1.20", "1.21"]` |
| `versions_rust` | List of Rust versions | `["1.70.0", "1.71.0", "stable"]` |
| `versions_php` | List of PHP versions | `["8.2.0", "8.3.0", "8.4.0"]` |
| `versions_dotnet` | List of .NET (C#) versions | `["8.0.100", "9.0.100"]` |
| `versions_java` | List of Java versions | `["21", "17", "11"]` |
| `versions_deno` | List of Deno versions | `["2.1.4", "1.46.3"]` |
| `versions_bun` | List of Bun versions | `["1.3.14", "1.2.23"]` |
| `versions_zig` | List of Zig versions | `["0.15.2", "0.14.1"]` |
| `versions_elixir` | List of Elixir versions | `["1.19.5", "1.18.4"]` |
| `versions_dart` | List of Dart versions | `["3.12.1", "3.11.6"]` |
| `versions_swift` | List of Swift versions | `["6.2.1", "6.1.3"]` |
| `versions_julia` | List of Julia versions | `["1.11", "1.10"]` |
| `versions_crystal` | List of Crystal versions | `["1.20.2", "1.19.2"]` |
| `versions_haskell` | List of Haskell (GHC) versions | `["9.10.1", "9.8.4"]` |
| `versions_ocaml` | List of OCaml versions | `["5.3.0", "5.2.1"]` |
| `versions_kotlin` | List of Kotlin versions | `["2.4.0", "2.3.21"]` |
| `versions_clang` | List of Clang/LLVM versions | `["20.1.8", "19.1.7"]` |
| `versions_gcc` | List of GCC versions | `["15.1.0", "14.3.0"]` |
| `versions_flutter` | List of Flutter versions | `["3.44.2", "3.41.9"]` |
| `ghpages_branch` | GitHub Pages branch name | `"gh-pages"` |

## Usage Notes

### Strategy Types

The dynamic update feature supports three different strategies:

- **`stable`**: Include only stable versions (recommended for production)
- **`latest`**: Include only the newest release (for testing cutting-edge features; pre-releases are never selected)
- **`both`**: Include both stable and latest versions (for maximum compatibility testing)

### Input Relationships and Constraints

Some input parameters have relationships or constraints:

1. **Mutually Exclusive Strategies**:
      - `update-matrix: 'true'` and `use-cache: 'true'` cannot be used together
      - If both are specified, `update-matrix` takes precedence

2. **Strategy Hierarchy**:
      - If `update-strategy` is specified, it applies to all languages
      - Language-specific strategies (e.g., `python-strategy`) override the global strategy for that language

3. **Cache-Related Dependencies**:
      - `template-only` requires an existing cache file
      - `force-cache-update` is only relevant when `use-cache: 'true'`
      - `cache-incremental` works best with a higher `cache-count` value

### Example Usage

#### Dynamic Update Strategy

```yaml
- name: Set variables with dynamic update
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    python-strategy: 'stable'
    nodejs-strategy: 'latest'
```

#### Caching Strategy

```yaml
- name: Set variables with caching
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    use-cache: 'true'
    cache-max-age: '7'
    cache-languages: 'python,nodejs'
    keep-existing: 'true'
```

#### Basic Usage (No Updates)

```yaml
- name: Set variables from static JSON
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
```

## Best Practices

- **Always set an `id`** for the step to reference the outputs
- **Use caching with `cache-max-age`** to reduce API calls in frequently run workflows
- **Use `dry-run: 'true'`** to test update strategies before applying them
- **Set up `GITHUB_TOKEN`** environment variable to avoid API rate limits
- **For scheduled updates**, use a dedicated job that commits changes to the repository

## Error Handling

Common error scenarios and how to handle them:

- **API Rate Limits**: Add `env: GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}` to your step
- **Missing Outputs**: Check if you've specified the correct `id` and using the outputs correctly
- **Cache File Errors**: Ensure the cache directory exists; use `force-cache-update: 'true'` to reset

For more troubleshooting help, see the [Troubleshooting Guide](../examples/troubleshooting.md).

## Next Steps

- Learn about [basic usage](../examples/basic.md)
- See [CI/CD integration examples](../examples/ci-cd.md)
- Check [troubleshooting tips](../examples/troubleshooting.md)
