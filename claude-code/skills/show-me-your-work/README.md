# Show me your work

A Claude Code skill that keeps an append-only TSV decision trail for tasks that change code, configuration, analysis, or documentation.

Adapted from `pstack` in [cursor/plugins](https://github.com/cursor/plugins/tree/main/pstack/skills/show-me-your-work) (MIT, see [LICENSE](LICENSE) and [UPSTREAM](UPSTREAM)).

## What it does

[SKILL.md](SKILL.md) records qualifying method and direction decisions in a six-column TSV file (`ts`, `phase`, `decision`, `why`, `evidence`, `result`) stored outside the project at `~/.claude/decision-logs/<project>/<date>-<session>.tsv`.

The folder includes:

- [references/decision-log-template.tsv](references/decision-log-template.tsv), the TSV header template.
- [scripts/log.sh](scripts/log.sh), a shell helper that timestamps rows, strips embedded tabs and newlines, and neutralizes leading spreadsheet formula characters (`=`, `+`, `-`, `@`).

Before handing back, the skill audits the logged rows against the active session transcript and supersedes inaccurate entries instead of rewriting history. By default it keeps the log silent on disk unless you ask for a summary.

## Install

```bash
ln -s "$PWD/claude-code/skills/show-me-your-work" ~/.claude/skills/show-me-your-work
```

## Limits

- Transcript audit paths in [SKILL.md](SKILL.md) target Claude Code session logs under `~/.claude/projects/`.
- It logs only method, design, scope, and verification decisions, not low-level implementation details.
