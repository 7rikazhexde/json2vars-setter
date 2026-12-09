# JSON to Variables

The JSON to Variables Parser (`github_output.py`) is the core component of the json2vars-setter action. It reads a JSON configuration file and sets its values as output variables in GitHub Actions workflows.

## Overview

This component serves as the foundation of the entire action, transforming static JSON configuration into dynamic workflow variables. It parses a JSON file and converts its contents into GitHub Actions output variables, making them available for use in subsequent steps or jobs in your workflow.

```mermaid
flowchart TD
    A[("Matrix JSON")]:::file --> B["github_output<br/>flatten nested keys<br/>versions.python -> VERSIONS_PYTHON"]:::process
    B --> R{{"os-resolution"}}:::decision
    R -->|"none (default)"| D
    R -->|"fallback / pin"| X["Rewrite only the os output<br/>(the JSON file is not modified)"]:::check
    X --> D["GITHUB_OUTPUT<br/>lists as JSON strings"]:::output
    D --> E["Later steps<br/>steps.&lt;id&gt;.outputs"]:::external
    D --> F["Downstream jobs<br/>needs.&lt;job&gt;.outputs"]:::external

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

### Smart JSON Parsing

The parser recursively processes JSON data, handling various data types and structures:

- **Simple Values**: Scalar values like strings or numbers
- **Arrays**: Lists of values, preserved as JSON strings for matrix usage
- **Nested Objects**: Complex hierarchical structures with appropriate naming

### Array Support for Matrix Strategies

One of the key features is its ability to handle arrays, which are essential for GitHub Actions matrix strategies. Arrays are preserved as JSON strings, making them directly usable with `fromJson()` in matrix configurations:

```yaml
strategy:
  matrix:
    os: ${{ fromJson(needs.set_variables.outputs.os) }}
    python-version: ${{ fromJson(needs.set_variables.outputs.versions_python) }}
```

### Automated Naming Conventions

The component applies appropriate naming conventions for GitHub Actions outputs:

- **Key Standardization**: Variables are converted to uppercase
- **Nested Object Handling**: Keys are concatenated with underscores for nested objects
- **Consistent Output Format**: Array elements are preserved in JSON format for easy parsing

## How It Works

The parser works in the following steps:

1. **Read JSON File**: The file is read from the specified path
2. **Parse Structure**: The JSON structure is recursively parsed
3. **Transform Data**: Values are converted to appropriate formats for GitHub Actions
4. **Set Outputs**: All parsed variables are set as GitHub Actions outputs

For example, when processing this JSON structure:

```json
{
    "os": [
        "ubuntu-latest",
        "windows-latest",
        "macos-latest"
    ],
    "versions": {
        "python": [
            "3.10",
            "3.11",
            "3.12"
        ]
    },
    "ghpages_branch": "gh-pages"
}
```

The parser generates these outputs:

- `os`: `["ubuntu-latest", "windows-latest"]`
- `versions_python`: `["3.10", "3.11", "3.11"]`

## Usage

!!! tip "Reference"

    Please also refer to the workflow ([Python Test](https://github.com/7rikazhexde/json2vars-setter/blob/main/.github/workflows/python_test.yml)).

### Basic Example

```yaml
- name: Set variables from JSON
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
```

### Accessing Variables

#### Within the Same Job

You can access the variables within the same job using the `steps` context:

```yaml
- name: Use variables
  run: |
    echo "OS List: ${{ steps.json2vars.outputs.os }}"
    echo "First OS: ${{ fromJson(steps.json2vars.outputs.os)[0] }}"
    echo "Python Versions: ${{ steps.json2vars.outputs.versions_python }}"
```

#### In Subsequent Jobs

You can use the variables in subsequent jobs with the `needs` context:

```yaml
jobs:
  set_variables:
    # Job that sets variables
    outputs:
      os: ${{ steps.json2vars.outputs.os }}
      versions_python: ${{ steps.json2vars.outputs.versions_python }}

  use_variables:
    needs: set_variables
    runs-on: ${{ fromJson(needs.set_variables.outputs.os)[0] }}
    steps:
      - name: Set up Python
        uses: actions/setup-python@v7.1.0
        with:
          python-version: ${{ fromJson(needs.set_variables.outputs.versions_python)[0] }}
```

## JSON File Example

```json
{
    "os": [
        "ubuntu-latest",
        "windows-latest",
        "macos-latest"
    ],
    "versions": {
        "python": [
            "3.10",
            "3.11",
            "3.12"
        ]
    },
    "ghpages_branch": "gh-pages"
}
```

This example generates the following output variables:

- `os`: `["ubuntu-latest", "windows-latest", "macos-latest"]`
- `versions_python`: `["3.10", "3.11", "3.12"]`
- `ghpages_branch`: `"gh-pages"`

## Comments in the Matrix File (JSONC)

The matrix file may be **JSONC**: `//` line comments, `/* */` block comments and
trailing commas are accepted everywhere the file is read (parsing, `update-matrix`,
`use-cache`). Name it `matrix.jsonc` (or keep `matrix.json`; the extension doesn't
matter) and point `json-file` at it:

