# Report writing

A Claude Code skill with rules for English reports, analyses, and summaries of findings that are saved as files.
That includes a `report.html` and the headings, chart labels, and tooltips that a script writes into it.

## What it does

The agent loads the skill when it writes or revises report text. [SKILL.md](SKILL.md) sets eight rules. Three
examples:

- Make a report short by its structure, never by dropping words.
- Keep file paths, script names, and run IDs out of the body. Put them in a "Reproducibility" note at the end.
- Define each core term once, then use only that term.

The skill ends with a before and after example.

## Install

```bash
ln -s "$PWD/claude-code/skills/report-writing" ~/.claude/skills/report-writing
```

## Limits

- It covers report prose only. It does not cover chat replies or developer text such as READMEs, commit messages,
  and code comments.
- It sends developer text to a `technical-writing` skill, which this repository does not include.
- It does not check facts. It requires only that a rewrite keep each number, rule, and scope unchanged.
