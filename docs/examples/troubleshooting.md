# Troubleshooting Guide

This guide helps you diagnose and resolve common issues when using the JSON to Variables Setter action. It also provides debugging techniques and best practices for handling edge cases.

## Common Issues and Solutions

### API Rate Limit Exceeded

!!! Note "Symptom"

    Actions fail with `API rate limit exceeded` error in logs.

!!! Note "Solution"

    Add GitHub authentication token to increase rate limits.

```yaml
- name: Set variables with authentication
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.1.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

### Missing or Empty Outputs

!!! Note "Symptom"

    Expected outputs are not available or are empty.

!!! Note "Possible Causes and Solutions"

    1. **Missing `id` attribute**:

          ```yaml
          # Incorrect - missing id
          - name: Set variables from JSON
            uses: 7rikazhexde/json2vars-setter@v2.1.0

          # Correct
          - name: Set variables from JSON
            id: json2vars  # This is required to reference outputs
            uses: 7rikazhexde/json2vars-setter@v2.1.0
          ```

    2. **JSON structure issue**:

          - Ensure your JSON file has the expected structure:

          ```json
          {
            "os": ["ubuntu-latest"],
            "versions": {
              "python": ["3.10", "3.11"]
            }
          }
          ```

          - Language versions must be under `versions.<language>` key

    3. **Output references**:

          ```yaml
          # Incorrect output reference
          echo "Python versions: ${{ steps.json2vars.versions_python }}"

          # Correct output reference
          echo "Python versions: ${{ steps.json2vars.outputs.versions_python }}"
          ```

### Matrix Strategy Failures

!!! Note "Symptom"

    Matrix strategy fails with error like `The value of 'matrix.python-version' is invalid`.

!!! Note "Solutions"

    1. **Check JSON parsing**:

        ```yaml
        # Incorrect - missing fromJson
        matrix:
          python-version: ${{ needs.set_variables.outputs.versions_python }}

        # Correct
        matrix:
          python-version: ${{ fromJson(needs.set_variables.outputs.versions_python) }}
        ```

    2. **Verify output content**:

        ```yaml
        - name: Debug outputs
          run: |
            echo "Raw output: ${{ steps.json2vars.outputs.versions_python }}"
            echo "Type: ${{ typeof(steps.json2vars.outputs.versions_python) }}"
        ```

### A version like `3.10` becomes `3.1`

!!! Note "Symptom"

    The setup action tries to install `3.1` (or Go `1.2`) although the JSON says
    `3.10` (`1.20`), and json2vars-setter logs a warning such as
    `versions.python: 3.10 is a number, not a string, and is read as 3.1`.

!!! Note "Solutions"

    Write versions as **strings**. An unquoted version is a JSON number, and every
    JSON parser reads `3.10` as `3.1`:

    ```json
    { "versions": { "python": [3.10, 3.12] } }      // Incorrect - read as 3.1, 3.12
    { "versions": { "python": ["3.10", "3.12"] } }  // Correct
    ```

    json2vars-setter warns about every numeric version (the output is left
    unchanged). Integers such as Node.js `20` are exact and not reported.

### A `*-latest` runner moved and a version no longer installs { #a-latest-runner-moved-and-a-version-no-longer-installs }

!!! Note "Symptom"

    A matrix that used to pass starts failing in the **setup step**, often for only
    some versions or only one OS, without any change in your repository. Typical
    errors:

    ```text
    The version '3.14.4' with architecture 'x64' was not found for Ubuntu 26.04.
    Error: Version "26.04" of Ubuntu is not supported
    this SDK is not supported by the compiler
    ```

!!! Note "Cause"

    `ubuntu-latest`, `macos-latest` and `windows-latest` are aliases that GitHub moves
    to a new OS release over time. A freshly released OS image often has no builds yet
    for older versions of a language (or for any version), and some setup actions
    reject an OS version they do not know. json2vars-setter outputs exactly the `os`
    and version lists in your JSON, so every combination in the matrix is attempted.

!!! Note "Solutions"

    1. **Confirm it is the runner, not your code**: the failing leg dies in the setup
       step, and the same version passes on another OS. Check the language's
       availability data, for example
       [actions/python-versions](https://raw.githubusercontent.com/actions/python-versions/main/versions-manifest.json)
       (`platform_version` per file), [nodejs.org](https://nodejs.org/dist/index.json) /
       [go.dev](https://go.dev/dl/?mode=json&include=all) (`files` per release) or the
       [swift.org install API](https://www.swift.org/api/v1/install/releases.json)
       (`platforms` per release).

    2. **Let json2vars-setter resolve it**: set `os-resolution: fallback` on the action
       (or `compat-policy: pin-os` / `drop-versions` when you generate the JSON). The
       `os` output then uses a runner every listed version installs on, with a
       warning explaining why — see
       [OS / Version Compatibility](../features/os-compatibility.md). This covers
       languages with availability data (Python, Node.js, Go, Swift); for others, use the manual
       options below.

    3. **Pin the affected leg to the previous runner** at `runs-on`, keeping the label
       in your matrix JSON so it still documents what you support:

        ```yaml
        runs-on: ${{ matrix.os == 'ubuntu-latest' && 'ubuntu-24.04' || matrix.os }}
        ```

    4. **Or drop / replace the version** in the matrix JSON if newer versions of the
       same line install fine (e.g. use `3.14.6` instead of `3.14.4`).

    5. **Remove the workaround** once upstream publishes builds for the new OS.
       Record why it exists and when it can go, as this repository does in
       [Compatibility Notes](../reference/compatibility-notes.md).

    !!! tip "Catch it early"

        A weekly `schedule:` run of your test workflow surfaces this within a week,
        even when no pull request touches it.

### Cache-Related Issues

!!! Note "Symptom"

    Cache is not updating or is generating incorrect templates.

!!! Note "Solutions"

    1. **Force cache update**:

        ```yaml
        - name: Force cache update
          uses: 7rikazhexde/json2vars-setter@v2.1.0
          with:
            json-file: .github/json2vars-setter/sample/matrix.json
            use-cache: 'true'
            force-cache-update: 'true'
        ```

    2. **Check cache file location**:

        The default cache location is `.github/json2vars-setter/cache/version_cache.json`. Ensure this directory exists and is writable.

    3. **Commit cache files**:

        ```yaml
        - name: Commit updated cache
          run: |
            git config --local user.email "actions@github.com"
            git config --local user.name "GitHub Actions"
            git add .github/json2vars-setter/cache/version_cache.json
            git commit -m "Update version cache"
            git push
        ```

### Conflicting Strategies

!!! Note "Symptom"

    Unexpected behavior when using multiple strategies.

!!! Note "Solutions"

    Never use `update-matrix: 'true'` and `use-cache: 'true'` together. </br>
    They are mutually exclusive strategies.

    ```yaml
    # Incorrect - conflicting strategies
    - name: Set variables
      uses: 7rikazhexde/json2vars-setter@v2.1.0
      with:
        json-file: .github/json2vars-setter/sample/matrix.json
        update-matrix: 'true'
        use-cache: 'true'  # Will be ignored when update-matrix is true

    # Correct - choose one strategy
    - name: Set variables with dynamic update
      uses: 7rikazhexde/json2vars-setter@v2.1.0
      with:
        json-file: .github/json2vars-setter/sample/matrix.json
        update-matrix: 'true'
    ```

## Debugging Techniques

### Enable Verbose Logging

Add the `--verbose` flag to see detailed logs:

```yaml
- name: Debug cache version info
  run: |
    python ${{ github.action_path }}/json2vars_setter/features/version_cache.py --verbose
