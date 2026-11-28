# agent-config-lint

A standalone Python linter that validates local AI coding agent configs, rule budgets, symlinks, and hooks against one JSON policy file.

## What it does

`agent_config_lint.py` checks these classes of configuration drift in one command:

- **Prose budget and global symlinks**: fails if the global `AGENTS.md` exceeds its configured line or word limit, or if any tool-specific symlink points elsewhere.
- **Skill mirror parity and conflicts**: verifies that every skill in the canonical folder is symlinked (not copied) into each mirror folder, and fails when both sides of a conflicting skill pair are active. Folders in `skills.extra_dirs` are checked for conflicts together with the canonical folder, but not for parity.
- **Project rule pairs**: verifies that in each listed project folder `AGENTS.md` is the real rule file and `CLAUDE.md` is a symlink to it.
- **Claude settings alignment**: checks empty attribution, disabled plugins, absent banned `modelSettings` keys, and registered `PreToolUse` hooks.
- **Codex config alignment**: checks `service_tier`, reasoning efforts, second-tier subagent model parity, disabled plugins, `features.hooks`, `hooks.json`, and duplicate lines in `default.rules`.
- **Antigravity hooks**: checks that each listed Antigravity `hooks.json` registers the required `PreToolUse` hooks in an enabled hook group.
- **Stale hook references**: warns when project rule files still treat an inactive hook as active.
- **Scheduled task models**: checks `model:` in each scheduled task's `SKILL.md` frontmatter against banned models (for example, `fable` or `sonnet`) and flags missing pins.
- **Rule-to-Enforcer table**: verifies that the table exists and that every referenced local script path resolves on disk.

## Why

Global agent instruction files grow silently over time, while tool configs, plugins, and symlinks drift away from what the markdown claims. Running one deterministic linter after any config or skill edit catches drift before an agent hits it.

## Install

Requires Python 3.11 or newer (uses standard-library `tomllib`). Symlink the script onto `PATH`:

```bash
chmod +x agent_config_lint.py
ln -sfn "$(pwd)/agent_config_lint.py" ~/.local/bin/agent-config-lint
```

## Configure

Write your machine-specific policy outside this repository at `~/.config/agent-guard/policy.json` (or pass `--policy <file>`). Every top-level section is optional; the linter runs only the sections present in the policy file.

Run the linter:

```bash
agent-config-lint
agent-config-lint --json
agent-config-lint --check-agents-md ~/.codex/AGENTS.md.backup-example
```

## Test

```bash
python3 -m unittest test_agent_config_lint.py
```

## Limits

- The linter checks configuration files on disk. It does not inspect runtime flags passed to an active session or third-party harness defaults.
- Stale-hook scanning uses substring matching on project rule files; lines that explicitly mention `if ... re-enabled`, `disabled`, or `retired` are ignored.
