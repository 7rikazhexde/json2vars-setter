# Features Overview

JSON to Variables Setter (json2vars-setter) provides a comprehensive set of features to streamline the management of GitHub Actions workflow configurations. At its core it parses a matrix JSON **that you write yourself** into workflow outputs. Optional components can generate or update that JSON before it is parsed, and check OS × version compatibility, depending on the inputs you set. Only the JSON parser always runs.

## Core Components

```mermaid
flowchart TD
    API["Version sources<br/>GitHub tags, release APIs"]:::api
    U["Dynamic Update<br/>update-matrix (optional)"]:::process
    V["Version Cache<br/>use-cache (optional)"]:::process
    C["compat-policy<br/>drop-versions / pin-os"]:::check
    J[("Matrix JSON")]:::file
    P["JSON to Variables<br/>always runs"]:::process
    R["os-resolution<br/>fallback / pin"]:::check
    O["Outputs<br/>os, versions_*, ..."]:::output
    W["Workflow jobs<br/>fromJson(...)"]:::external

    API --> U & V
    U & V --> C
    C -->|writes| J
    J -->|read| P
    P --> R
    R --> O
    O --> W

    classDef start fill:#9c27b033,stroke:#9c27b0,stroke-width:2px
    classDef process fill:#43a04733,stroke:#43a047,stroke-width:2px
    classDef decision fill:#ff980033,stroke:#ff9800,stroke-width:2px
    classDef check fill:#00acc133,stroke:#00acc1,stroke-width:2px
    classDef file fill:#fbc02d33,stroke:#fbc02d,stroke-width:2px
    classDef api fill:#e91e6333,stroke:#e91e63,stroke-width:2px
    classDef output fill:#1e88e533,stroke:#1e88e5,stroke-width:2px
    classDef external fill:#78909c33,stroke:#78909c,stroke-width:2px
```

### 1. JSON to Variables Parser (`github_output.py`)

The core component of the action. It reads a JSON configuration file and converts its contents into GitHub Actions output variables that can be used in your workflows.

#### Key Capabilities

- Parse JSON files into GitHub Actions outputs
- Support for nested structures with appropriate naming conventions
- Efficient handling of array data for matrix strategies
- Convert complex data structures into workflow-friendly formats
- Optionally resolve `*-latest` labels in the `os` output at run time (`os-resolution`)

[Learn more about JSON to Variables](json-to-variables.md)

### 2. Dynamic Matrix Updater (`matrix_update.py`)

Automatically updates your matrix configuration with the latest or stable language versions from official sources.

#### Key Capabilities

- Update matrix configuration on-the-fly during workflow execution
- Select between latest versions, stable versions, or both
- Configurable update strategies per language
- Dry-run mode for testing before committing changes
- OS-aware selection: only versions installable on every listed runner (`compat-policy`)

[Learn more about Dynamic Updates](dynamic-update.md)

### 3. Version Cache Manager (`version_cache.py`)

Manages version information cache to optimize API usage and workflow performance.

#### Key Capabilities

- Cache version information to reduce API calls
- Configurable cache expiration and refresh policies
- Incremental updates to build version history
- Template generation from cached data
- Sort versions in ascending or descending order
- OS-aware template generation: drop versions a runner can't install, or pin `*-latest` labels (`compat-policy`)

[Learn more about Version Caching](version-caching.md)

### OS / Version Compatibility (`compat/`)

Checks every OS × version combination against official availability data (the
runner-images label table, actions/python-versions, nodejs.org, go.dev, swift.org) when a matrix is
generated or updated (`compat-policy`), and resolves `*-latest` labels in the `os`
output at run time (`os-resolution`), so moving `*-latest` runners don't break the
matrix.

[Learn more about OS / Version Compatibility](os-compatibility.md)

## How These Components Work Together

The components of json2vars-setter can be used independently or in combination:

```mermaid
flowchart TD
    S(["json2vars-setter step"]):::start --> Q1{{"update-matrix<br/>= true?"}}:::decision
    Q1 -->|yes| U["matrix_update<br/>fetch stable / latest,<br/>rewrite the JSON"]:::process
    Q1 -->|no| Q2{{"use-cache<br/>= true?"}}:::decision
    Q2 -->|yes| V["version_cache<br/>refresh the cache,<br/>generate the JSON"]:::process
    Q2 -->|"no (JSON as written)"| G
    U --> G["github_output<br/>JSON to outputs"]:::process
    V --> G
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

1. **Basic Usage** (default): Use only the JSON parser to read your manually maintained matrix file — no extra inputs
2. **Automated Matrix Updates** (`update-matrix`): Combine the Dynamic Updater with the parser to always test against the latest versions
3. **Optimized CI/CD** (`use-cache`): Generate the matrix from a version cache for an up-to-date matrix with minimal API calls
4. **OS-aware matrices** (`compat-policy`, `os-resolution`): Add to any of the above so every OS × version leg can actually be installed

## Use Cases

- **Standardized Matrix Testing**: Define testing environments once and reference them consistently across workflows
- **Automated Version Updates**: Keep testing matrices current without manual intervention
- **Efficient API Usage**: Reduce external API calls by caching version information
- **Cross-Platform Testing**: Define operating systems and language versions for comprehensive testing
- **Multi-Language Projects**: Support for Python, Ruby, Node.js, Go, Rust, PHP, .NET (C#), Java, Deno, Bun, Zig, Elixir, Dart, and Swift in a single configuration

## Component Integration

The flexibility of json2vars-setter allows you to choose the components that best suit your project's needs:

### Basic Configuration (Manual JSON)

```yaml
- name: Set variables from JSON
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
```

### Dynamic Updates (Automated Version Management)

```yaml
- name: Update matrix with latest versions
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    python-strategy: 'stable'
    nodejs-strategy: 'latest'
```

### Version Caching (Optimized API Usage)

```yaml
- name: Update using cached version info
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    use-cache: 'true'
    cache-max-age: '7'
    cache-incremental: 'true'
```

Choose the components that best suit your project's needs, from simple variable parsing to fully automated matrix management.