```

Or use the built-in debug output:

```yaml
- name: Set variables with debug
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.1.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
    # Verbose debug logging is always emitted by the action (no input needed)
```

### Test Configurations Locally

You can run the same engines locally with the `json2vars` CLI before using them in
GitHub Actions (in a clone, prefix with `uv run`):

```bash
# Version cache (the engine behind the caching feature)
json2vars cache-version --template-only --verbose

# Matrix update (the engine behind the dynamic-update feature)
json2vars update-matrix --json-file ./matrix.json --all stable --dry-run
```

### Inspect Generated Files

Examine the generated files for debugging:

```yaml
- name: Inspect generated files
  run: |
    echo "Matrix JSON content:"
    cat .github/json2vars-setter/matrix.json

    echo "Cache content:"
    cat .github/json2vars-setter/cache/version_cache.json
```

### Check GitHub API Quota

Monitor your GitHub API quota:

```yaml
- name: Check API rate limit
  run: |
    curl -s -H "Authorization: token ${{ secrets.GITHUB_TOKEN }}" https://api.github.com/rate_limit
```

## Edge Cases and Advanced Solutions

### Handling Large Matrices

If your matrix becomes too large, you can split it into smaller jobs:

```yaml
jobs:
  set_variables:
    # ... set variables job ...

  python_tests:
    needs: set_variables
    strategy:
      matrix:
        python-version: ${{ fromJson(needs.set_variables.outputs.versions_python) }}
        group: [1, 2, 3]  # Split tests into groups

    steps:
      # ... setup ...
      - name: Run tests for group ${{ matrix.group }}
        run: |
          pytest tests/group${{ matrix.group }} --verbose
