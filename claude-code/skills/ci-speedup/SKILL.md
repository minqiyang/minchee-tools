---
name: ci-speedup
description: "Use for any task that creates, edits, reviews, debugs, or speeds up CI, mainly GitHub Actions (.github/workflows/*.yml), in any project and in any language of the request. Also use when an agent loop keeps waiting on CI."
---

# CI speedup

Goal: make CI wall-clock time as short as possible without making the checks less reliable.

The full Chinese explanation, the source labels, the priority table, and all YAML examples are in [references/guide-zh.md](references/guide-zh.md). Read it when you need detail or a template. The timing script is [scripts/ci_timing.py](scripts/ci_timing.py).

## Hard rules

1. Measure before you change anything. Do not guess where the time goes.
2. Do not delete checks or tests to make CI faster. Do not hide failures with `|| true`, `continue-on-error`, or a gate that passes when every job is skipped.
3. After each change, measure again and report the before and after numbers (median and p90 over at least 10 runs when possible).
4. Ask the user before you do any of these:
   - Use paid runners or larger runners.
   - Add path filters or test selection.
   - Shard tests across jobs.
   - Make a repository public.
   - Push, merge, or change branch protection.
5. Versions and prices below were checked on 2026-10-31. Check them again against the official release page before you pin them.

## When you create a new workflow

Apply phase B defaults directly. Use the template in `references/guide-zh.md` section 4.1 (parallel jobs, uv cache that main saves and PRs only restore, concurrency, one required gate job).

## Phase A: measure (read-only)

1. Collect timing for the last 50-150 runs:
   ```bash
   gh run list --workflow <file>.yml --limit 100 --json databaseId --jq '.[].databaseId' > runs.txt
   python scripts/ci_timing.py   # run in the repo; copy the script from this skill
   ```
   For each job, this gives wait (`started_at - created_at`) and run time. It also gives the median time of each step.
2. Mark these items:
   - Jobs that wait more than 30 s.
   - The share of each job that is setup: checkout, Python or uv install, dependency install, data download, database start.
   - The slowest job on the critical path.
3. Cache hit rate: count `cache-hit=true` for each cache step. Count push-to-main runs and pull_request runs apart. Check that a push-to-main run saves the cache.
4. Run these locally:
   - `pytest --durations=30`
   - `python -X importtime -c "import <pkg>" 2> import.log`
5. List every place where tests use the network or download data.
6. Report to the user: the time split, the top 3 bottlenecks, the order of changes you propose, and the expected saving for each. Wait for approval.

## Phase B: free changes (one at a time, measure each)

1. **Dependency cache seeded from main.**
   - Use uv with `uv.lock`.
   - In PR runs, set `save-cache: ${{ github.event_name == 'push' }}`, or use `actions/cache/restore`, or set job `cache-mode: read`.
   - Pin `astral-sh/setup-uv` to a full version or a SHA. Since v8 it has no floating major tag, so `@v10` fails.
2. **Concurrency.** Use `group: ${{ github.workflow }}-${{ github.head_ref || github.run_id }}` with `cancel-in-progress` only for pull_request.
3. **Data.** Do not download data live in CI.
   - Commit small fixture datasets.
   - Replay recorded HTTP calls with pytest-recording.
   - Block the network in tests with pytest-socket (`--disable-socket`).
   - For large data that is necessary, use a date-stamped cache key. Save it only from schedule or push-to-main runs.
4. **Parallel jobs.** Run lint, typecheck, and test as separate jobs. Move unrelated work out of the slowest job.
5. **Fast tools.**
   - Ruff for lint and format.
   - Pyrefly (stable) or a pinned ty (beta) for type checks. If you keep mypy, cache `.mypy_cache` with a key that does not contain `github.sha`.
6. **Test parallelism.** Use pytest-xdist with `-n` equal to the runner core count: 2 for private repos, 4 for public repos. If a test is flaky, lower the concurrency first.
7. **Test layering.**
   - Widen the scope of expensive fixtures only when the shared object is read-only or cleaned up after each test.
   - Mark full backtests and other slow tests `slow`. Run `-m "not slow"` on PRs and the full suite nightly on main (schedule).
8. **Pre-push hook.** Use prek or pre-commit with Ruff and the type checker on changed files. The target is under 10 s. Use a hook, not an instruction in AGENTS.md or CLAUDE.md, because agents skip instructions.
9. **Checkout.** Keep the default shallow clone unless the job needs git history. If it needs history, use `fetch-depth: 0` together with `filter: blob:none`. `filter` alone is still shallow.

## Phase C: risky or paid changes (ask first)

1. **Path filters.**
   - Use `dorny/paths-filter@v4`. Make one gate job the only required check, and use `re-actors/alls-green@release/v1` with an explicit `allowed-skips` list.
   - Keep the rules conservative. A change to `src/`, `tests/`, `pyproject.toml`, `uv.lock`, `conftest.py`, or `.github/` runs everything.
   - Make a test change that the filter should catch, and confirm that the gate fails when it is skipped.
   - Keep a nightly full run.
2. **Faster runners.**
   - Third-party runners: Blacksmith needs an organization account. It costs $0.004/min and gives 3,000 free minutes a month.
   - GitHub larger runners: only on the Team or Enterprise plans.
   - Try one job first, then compare the time and the monthly cost.
3. **Sharding.**
   - Use pytest-split with a matrix and `fail-fast: false`. Refresh `.test_durations` from time to time.
   - Shorten setup first. Each shard repeats setup, and GitHub bills each job rounded up to the next full minute.
   - Prefer bigger machines over more shards.
4. **Test audit.** Do this last. In the case study behind this skill (`references/guide-zh.md`), it found almost nothing to cut.

## Facts that are easy to get wrong (checked 2026-10-31)

- **Cache scope.**
  - A cache that a PR run saves belongs to `refs/pull/N/merge`. Only re-runs of that PR can use it.
  - A PR can restore caches from its base branch and from the default branch.
  - Only trusted triggers (push, schedule, workflow_dispatch, and similar) can write to the default-branch scope.
  - Cache entries are deleted after 7 days without use. The default limit is 10 GB per repository, and the least recently used entries are evicted first.
  - `setup-uv` restores only with the exact key and has no restore-keys fallback.
- **Skips.**
  - A job that `if:` skips reports Success and does not block merge.
  - A workflow that `paths` filters out never starts, so its required check stays Pending.
  - A hand-written gate such as `contains(needs.*.result, 'failure')` passes when every job was skipped.
  - pytest exit code 5 means no tests were collected. Do not swallow it.
- **Runners.**
  - `ubuntu-latest` on a private repository: 2 vCPU and 8 GB RAM, billed against the monthly allowance.
  - On a public repository: 4 vCPU and 16 GB RAM, free.
  - GitHub Pro (also in the Student Developer Pack) includes $18 a month, which is about 3,000 Linux 2-core minutes.
- **Action versions.** `actions/checkout@v7`, `actions/cache@v6`, `actions/setup-python@v7`, `astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2 # v10.3.3`.
- **Actions cache security.** Anyone who can open a PR can read the cache. Do not cache licensed market data or secrets in a public repository.
