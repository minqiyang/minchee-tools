---
name: claude-article-style
description: "Apply Anthropic and Claude's official editorial article aesthetic to HTML reports, essays, static sites, MyST/Quarto themes, dashboards, and long-form web pages. Use whenever the user asks for 'Claude article' style, 'Anthropic article/editorial' layout, warm humanist editorial typography, or Claude-inspired reading pages (in English or Chinese). Covers visual tokens, typography scales, line rhythm, spacing, layout geometry, figures, tables, dark mode, print styles, and verified open-source font substitutes for Anthropic Serif, Anthropic Sans, and Anthropic Mono. Does not govern English prose rules (use report-writing or technical-writing for copy)."
---

# Claude article style

Design long-form articles, reports, and documentation pages using Anthropic's live editorial system (`claude.com/resources/articles`, `claude.dev/blog`, and `anthropic.com/engineering`). Read [references/tokens.css](references/tokens.css) for the drop-in stylesheet covering all three modes, light/dark themes, and both local-first and pure open-source font stacks.

## Core aesthetic thesis

Anthropic's reading pages feel calm, literary, and authoritative because of six interlocking constraints. Breaking any two of them collapses the page back into generic SaaS:

1. **Warm paper and charcoal ink, never pure white on pure black.** Page ground is `#faf9f5` (Ivory Light); primary text is `#141413` (Slate 950). Surfaces step gently through `#ffffff`, `#f5f4ed`, `#f0eee6`, and `#e8e6dc`.
2. **Medium-weight (`500`) headings, not heavy bold (`700`).** On `claude.com`, headings earn hierarchy from scale and serif contrast, not shouty weight. Body emphasis (`<strong>`) stops at `600`.
3. **Generous body size with unhurried vertical rhythm.** `claude.com` sets prose at `19px–20px` with `line-height: 1.6` (`~31.8px`) and paragraph gaps of `1em–1.6em`, inside a restrained `560px–660px` (`60ch`) reading column.
4. **Hairline structure over shadows.** Sections, figures, KPI bands, and tables use `1px solid #e8e6dc` / `#b0aea5` rules instead of drop shadows, zebra stripes, or heavy card frames.
5. **Ink-colored underlined links.** Links inherit text color with a muted `1px` underline (`#b0aea5`, `text-underline-offset: 3px`) that darkens to `#141413` on hover. Never use default blue links.
6. **Rationed earthy color.** Keep 95% of the page in the warm stone neutral scale. Reserve Terracotta Clay (`#d97757` / `#c6613f`) for focus rings, progress indicators, and primary CTAs, and muted natural pigments for data series.

## Choose one of the three official modes

Pick **Mode A** by default unless the user specifically asks for an engineering/terminal blog or an academic research monograph. Never mix modes on one page.

| Mode | Official reference | Headings | Body prose | Reading column | Best for |
|---|---|---|---|---|---|
| **A. Claude Article (Default)** | `claude.com/resources/articles` | Serif `500` (`H1 34–52px`, `H2 28–36px`, `H3 20–25px`) | Sans `400` (`19–20px`, `lh 1.6`, `#141413`) | `560–660px` (`60ch`); figures widen to `760px` | Analytical reports, essays, product posts, project websites |
| **B. Claude Dev Blog** | `claude.dev/blog` | Sans Display `500` H1 (`24–32px`); **Mono `500` uppercase** H2 (`15.75px`, `+0.02em`) | Sans `400` (`18px`, `lh 1.7`, softer ink `#4c4b45`) | `660px` prose + `366px` sticky left mono `TREE` sidebar (`└`) | Engineering deep-dives, postmortems, developer logs |
| **C. Anthropic Research** | `anthropic.com/engineering`, `/news` | Sans **`700`** (`H1 31–42px`, `opsz 48`; `H2 25px`; `H3 21px`) | **Serif `400`** (`17–19px`, `lh 1.55–1.6`, `#141413`) | `545–640px` (`--text-column-max-width: 640px`) | Research monographs, policy papers, long essays |

## Typography, local-first default, and open-source substitutes

### Font selection policy

