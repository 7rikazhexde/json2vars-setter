# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

json2vars-setter is a **GitHub Action** (composite action) that parses JSON files and sets their values as GitHub Actions output variables. It supports dynamic version management and caching for Python, Node.js, Ruby, Go, Rust, PHP, .NET (C#), Java, Deno, Bun, Zig, Elixir, Dart, Swift, Julia, Crystal, Haskell, OCaml, Kotlin, Flutter, and the Clang/LLVM and GCC C++ compilers. The action reads a matrix JSON file (default: `.github/json2vars-setter/matrix.json`) and exposes OS lists, language versions, and other config as workflow outputs.

## Common Commands

This project uses [uv](https://docs.astral.sh/uv/) for dependency management and
[just](https://github.com/casey/just) as the task runner (see `justfile`).

```bash
# Install dependencies (creates .venv from uv.lock)
uv sync

# Run tests with coverage (just recipe)
just test-cov

# Run tests verbose
just test-cov-verbose

# List all available just recipes
just

# Run a single test file
uv run pytest tests/features/test_github_output.py

# Run a single test by name
uv run pytest tests/features/test_version_cache.py -k "test_function_name"

# Lint (ruff)
uv run ruff check json2vars_setter
uv run ruff format --check json2vars_setter

# Type check (mypy)
uv run mypy --config-file=pyproject.toml

# Pre-commit hooks (runs all checks)
uv run pre-commit run --all-files

# Validate pyproject.toml schema / spell check (also run by pre-commit)
uvx validate-pyproject pyproject.toml
uvx typos            # config in [tool.typos] (excludes via files.extend-exclude)

# CLI usage help
uv run json2vars --help
```

### Modern quality preview (`.github/workflows/modern-quality.yml`)

A non-blocking CI suite (every analysis job is `continue-on-error`, results land
in the run summary): `validate-pyproject`, `typos`, `zizmor` (Actions security
audit), `ty` (Astral type checker — mypy stays canonical), `pip-audit` (dependency
CVEs), and `gitleaks` (secret scan, CI-only — no `GITLEAKS_LICENSE` needed for this
personal-account repo). pre-commit + the test workflows remain the required checks.
All `uses:` actions in `.github/workflows/**` and `action.yml` are pinned to commit
SHAs (with the version tag as a trailing comment) — except the self-reference
`uses: 7rikazhexde/json2vars-setter@vX.Y.Z`, which the Versioning Rule keeps as a tag.

zizmor (`.github/workflows` + `action.yml`) reports **no low/medium/high findings**;
keep it that way. Its config `.github/zizmor.yml` holds the only deliberate exceptions
(self-ref `ref-pin`, `self-repository` for `uses: ./`, `dangerous-triggers` for the three
`workflow_run` workflows, which never run PR code); the three checkouts that push with
`PAT_FOR_PUSHES` carry an inline `# zizmor: ignore[artipacked]`. Rules of thumb:
every `actions/checkout` gets `persist-credentials: false` unless the job pushes;
`${{ ... }}` never goes inside `run:` (pass it through `env:` — this includes
`action.yml`, where every input reaches the scripts as an env var); `permissions`
default to `contents: read` at the workflow level and anything broader is granted
per job; "is this a Dependabot PR" checks use `github.event.pull_request.user.login`,
not the spoofable `github.actor`. The remaining *informational* template-injection
notes are `${{ }}` of trusted values (own step outputs, matrix) in debug `echo`s.

### Dependabot PR safety gate

A passing test run shows the code still works; it does **not** prove a dependency bump
is safe to merge. Four layers decide that, and **merging always stays manual** (repo
auto-merge is disabled):

1. **`cooldown`** (in `.github/dependabot.yml`) delays every bump until the release has
   been public for a few days (longer for major), so a freshly-published / compromised
   version is not pulled the instant it ships.
2. **`dependency-review.yml`** (on every PR to `main`) fails the PR if the dependency diff
   introduces a vulnerability ≥ moderate (GitHub Advisory DB). No-op on PRs with no
   manifest change, so it is cheap to run on everything.
3. **`dependabot-metadata.yml`** (`pull_request` with `pull-requests: write`, Dependabot PRs only — not `pull_request_target`, which GitHub now blocks on public repos by default) labels each
   PR by semver bump (`dependency:patch` vs `dependency:major`) so the risk is obvious at a
   glance. It only labels — it never checks out the PR's code, and never merges.
4. **`dependabot-auto-rebase.yml`** only *rebases* open Dependabot PRs so they stay
   mergeable (see [[dependabot-auto-rebase-setup]] in memory); a human still clicks Merge.

`dependency-review` should be a **required** status check in branch protection so the gate
cannot be skipped (branch protection is configured in the repo settings, not in-repo).

**`ignore: update-types` needs a committed lockfile to actually apply.** Without one (seen
twice on `examples/php`, which had no `composer.lock`: #706, #708), Dependabot proposes an
"update the requirement to permit the latest version" PR instead of a normal version-bump
PR, and that PR type bypasses the ecosystem's `ignore` rule even though it's correctly
labeled `dependency:major`. `.github/workflows/generate-composer-lock.yml`
(`workflow_dispatch`) fixes this for PHP by running `composer update` on a Linux runner
(no local PHP/composer) and opening a PR with the generated `composer.lock`, resolved
against `examples/php/composer.json`'s `config.platform.php` floor (8.2, matching
`php_project_matrix.json`) so the lock only ever contains package versions that support
every PHP version in the test matrix. Any other lockfile-less manifest ecosystem added to
`.github/dependabot.yml` in the future needs the same treatment.

### Stale `poetry.lock` Dependabot alerts (auto-dismissed)

`poetry.lock` was removed in the Poetry→uv migration (commit `5157d99`, 2026-06-01), but
GitHub's dependency graph kept a stale snapshot of it and keeps matching **newly-published**
advisories against that dead snapshot indefinitely — there is no public-repo API/UI to purge
a stale manifest from the graph (confirmed via the GraphQL `dependencyGraphManifests` query:
`poetry.lock` is still listed with a `blobPath` that 404s on `main`). So Dependabot
periodically reopens security alerts against a file that no longer exists.

`.github/workflows/dismiss-stale-poetry-alerts.yml` (weekly + `workflow_dispatch`) runs
`.github/scripts/dismiss-stale-poetry-alerts.sh`, which:

- Auto-dismisses **only** alerts whose `manifest_path` is exactly `poetry.lock`, and only
  after re-verifying `poetry.lock` is genuinely absent from the repo (`git ls-files`) — if it
  ever exists again, the script refuses to touch anything.
- Leaves every other open alert untouched and instead files/updates a single tracking GitHub
  issue titled "Dependabot alerts need manual review" listing them, so anything it isn't
  certain about surfaces for a human (or a future Claude Code session) instead of being
  silently ignored or wrongly auto-resolved.

Uses `PAT_FOR_PUSHES` (same secret as `dependabot-auto-rebase.yml`) because writing to the
Dependabot alerts API needs the repo owner's "Dependabot alerts" write permission, which
`GITHUB_TOKEN` cannot be granted.

### Action self-test (`action_test.yml`)

Every other workflow calls the **published** tag (`@vX.Y.Z`), so an `action.yml` change
would otherwise only run after it is released. `.github/workflows/action_test.yml`
(PRs touching `action.yml` / `json2vars_setter/**` / deps, weekly, dispatch) runs the
in-repo action with `uses: ./` and asserts the outputs workflows rely on (`changed`,
parse on all three OSes, `use-cache` template-only, `update-matrix` incl. dry-run and the
`update-strategy` / `<lang>-strategy` override). When you add an action input or output,
extend it. It is named `*_test.yml`, so the Merge Gate counts it.

### Merge Gate (CI failure blocks squash-merge)

CI errors must **block merge** — including a per-language failure (e.g. the Elixir
Windows leg) even when the Python core gate is green, because the action as a whole is
then NG. The per-language `*_test.yml` workflows are **paths-filtered** (they only run when
their own files change), so they **cannot** be named directly as required checks: a PR that
doesn't touch a language would never run that workflow and would deadlock on
"Expected — Waiting for status".

`.github/workflows/merge_gate.yml` resolves this. It is a `workflow_run` **aggregator**:
when any blocking test workflow completes on a PR, it re-queries every PR-triggered run for
that commit SHA and writes a single commit status named **`Merge Gate`** — `failure` if any
leg failed, `pending` while any is still running, else `success`. The always-on core
workflows (`prch_test_matrix_json.yml` / `dependabot_prch.yml`) run on every PR, so the gate
always fires at least once → **no deadlock**. Set **only `Merge Gate`** (plus
`Dependency Review`) as the **required** status check in branch protection; that one check
reflects whatever actually ran.

The aggregation is **path-based / self-maintaining** (it counts every `*_test.yml`, every
`sample_*.yml` except the `workflow_call`-only `sample_reusable_lib.yml`, and the two core
workflows by path), so a new language is included automatically. The **one** thing to keep
in sync is the `on.workflow_run.workflows:` trigger list in `merge_gate.yml` — a workflow
absent from it won't re-fire the gate on its completion. **Adding a language → add its
`"<Lang> Test"` line there** (see the Adding-a-New-Language checklist).

### Retrying macOS runner timeouts

GitHub's hosted `macos-latest` runners periodically fail to start a job at all: it sits
queued, acquires no runner, and GitHub itself cancels it after ~15–25 minutes with zero
steps recorded (`conclusion: "cancelled"`, `steps: []`). This has hit unrelated workflows
on unrelated dates (Ruby Test + the core Python matrix on PR #713; Crystal Test on
PR #727; Dart Test and Crystal Test again a day apart) — always `macos-latest`, never
ubuntu/windows, always zero steps — and a plain re-run (`gh run rerun --failed`) almost
always succeeds. It is GitHub Actions infra flakiness, not a bug in this repo.

`.github/workflows/retry-macos-runner-timeouts.yml` automates that re-run so a PR doesn't
sit red until someone notices. It watches the **same** `workflows:` trigger list as
`merge_gate.yml` (core + per-language + sample workflows, so this also covers scheduled
sample-workflow runs on `main`, which saw the same signature on 2026-11-16) and, on each
`completed` event with `conclusion: "failure"`, inspects that run's jobs via
`actions/github-script`. It calls `reRunWorkflowFailedJobs` **only if** at least one job
matches the signature — `cancelled` or `failure` **with zero steps recorded** (OS-agnostic:
not even "Checkout" running means nothing about the PR's own code could be the cause, so
the check no longer requires a `macos` label, though that's overwhelmingly where it still
happens) — up to **5 retries (6 attempts total)**, each waiting
`RETRY_DELAY_SECONDS * run_attempt` first (3/6/9/12/15 min) so back-to-back attempts don't
hit the same momentarily-starved runner pool — a single flat-rate retry wasn't enough on
PR #735 (2026-11-30/12-01: attempts 1 and 2 both timed out, and a manual attempt 3 sat queued
with no runner acquired). A run that still fails the same way after 5 retries is left alone
for a human instead of retried forever. A genuine test failure (any job with an actual
failed step) is never touched.

That workflow is still **reactive** — it only fires once a run *completes*, which for a job
stuck in queue means waiting for GitHub's own ~15–25 minute auto-cancel first.
`.github/workflows/unstick-queued-jobs.yml` closes that gap. Its primary trigger is
`workflow_run: requested` (same workflow list as `merge_gate.yml`): when a watched workflow
starts, a watchdog job (one per head SHA via `concurrency`) re-scans every run of that commit
once a minute for up to 60 minutes and exits when they have all completed — the `*/5`
schedule alone ran about once a day because GitHub throttles high-frequency crons (#768);
it stays as a backup, and `workflow_dispatch` does a one-shot scan of all runs. On each scan it checks every active run for a
job that is still `queued`, has zero steps, and has been queued longer than
`STUCK_MINUTES` (5) — i.e. a job that simply isn't progressing — and forces an immediate
cancel + `reRunWorkflowFailedJobs` instead of waiting GitHub out (PR #735, 2026-12-01: three
macOS jobs sat queued 25+ minutes before anything reacted). GitHub has no "cancel one job"
API, only "cancel the whole run", so this can also re-queue a healthy sibling job that
happened to be running alongside the stuck one in the same run — accepted as cheap compared
to a PR sitting red for 20+ minutes. Shares the same 6-attempt cap (reads `run_attempt` off
the same run as the other workflow). **Adding a language → add its `"<Lang> Test"` line to
this trigger list too**, alongside `merge_gate.yml`'s (see the
Adding-a-New-Language checklist).

### macOS is not run on pull requests

Every PR-triggered matrix excludes `macos-latest` via
`exclude: ${{ github.event_name == 'pull_request' && fromJSON('[{"os":"macos-latest"}]') || fromJSON('[]') }}`
(31 workflows; `action_test.yml` too). **Why:** GitHub-hosted macOS runners for this
repo are very often never assigned at all — on 2026-12-08, 14 macOS jobs sat queued
with 0 running while ubuntu/windows ran normally and githubstatus reported no
incident, and forced cancel + re-run did not help (a re-run only rejoins the back of
the same starved queue). Every PR (and the Merge Gate) was blocked for 20+ minutes or
indefinitely, which made development impossible. **How macOS stays covered:** the
weekly `schedule` and `workflow_dispatch` runs on `main` still include macOS (the
exclusion is PR-only), and their failures surface in the CI health report. A new
workflow with an `os` matrix must add the same `exclude` line (and the comment
pointing here). `unstick-queued-jobs.yml` likewise no longer cancels queued macOS
jobs, for the same reason; `retry-macos-runner-timeouts.yml` still re-runs them after
GitHub's own timeout on scheduled runs.

### Scheduled drift detection (weekly runs + CI health issue)

The per-language `*_test.yml` workflows are paths-filtered, so a language nobody touches
can sit **silently broken for months** by a change *outside* this repo. Real example:
`ubuntu-latest` moved to Ubuntu 26.04, and actions/python-versions only ships 26.04 builds
from Python 3.14.6 on, so `sample_version_cache.yml`'s 3.14.4/3.14.5 legs failed every week
from 2026-11-09 until noticed (fixed by pinning that job to `ubuntu-24.04`). Similarly a
Dependabot security update for `minimatch` in `examples/nodejs` failed for days because the
`overrides` floor kept the vulnerable version.

Rather than predicting each such break per language (each `setup-*` action has its own
availability source, and several — setup-go, setup-node — fall back to upstream downloads
anyway, so a per-language availability checker would be 22 bespoke scripts to maintain),
the **real install on the real runner is the check**:

- Every `*_test.yml` also has `schedule` (weekly, Wednesday, **one language per UTC hour**:
  `41 <N> * * 3`, N = alphabetical index 0–21) + `workflow_dispatch`. Samples already run
  weekly on Monday. A new language takes the next free hour (22, 23, then another weekday).
- `.github/workflows/ci-health-report.yml` (Thursday 06:00 UTC + `workflow_dispatch`)
  collects the latest `main` result of every `*_test.yml` / `sample_*.yml` and the latest
  Dependabot update job per target, and keeps **one** tracking issue titled
  "CI health: scheduled workflow failures need attention" in sync (created/updated on any
  failure, commented + closed when all green). Zero-step failures are labeled
  "runner never started (infra)" so they aren't mistaken for real breakage. A failed
  Dependabot **security** update (`… for <package>`) is skipped once no open alert for
  that package remains (read with `PAT_FOR_PUSHES`), because Dependabot never retries an
  alert that was fixed another way, so the stale failure would otherwise be re-reported
  for 8 days (#774).

The schedule runs are on `main`, so they don't affect the Merge Gate (it only aggregates
`pull_request` runs) and they refresh the badges with `main`'s real status. Runner-timeout
retries (`retry-macos-runner-timeouts.yml`) cover them too.

When the issue appears: fix the cause (pin the job's runner, drop/replace a version in the
matrix JSON, bump an `overrides` floor, …), then re-run the failed workflow via
`workflow_dispatch` — the next report closes the issue.

## Architecture

### Three Feature Modules (`json2vars_setter/features/`)

The action has three processing stages with a priority chain: **dynamic update > cache version > JSON parse**. Each stage is a module under `json2vars_setter/features/` exposing a `build_parser()` + `main(argv=None)` pair (so it runs both via `python -m` and in-process from the CLI):

1. **`features/github_output.py`** — Always runs. Recursively flattens a JSON file into `GITHUB_OUTPUT` key-value pairs. Nested keys are joined with underscores and uppercased (e.g., `versions.python` → `VERSIONS_PYTHON`). Lists are serialized as JSON strings.

2. **`features/matrix_update.py`** — Optionally runs (highest priority). Fetches latest/stable language versions from GitHub APIs and updates the matrix JSON in-place before parsing. Uses `VersionStrategy` (STABLE, LATEST, BOTH) per language.

3. **`features/version_cache.py`** — Optionally runs (medium priority, only if dynamic update is off). Manages a TTL-based version cache file, supports incremental updates, and generates matrix templates from cached data.

### Version Fetcher System (`json2vars_setter/version/`)

A pluggable architecture for fetching language versions from GitHub:

- **`version/registry.py`** — `get_version_fetcher(language)` and the `LANGUAGE_FETCHERS` map: the single source of truth pairing each language with its fetcher (shared by the matrix-update and version-cache features)
- **`version/core/base.py`** — `BaseVersionFetcher` abstract class handles GitHub API pagination, authentication (via `GITHUB_TOKEN`), and defines the interface (`_is_stable_tag()`, `_parse_version_from_tag()`)
- **`version/core/exceptions.py`** — Exception hierarchy: `VersionFetchError` → `GitHubAPIError`, `ParseError`, `ValidationError`
- **`version/core/utils.py`** — Shared data classes (`VersionInfo`, `ReleaseInfo`) and helpers
- **`version/fetchers/`** — Language-specific implementations (`python.py`, `nodejs.py`, `ruby.py`, `go.py`, `rust.py`, `php.py`, `dotnet.py`, `java.py`, `deno.py`, `bun.py`, `zig.py`, `elixir.py`, `dart.py`, `swift.py`, `julia.py`, `crystal.py`, `haskell.py`, `ocaml.py`, `kotlin.py`, `clang.py`, `gcc.py`, `flutter.py`). Most parse tags from the respective GitHub repository; `java.py`, `dart.py`, `swift.py`, and `flutter.py` are exceptions — they override `fetch_versions` to query the Adoptium API, the Dart release archive, the swift.org install API, and the Flutter release manifest JSON respectively (see `docs/reference/version-sources.md`). `flutter.py` filters the manifest's `stable`-channel `X.Y.Z` versions and uses the previous distinct `major.minor` line for `stable` (Flutter ≠ Dart: it bundles its own Dart SDK and is a separate language). `julia.py`, `crystal.py`, `haskell.py`, `ocaml.py`, and `gcc.py` read GitHub tags but override `_get_github_tags` to sort by semantic version first, because the JuliaLang/julia, crystal-lang/crystal, ghc/ghc, ocaml/ocaml, and gcc-mirror/gcc tag APIs are not reliably newest-first (`crystal.py` also accepts both the `vX.Y.Z` and prefix-less `X.Y.Z` tag forms; `haskell.py` parses `ghc-X.Y.Z-release` tags; `ocaml.py` excludes `-beta`/`-alpha` and ancient `csl-*` tags). `kotlin.py` (JetBrains/kotlin) is a plain GitHub-tags fetcher like `ruby.py`/`go.py` — its tags are already newest-first, so it needs no sort override; stable means a bare `vX.Y.Z` tag (an anchored regex rejects `-RC`/`-Beta`/`-M` pre-releases). `clang.py` (llvm/llvm-project) is also a plain GitHub-tags fetcher (newest-first, no sort override): stable is an anchored `llvmorg-X.Y.Z` tag (rejecting `-rcN` and the dev-cycle `llvmorg-NN-init` tags), and it overrides `_get_stability_criteria` to treat `stable` as the previous distinct `major.minor` *line* (LLVM bumps the major ~yearly with the minor almost always `1`, so "previous minor" is not meaningful). `gcc.py` (gcc-mirror/gcc) is a sorted-tags fetcher (filters `releases/gcc-X.Y.Z`, excluding interleaved `libgcj-*`/`libf2c-*`/`vendors/*`/`basepoints/*` tags, then semver-sorts); GCC's release **series is the major** (15.1.0/15.2.0/15.3.0 are all "GCC 15"), so its `_get_stability_criteria` makes `stable` the newest release of the previous **major** (not previous minor)

### JSONC matrix files (`json2vars_setter/jsonc.py`, issue #784)

The matrix file may contain `//` / `/* */` comments and trailing commas. **Every reader
of a user's matrix JSON goes through `jsonc.loads`** (`github_output`, incl. the
numeric-version warning; `matrix_update.load_json_file`; the `use-cache` template's
existing file) and **every writer through `jsonc.render(data, original_text)`**
(`matrix_update.save_json_file`, `generate_version_template`). `strip_comments` blanks
comments / trailing commas to spaces so offsets stay valid; `render` re-serializes plain
JSON exactly as before (no diff churn) and, for JSONC, splices only the changed values
into the original text and inserts new keys after the last member. It returns
`comments_dropped=True` (callers log a warning) when that isn't possible: a key removed,
an empty object to insert into, or unparsable text. A comment *inside* a replaced value
is lost by design. `generate_version_template` keeps unknown top-level keys of the
existing file (it used to drop them, which also forced a JSONC rewrite). Tests:
`tests/test_jsonc.py` (unit), `tests/test_jsonc_files.py` (the real fixture
`tests/python_project_matrix.jsonc` through all three stages), and `action_test.yml`
(parse + update-matrix on a `.jsonc` via `uses: ./`). The version **cache** file is
written by the tool only and stays plain JSON.

### OS-aware compatibility (`json2vars_setter/compat/`)

Answers *"is language version X installable on runner label Y?"* (epic #739; phase 1 is
the data layer, consumed by the generation pre-check and runtime OS resolution):

- **`version/core/platform.py`** — `Platform(os, arch, os_version)`; `os_version=None` in a
  support entry means "any release of that OS". `supports()` is tri-state (`None` = unknown).
- **`BaseVersionFetcher.get_platform_support(version)`** — optional hook, default `None`
  (unknown → never filtered). Implemented by `python.py` (actions/python-versions
  `versions-manifest.json`), `nodejs.py` (nodejs.org `dist/index.json` `files`), `go.py`
  (go.dev `?mode=json&include=all`, stable `archive` files; `go1.20` → `1.20.0`) and
  `swift.py` (swift.org `releases.json` `platforms[]`, macOS assumed via Xcode). Node/Go
  use the **upstream** index, not actions/node-versions / go-versions: setup-node/setup-go
  fall back to upstream downloads, and those manifests miss Linux `platform_version` and
  some arm64 builds. New URL-based sources should use `BaseVersionFetcher._lookup_support_from_url`
  (download + parse once per fetcher, failure → unknown). `update_versions` calls `annotate_platform_support` and stores the
  result per release as `recent_releases[].platforms` (key omitted while unknown, so old
  caches and languages without a source are unchanged). Lookup failures become unknown,
  never an error.
- **`compat/runners.py`** — runner label → `Platform` map parsed from the
  actions/runner-images README table, cached with a TTL in `metadata.runner_labels`;
  fallback order: fresh cache → fetch → stale cache → bundled `STATIC_RUNNER_LABELS`
  (update that table when GitHub moves a `*-latest` alias).
- **`compat/query.py`** — `CompatibilityIndex.is_supported(lang, version, label)` /
  `compatible_labels(...)` and `load_index(cache_file)`: the only entry point other
  features should use.
- **`compat/policy.py`** — the `compat-policy` option (`none` default / `drop-versions` /
  `pin-os`), wired into `generate_version_template` (filter **before** `output_count`;
  `pin-os` looks at every language because `os` is shared) and `update_matrix_json`
  (`drop-versions` swaps a non-installable `stable`/`latest` for the newest older
  installable release of the same `major.minor`; fetches `COMPAT_RECENT_COUNT` releases
  so a substitute exists). Unknown availability is always kept (warning only); every
  change goes to the log and `$GITHUB_STEP_SUMMARY`. `action.yml` passes the input via
  `env: COMPAT_POLICY` (never inlined into `run:`). Template-only mode stays offline
  (cached / bundled runner labels). Tests that mock `args` must set
  `args.compat_policy = "none"`, otherwise a `MagicMock` policy triggers a real
  runner-label fetch.
- **`compat/resolution.py`** — the `os-resolution` input (`none` default / `fallback` /
  `pin`): at **run time**, `github_output.py` rewrites only the `os` *output* (never the
  JSON). `live_index` asks each fetcher's `get_platform_support` directly for the JSON's
  versions (no cache); `fallback` reuses `policy.pin_os`, `pin` additionally maps the
  remaining aliases to `concrete_label` (`ubuntu-latest` -> `ubuntu-26.04`, reported as a
  note, not a warning). Problems print `::warning title=os-resolution::...`; any
  exception passes `os` through unchanged — the step must never fail because of
  resolution. `github_output.OS_RESOLUTION_CHOICES` mirrors `OsResolution.CHOICES` so
  plain parsing doesn't import the fetchers (a test keeps them equal).
- **Version specs** go through `platform.lookup_support`: an exact release uses its own
  builds; a partial spec (`3.13`) is the **union** over that line (setup actions pick
  the newest release with a build *per runner* — e.g. source-only security releases
  like Python 3.13.18 are Linux-only); non-numeric specs are unknown.

### Entry Points

- **GitHub Action**: `action.yml` defines the composite action with inputs/outputs; its steps invoke `python -m json2vars_setter.features.<module>`
- **CLI**: `json2vars_setter/cli.py` — Typer app exposed as `json2vars` via `[project.scripts]`; commands call each feature's `main()` **in-process** (no subprocess). The three feature commands are **bridged** from each feature's `build_parser()`: `cli.py` generates the matching options dynamically (argparse stays the single source of truth) so shell completion covers the per-command options **and values**, then reconstructs argv and calls `main()`. A new feature option therefore needs **no** cli.py change. **The bridged params must be built as `typer.core.TyperOption` (not plain `click.Option`)**: Typer's completer only resolves an option's *value* when the param is a `TyperOption`, and choice values are supplied via the public `shell_complete=` callback — a plain `click.Option` completes option *names* but silently drops value completion. One consequence: the repeated argparse option `--languages` is completed one value at a time, so via the `json2vars` script you repeat the flag (`--languages python --languages nodejs`); `python -m …` still takes the space-separated list.
- **Shell completion**: bash uses Typer's generated completer as-is (its output is plain values — robust). **PowerShell** ships a hand-written completer at `scripts/json2vars-completion.ps1` (dot-source it from `$PROFILE`; documented in `docs/getting-started.md`) — Typer's generated PowerShell completer splits each `value:::help` line on `:::` and builds a `CompletionResult` whose tooltip must be non-empty, so **long help that wraps across lines throws and a whole command returns zero completions while leaking the completion env vars** (a later `--help` then prints completion noise). The shipped completer keeps only `:::` lines, splits on the first separator, falls back to the value for an empty tooltip, resets env vars in `finally`, and surfaces options at the bare command position. **Command-execution (subprocess) tests** for this live in `tests/test_cli_exec.py`, separate from the in-process `tests/test_cli.py`.
- **Direct module execution**: `python -m json2vars_setter.features.<module>`
- **Reusable workflow** `.github/workflows/update-matrix-pr.yml` (`workflow_call`, issue
  #764): runs the action with `update-matrix` (per-language `strategies` JSON →
  `fromJSON(...)` into each `<lang>-strategy`), detects the change itself with
  `git diff` (so it works with the **published** action tag it pins — never `uses: ./`,
  which would resolve to the *caller's* repo), deletes the `.bak`, and opens / updates
  a PR via `peter-evans/create-pull-request` (`add-paths` = only the JSON) unless
  `dry-run`. The job declares no `permissions` (inherits the caller's, so the
  `contents: read` dry-run sample works). Demonstrated by `sample_update_matrix_pr.yml`
  (dry-run).

## Adding a New Language (complete checklist)

Adding a supported language touches **code, the action contract, tests, an example
project, a CI workflow, status badges, and docs**. All of the following must be done
or the addition is incomplete:

1. **Fetcher** — `json2vars_setter/version/fetchers/<lang>.py`: a `BaseVersionFetcher`
   subclass implementing `_is_stable_tag` / `_parse_version_from_tag` (and usually
   `_get_stability_criteria`) plus a `<lang>_filter_func` and the `__main__` block,
   modeled on the closest existing fetcher (e.g. `ruby.py` / `go.py`).
2. **Registry** — register the fetcher in `json2vars_setter/version/registry.py`
   (`LANGUAGE_FETCHERS`). This map is the **single source of truth** for the supported
   language set: the version-cache feature derives its `--languages` choices and `all`
   expansion from it (`SUPPORTED_LANGUAGES = list(LANGUAGE_FETCHERS)` in
   `features/version_cache.py`), so registering here automatically extends
   `cache-version` too. **Never hardcode a language list** anywhere that the registry
   can supply — derive it, the way `version_cache.py` does.
3. **Matrix update CLI** — `json2vars_setter/features/matrix_update.py`: add the
   `--<lang>` argument, the `args.<lang> = args.<lang> or args.all` line in the `--all` block (a per-language flag overrides `--all`), and
   the `if args.<lang>: language_strategies["<lang>"] = ...` wiring.
4. **Action contract** — `action.yml`: add the `<lang>-strategy` input, the
   `versions_<lang>` output, and the strategy-arg building block (the
   `<LANG>_STRATEGY: ${{ inputs.<lang>-strategy }}` env line of the update step + the
   `if [[ -n "${<LANG>_STRATEGY}" ]]` block — never inline `${{ inputs.* }}` in `run:`). **No per-language
   summary `echo` is needed**: `features/github_output.py` (`print_output_summary`)
   logs a matrix-proportional summary of only the keys present in the JSON, so the
   action's output log scales with the matrix, not the language set. Also add the
   `<lang>-strategy: ${{ fromJSON(inputs.strategies).<lang> || '' }}` line to
   `.github/workflows/update-matrix-pr.yml` (`tests/test_update_matrix_pr.py` fails
   otherwise).
5. **Tests (keep 100% coverage)** — `tests/version/fetchers/test_<lang>.py`, plus add
   the language to `tests/version/test_registry.py` and the `--all` / individual-flag
   assertions in `tests/features/test_matrix_update.py`. The version-cache tests are
   registry-derived (`test_supported_languages_matches_registry` and the `all`-expansion
   assertion in `tests/features/test_version_cache.py` reference `LANGUAGE_FETCHERS` /
   `SUPPORTED_LANGUAGES`), so they pick up the new language automatically — re-run them
   to confirm, no hardcoded list to edit.
6. **Example project** — `examples/<lang>/`: a small JSON-parser project with source,
   tests, `<lang>_project_matrix.json`, build config, and `README.md` (mirror
   `examples/ruby/`). The matrix versions must be in the format the language's
   `setup-*` action accepts. **Also decide on Dependabot coverage**: if the example
   ships a dependency manifest that Dependabot supports (e.g. `composer.json`→`composer`,
   `*.csproj`→`nuget`, `pom.xml`→`maven`, `pubspec.yaml`→`pub`, `Package.swift`→`swift`,
   `go.mod`→`gomod`, `Cargo.toml`→`cargo`, `package.json`→`npm`, `Gemfile`→`bundler`), add a
   matching `package-ecosystem` block in `.github/dependabot.yml` mirroring the existing
   example entries (weekly, grouped `*`, **major-version bumps ignored**, limit 10).
   Languages whose manifest Dependabot does **not** support — crystal (shards), haskell
   (cabal), julia (Pkg), ocaml (opam), kotlin (kotlinc CLI, no build file), clang/gcc (C++,
   no package manifest), deno, zig — get **no** entry; note that in the PR so
   the omission is intentional, not drift.
7. **Example CI workflow** — `.github/workflows/<lang>_test.yml` (mirror
   `ruby_test.yml`): `set_variables` → `run_tests` (matrix) → `update_badge`. Keep the
   PR-only macOS `exclude` line in the matrix (see "macOS is not run on pull requests"). The
   `update_badge` job needs a **dedicated gist** (`<lang>-test-badge.json`, written via
   `GIST_TOKEN`) — its `gistID` must be created by the repo owner and cannot be
   generated programmatically. **Also add the new `"<Lang> Test"` to the
   `on.workflow_run.workflows:` trigger list in both `.github/workflows/merge_gate.yml`**
   (so a failure on a language-only PR blocks merge — the Merge Gate's aggregation is
   path-based and needs no edit, only the trigger list does; see the Merge Gate section
   above) **and `.github/workflows/retry-macos-runner-timeouts.yml`** (same list, so the
   new language's macOS leg gets auto-retried on a runner timeout too) **and
   `.github/workflows/unstick-queued-jobs.yml`** (same list, so a stuck-in-queue leg is
   retried within minutes; see the Retrying macOS runner timeouts section below). **Also give it the weekly
   `schedule` (next free staggered hour) + `workflow_dispatch` triggers** like every other
   `*_test.yml` (see the Scheduled drift detection section above) — the CI health report
   picks it up automatically by path.
8. **Status badges** — add a row to the language table in `README.md` **and** the
   matching badge in `docs/index.md`, pointing at the new gist
   (`gist.githubusercontent.com/7rikazhexde/<GIST_ID>/raw/<lang>-test-badge.json`) and
   the new workflow. Also update any "supported languages" prose (README intro,
   `docs/features/dynamic-update.md`, `docs/features/version-caching.md`,
   `docs/reference/options.md`, `docs/reference/inputs.md` (the `<lang>-strategy` list — `tests/test_docs_inputs.py` fails if an action.yml input is missing there), this file's Project Overview + fetcher list).
8b. **Language docs page** — add a `Lang(...)` entry to the `LANGS` list in
   `.github/scripts/gen_language_docs.py` and a nav line under `Languages` in
   `zensical.toml`, then run `python .github/scripts/gen_language_docs.py`. The page
   `docs/languages/<lang>.md` is **generated, never hand-written** (OS + example versions
   from the matrix JSON, the setup-action snippet auto-extracted from `<lang>_test.yml`,
   `stable`/`latest` from the version cache); the `gen-language-docs` pre-commit hook and
   `sync-language-docs.yml` keep it synced, so a Dependabot action bump or a cache refresh
   flows into the docs automatically. **Never edit `docs/languages/*.md` by hand.**
9. **Release ordering (two-phase action reference)** — a new language's
   `versions_<lang>` output does not exist in the published tag until the release that
   adds it, so a tag ref (`@vX.Y.Z`) in `<lang>_test.yml` would fail on the introducing
   PR. Handle this in two phases:
   - **In the introducing PR:** point `<lang>_test.yml` at the in-repo action with
     `uses: ./` so the workflow tests the PR's own code and is green from the start.
   - **After the release that adds the language:** switch it to the pinned tag
     `uses: 7rikazhexde/json2vars-setter@vX.Y.Z` to match every other `*_test.yml` and
     the Versioning Rule. From then on `sync-version-refs.sh` keeps it pinned to the
     latest release. **This swap is a required follow-up** — track it so the example
     workflow does not stay on `./`.

## Sample Workflows (use-case gallery)

Beyond the per-language `*_test.yml` tests, the repo carries **`sample_*.yml`** workflows:
runnable, CI-validated demonstrations of *use cases* (single source of truth, monorepo,
template-from-cache, …). Their purpose is adoption confidence — a cautious user trusts a
**green badge on a real run** far more than a doc snippet, and can copy the files to
reproduce it. The "Sample Workflows" tables in `README.md` and `docs/index.md` are the
registry. The roadmap (remaining: conditional matrix, dynamic-update/scheduled
maintenance, reusable `workflow_call`, version caching) lives in the
`sample-workflows-gallery` memory.

**Execution & maintenance policy (keeps CI cheap as the gallery grows):**

- **Distinguish by filename, not folders** — GitHub only scans `.github/workflows/`
  flatly, so each sample is `sample_<usecase>.yml`.
- **Triggers:** `schedule` (weekly, **stagger the cron** across samples so they don't all
  fire at once) + `workflow_dispatch` + `pull_request` scoped to **that sample's own
  files only** (its `examples/showcase/<usecase>/**` dir + the workflow file). So routine
  PRs never run samples; editing a sample (or a Dependabot action bump touching it) runs
  only that one; the weekly run keeps the badge fresh and catches upstream drift.
- **Version maintenance stays automatic:** Dependabot bumps the third-party action SHAs
  (the bump PR touches the sample file → validates by running just that sample);
  `sync-version-refs.sh` keeps the `json2vars-setter@vX.Y.Z` self-ref current on release
  (validated by the next weekly run).
- **API-hitting samples** (dynamic update, cache refresh) must pass
  `env: GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}`; prefer `dry-run`/template-only where
  possible so the run is green and side-effect-free.
- **High-impact changes** to the action itself (`action.yml`, `json2vars_setter/**`) do
  **not** auto-run all samples — run them on demand via `workflow_dispatch`.

**Adding a Sample Workflow (checklist):**

1. **Example data** — `examples/showcase/<usecase>/` with the matrix JSON(s) + a
   `README.md` (what it shows + copy-to-adopt steps), mirroring
   `examples/showcase/monorepo/`.
2. **Workflow** — `.github/workflows/sample_<usecase>.yml`: triggers per the policy above
   (staggered `schedule` + `workflow_dispatch` + own-file `paths`),
   `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24`, the demo jobs, and an `update_badge` job mirroring
   the per-language pattern.
3. **Badge gist** — a **dedicated gist** (`sample-<usecase>-badge.json`, written via
   `GIST_TOKEN`) whose `gistID` must be created by the repo owner (cannot be generated in
   CI). Wire it into the `update_badge` job.
4. **Registry** — add a row to the "Sample Workflows" table in **both** `README.md` and
   `docs/index.md` (endpoint badge + links to the workflow and the example).

## Code Conventions

- **Commit messages**: Follow [gitmoji](https://gitmoji.dev/) conventions. Releases are automated by **semantic-release-gitmoji**, which reads the gitmoji to pick the next version: `:boom:` → major, `:sparkles:` → minor, and fixes/maintenance (`:bug:`, `:lock:`, `:ambulance:`, `:zap:`, `:wrench:`, `:recycle:`, `:arrow_up:`, …) → patch. Other gitmoji (e.g. `:memo:`, `:art:`, `:white_check_mark:`) don't trigger a release. The full mapping is the `releaseRules` in `.releaserc.cjs` (CommonJS so it can read the custom release-notes template from `.github/release-notes-template.hbs`, which adds a section per gitmoji so maintenance/patch releases get non-empty notes).
- **Branch naming**: Use prefixes: `feature-`, `bugfix-`, `docs-`, `refactor-`
- **GitHub Actions selection**: Prefer **official** actions (the `actions/*` org, or the
  language's first-party action such as `ruby/setup-ruby`, `actions/setup-dotnet`,
  `actions/setup-java`). When no official action exists, use a widely-adopted,
  actively-maintained third-party action (highest usage / trending), e.g.
  `shivammathur/setup-php` for PHP. Pin every `uses:` to a commit SHA with the version
  tag as a trailing comment (except the `7rikazhexde/json2vars-setter@vX.Y.Z`
  self-reference, which the Versioning Rule keeps as a tag).
- **Python version**: 3.11+ (mypy `python_version` and ruff `target-version` both track the 3.11 support floor; raised from 3.10 because filelock, a transitive dev dependency via pre-commit→virtualenv, dropped 3.10 support exactly at the release that fixed GHSA alerts #101/#103/#104/#106/#108/#109/#110/#111 — no 3.10-compatible patched release exists upstream)
- **Linting**: Ruff with E, F, I rules (E402 and E501 ignored)
- **Type checking**: mypy with strict settings (`disallow_untyped_defs`, `warn_return_any`)
- **Test coverage**: Minimum 95%, goal 100%. Branch coverage is disabled in config due to testmon compatibility
- **Testing framework**: pytest with pytest-mock, pytest-cov

## Versioning Rule

When the action version is bumped, **all usage examples must be pinned to the new version**. Every `uses: 7rikazhexde/json2vars-setter@vX.Y.Z` reference (and reusable-workflow
reference `7rikazhexde/json2vars-setter/.github/workflows/<file>.yml@vX.Y.Z`) across `README.md`, `docs/**`, `examples/**` (showcase READMEs), and the example workflows in `.github/workflows/**` must point to the version being released — usage examples must never lag behind the latest tag. Releases are automated by **semantic-release** (`.github/workflows/semantic-release.yml`): its `@semantic-release/exec` step runs `.github/scripts/sync-version-refs.sh <new-version>` (and `uv version` / `uv lock`), then `@semantic-release/git` commits the synced references back to `main` as part of the release. Keep that script — **and the `@semantic-release/git` `assets` list in `.releaserc.cjs`, which decides what actually gets committed** — in sync if reference locations change, and apply the same rule for any manual version bump.

The **third-party / official** action versions in the docs/README usage examples (`actions/checkout`, `actions/setup-python`, …) are a separate concern: `sync-version-refs.sh` only touches the `json2vars-setter` self-reference, and Dependabot only updates real workflows / `action.yml` (never Markdown). `.github/scripts/sync_doc_action_refs.py` closes that gap — it treats the SHA-pinned workflows + `action.yml` as the source of truth and rewrites each matching action's version tag in `README.md` and `docs/**`. It runs three ways: the `sync-doc-action-refs` pre-commit hook (auto-fix on local commits that touch those files), a `--check` mode for ad-hoc verification, and the **`sync-doc-action-refs.yml`** workflow which re-runs it on every push to `main` that changes `.github/workflows/**` or `action.yml` (e.g. a merged Dependabot action bump) and commits the resulting doc updates back to `main` via `PAT_FOR_PUSHES` with `[skip ci]` — so the docs follow Dependabot's workflow bumps without manual intervention. Actions that appear only in the docs (e.g. `dorny/paths-filter`) have no source of truth and are left alone.

### Releasing (semantic-release-gitmoji)

Releases are **manually triggered** (`workflow_dispatch` on `semantic-release.yml`) but otherwise automatic: semantic-release-gitmoji derives the next version from the gitmoji of commits since the last tag, bumps `pyproject.toml` + `uv.lock`, syncs usage-example references, updates `CHANGELOG.md`, commits these to `main`, and creates the `vX.Y.Z` tag + GitHub Release. It uses `PAT_FOR_PUSHES` so the new tag can trigger downstream workflows. (Switch the trigger to `push: branches: [main]` for fully continuous releases.)

## Key File Locations

- Matrix JSON: `.github/json2vars-setter/matrix.json`
- Cache file: `.github/json2vars-setter/cache/version_cache.json`
- **Refreshing the sample data** (`matrix.json`, `cache/`, `sample/matrix.json`): run the
  `Refresh data files` workflow (`.github/workflows/refresh-data-files.yml`,
  `workflow_dispatch`). It runs the version tooling on a Linux runner (the fetchers crash
  on Windows OpenSSL locally) and opens a reviewable PR — never hand-edit the cache (its
  per-release commit SHAs can only come from the fetchers).
- Test fixtures: `tests/python_project_matrix.json`
- Docs site: `docs/` (MkDocs Material, deployed to GitHub Pages)
- Per-language docs: `docs/languages/*.md` — **generated** by
  `.github/scripts/gen_language_docs.py` from the matrix JSONs + `*_test.yml` + version
  cache (kept synced by the `gen-language-docs` pre-commit hook + `sync-language-docs.yml`).
  Never hand-edit; edit the source + regenerate.
- PowerShell completion script: `scripts/json2vars-completion.ps1`
- Stale Dependabot alert cleanup: `.github/scripts/dismiss-stale-poetry-alerts.sh` (see the
  "Stale `poetry.lock` Dependabot alerts" section above) — never hand-edit its dismissal
  comment without keeping it under 280 characters (the API 422s past that).
- Future-improvement backlog: `.issues/`

## Future-Improvement Backlog (`.issues/`)

`.issues/` is a **lightweight, in-repo backlog** of ideas that are **not worth a
GitHub issue yet** but could be **promoted to one later** (kept visible in the repo
rather than lost in chat). It is a notepad, not a tracker. One Markdown file per idea,
named `issue<N>-<type>-<slug>.md` (`<type>` ∈ `enhancement`/`bug`/`docs`/`refactor`),
each capturing the problem, findings, options, and effort. See `.issues/README.md`.
