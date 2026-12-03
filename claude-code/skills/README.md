# Claude Code skills

Skills are folders with a `SKILL.md` file (YAML front matter with `name` and `description`, then instructions) and
any supporting files. Claude Code loads them from `~/.claude/skills/<name>/` (all projects) or
`<project>/.claude/skills/<name>/` (one project).

Conventions for a skill in this folder:

- One folder per skill, named as the skill is named, with `SKILL.md` at its top and a short README for people.
- Install by copying or symlinking the folder into a skills directory, for example
  `ln -s "$PWD/claude-code/skills/<name>" ~/.claude/skills/<name>`.
- No secrets, account identifiers, or personal paths; read them from the environment at run time.

| Skill | Purpose |
|---|---|
| [claude-article-style](claude-article-style/README.md) | Style HTML reports and long-form pages after the editorial pages on `claude.com` and `anthropic.com`. |
| [oss-etiquette](oss-etiquette/README.md) | Polite, natural tone for issues, pull requests, review replies, and discussions in public repositories. |
| [open-in-rex](open-in-rex/README.md) | Continue a Claude Code, Codex, or Antigravity CLI session in a new Rex terminal tab, with the `cresume` command. |
| [report-writing](report-writing/README.md) | Rules for English reports, analyses, and summaries of findings saved as files. |
