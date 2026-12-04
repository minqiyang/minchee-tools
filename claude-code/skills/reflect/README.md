# Reflect

A Claude Code skill that mines the active conversation transcript for durable lessons and proposes concrete edits to existing skills or agent rule files.

Adapted from `pstack` in [cursor/plugins](https://github.com/cursor/plugins/tree/main/pstack/skills/reflect) (MIT, see [LICENSE](LICENSE) and [UPSTREAM](UPSTREAM)).

## What it does

When invoked explicitly, [SKILL.md](SKILL.md) reads the active session transcript for Claude Code, Codex, or Antigravity, extracts corrections and recurring failure modes that will still matter in six months, and splits findings into Accepted, Rejected, and Backlog lists. It waits for approval before editing any skill or rule file, edits symlinked skills at their target, and never edits plugin-managed or synced skills.

## Install

```bash
ln -s "$PWD/claude-code/skills/reflect" ~/.claude/skills/reflect
```

## Limits

- `disable-model-invocation: true` is set in [SKILL.md](SKILL.md), so it runs only when you explicitly ask for `reflect`.
- It assumes a local layout where skills live in `~/.agents/skills/` or `~/.claude/skills/` and global rules live in `~/.codex/AGENTS.md` (symlinked at `~/.claude/CLAUDE.md`).
- It never opens a pull request or pushes changes.
