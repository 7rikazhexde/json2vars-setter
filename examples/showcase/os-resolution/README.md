# Showcase: OS Resolution (`*-latest` safety)

A runnable example of **`os-resolution`**: keep writing `ubuntu-latest` /
`macos-latest` in the matrix JSON, and let the action swap a label for a runner every
listed version can actually be installed on — **at run time, without editing the
JSON**.

This runs in this repository via
[`Sample - OS Resolution`](../../../.github/workflows/sample_os_resolution.yml); the
green badge in the [README](../../../README.md#sample-workflows) is proof it works.

## The problem it solves

`*-latest` labels move to new OS releases. When `ubuntu-latest` moved to Ubuntu 26.04,
actions/python-versions only had 26.04 builds from Python 3.14.6 on, so a matrix
containing `3.14.4` started failing in `setup-python` — with no change in the
repository. [`matrix.json`](matrix.json) here reproduces that on purpose:

```json
{
    "os": ["ubuntu-latest", "macos-latest"],
    "versions": { "python": ["3.14.4", "3.14.6"] }
}
```

## How it works

```yaml
- id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: examples/showcase/os-resolution/matrix.json
    os-resolution: fallback
```

The action checks every version against the runner each `*-latest` label points to
(actions/python-versions for Python, nodejs.org for Node.js, go.dev for Go,
swift.org for Swift) and resolves only the
`os` **output**:

| Mode | `os` output | Why |
|---|---|---|
| `none` (default) | `["ubuntu-latest", "macos-latest"]` | the JSON as written |
| `fallback` | `["ubuntu-24.04", "macos-latest"]` | 3.14.4 has no Ubuntu 26.04 build → newest Ubuntu runner with both versions; macOS is fine, kept |
| `pin` | `["ubuntu-24.04", "macos-26"]` | as `fallback`, plus every remaining alias pinned to its concrete label |

The replacement is reported as a `::warning` and in the job summary, e.g.
`ubuntu-latest -> ubuntu-24.04: python 3.14.4 - no build for ubuntu-latest (Ubuntu 26.04 x64)`.
The `test` job then runs `runs-on: ${{ matrix.os }}` over the resolved list, and every
leg installs. The sample's summary shows all three modes side by side.

When the versions become installable on the new OS (or you drop `3.14.4`), `fallback`
goes back to outputting `ubuntu-latest` by itself.

Unknown availability (languages without a data source yet, self-hosted labels, a
failed lookup) passes through unchanged — resolution never fails the step.

## Adopt it

1. Add `os-resolution: fallback` (or `pin`) to your json2vars-setter step.
2. Use the `os` output for `runs-on` as usual
   (`os: ${{ fromJson(needs.<job>.outputs.os) }}` + `runs-on: ${{ matrix.os }}`).

To fix the JSON itself when you generate it (cache template / dynamic update), see
`compat-policy`. Both are explained in
[OS / Version Compatibility](https://7rikazhexde.github.io/json2vars-setter/features/os-compatibility/).

## Try it locally

```bash
GITHUB_OUTPUT=/dev/stdout uv run json2vars parse \
  examples/showcase/os-resolution/matrix.json --os-resolution fallback
```
