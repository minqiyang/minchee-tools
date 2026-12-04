# Correct

A Claude Code skill that finds mistakes agents keep repeating in a repository and prevents them at the highest level that works.

Adapted from `pstack` in [cursor/plugins](https://github.com/cursor/plugins/tree/main/pstack/skills/correct) (MIT, see [LICENSE](LICENSE) and [UPSTREAM](UPSTREAM)).

## What it does

When you invoke `/correct`, [SKILL.md](SKILL.md) instructs the agent to:

1. Audit recent commits, reverts, review comments, and agent rule files to group repeated mistakes into classes.
2. Fix each class at the highest effective layer: architecture first, then types, then a lint or CI check whose error names the fix, then behavioral tests, and documentation last.
3. Prove every new check fails on a real past mistake and runs identically locally and in CI.
4. Maintain a rule-to-enforcer table in `AGENTS.md` or `CLAUDE.md`, removing rules once the mistake becomes impossible.

## Install

```bash
ln -s "$PWD/claude-code/skills/correct" ~/.claude/skills/correct
```

## Limits

- `disable-model-invocation: true` is set in [SKILL.md](SKILL.md), so the skill runs only when invoked directly (for example `/correct`).
- It refers to the [ci-speedup](../ci-speedup/README.md) skill before editing workflow files.
- It commits changes only when you ask.