1. **Default — Locally installed Anthropic variable fonts first (with seamless OFL fallback):**
   - By default, target the user's locally installed Anthropic Variable TTF families in `~/Library/Fonts/`, followed by the user's finalized open-source (OFL) Google Fonts triad as automatic fallback.
   - **Local family names:** List the spaced Variable TTF names first (`"Anthropic Serif"`, `"Anthropic Sans"`, `"Anthropic Mono"`), followed by legacy no-space names (`"AnthropicSerif"`, `"AnthropicSans"`, `"AnthropicMono"`) for backward compatibility.
   - **Local Variable TTF capabilities & alignment (`v25.258`/`v25.184` re-aligned to `claude.com v26.043.1`):**
     - Installed local fonts are 5 desktop Variable TTFs (`AnthropicSerif-Variable.ttf`, `AnthropicSerif-Italic-Variable.ttf`, `AnthropicSans-Variable.ttf`, `AnthropicSans-Italic-Variable.ttf`, `AnthropicMono-Variable.ttf`) with continuous `wght 300..800` (default pinned to `400` Regular, matching `claude.com` Sans/Mono and preventing desktop apps from defaulting to `300 Light`) and native `opsz 16..48` on Serif and Sans.
     - Keep `font-optical-sizing: auto` and `font-variation-settings: normal` on headings when using local Variable `Anthropic Serif` so display headings (`34–52px`) automatically engage true `opsz 48` Display outlines. Apply `font-variation-settings: "opsz" 18` **only** in pure OFL mode (`:root[data-fonts="ofl"]`) for `Literata`.
     - Always declare explicit `font-weight: 500` on Mode A/B headings and `600` on `strong`.
     - Keep `-webkit-font-smoothing: antialiased` by default to match `claude.com`'s crisp rendering; omit it only when heavier native macOS subpixel weight is desired.
     - Local `Anthropic Mono` has full `300..800` named instances and fixed `sCapHeight=1440`, while keeping the `v25.184` slashed `0` and `1220 UPM` (`0.61em`) advance width; always disable ligatures in prose (`font-variant-ligatures: none`).

2. **Switch to pure open-source (OFL) substitutes (`data-fonts="ofl"`) ONLY when:**
   - The user explicitly requests substitute or open-source fonts, **OR**
   - The executing agent determines local proprietary Anthropic fonts are inappropriate for the target:
     - Public websites, GitHub Pages, MyST/Quarto sites, or shared HTML deliverables viewed primarily on other people's machines where consistent cross-device typography matters.
     - Academic or public repositories whose rules prohibit tool/brand references (never write `"Anthropic"` or `"Claude"` in CSS or commit proprietary font binaries in those repos).
     - Externally shared air-gapped/offline HTML files (if truly offline embedding is required, embed Latin-subset **OFL `.woff2`** at ~18–25 KB/weight — never unsubsetted WOFF1 or proprietary binaries).

### Finalized open-source (OFL / Google Fonts) substitute triad

Locked per user preference after 100px Canvas metric and visual side-by-side audits against live `claude.com` variable fonts (`Anthropic Serif`: x-height `0.515`, cap `0.750`; `Anthropic Sans`: x-height `0.508`, cap `0.750`; `Anthropic Mono`: x-height `0.540`, cap `0.720`, width `0.60em`):

| Role | Chosen OFL substitute | Measured match & required CSS tuning | Secondary alternatives | Avoid |
|---|---|---|---|---|
| **Serif** (`AnthropicSerif`) | **`Literata`** (`opsz 7..72`, `wght 400..600`) | Exact x-height `0.515` (`+2.2%` width), matching warm weight-`500` mass. Lock heading optical size with `font-variation-settings: "opsz" 18` so serifs stay sturdy instead of thinning | **`Fraunces`** (`"opsz" 32, "SOFT" 30, "WONK" 0`) for warm display H1/H2; **`Source Serif 4`** (`"opsz" 20`, weight `600`, size `+6%`) | `Newsreader` at auto `opsz` (sharp/thin newspaper cut at 48px); `Times New Roman` |
| **Sans** (`AnthropicSans`) | **`Instrument Sans`** (`wght 400..600`) | x-height `0.510` vs `0.508`, width `-1.4%`, exact line wrap, double-story `a`, single-story `g`, matching `400` density | **`Onest`** (warmer humanist curves); **`Geist`** (Mode B dev posts); **`Plus Jakarta Sans`** | Bare `system-ui` / SF Pro (narrow and cold); `DM Sans` / `Figtree` at `400` (visibly lighter) |
| **Mono** (`AnthropicMono`) | **`JetBrains Mono`** (`wght 400..600`, local fallback `"JetBrainsMonoNL Nerd Font Mono"`) | Closest x-height/cap-height (`0.550 / 0.730`), exact `0.60em` width, officially shipped on `anthropic.com`. Disable ligatures in prose (`font-variant-ligatures: none; font-feature-settings: "calt" 0, "liga" 0`) | **`Geist Mono`** (dotted `0`); **`IBM Plex Mono`** (warmer literary feel) | Bare `Menlo` / `Courier` at `13px` |
| **CJK (Chinese)** | **`Noto Serif SC`** (headings `500–600`) + **`Noto Sans SC`** (body `400`) | Bump CJK body `line-height` to `1.75` and `letter-spacing: 0.01em` | macOS system `"Songti SC"` + `"PingFang SC"` | Heavy bold Heiti paired with delicate Latin serif |

