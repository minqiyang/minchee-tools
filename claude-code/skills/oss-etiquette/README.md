# OSS etiquette

A Claude Code skill that sets the tone of public text in open-source and shared repositories: issues, issue
comments, pull request descriptions, review replies, and discussions, in English or Chinese.

## What it does

The agent loads the skill when it writes or revises text that maintainers and other contributors will read.
[SKILL.md](SKILL.md) asks for the voice of a considerate human contributor instead of a status log. Three examples:

- Open with a short greeting or thanks, not with raw counters or an error string.
- Frame an observation as what you saw ("It looks like...") instead of a verdict ("This is broken:").
- Keep machine-parsed commands, such as CLA phrases and `/recheck`, exactly as the bot expects them.

It gives guidance for each kind of post (closed-issue follow-up, bug report, pull request description, review reply,
check-in) and ends with before and after examples and a five-point check to run before posting.

## Why

Text that an agent writes for a repository is often correct but curt. It reads like a log, and maintainers can take
it as impatience. This skill keeps the facts unchanged and adds only the courtesy that a person would add.

## Install

```bash
ln -s "$PWD/claude-code/skills/oss-etiquette" ~/.claude/skills/oss-etiquette
```

## Limits

- It covers tone and framing only. For clear technical content, it refers to a `technical-writing` skill, which this
  repository does not include.
- It does not check facts. It tells the agent to verify every number, link, and version before it posts.
- It does not post anything. It requires the user's approval before any public post or edit.
