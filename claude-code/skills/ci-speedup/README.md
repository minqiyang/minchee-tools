# CI speedup

A Claude Code skill for measuring, reviewing, and speeding up GitHub Actions CI workflows without weakening checks.

## What it does

[SKILL.md](SKILL.md) splits CI work into three phases:

1. **Measure (read-only):** collect queue wait, setup, and step timings from recent workflow runs, check cache hit rates, profile slow tests and imports locally, and report bottlenecks before changing anything.
2. **Free changes:** seed dependency caches from `main` while pull requests only restore, cancel stale pull-request runs with `concurrency`, replace live network downloads with fixtures or recorded HTTP responses, split jobs in parallel, switch to faster linters and type checkers, and add a fast pre-push hook.
3. **Risky or paid changes (ask first):** conservative path filters with a required `alls-green` gate job, faster runners, and test sharding.

The folder also includes [scripts/ci_timing.py](scripts/ci_timing.py) to summarize recent `gh` workflow run timings and [references/guide-zh.md](references/guide-zh.md) with extended notes, YAML templates, and source links.

## Install

```bash
ln -s "$PWD/claude-code/skills/ci-speedup" ~/.claude/skills/ci-speedup
```

## Limits

- Action versions and runner pricing in [SKILL.md](SKILL.md) and [references/guide-zh.md](references/guide-zh.md) were checked on 2026-10-31. Verify versions against upstream release pages before pinning them.
- [references/guide-zh.md](references/guide-zh.md) is written in Chinese and focuses on Python repositories.
- [scripts/ci_timing.py](scripts/ci_timing.py) requires the GitHub CLI (`gh`) and a `runs.txt` file of workflow run IDs in the target repository.
