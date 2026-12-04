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
| [be-ambitious](be-ambitious/README.md) | Turn a task or prompt into a deeper version of itself with expert moves, primary sources, tools, and external checks. |
| [ci-speedup](ci-speedup/README.md) | Measure GitHub Actions bottlenecks first, then speed up CI workflows without weakening checks. |
| [claude-article-style](claude-article-style/README.md) | Style HTML reports and long-form pages after the editorial pages on `claude.com` and `anthropic.com`. |
| [correct](correct/README.md) | Audit repeated agent mistakes in a repository and prevent them at the highest layer that works. |
| [explain](explain/README.md) | Structure concept explanations and format LaTeX and Unicode formulas cleanly across desktop chat UIs and terminals. |
| [open-in-rex](open-in-rex/README.md) | Continue a Claude Code, Codex, or Antigravity CLI session in a new Rex terminal tab, with the `cresume` command. |
| [oss-etiquette](oss-etiquette/README.md) | Polite, natural tone for issues, pull requests, review replies, and discussions in public repositories. |
| [reflect](reflect/README.md) | Mine the active session transcript for durable lessons and route them to concrete skill or rule edits. |
| [report-writing](report-writing/README.md) | Rules for English reports, analyses, and summaries of findings saved as files. |
| [show-me-your-work](show-me-your-work/README.md) | Keep an append-only TSV decision trail for method and design choices, audited against the session transcript. |
| [technical-writing](technical-writing/README.md) | Layered standard for English developer documentation, PR descriptions, commit messages, and code comments. |
| [video-project](video-project/README.md) | End-to-end video editing workflow with `v2`, Tella, FFmpeg, and HyperFrames. |
