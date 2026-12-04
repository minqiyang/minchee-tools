---
name: explain
description: "Use for every explanation of course material or a concept in any subject (physics, math, statistics, engineering, CS theory, economics, and similar), for every request to explain images, links, slides, lecture notes, or articles that the user sends, and for every reply that contains formulas, in any project and in any language of the request. Sets how to write formulas in chat (LaTeX in the message, selectable, checked against known render failures) and how to build the explanation (source, general to special, formula before substitution, symbols before numbers)."
---

# Explain

Scope: every explanation of course material, concepts, slides, notes, or problems, in any subject. Not for explaining code in a repository, but if that reply has formulas, the formula rules below still apply.

## Goal

The user reads replies in a desktop chat UI (Claude desktop app, T3 Code, Codex, or Antigravity) or in a terminal. They must be able to select any part of a reply, text or formula, and follow up on it. Formulas must render cleanly at about body-text size, and the layout must stay compact so the user can scan line by line fast.

## First: where does the reply show?

Decide this before you write any formula.

- Desktop UI: Claude desktop app (`CLAUDE_CODE_ENTRYPOINT=claude-desktop`), T3 Code, Codex desktop, or Antigravity UI. The chat renders `$...$` and `$$...$$`. Use the "Formula format" and "Preflight check" sections below.
- Terminal: plain-text CLI sessions (for example `claude` or `codex` CLI in Rex, ghostty, or a herdr pane). Output is plain text and LaTeX does not render. Use the "Terminal format" section instead. Do not write `$`, `\frac`, `\sqrt` or other LaTeX commands there.

## Terminal format

- Write formulas in Unicode: ∫₋₁¹ g(t) dt ≈ w₁·g(t₁) + w₂·g(t₂), √3, x², tᵢ, ≈, ≤, Σᵢ₌₁ⁿ, π, ∂.
- Write a fraction as a/b. Put parentheses around a numerator or denominator with more than one term: (b − a)/2.
- Write an exponent that holds more than one symbol as e^(...): e^(2 − 2/√3).
- Put a long derivation one step per line, so each line stays short.
- All other sections (explanation structure, language) apply the same way.

## Formula format (desktop app)

1. Write formulas as LaTeX in the chat message itself. Inline: `$...$`. Display: `$$...$$` on its own line, for one or two key results only, because display math is larger.
2. Do not put formulas in visual widgets (show_widget, "Made a visual"). The user cannot select widget content. Use widgets only for plots or diagrams that the user asks for.
3. Write the whole explanation in the last message of the turn, after all tool calls. The app can replace text written between tool calls with a short summary.
4. Keep the layout compact: one item per list line, a line break only when needed, no blank decoration.

## Preflight check before you send (desktop app)

The app does not render every inline `$...$`. The cause is length, not any single command. Tests on 2026-10-21:

- Each of these rendered inline: `/`, `\cdot`, `\left( \right)`, `\!`, `[ ]`, `\frac` in an exponent.
- Longest inline formula seen to render: 54 characters of LaTeX (`\int_{-1}^{1} g(t)\,dt \approx w_1 g(t_1) + w_2 g(t_2)`).
- Shortest inline formula seen to fail: 62 characters (`w_1 g(t_1) = 1\cdot e^{2(-1/\sqrt3)+2} = 1\cdot e^{2-2/\sqrt3}`). A 95-character formula with no special commands also failed.
- `\( ... \)` is not supported. The backslashes are removed and the raw code shows. Never use it.
- `$$...$$` on its own line rendered with long content.

Before you send, check every inline formula:

1. Count the characters between the two `$`. Keep each one at 50 or fewer.
2. If a formula is longer, split it into two or more short inline pieces with text between them (for example "Term 1 is $w_1 g(t_1) = 1\cdot e^{2(-1/\sqrt3)+2}$, which simplifies to $1\cdot e^{2-2/\sqrt3}$"), or put it in `$$...$$` on its own line.
3. Use `$$...$$` only for the one or two key results, so the reply stays compact.
4. In a Markdown table cell, do not write `|` or `\|` inside `$...$`. The pipe splits the cell and the formula shows as raw code. Write a norm as `\Vert\beta\Vert_2^2` and an absolute value as `\lvert x \rvert`.

## Explanation structure

1. Open with what kind of problem or idea this is, and where it is in the course: the lecture number and the textbook section. Look this up in the project's syllabus or notes (for example `syllabus.html`) before you write. Do not wait for the user to ask.
2. Go from the general form to the special case. Give the general formula the course already gave, then expand it for the case at hand (for example the n-point sum, then its 2 terms).
3. At each step that uses a formula, write the formula again, even if an earlier reply had it.
4. Match each symbol to the problem first (what f, a, b, g, nodes, weights are here). Then put in the numbers one at a time. Then check (endpoints, a simple case).
5. Say where each constant comes from. State fixed template values plainly ("fixed, can go on the cheat sheet").
6. Tie each piece of the result to the user's notes ("the outer 2 comes from dx = 2dt").
7. Use this structure for every formula in the reply, not only the step the user pointed to.
8. When the user shows an example of good teaching, rebuild the answer to follow its structure. Do not patch only one piece.
9. End with a short recipe of about 3 steps and offer one small practice problem.
10. Keep side topics the user did not ask for (proofs, error theory) out of the main answer.
11. When the user sends images, links, slides, lecture notes, or articles to explain, assume they have not read that material and do not know what is in it. Read and absorb the material first, then write one complete, self-contained explanation from start to end for a reader who has none of that material. Define every symbol and term on first appearance, and put every step, example, and result in your own text—never point to "the slide", "the screenshot", "Example 4.8", or "the handwritten note" in place of its content.

## Language

Use the user's language for the whole turn. Never drift into another language in the middle of a turn.

- Write every technical term in English, including general math words: definition, theorem, limit, root, simple root, multiple root, interval, error, derivative, polynomial, coefficient. Use the user's language for the connecting prose.
- Give each definition in full: all hypotheses, the formula, and the names of the constants.
- Write logic as normal sentences. Do not write chains such as "limit = 0 ⇒ order > α", and do not use short source tags such as "(J)". Spell the source out.