### OpenType & typographic polish

Apply these globally on every article:

```css
body {
  font-variant-numeric: lining-nums proportional-nums;
  font-feature-settings: "liga" 1, "lnum" 1, "pnum" 1;
  font-optical-sizing: auto;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}
h1, h2, h3 { text-wrap: balance; }
p, li, .dek { text-wrap: pretty; }
td.n, th.n, .num, .kpi { font-variant-numeric: tabular-nums; }
```

## Color system

Use the official 20-step warm stone palette from `claude.com` and `anthropic.com` (full scale in [references/tokens.css](references/tokens.css)):

| Semantic token | Light mode | Dark mode | Role |
|---|---|---|---|
| `--page` | `#faf9f5` (Gray 050) | `#141413` (Gray 950) | Page canvas |
| `--surface` | `#ffffff` (Gray 000) | `#1f1e1d` (Gray 850) | Figure cards, tooltips, elevated panels |
| `--surface-subtle` | `#f5f4ed` (Gray 100) | `#1a1918` (Gray 900) | Inline code pills, subtle callouts |
| `--soft` | `#f0eee6` (Gray 150) | `#262624` (Gray 800) | Hover fills, active pills, secondary buttons |
| `--grid` | `#e8e6dc` (Gray 200) | `#30302e` (Gray 750) | Hairline dividers, card borders, chart gridlines |
| `--axis` | `#b0aea5` (Gray 400) | `#5e5d59` (Gray 600) | Table header/outer rules, default link underlines |
| `--muted` | `#5e5d59` (Gray 600) | `#87867f` (Gray 500) | Metadata labels, captions, TOC unread items, kickers |
| `--ink2` | `#30302e` (Gray 750) | `#b0aea5` (Gray 400) | Lead dek, secondary prose (`#4c4b45` in Mode B body) |
| `--ink` | `#141413` (Gray 950) | `#faf9f5` (Gray 050) | Primary text, headings, active TOC items |
| `--accent` | `#d97757` (Clay) | `#d97757` (Clay) | Top reading progress bar, single primary CTA, focal highlights (strictly rationed) |
| `--focus` | `#c46849` (Clay Dark) | `#d97757` (Clay) | `:focus-visible` outline (`2px solid`, `offset: 2px`) |
| `--oat` / `--manilla` | `#e3dacc` / `#f5e3c7` | `#262624` / `#2c261f` | Optional warm paper callout / featured editorial spread fills (zero shadows) |
| Dark anchor band | `#141413` bg / `#faf9f5` ink | `#0f0f0e` bg / `#faf9f5` ink | Optional full-bleed closing band or footer (`#b0aea5` links, `#3d3d3a` internal rules) |

**Contrast guard:** Never use `#b0aea5` (`--axis`) for body or caption text on light ivory (`2.1:1`, fails WCAG AA); use `#5e5d59` (`--muted`, `6.2:1`) on light surfaces and reserve `#b0aea5` for hairline underlines or links on dark `#141413` bands.

**Charts & static figures in dark mode:** Keep light-background raster PNG charts inside a fixed `#faf9f5` card with `#e8e6dc` border so white/cream plots never clash on dark backgrounds. For inline SVGs, use the dark-mode-adapted 8-pigment palette in [references/tokens.css](references/tokens.css).

## Type scale, measure, and vertical rhythm (Mode A)

All display and body tokens scale fluidly across `320px → 1440px` (`1120px` span):

