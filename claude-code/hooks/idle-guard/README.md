# Idle Guard

A Claude Code hook that stops you from paying for a full uncached re-read of a long conversation after a
long pause, at zero token cost.

## Why

- Claude Code caches the conversation prompt. The cache lasts 1 hour on a Claude subscription and 5 minutes
  by default on the API ([prompt caching](https://code.claude.com/docs/en/prompt-caching.md)).
- After it expires, your next message re-reads the whole context as uncached input. With a 300K-token
  conversation, that one message is expensive.
- Compacting after the cache has expired does not avoid this: the summary request reads the full history
  once. `/clear` reads none of it.
- Neither the model nor a hook can run `/compact` or `/clear`. Only you can
  ([hooks guide](https://code.claude.com/docs/en/hooks-guide.md)).
- A `UserPromptSubmit` hook that blocks a prompt keeps it from the model entirely: no API call, no tokens
  ([hooks reference](https://code.claude.com/docs/en/hooks.md)).

So the guard does the two useful things a hook can do:

1. **Before the cache expires** it sends a desktop notification, so you can `/compact` while the cache is
   still warm. Compacting reads the whole context once either way, but a warm read is cached input (far
   cheaper) and leaves a small summary, so the cold re-read after the pause is small too.
2. **If the cache expires anyway** it stops the first message after the pause, when the context is big enough
   for the re-read to matter, and tells you, so you can decide to `/clear` first.

These facts were checked against the official docs on 2026-09-30. Recheck them if Claude Code changes.

## What it does

| Event | Behavior |
|---|---|
| `Stop` | Records when the session's last turn ended. Any turn refreshes the cache, including turns started by background-task notifications. Also keeps one background timer running per Claude Code process (see below). |
| `UserPromptSubmit` | If the last turn ended more than 1 hour ago **and** the context is at least 150K tokens, blocks your first message once and shows why. Send the same message again to go through. Slash commands are never blocked. Prompts that Claude Code sends by itself are never blocked (see [Prompts from Claude Code](#prompts-from-claude-code)). |
| `SessionStart` (matcher `clear`) | After `/clear`, tells the fresh session to rebuild its state from disk (memory files, handoff file), and stops the timer. |

### The notification

After a turn ends, a small detached timer waits. If 50 minutes pass with no new activity and the context is at
least 150K tokens, it sends one notification, for example: "Cache expires in about 10 min. Context is about
406.9k tokens. Run /compact now?". It does not run anything for you.

- New activity (a new turn, or any write to the session transcript) pushes the notification back.
- The timer exits quietly when Claude Code quits, after `/clear`, if the context is below the threshold or
  was already compacted, or if the cache has already expired (the blocking guard handles that case).
- There is at most one timer per Claude Code process, found by walking up from the hook to the `claude`
  process. If that process cannot be found, no timer starts.
- macOS uses `osascript`; the first time, you may need to allow notifications for Script Editor in System
  Settings. Linux uses `notify-send` if it is installed; otherwise no notification is sent.

Context size is read from the session transcript: the newest main-thread assistant message's
`input_tokens + cache_read_input_tokens + cache_creation_input_tokens`, which is what the last request
actually sent. Sub-agent messages are ignored. If the size cannot be determined (no transcript, no usage
data, or a compaction happened after the last request), the prompt is not blocked. The guard does not
inspect the cache itself or whether your work was saved, and its message says so. Whether `/clear` is safe is your call; the
[checkpoint rule](../../rules/checkpoint-rule/README.md) makes that call easy.

## Install

```bash
git clone https://github.com/minqiyang/minchee-tools.git
cd minchee-tools/claude-code/hooks/idle-guard
./install.sh ~/.claude/settings.json                         # all projects
# or: ./install.sh /path/to/project/.claude/settings.local.json   # one project, not committed
```

The installer copies `idle_guard.py` to `~/.claude/hooks/`, backs up the settings file to
`~/.claude/state/idle_guard/backups/`, and appends three hooks without touching existing ones. Running it
twice adds nothing. It needs `python3` and `jq`. If a running session does not pick up the change, open
`/hooks` once or restart Claude Code.

To uninstall, remove the three entries whose command contains `idle_guard.py` from the settings file.

## Configure (optional)

| Setting | Default |
|---|---|
| `IDLE_GUARD_DISABLE` | unset; `1` turns the hook off for that session |
| `IDLE_GUARD_SECONDS` | `3600` |
| `IDLE_GUARD_NOTIFY_SECONDS` | `3000` (50 minutes); `0` turns the notification off |
| `IDLE_GUARD_MIN_TOKENS` | `150000`; `0` acts on idle time alone |
| `IDLE_GUARD_STATE_DIR` | `~/.claude/state/idle_guard` |
| Block message | `IDLE_GUARD_MESSAGE_FILE`, else `~/.config/idle-guard/message.txt`, else built-in English. Replaced: `{minutes}` (idle minutes), `{limit}` (idle limit in minutes), `{tokens}` (context size in k, e.g. 406.9k). |
| Hint after `/clear` | `IDLE_GUARD_CLEAR_HINT_FILE`, else `<project>/.claude/idle_guard_clear_hint.md`, else `~/.config/idle-guard/clear_hint.txt`, else built-in. |

Environment variables can be set in the `env` block of a settings file. A message file is the easy way to
use your own language. A per-project hint file can name that project's handoff file and tools.

State files older than 30 days are pruned automatically.

## Prompts from Claude Code

`UserPromptSubmit` also fires for prompts that no person typed: a background command, agent, or monitor that
finishes (`<task-notification>`), a subagent report, a message from another session or from a coordinator, a
channel message, a `/loop` wakeup, a scheduled task, and the automatic continue after a usage limit
([hooks reference](https://code.claude.com/docs/en/hooks.md#userpromptsubmit)). No person is there to send a
blocked prompt again, so a block drops it. For example, a coordinator idle for over an hour would lose the
notification that its worker finished. The guard never blocks these prompts:

- If the hook input has a `source` field, only `source: "user"` can be blocked. Claude Code 2.1.292 declares
  this field but does not send it yet.
- Without `source`, the guard checks the start of the prompt for the text that Claude Code adds to these
  prompts, such as `<task-notification>` or "Another Claude session sent a message". The list is
  `MACHINE_PROMPT_PREFIXES` in `idle_guard.py`.

Limit: a scheduled task (`CronCreate`, `/loop` with your own prompt) delivers your prompt text as is. The guard
cannot tell it from a typed prompt until Claude Code sends `source`. If such a task fires after more than an
hour of idle time and the context is over the threshold, it is blocked once. Use `IDLE_GUARD_DISABLE=1` for
sessions that run long-interval scheduled tasks.

## Background agents

If a script types prompts into a Claude Code session (for example, a coordinator that sends text to a worker's
terminal pane), the prompt looks typed, so a worker idle for over an hour would have its next prompt blocked once. Start such sessions with
`IDLE_GUARD_DISABLE=1` in their environment, or start a fresh session instead of reusing one idle that long. A fresh
session has no state file and is never blocked.

## Test

```bash
python3 -m unittest test_idle_guard.py
```
