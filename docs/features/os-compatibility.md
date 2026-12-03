# OS / Version Compatibility

## Overview

A language version *existing* does not mean it *installs* on every runner. GitHub-hosted
`*-latest` labels move to new OS releases (`ubuntu-latest` → Ubuntu 26.04,
`macos-latest` → macOS 26 arm64, …), and setup actions only install versions that have
a build for the runner's OS release. For example, when `ubuntu-latest` moved to Ubuntu
26.04, Python `3.14.4` / `3.14.5` stopped installing there (actions/python-versions only
ships 26.04 builds from `3.14.6` on) and Swift `6.3.x` had no 26.04 toolchain at all.

The **`compat-policy`** option makes json2vars-setter check every OS × version
combination while it **generates** (version cache template) or **updates** (dynamic
update) a matrix JSON, so the matrix it writes only contains combinations that can be
installed. The JSON format does not change — it is still `os` × `versions`.

json2vars-setter offers two complementary options:

| Option | When it acts | What it changes |
|---|---|---|
| [`compat-policy`](#policies) | When a matrix JSON is **generated or updated** (`use-cache`, `update-matrix`) | The JSON written (versions or `os` labels) |
| [`os-resolution`](#runtime-resolution-os-resolution) | **Every run**, when the `os` output is produced | Only the `os` output — the JSON file is never modified |

```mermaid
flowchart TD
    subgraph gen ["When the JSON is generated / updated"]
        G1["use-cache / update-matrix"]:::process --> G2["compat-policy<br/>drop-versions / pin-os"]:::check
    end
    G2 -->|writes| J[("Matrix JSON<br/>os x versions")]:::file
    J -->|"every run"| P["github_output"]:::process
    subgraph run ["At run time"]
        P --> R["os-resolution<br/>fallback / pin"]:::check
    end
    R -->|"os output only"| O["Matrix jobs<br/>runs-on: matrix.os"]:::output
    D[("Availability data<br/>python-versions, nodejs.org,<br/>go.dev, swift.org, runner-images")]:::api -.-> G2
    D -.-> R

    classDef start fill:#9c27b033,stroke:#9c27b0,stroke-width:2px
    classDef process fill:#43a04733,stroke:#43a047,stroke-width:2px
    classDef decision fill:#ff980033,stroke:#ff9800,stroke-width:2px
    classDef check fill:#00acc133,stroke:#00acc1,stroke-width:2px
    classDef file fill:#fbc02d33,stroke:#fbc02d,stroke-width:2px
    classDef api fill:#e91e6333,stroke:#e91e63,stroke-width:2px
    classDef output fill:#1e88e533,stroke:#1e88e5,stroke-width:2px
    classDef external fill:#78909c33,stroke:#78909c,stroke-width:2px
```

Use `compat-policy` to keep the committed JSON correct, and `os-resolution` to stay
safe when a `*-latest` alias moves **after** the JSON was written, without a PR.

## Policies

| Policy | What it does | When to use |
|---|---|---|
| `none` (default) | No check — the previous behavior | Backward compatibility; languages without availability data |
| `drop-versions` | Keep `os`; remove versions that are not installable on **every** listed label | You want `*-latest` runners and are fine testing slightly different versions |
| `pin-os` | Keep the versions; replace a `*-latest` label with the newest **pinned** label of the same OS / arch on which **all** versions install (e.g. `ubuntu-latest` → `ubuntu-24.04`) | You must test specific versions and can run them on an older OS release |

### `drop-versions` in detail

- **Template generation (`use-cache`)**: incompatible versions are removed *before*
  `output-count` is applied, so you still get `output-count` versions — the newest
  installable ones:

    ```text
    # illustrative
    os: [ubuntu-latest, windows-latest, macos-latest], output-count: 3
    without check:   3.14.6, 3.14.5, 3.14.4   <- 3.14.5 / 3.14.4: no Ubuntu 26.04 build
    drop-versions:   3.14.6, 3.13.9, 3.13.8
    ```

    Languages kept unchanged by `keep-existing` (not in `cache-languages`) are not
    filtered.

- **Dynamic update (`update-matrix`)**: `stable` / `latest` are swapped for the newest
  *older* release of the **same `major.minor` line** that is installable on every
  label (e.g. `latest` `3.14.5` → `3.14.4` if only that one has the build). If the
  line has no installable release, the version is dropped. If a language ends up with
  no versions, its existing entry in the JSON is left as it was.

### `pin-os` in detail

The `os` list is shared by every language, so `pin-os` looks at **all** versions of
all languages in the matrix. Only moving `*-latest` labels are replaced; candidates are
the GitHub-hosted labels of the same OS family and architecture (the canonical label
per OS release, e.g. `macos-15` rather than `macos-15-xlarge`), newest OS release
first. If no pinned label fits every version, or the label is already pinned, the label
is kept and the problem is reported.

```json
{
  "os": ["ubuntu-24.04", "windows-latest", "macos-latest"],
  "versions": { "python": ["3.14.4", "3.13.9"] }
}
```

## Usage

=== "Version cache (template)"

    ```yaml
    - uses: 7rikazhexde/json2vars-setter@v2.2.0
      with:
        json-file: .github/json2vars-setter/matrix.json
        use-cache: 'true'
        cache-languages: 'python'
        output-count: '3'
        compat-policy: 'drop-versions'
    ```

=== "Dynamic update"

    ```yaml
    - uses: 7rikazhexde/json2vars-setter@v2.2.0
      with:
        json-file: .github/json2vars-setter/matrix.json
        update-matrix: 'true'
        python-strategy: 'both'
        compat-policy: 'pin-os'
      env:
        GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    ```

=== "CLI"

    ```bash
    json2vars cache-version --template-only --languages python --output-count 3 \
      --compat-policy drop-versions
    json2vars update-matrix --python both --compat-policy pin-os --dry-run
    ```

## Runtime resolution (`os-resolution`)

Writing `ubuntu-latest` in the JSON is convenient, but the label silently starts to
mean a new OS release one day. `os-resolution` checks, at run time, that every version
in the JSON installs on each `*-latest` label and adjusts **only the `os` output**:

| Mode | Behavior |
|---|---|
| `none` (default) | Pass `os` through unchanged |
| `fallback` | Keep a `*-latest` label while every listed version installs on it; otherwise output the newest **pinned** label of the same OS / arch on which they all install, and emit a `::warning` |
| `pin` | Always output the concrete label each alias points to today (`ubuntu-latest` → `ubuntu-26.04`, `macos-latest` → `macos-26`) for reproducible runs, with the same fallback as above |

```yaml
- id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.2.0
  with:
    json-file: .github/json2vars-setter/matrix.json
    os-resolution: fallback

# later: runs-on: ${{ matrix.os }} with os: ${{ fromJson(needs.<job>.outputs.os) }}
```

With `os: ["ubuntu-latest", "windows-latest", "macos-latest"]` and Python `3.14.4` in
the JSON (no Ubuntu 26.04 build), `fallback` outputs
`["ubuntu-24.04", "windows-latest", "macos-latest"]` and warns:

```text
ubuntu-latest -> ubuntu-24.04: python 3.14.4 - no build for ubuntu-latest (Ubuntu 26.04 x64)
```

- Version specs are judged like the setup actions resolve them: an exact release
  (`3.14.4`) by its own builds, a partial one (`3.13`) by every platform some release
  of that line has a build for. Non-numeric specs (`3.x`, `>=3.10`) are unknown.
- Availability is looked up live for the versions in the JSON (no version cache
  needed); only languages with an availability source make a request.
- Self-hosted / custom labels and anything unknown pass through unchanged. If the
  lookup fails entirely, `os` is passed through with a warning — **the step never
  fails because of resolution**.
- macOS aliases can change architecture between releases; replacements always keep the
  alias's current OS family **and** architecture.

## Reporting

Every dropped version, swapped version, and replaced label is logged with its reason
and, on GitHub Actions, appended to the **job summary** (`os-resolution` also emits a
`::warning` annotation per replacement):

```text
### json2vars-setter: OS / version compatibility

- python 3.14.5: dropped - no build for ubuntu-latest (Ubuntu 26.04 x64)
- ubuntu-latest -> ubuntu-24.04: python 3.14.4 - no build for ubuntu-latest (Ubuntu 26.04 x64)
```

## Where the data comes from

| Data | Source |
|---|---|
| What each runner label runs (incl. where `*-latest` points) | The label table in the [actions/runner-images README](https://github.com/actions/runner-images#available-images), cached with a TTL in the version cache (`metadata.runner_labels`); a bundled table is used if it can't be fetched |
| Python availability | [`actions/python-versions` `versions-manifest.json`](https://raw.githubusercontent.com/actions/python-versions/main/versions-manifest.json) — exactly what `actions/setup-python` installs |
| Node.js availability | [nodejs.org `dist/index.json`](https://nodejs.org/dist/index.json) (`files` per release) — `actions/setup-node` falls back to these downloads |
| Go availability | [go.dev download list](https://go.dev/dl/?mode=json&include=all) (`archive` files per stable release) — `actions/setup-go` falls back to these downloads |
| Swift availability | [swift.org install API](https://www.swift.org/api/v1/install/releases.json) (`platforms[]`); macOS toolchains ship with Xcode, so macOS counts as supported |

Details: [Version Sources — Platform availability sources](../reference/version-sources.md#platform-availability-sources).

!!! note "Unknown availability is never filtered"
    Languages without an availability source yet (everything except Python, Node.js,
    Go and Swift today), versions with no recorded platform data, and self-hosted / unknown runner
    labels are treated as **unknown**: they are kept as-is and a warning is logged. A
    policy can only remove combinations that are *known* to fail.

!!! tip "Template-only mode stays offline"
    With `template-only`, the runner label map comes from the cached copy in the version
    cache (or the bundled table) — no network request is made. Platform data per
    version is recorded whenever the cache itself is refreshed.

## Related

- [Version Caching](version-caching.md) — template generation
- [Dynamic Update](dynamic-update.md) — `stable` / `latest` strategies
- [Troubleshooting: a `*-latest` runner moved](../examples/troubleshooting.md#a-latest-runner-moved-and-a-version-no-longer-installs)
