# Action Inputs (`with:`)

Every input the action accepts, its default, and what it does — at a glance.
For detailed behavior and examples, follow the links in each section.

!!! tip "Nothing is required"
    With no `with:` at all, the action parses `.github/json2vars-setter/matrix.json`
    (a JSON file **you write yourself**) into outputs. Every other input turns on an
    optional step. Values are strings: write `'true'`, not `true`.

```yaml
- id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/matrix.json   # the only input most workflows need
```

## Basic

| Input | Default | Meaning |
|---|---|---|
| `json-file` | `.github/json2vars-setter/matrix.json` | The matrix JSON to parse (and to update / generate, when those steps are on). JSONC (comments, trailing commas) is accepted, e.g. `matrix.jsonc`; updates keep the comments ([details](../features/json-to-variables.md#comments-in-the-matrix-file-jsonc)) |
| `summary` | `true` | Show the outputs (`os`, `versions_*`, …) as a table in the job summary; `'false'` turns it off |

## Dynamic update — `update-matrix`

Fetch the latest / stable versions and rewrite the JSON before parsing it.
Details: [Dynamic Update](../features/dynamic-update.md).

| Input | Default | Meaning |
|---|---|---|
| `update-matrix` | `false` | `'true'` turns the dynamic update on |
| `update-strategy` | (none) | Default strategy for **every** language: `stable`, `latest` or `both` |
| `<lang>-strategy` | (none) | Strategy for that language only (`stable`, `latest` or `both`); overrides `update-strategy`. Without either, the language is left as it is |
| `dry-run` | `false` | `'true'` shows what would change without writing the JSON |

Per-language inputs: `python-strategy`, `nodejs-strategy`, `ruby-strategy`, `go-strategy`, `rust-strategy`, `php-strategy`, `dotnet-strategy`, `java-strategy`, `deno-strategy`, `bun-strategy`, `zig-strategy`, `elixir-strategy`, `dart-strategy`, `swift-strategy`, `julia-strategy`, `crystal-strategy`, `haskell-strategy`, `ocaml-strategy`, `kotlin-strategy`, `clang-strategy`, `gcc-strategy`, `flutter-strategy`.

Strategies (pre-releases are never selected):

- `latest` — the newest release
- `stable` — the language's "stable" pick, usually the newest release of the previous
  minor line ([per-language rules](version-sources.md))
- `both` — `stable` and `latest`

The language's version list in the JSON is **replaced** by the selected versions.
With `update-matrix: 'true'`, set `update-strategy` or at least one
`<lang>-strategy` — otherwise the step fails.

## Version cache — `use-cache`

Keep a version cache file and generate the matrix JSON from it before parsing.
Details: [Version Caching](../features/version-caching.md).

| Input | Default | Meaning |
|---|---|---|
| `use-cache` | `false` | `'true'` turns the version cache on |
| `cache-languages` | `all` | Languages to refresh / write, comma-separated (`python,nodejs`) |
| `cache-file` | `.github/json2vars-setter/cache/version_cache.json` | Where the cache is stored |
| `cache-max-age` | `1` | Refresh a language only when its cache is older than this many days |
| `force-cache-update` | `false` | `'true'` refreshes even if the cache is fresh |
| `cache-count` | `10` | Versions fetched and stored per language |
| `cache-incremental` | `false` | `'true'` adds new versions to the cache instead of replacing it (builds a history) |
| `output-count` | `0` | Versions written to the matrix JSON per language; `0` = same as `cache-count` |
| `sort-order` | `desc` | Order in the matrix JSON: `desc` (newest first) or `asc` |
| `keep-existing` | `true` | Keep the JSON's entries for languages not in `cache-languages` |
| `template-only` | `false` | `'true'` generates the JSON from the existing cache only (no API calls) |
| `cache-only` | `false` | `'true'` refreshes the cache only; the JSON is not touched |

## OS / version compatibility

Details: [OS / Version Compatibility](../features/os-compatibility.md).

| Input | Default | Meaning |
|---|---|---|
| `compat-policy` | `none` | Check OS × version combinations while the JSON is updated / generated (only with `update-matrix` or `use-cache`): `none` = no check, `drop-versions` = drop or swap versions that don't install on every `os` label, `pin-os` = replace a `*-latest` label with a pinned one they all install on |
| `os-resolution` | `none` | Adjust `*-latest` labels in the `os` **output** on every run (the JSON is never modified): `none` = as written, `fallback` = swap a label only when a listed version can't install on it, `pin` = always output the concrete label (`ubuntu-latest` → `ubuntu-26.04`) |

## How the inputs combine

- Only one refresh step runs: if `update-matrix` and `use-cache` are both `'true'`,
  **`update-matrix` wins** and the cache step is skipped.
- `update-strategy` sets the default for every language and `<lang>-strategy` overrides
  it, e.g. `update-strategy: stable` + `python-strategy: both` updates Python with `both`
  and every other language with `stable`.
- `compat-policy` acts only while a refresh step writes the JSON; `os-resolution` acts on
  every run, with or without a refresh step.
- Steps that fetch versions (`update-matrix`, `use-cache` without `template-only`) call
  GitHub APIs — pass `env: GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}` to avoid rate limits.

## Outputs

| Output | Meaning |
|---|---|
| `changed` | `'true'` when `update-matrix` / `use-cache` wrote a JSON that differs from the original file; `'false'` otherwise (nothing changed, `dry-run`, `cache-only`, or neither step ran) |

```yaml
- if: steps.json2vars.outputs.changed == 'true'
  run: echo "the matrix JSON was updated - commit it / open a PR"
```

Besides `changed`, every top-level key of the JSON becomes an output (`os`, `versions_python`, …; lists as
JSON strings for `fromJson()`). See [Command Options — Output Variables](options.md#output-variables)
and [JSON to Variables](../features/json-to-variables.md).
