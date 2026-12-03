# Showcase: Update Matrix PR (reusable workflow)

Keep the **committed** matrix JSON current without writing any git / pull-request
code: call the
[`update-matrix-pr.yml`](../../../.github/workflows/update-matrix-pr.yml) reusable
workflow on a schedule. It refreshes the JSON with the latest versions and opens
(or updates) a pull request **only when the file actually changed**, so your test
matrix runs on the new versions before anything lands on your default branch.

This runs in this repository via
[`Sample - Update Matrix PR`](../../../.github/workflows/sample_update_matrix_pr.yml)
in `dry-run` mode (shows the diff, opens no PR), so the badge in the
[README](../../../README.md#sample-workflows) proves it works every week.

## Adopt it

Add a workflow such as `.github/workflows/update-matrix.yml`:

```yaml
name: Update test matrix

on:
  schedule:
    - cron: '0 3 * * 1'   # every Monday
  workflow_dispatch:

jobs:
  update-matrix:
    uses: 7rikazhexde/json2vars-setter/.github/workflows/update-matrix-pr.yml@v2.1.0
    with:
      json-file: .github/json2vars-setter/matrix.json
      strategies: '{"python": "stable", "nodejs": "both"}'
    permissions:
      contents: write        # push the update branch
      pull-requests: write   # open / update the pull request
```

Then enable **Settings → Actions → General → "Allow GitHub Actions to create and
approve pull requests"** so `GITHUB_TOKEN` may open the PR.

> [!NOTE]
> A PR opened with `GITHUB_TOKEN` does not trigger other workflows (a GitHub rule),
> so your test workflow won't run on it automatically. If it must, pass a
> fine-grained PAT (Contents + Pull requests: read & write):
>
> ```yaml
>     secrets:
>       token: ${{ secrets.MATRIX_PR_TOKEN }}
> ```

## Inputs

| Input | Default | Meaning |
|---|---|---|
| `json-file` | `.github/json2vars-setter/matrix.json` | Matrix JSON to refresh |
| `strategies` | `{}` | Per-language strategy as JSON (`stable` / `latest` / `both`); only these languages are updated |
| `update-strategy` | (none) | One strategy for **every** supported language (adds missing ones); `strategies` overrides it |
| `compat-policy` | `none` | Drop / pin OS × version combinations that can't install (see [OS compatibility](../../../docs/features/os-compatibility.md)) |
| `dry-run` | `false` | Show the diff in the job summary but open no PR |
| `branch` | `json2vars-setter/update-matrix` | Branch the PR comes from; later runs update the same PR |
| `base` | (branch the workflow runs on) | Base branch of the PR |
| `title` | `Update the test matrix to the latest language versions` | PR title |
| `commit-message` | (the title) | Commit message |
| `labels` | (none) | Comma-separated PR labels |

Secret `token` (optional, default `GITHUB_TOKEN`). Outputs: `changed`
(`'true'`/`'false'`), `pull-request-number`, `pull-request-url`.

## How it works

1. Checks out your repository and runs json2vars-setter with
   `update-matrix: 'true'` and your strategies.
2. Compares the JSON with the committed copy (`git diff`); the diff goes to the job
   summary.
3. Only if it changed (and not `dry-run`), commits **just that file** to `branch` and
   opens / updates the PR with
   [peter-evans/create-pull-request](https://github.com/peter-evans/create-pull-request).
   If a later run finds nothing new, no PR is touched.
