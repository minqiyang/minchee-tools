---
name: open-in-rex
description: "Use when the user wants to continue a Claude, Codex, or Antigravity CLI session in the Rex terminal, or wants the resume command copied, in any language of the request. Opens a new Rex tab that resumes this session (auto-detecting Claude, Codex, or Antigravity CLI) or another session the user names by title or ID."
---

# Open in Rex

`cresume` is on PATH (source: `scripts/cresume.py` in this skill). It supports **Claude Code** (`claude --resume`), **Codex** (`codex resume`), and **Antigravity CLI** (`agy --resume`). It finds a session by sidebar title, by session/conversation ID, or from the active harness environment (`$CLAUDE_CODE_SESSION_ID`, `$CODEX_THREAD_ID`, or `$ANTIGRAVITY_CONVERSATION_ID`), waits if the session is still busy in another window, and resumes it in its working folder.

Note on Antigravity: interactive `agy --resume` only reads `~/.gemini/antigravity-cli`. Sessions created inside the Antigravity desktop app (`~/.gemini/antigravity`) or T3 Code (`antigravity-acp`) live in separate app-data stores and cannot be resumed directly by `agy --resume`; `cresume` detects them and reports this clearly instead of guessing.

## Steps

1. Choose the session.
   - The user names no session: omit the query so `cresume` uses the current harness session ID (`$CLAUDE_CODE_SESSION_ID`, `$CODEX_THREAD_ID`, or `$ANTIGRAVITY_CONVERSATION_ID`). Pass `--agent claude|codex|agy` only if the user explicitly specifies a harness.
   - The user names a session: run `cresume "<title>" --print` (add `--agent claude|codex|agy` if specified). If it lists more than one session, show the list and ask which one. Use the `--agent <harness> <session ID>` of that session.
   - The user only wants the command (for example, to copy it): run `cresume [--agent <harness>] ["<title>"] --print | pbcopy`. Tell the user that the command is on the clipboard, and stop here.
2. Open the tab in Rex. Run `rex ls --json`.
   - One Rex session: use its `session_id` as `S`, then run:
     `rex run -s "$S" --label "<session title>" -- cresume [--agent <harness>] <session ID>`
   - More than one Rex session: ask the user which one. Then do as for one session.
   - No Rex session: run `rex new --json -- cresume [--agent <harness>] <session ID>`. Its first tab runs `cresume`. Use `.session_id` as `S`.
3. Show it in the Rex app. `open -a` comes first, because the app cannot select a session when it has no window:
   ```sh
   open -a "Rex Beta"
   C=$(rex client ls --json | jq -r '[.clients[] | select(.info.kind=="app")][0].client_id')
   rex -C "$C" do session.select session_id="$S"
   ```
   If `session.select` fails, continue. The tab is in Rex, and the user can select it.
4. Tell the user in one or two sentences that the session is open in Rex. For this session, say that the Rex tab starts when this turn ends. Then end the turn at once. Do no other work, because the Rex tab waits for this turn to end.

## Rules

- For Claude sessions, do not add `--fork-session` unless the user asks for a copy. Without it, Rex continues the same session ID.
- For Codex sessions, `cresume` automatically adds `-c 'service_tier="default"'` unless the user passes a `service_tier` override.
- When the session continues in Rex, the user must not type in the app and in Rex at the same time, because both write to the same transcript. Tell the user this once.
- If `cresume` fails, show its message. Do not guess a folder or a session ID.
