# Explain

A Claude Code skill that governs how an agent explains course material, concepts, slides, notes, and formulas across desktop chat interfaces and plain-text terminals.

## What it does

[SKILL.md](SKILL.md) covers two areas:

- **Safe formula rendering:** switches between LaTeX (`$...$` and `$$...$$`) in desktop chat UIs and clean Unicode math in plain-text terminals. In desktop chat UIs, it keeps inline formulas under 50 characters, avoids `\(...\)` and raw `|` inside Markdown table cells, and keeps formulas in selectable chat text rather than visual widgets.
- **Explanation structure:** opens with the topic and syllabus context, moves from the general formula to the specific case, maps symbols before substituting numbers, states where constants come from, keeps explanations self-contained when working from slides or images, and stays in the user's language with English technical terms.

## Install

```bash
ln -s "$PWD/claude-code/skills/explain" ~/.claude/skills/explain
```

## Limits

- It covers concept explanations and replies that contain formulas. It does not govern code walkthroughs unless they include formulas.
- The 50-character inline LaTeX threshold reflects desktop chat rendering behavior tested on 2026-10-21 and may differ across other clients.
