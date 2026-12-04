# Technical writing

A Claude Code skill for writing and reviewing English developer documentation: READMEs, RFCs, design notes, installation guides, pull request descriptions, commit messages, and code comments.

Adapted from `pstack` in [cursor/plugins](https://github.com/cursor/plugins/tree/190d28736eff128ec94f502a22c7fe0c4b56cd37/harness/pstack/claude-code/skills/technical-writing) (MIT, see [LICENSE](LICENSE) and [UPSTREAM](UPSTREAM)).

## What it does

[SKILL.md](SKILL.md) applies four layered standards:

1. **Diataxis** to pick one mode per document (tutorial, how-to, reference, or explanation) without mixing modes.
2. **Google developer style** for direct, present-tense, active-voice sentences addressed to the reader.
3. **STE rules** to keep each instruction to one action and put conditions before steps.
4. **Global English** to remove ambiguous pronouns, noun strings, slashes, and idioms.

It also pairs with [oss-etiquette](../oss-etiquette/README.md) for public pull requests, issues, and review replies, and keeps user chat context out of public repository text.

## Install

```bash
ln -s "$PWD/claude-code/skills/technical-writing" ~/.claude/skills/technical-writing
```

## Limits

- It covers developer text only. For English reports, analyses, and summaries of findings, use [report-writing](../report-writing/README.md).
- It does not govern chat replies, essays, or UI copy.
