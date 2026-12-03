# minchee-tools

Small tools and working rules for running AI coding agents, mainly Claude Code, cheaply and reliably.

## Tools

| Tool | Category | What it does |
|---|---|---|
| [idle-guard](claude-code/hooks/idle-guard/README.md) | Claude Code hook | Blocks the first message after an idle hour at zero token cost, so you can `/clear` before a full uncached re-read. |
| [agent-guard](claude-code/hooks/agent-guard/README.md) | Claude Code / Codex / Antigravity hook | Blocks AI attribution, destructive git or bypass commands, and disallowed model or effort flags in `PreToolUse`. |
| [checkpoint-rule](claude-code/rules/checkpoint-rule/README.md) | Claude Code rule | Keeps an agent's resume state on disk at every pause, so `/clear` loses nothing. |
| [claude-article-style](claude-code/skills/claude-article-style/README.md) | Claude Code skill | Styles HTML reports and long-form pages after the editorial pages on `claude.com` and `anthropic.com`, with a drop-in stylesheet. |
| [open-in-rex](claude-code/skills/open-in-rex/README.md) | Claude Code skill | Continues a Claude Code, Codex, or Antigravity CLI session in a new Rex terminal tab. `cresume` finds the session by title or ID. |
| [oss-etiquette](claude-code/skills/oss-etiquette/README.md) | Claude Code skill | Keeps issues, pull requests, and review replies in public repositories polite and natural, like a human contributor. |
| [report-writing](claude-code/skills/report-writing/README.md) | Claude Code skill | Sets rules for English reports, analyses, and summaries of findings saved as files. |
| [agent-config-lint](scripts/agent-config-lint/README.md) | Script | Validates global `AGENTS.md` budgets, skill and project rule symlinks, hook registration, and config alignment. |

## Layout

```text
claude-code/          tools for Claude Code
  hooks/              hook scripts and their installers (settings.json "hooks")
  skills/             skills: one folder per skill with a SKILL.md (~/.claude/skills/<name>/)
  agents/             subagent definitions (~/.claude/agents/<name>.md)
  rules/              working rules to paste into CLAUDE.md or memory
codex/                tools for the Codex CLI (AGENTS.md rules, config snippets)
scripts/              standalone command-line utilities, and this repository's own scripts
docs/                 conventions for this repository
```

Each tool lives in its own folder inside one category, with a README and, where it has code, tests next to it.
Each category folder has a README that says what belongs there and how its tools are installed. To add a tool,
follow [docs/adding-a-tool.md](docs/adding-a-tool.md).

## Tests

```bash
scripts/run-tests.sh
```

It runs every `test_*.py` file in the repository. GitHub Actions runs it on each push and pull request.

## License

[MIT](LICENSE).
