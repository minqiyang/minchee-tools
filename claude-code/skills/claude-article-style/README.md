# Claude article style

A Claude Code skill that styles HTML reports, essays, and long-form web pages after the editorial pages on
`claude.com` and `anthropic.com`: warm neutral colors, medium-weight serif headings, a narrow reading column, and
hairline rules instead of shadows.

## What it does

- Picks one of three layouts: Claude article (the default), Claude developer blog, or Anthropic research.
- Sets the color tokens, type scale, vertical rhythm, page layout, figures, tables, dark mode, and print styles.
- Ships [references/tokens.css](references/tokens.css), a stylesheet that covers all three layouts and both themes.
- Chooses fonts. It uses Anthropic Serif, Anthropic Sans, and Anthropic Mono when they are installed on the
  machine. Otherwise it uses open-source substitutes from Google Fonts: Literata, Instrument Sans, and JetBrains
  Mono. To use only the substitutes, set `data-fonts="ofl"` on the root element.

[SKILL.md](SKILL.md) has the full rules and a check to run before a page is handed back.

## Install

```bash
ln -s "$PWD/claude-code/skills/claude-article-style" ~/.claude/skills/claude-article-style
```

## Limits

- This is not an Anthropic project. The values describe the public pages as observed. Anthropic has not published
  or reviewed them.
- This repository ships no font files. Anthropic Serif, Anthropic Sans, and Anthropic Mono are proprietary. Without
  them, pages use the open-source substitutes.
- `tokens.css` loads the substitutes from `fonts.googleapis.com`, so a page that uses it makes a network request.
  For an offline page, SKILL.md describes how to embed subset open-source `.woff2` files.
- It does not cover prose. Use a writing skill, such as [report-writing](../report-writing/README.md), for the
  text.