```

### Handling Missing Languages

Create a fallback for languages not defined in your JSON:

```yaml
- name: Set fallback versions
  id: fallback
  run: |
    # Default values if not found in matrix.json
    echo "versions_ruby=[\"3.1\",\"3.2\"]" >> $GITHUB_OUTPUT

- name: Use actual or fallback versions
  run: |
    if [[ "${{ steps.json2vars.outputs.versions_ruby }}" == "" ]]; then
      echo "Using fallback Ruby versions: ${{ steps.fallback.outputs.versions_ruby }}"
      echo "RUBY_VERSIONS=${{ steps.fallback.outputs.versions_ruby }}" >> $GITHUB_ENV
    else
      echo "Using configured Ruby versions: ${{ steps.json2vars.outputs.versions_ruby }}"
      echo "RUBY_VERSIONS=${{ steps.json2vars.outputs.versions_ruby }}" >> $GITHUB_ENV
    fi
```

### Dynamic File Path Selection

Choose a JSON file dynamically based on context:

```yaml
- name: Determine config file
  id: config_file
  run: |
    if [[ "${{ github.ref }}" == "refs/heads/main" ]]; then
      echo "file=.github/json2vars-setter/production_matrix.json" >> $GITHUB_OUTPUT
    else
      echo "file=.github/json2vars-setter/development_matrix.json" >> $GITHUB_OUTPUT
    fi

- name: Set variables from dynamic path
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.1.0
  with:
    json-file: ${{ steps.config_file.outputs.file }}
```

### Conditional Strategy Selection

Select update strategy based on specific conditions:

```yaml
- name: Determine strategy
  id: strategy
  run: |
    DAY_OF_WEEK=$(date +%u)
    if [[ $DAY_OF_WEEK -eq 1 ]]; then  # Monday
      echo "update=true" >> $GITHUB_OUTPUT
      echo "strategy=latest" >> $GITHUB_OUTPUT
    else
      echo "update=false" >> $GITHUB_OUTPUT
    fi

- name: Set variables
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.1.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: ${{ steps.strategy.outputs.update }}
    update-strategy: ${{ steps.strategy.outputs.strategy }}
```

## GitHub API Rate Limit Management

### Authentication for Higher Limits

Use GitHub authentication to increase API rate limits:

```yaml
- name: Set up GitHub token
  run: |
    echo "GITHUB_TOKEN=${{ secrets.GITHUB_TOKEN }}" >> $GITHUB_ENV

- name: Set variables with authentication
  id: json2vars
  uses: 7rikazhexde/json2vars-setter@v2.1.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    update-matrix: 'true'
  env:
    GITHUB_TOKEN: ${{ env.GITHUB_TOKEN }}
```

### Minimize API Calls

Optimize your workflow to reduce API calls:

1. **Use caching with appropriate `max-age`**

    ```yaml
    - name: Set variables with caching
      uses: 7rikazhexde/json2vars-setter@v2.1.0
      with:
        json-file: .github/json2vars-setter/sample/matrix.json
        use-cache: 'true'
        cache-max-age: '7'  # Update weekly
    ```

2. **Use template-only mode when cache exists**

    ```yaml
    - name: Set variables from cache
      uses: 7rikazhexde/json2vars-setter@v2.1.0
      with:
        json-file: .github/json2vars-setter/sample/matrix.json
        use-cache: 'true'
        template-only: 'true'  # No API calls
    ```

3. **Schedule updates during low-traffic periods**

    ```yaml
    on:
      schedule:
        - cron: '0 3 * * 0'  # Sunday 3 AM
    ```

### Using Cache with Incremental Updates

Keep a comprehensive version history while minimizing API usage:

```yaml
- name: Update cache incrementally
  uses: 7rikazhexde/json2vars-setter@v2.1.0
  with:
    json-file: .github/json2vars-setter/sample/matrix.json
    use-cache: 'true'
    cache-max-age: '7'
    cache-incremental: 'true'
    cache-count: '30'  # Store up to 30 versions
```

## Next Steps

- Check the [Basic Usage Examples](basic.md) for simple configurations
- See the [CI/CD examples](ci-cd.md) for integration patterns
- Review the [command options](../reference/options.md) reference for all available options