```jsonc
{
    // Runners for the test matrix
    "os": ["ubuntu-latest", "windows-latest", "macos-latest"],
    "versions": {
        "python": ["3.11", "3.12", "3.13"], /* oldest = our support floor */
        "nodejs": ["20", "22"], // keep 20 until its EOL
    },
    "ghpages_branch": "gh-pages",
}
```

```yaml
- uses: 7rikazhexde/json2vars-setter@v2.3.0
  with:
    json-file: .github/json2vars-setter/matrix.jsonc
```

The outputs are exactly the same as for the equivalent plain JSON.

**Updates keep your comments.** When `update-matrix` or `use-cache` writes the file back,
only the values that changed are replaced (and new languages are inserted), so comments
and the rest of your layout stay. Two limits:

- A comment **inside** a value that gets replaced (e.g. between the items of
  `"python": [...]`) goes with the old value — put comments next to the key instead.
- If a change can't be applied in place (e.g. inserting into an empty `"versions": {}`),
  the file is rewritten as plain JSON and a warning says the comments were dropped.

A plain JSON file (no comments, no trailing commas) is written exactly as before.

## Advanced Usage

### Working with Array Variables in Shell Scripts

When using list variables in shell scripts, use single quotes to preserve the JSON structure:

```yaml
- name: Process variables in shell
  run: |
    # Store JSON arrays with single quotes to preserve structure
    os_list='${{ steps.json2vars.outputs.os }}'
    python_versions='${{ steps.json2vars.outputs.versions_python }}'

    # Use jq to process JSON arrays
    first_os=$(echo "$os_list" | jq -r '.[0]')
    echo "First OS: $first_os"

    # Process all versions
    echo "$python_versions" | jq -r '.[]' | while read version; do
      echo "Setting up Python $version"
    done
```

### Accessing Individual Elements Directly

For direct access to specific array elements:

```yaml
- name: Access array elements
  run: |
    echo "Second OS: ${{ fromJson(steps.json2vars.outputs.os)[1] }}"
    echo "First Python version: ${{ fromJson(steps.json2vars.outputs.versions_python)[0] }}"
```

## Resolving `*-latest` labels in the `os` output

By default the `os` output is exactly the `os` list in your JSON. With
`os-resolution: fallback` (or `pin`), json2vars-setter replaces a moving `*-latest`
label in the **output** with a pinned label when a listed version can't be installed
on the release the alias currently points to — your JSON file is never modified. See
[Runtime resolution](os-compatibility.md#runtime-resolution-os-resolution).

## Job Summary

By default the outputs are also shown as a table in the run's **job summary**, so you can
see which OS × version legs a run used without opening the step log
(`os-resolution` / `compat-policy` changes appear in the same summary):

```text
### json2vars-setter: outputs

| Output          | Value                                   |
|-----------------|-----------------------------------------|
| os              | ["ubuntu-latest", "macos-latest"]       |
| versions_python | ["3.13", "3.14"]                        |
```

Set `summary: 'false'` to turn it off (e.g. when the action runs several times in one
job). Locally: `json2vars parse matrix.json --summary` appends to `$GITHUB_STEP_SUMMARY`.

## Considerations

- **Variable Size Limits**: GitHub Actions has limits on environment variable sizes
- **JSON Parsing**: List variables are serialized as JSON strings, requiring `fromJson()` when used
- **Comments**: the file may be JSONC (`//`, `/* */`, trailing commas) — see [Comments in the Matrix File](#comments-in-the-matrix-file-jsonc)
- **Quote versions**: write `"3.10"`, not `3.10` - an unquoted version is a JSON number and `3.10` is read as `3.1`. A `::warning` is printed for every numeric version under `versions` ([details](../examples/troubleshooting.md#a-version-like-310-becomes-31))
- **Naming Conflicts**: Avoid duplicate keys in your JSON as they may cause unpredictable behavior
- **Debugging**: Use `--debug` flag with the script for verbose output when troubleshooting

## Technical Details

The `github_output.py` script:

1. Accepts a JSON file path as input
2. Uses Python's `json` module to parse the file
3. Recursively processes all elements using the `parse_json` function
4. Writes to the `GITHUB_OUTPUT` environment file using the format required by GitHub Actions

By understanding the internal workings of this component, you can leverage its full power to create dynamic, maintainable workflows.

## Next Steps

- Learn how to [dynamically update](dynamic-update.md) your matrix configurations
- Learn how to [version caching](version-caching.md) your matrix configurations
- See [basic examples](../examples/basic.md) of complete workflow configurations
- Review the [command options](../reference/options.md) reference for all available options
