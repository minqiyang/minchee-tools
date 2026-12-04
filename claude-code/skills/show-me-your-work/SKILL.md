---
name: show-me-your-work
description: "Keep a reviewable decision trail for tasks that change code, config, analysis, or docs: a TSV log with one row per qualifying method/direction decision (what, why, evidence, result). Local by default at ~/.claude/decision-logs/; do not list it in replies unless asked. Use for /show-me-your-work, autonomous runs, or any work with qualifying decisions."
---

# Show me your work

Keep one canonical log.

## The format

A single TSV file, one row per decision. Cells stay single-line. Evidence is a pointer, not prose.

Copy `references/decision-log-template.tsv` (the header row) to start a clean log. Columns:

- **ts.** ISO8601 timestamp.
- **phase.** The phase or workstream.
- **decision.** What was chosen or done, one line.
- **why.** The reason in plain words. If a principle drove it, say it plainly, not as a jargon tag.
- **evidence.** A link or path that proves it: commit SHA, PR number, `file:line`, or an artifact, trace, or screenshot path. Never a paragraph.
- **result.** The outcome or predicate state: `tests green`, `reverted`, `pixel-diff 0`, `INCONCLUSIVE`, `open`.

An example, plain-spoken so a reviewer reads it at a glance.

```
ts	phase	decision	why	evidence	result
2026-05-24T09:02:00Z	frame	counted the work first, about 100 components and roughly 75 hours	wanted to know the size before starting a long run	commit 3a9f1c2	found 5 things to sort out before starting
2026-05-24T09:40:00Z	harness	took screenshots of the old version before changing anything	so we can compare old against new and catch any visual change	scripts/snapshot.sh, baseline/	saved 120 reference screenshots
2026-05-24T11:15:00Z	widget	moved the widget styles over without changing how it looks	keep the change small and the result identical	commit 7c21e0a, pixel-diff 0	looks identical, tests pass
2026-05-24T12:30:00Z	widget	threw out a helper's work because its screenshots were blank	checked the real files instead of trusting its summary	worktree reset	reverted, tightened the instructions for next time
```

## Logging a row

Write each entry the way you'd tell a teammate what you did. Plain words, concrete actions, no AI speak or abstract jargon.

Use the helper `scripts/log.sh <logfile> <phase> <decision> <why> <evidence> <result>`. It stamps `ts`, writes the header on first use, strips stray tabs/newlines, and prefixes any cell starting with `=`, `+`, `-`, or `@` with a single quote. A bare `printf` appending a row works too, but mind those same bytes if cells come from generated or user-supplied text.

Log decision points and checkpoints, not every action: a fork chosen, a unit completed with its verification result, a pivot or revert with its trigger, a blocker surfaced, a gate fixed. For loop runs, one row per iteration. Skip the trivial and self-evident.

A run is one agent conversation, including its later turns and any summary of it. A pickup, a replacement agent, or a new chat starts a new run. When a run adds to a log that already has rows, its first row has phase `start`, and so does its first row after another run's `start` row. So a run that comes back to a log in a later turn first reads the log's last rows to see whether another run wrote since. A `start` row names the `ts` range of the rows before it that this run did not write, and its evidence names this run, such as its agent id. Use phase `start` for nothing else.

## Where it lives

The log is a working artifact, and it stays outside the project. Keep it at `~/.claude/decision-logs/<project folder>/<date>-<session id>.tsv`. `<project folder>` is the name of the working directory, `<date>` is the day the session started as `YYYY-MM-DD`, and `<session id>` is `$CLAUDE_CODE_SESSION_ID` in Claude Code (an agent with no session id uses the session start time as `HHMM`). If this session already has a log there, add to that log. If no decision qualifies, create no file.

Copy the log into the repository and commit it only when the work is ambitious enough that a reviewer needs the trail to trust the result.

## What qualifies as a decision

Log a decision only when both of these are true:

- It is about method, direction, or approach: what the work answers, which method or design it uses, which source or data it relies on, what it includes or leaves out, or how the result is checked.
- One of these happened: you chose one of two or more approaches; you dropped or reverted an approach that you had started; you skipped a check, or a check could not run; the work differs from the request or from the plan; or you assumed something that you were not sure of and continued.

Do not log execution details (such as which function, variable name, order, or which of two equivalent ways to write the same thing). Test: would another choice change the result, or change how the user should judge the result? If not, do not log it. Example: log "used source B because source A was not available"; do not log "used a loop instead of a list comprehension".

## Rules

- Append-only. A wrong call gets a new row that supersedes it. Never edit or delete history.
- Prefer evidence produced by committed scripts over hand-made one-offs.

## Audit the log against the transcript

At the end of the run, before handing back, check the log told the truth. Read this run's transcript. Claude Code writes it to `~/.claude/projects/<slug>/<session-id>.jsonl`, and `$CLAUDE_CODE_SESSION_ID` holds the session id. Find the file with `ls ~/.claude/projects/*/"$CLAUDE_CODE_SESSION_ID".jsonl`. The transcripts of this run's subagents are in the `<session-id>/subagents/` directory beside that file. Read no other file under `~/.claude/projects/`. The other files are unrelated private chats. Walk this run's rows against what actually happened. Each stretch of them begins at one of this run's `start` rows, or at the first row if this run created the log, and ends at the next `start` row of another run:

- Check that every row maps to a real decision or action.
- Check that each row's evidence resolves and shows what the row claims.
- A fork, pivot, or abandoned approach that shaped the work but isn't logged is a gap. Add it.

Correct the log, not the story. The audit never edits or removes a row, even an invented one. When a row records neither a real decision nor a real action, or its claim or evidence is wrong, add a row that supersedes it with what actually happened and a pointer that resolves. This audit does not check rows outside this run's stretches. If this run's own work shows one of them is wrong, supersede it like any wrong call.

## Summarize the decisions in the reply (only when asked)

By default, keep the audited decision log on disk and do not write out or list it in the reply unless the user asks for it. When the user asks for the summary, list this run's decisions in the user's language, with each proper noun and technical term in English:

- Give one item per decision, in the order of the log: what you did, why, and the result.
- When a row supersedes an earlier row, give only the corrected decision and say that the audit corrected it.
- Say how many rows the audit added, or say that the audit added no row.
- Link the log file after the list.

## Reviewing the trail

Read top to bottom, follow the evidence pointers, spot-check. GitHub renders a committed TSV as a table. `column -s$'\t' -t decisions.tsv` renders it in a terminal.

## Composing this skill

Other skills route their audit trail here instead of inventing one. Reference it by name and let it own the format. Don't restate the columns.