- **H1 (`--h1`)**: `clamp(34px, 34px + 18 * (100vw - 320px) / 1120, 52px)`, `line-height: 1.2`, weight `500`, `letter-spacing: -0.01em`, `margin: 0 0 24px`.
- **Lead / Dek (`--body-large`)**: `clamp(20px, 20px + 3 * (100vw - 320px) / 1120, 23px)`, `line-height: 1.5`, weight `400`, color `--ink2`, `margin: 0 0 48px`.
- **H2 (`--h2`)**: `clamp(28px, 28px + 8 * (100vw - 320px) / 1120, 36px)`, `line-height: 1.3`, weight `500`, **`margin: 1.5em 0 0.5em`** (3:1 top-to-bottom spacing keeps each heading anchored to its own section).
- **H3 (`--h3`)**: `clamp(20px, 20px + 5 * (100vw - 320px) / 1120, 25px)`, `line-height: 1.2`, weight `500`, `margin: 1.5em 0 0.8em`.
- **Body (`--body-1`)**: `clamp(19px, 19px + 1 * (100vw - 320px) / 1120, 20px)`, **`line-height: 1.6`**, weight `400`, `margin: 0 0 1.4em` (on `claude.com`, `1.6em` = one full baseline step).
- **UI / Tables / Captions (`--body-3`)**: `15px`, `line-height: 1.5–1.6`.
- **Metadata labels**: `12px`, `line-height: 1.6`, `letter-spacing: 0.01em`, color `--muted`; values `15px–17px`, color `--ink`.
- **Section cadence**: Separate major `<section>` blocks by `72px–88px`, `<hr>` by `64px 0` (`1px solid var(--grid)`), and `<figure>` by `32px–48px 0 12px`.

## Page architecture and components

- **Centered column + margin rails (`>= 1280px`)**:
  - Main text column: `max-width: 692px` with `16px` horizontal padding (`660px` inner measure; `560–660px` target).
  - **Figures & wide tables**: Break out cleanly to `760px` (`margin-left: -50px; margin-right: -50px` at `>= 800px`).
  - **Right metadata rail** (beside `<header>`): Floats at `left: calc(100% + 82px)`, `width: min(240px, ...)`, vertical stack of `dt`/`dd` pairs (`Category`, `Date`, `Reading time`, `Share`) with `24px` gap. Collapses into a responsive `auto-fit` grid below `1280px`.
  - **Left sticky Contents TOC**: Fixed at `top: 128px` to the left of the `760px` figure envelope (`32px` gutter, up to `264px` wide). Already-read and active sections render in `--ink` (`font-weight: 500` for active), unread in `--muted`. Hovering any link dims siblings to `opacity: 0.3`.
- **At-a-glance KPI band (`.glance`)**: 4-column hairline grid (`gap: 1px; background: var(--grid); border-top/bottom: 1px solid var(--grid)`), each tile on `var(--page)` with a `36px` `400`-weight serif numeral and `15px` caption. Collapses to 2 columns below `680px`.
- **Figures (`.fig`)**: `background: var(--surface)`, `border: 1px solid var(--grid)`, `border-radius: 12px` (or `0px` with full-bleed bottom caption rule in Mode B), `padding: 24px 24px 16px`, muted `15px` reading note underneath.
- **Tables**: Hairline top/bottom (`1px solid var(--axis)`), `1px solid var(--grid)` row separators, muted `500`-weight headers, **no zebra striping**, right-aligned mono `tabular-nums` for numeric columns (`td.n, th.n`).
- **Inline code & terminal blocks**:
  - Inline `<code>`: `0.9em`, `var(--mono)`, `background: var(--surface-subtle)`, `border: 1px solid var(--grid)`, `border-radius: 4px`, `padding: 0.08em 0.35em`.
  - Dark terminal `<pre>`: `#141413` background, `#faf9f5` text, `border-radius: 12px`, `padding: 20px 24px`, `font-size: 14.5px`, `line-height: 1.65`.
- **Print & PDF**: `@page { size: Letter; margin: 0.55in; }`, white canvas, hide sticky TOC/progress bar/interactive controls, `break-inside: avoid` on figures and KPI tiles, `break-after: avoid` on headings.

## Pre-delivery quality check

Before handing back any styled page or CSS, verify:

1. **Font policy matched to target**: Default drafts use local Variable `"Anthropic Serif"`, `"Anthropic Sans"`, `"Anthropic Mono"` (with `font-optical-sizing: auto` and OFL Google Fonts fallback); public/shared/course deliverables use pure OFL (`data-fonts="ofl"`, `Literata` locked at `opsz 18` + `Instrument Sans` + `JetBrains Mono`) with zero proprietary font binaries or unwanted brand names.
2. Body prose width stays between `540px` and `660px` (`55–70ch`), body size `18–20px`, and line-height `1.55–1.7`.
3. Heading weights follow the chosen mode (`500` in Modes A & B; `700` only in Mode C), and top margin above `h2` is at least `2.5×` its bottom margin.
4. Links are ink-colored with muted underlines (never default blue), tables have zero zebra stripes, and cards use hairline borders with zero drop shadows.
5. No bare `system-ui`/SF Pro body or uncalibrated high-`opsz` `Newsreader` headings remain.
