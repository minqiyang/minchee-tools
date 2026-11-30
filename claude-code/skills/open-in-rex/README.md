# open-in-rex

`open-in-rex` is an agent skill and a small command-line tool called `cresume`. It continues a Claude Code, Codex, or Antigravity CLI session in a new tab of the [Rex](https://www.superlogical.com/rex) terminal. `cresume` finds the session by title or ID, or detects the session you are in, then starts `claude --resume`, `codex resume`, or `agy --resume` in the session's working folder.

## Why

To resume a session in a terminal, you need two things: the session ID and the folder the session ran in. The Claude desktop app shows sessions by title. Claude Code, Codex, and Antigravity keep the ID and the folder in their own files and databases.

`cresume` reads those stores, finds the ID and the folder from a title, and runs the right resume command in the right folder.

## Requirements

- macOS. The Claude desktop app store path is under `~/Library/Application Support`, and the skill opens Rex with `open -a`.
- Python 3.8 or later. `cresume.py` is one file and uses only the standard library.
- The CLI for each harness you resume: `claude`, `codex`, or `agy`, on `PATH`.
- For the skill: [Rex](https://www.superlogical.com/rex) (the app is named "Rex Beta") with the `rex` CLI, and `jq`.

## Install

From the root of this repository, link the skill folder and the `cresume` command:

```sh
ln -s "$PWD/claude-code/skills/open-in-rex" ~/.claude/skills/open-in-rex
mkdir -p ~/.local/bin
ln -s ~/.claude/skills/open-in-rex/scripts/cresume.py ~/.local/bin/cresume
```

Make sure that `~/.local/bin` is on your `PATH`. Claude Code loads skills from `~/.claude/skills/`, so the skill is ready in new sessions.

## Usage

### From an agent session

In Claude Code, type `/open-in-rex`, or ask in plain words, for example "open this session in Rex". The request can be in any language. The agent opens a new Rex tab that continues the current session. The tab starts when the agent's current turn ends.

You can also give a session title or ID to open a different session, or ask for the resume command only. For the command only, the skill runs `cresume ... --print | pbcopy` and puts the command on the clipboard.

The skill follows `SKILL.md`:

1. If you name a session, it runs `cresume "<title>" --print` to find it. If more than one session matches, the agent shows the list and asks which one. If you name no session, `cresume` uses the current one.
2. It opens the tab with `rex run -s <rex-session> --label "<title>" -- cresume [--agent <harness>] <session-id>`. If Rex has more than one session, the agent asks which one to use. If Rex has no session, the skill runs `rex new --json -- cresume ...`.
3. It runs `open -a "Rex Beta"` and selects that Rex session in the app.

### From the terminal

Put the title or ID before any option for the CLI. `--agent` and `--print` can go anywhere:

```text
cresume [--agent claude|codex|agy|auto] [TITLE | SESSION_ID] [--print] [cli options...]
```

- `TITLE` matches session titles, case-insensitive. A partial match is enough. An exact title match wins over partial matches from the same harness.
- `SESSION_ID` is a Claude session UUID, a Codex thread UUID, or an Antigravity conversation UUID.
- With no title or ID, `cresume` uses the current session. Without `--agent`, it reads `CLAUDE_CODE_SESSION_ID`, then `CODEX_THREAD_ID`, then `CODEX_SESSION_ID`, then `ANTIGRAVITY_CONVERSATION_ID`, uses the first one that is set, and searches only that harness. With `--agent`, it reads only the variables of that harness. If no variable that it reads is set, `cresume` stops with an error.
- `--agent` limits the lookup to one harness. `antigravity` is accepted as a name for `agy`. The default is `auto`, which searches all three. Any other value stops `cresume` with an error. `--agent` with no value after it also stops `cresume` with an error.
- `--print` prints the command, as `cd <folder> && <command>`, and does not run it.
- `-h` or `--help` as the first argument prints the usage text.
- All other options go to the underlying CLI.

If more than one session matches, `cresume` prints up to 15 of them, newest first, with the time, the harness, the ID, the title, and `(archived)` where it applies. It then exits with status 2. Run it again with `--agent` and one ID. If no session matches, `cresume` prints an error and exits with status 1.

Claude Code:

```sh
cresume "Context bloat"                    # continue the session whose title contains "Context bloat"
cresume "Context bloat" --print | pbcopy   # copy the command: cd <folder> && claude --resume <id>
cresume --agent claude <session-id>        # continue a Claude session by its ID
cresume "HW3" --fork-session               # pass --fork-session to claude to start a copy of the session
```

Codex:

```sh
cresume --agent codex "Fix login bug"      # runs: codex resume -c 'service_tier="default"' <id>
cresume --agent codex <thread-id> --print
cresume --agent codex <thread-id> -c 'service_tier="flex"'   # your service_tier replaces the default
```

Antigravity CLI:

```sh
cresume --agent agy "Fix login page"       # runs: agy --resume <id>
cresume --agent agy <conversation-id> --print
```

Current session:

```sh
cresume            # inside a Claude Code, Codex, or Antigravity CLI session
cresume --print
```

### How `cresume` finds a session

- **Claude Code.** Titles come from the desktop app's session files in `~/Library/Application Support/Claude/claude-code-sessions/`. An ID also matches a CLI-only session that has a transcript in `~/.claude/projects/`. `cresume` starts `claude` in the folder that matches the transcript's project folder, so that `claude --resume` finds the transcript. If the ID has transcripts in more than one project folder, `cresume` uses the most recently modified one. If the ID has no transcript in `~/.claude/projects/`, `cresume` stops with an error.
- **Codex.** Titles come from `session_index.jsonl` and from the `threads` table of the newest `state_*.sqlite` in the Codex home folder. An ID also matches a rollout file in `sessions/`. The folder comes from the thread record or from the first line of the rollout.
- **Antigravity CLI.** Titles come from `~/.gemini/antigravity-cli/conversation_summaries.db`. The folder is the first workspace folder that still exists. If the session lists no workspace, or lists only paths that exist but are not folders (such as a `.code-workspace` file), the folder is `~`.

### What `cresume` does before it runs the CLI

For Codex, `cresume` adds `-c service_tier="default"` before your options, unless an option already sets `service_tier`. The `--print` output includes this option.

Without `--print`, `cresume` also checks whether the session is busy:

- **Claude Code.** `cresume` reads every file in `~/.claude/sessions/` to see whether a live process has the session open. If any live process reports a status other than `idle`, `cresume` checks again every second until every live process reports `idle` or exits. `Ctrl-C` cancels the wait. With `--fork-session`, it does not wait. If the session is still open elsewhere, `cresume` prints a reminder not to type in both places, because both write to the same transcript.
- **Antigravity CLI.** If the conversation status is `CASCADE_RUN_STATUS_RUNNING`, `cresume` checks again every second until the status changes. `Ctrl-C` cancels the wait.

If `cresume` cannot change to the folder or start the CLI, for example because `claude`, `codex`, or `agy` is not on `PATH`, it stops with `cresume: cannot run <cli>: <error>` and exits with status 1.

## Configure

`cresume` reads these environment variables:

| Variable | Effect |
| --- | --- |
| `CODEX_HOME` | The Codex home folder. The default is `~/.codex`. `cresume` reads `state_*.sqlite`, `session_index.jsonl`, and `sessions/` in it. |
| `ANTIGRAVITY_APP_DATA_DIR` | An extra Antigravity app-data folder. `cresume` reads its `conversation_summaries.db` only to recognize sessions that `agy --resume` cannot open. It does not change the store that `cresume` resumes from. |
| `CLAUDE_CODE_SESSION_ID` | The current Claude Code session. Used when you give no title or ID. |
| `CODEX_THREAD_ID`, `CODEX_SESSION_ID` | The current Codex session. Used when you give no title or ID. |
| `ANTIGRAVITY_CONVERSATION_ID` | The current Antigravity session. Used when you give no title or ID. |

The paths for Claude Code, the Claude desktop app, Antigravity, and T3 Code are fixed in the code.

## Test

The tests in `scripts/test_cresume.py` use temporary folders in place of the session stores and replace `os.chdir` and `os.execvp`, so they never read your sessions or start a CLI. From this folder, run:

```sh
cd scripts && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest test_cresume.py
```

## Limits

- `cresume` reads internal files and databases written by the Claude desktop app, Claude Code, Codex, and Antigravity. Their formats are not public APIs and can change.
- `cresume` works only on the Mac where the session ran. It does not move sessions between machines.
- A Claude title search reads only the desktop app's session files. To resume a CLI-only Claude session, give its ID.
- For Codex, `cresume` reads only the most recently modified `state_*.sqlite` that it can open, plus `session_index.jsonl`.
- `agy --resume` reads only `~/.gemini/antigravity-cli`. Sessions from the Antigravity desktop app (`~/.gemini/antigravity`), from T3 Code (`~/.t3/userdata/providers/antigravity/*/antigravity-acp`), or from `ANTIGRAVITY_APP_DATA_DIR` live in other stores. `cresume` stops with a message that names the store. It does not try to resume them.
- `cresume` searches those other Antigravity stores only with `--agent agy`, when it detects a current Antigravity session, or in `auto` mode when no other session matches.
- If none of the paths that an Antigravity session lists exists, `cresume` stops with an error. It starts `agy` in `~` when the session lists no workspace, or lists only paths that are not folders. For Claude Code and Codex, a missing folder also stops `cresume` with an error.
- If a conversation ID is in `~/.gemini/antigravity-cli` and also in another Antigravity store, `cresume` uses the `antigravity-cli` row.
- With no title or ID and no `--agent`, `cresume` checks `CLAUDE_CODE_SESSION_ID` first. A Codex or Antigravity CLI started inside a Claude Code shell inherits that variable, so pass `--agent codex` or `--agent agy` there.
- `cresume` treats its first argument other than `--agent` and `--print` as the title or ID only if that argument does not start with `-`. In `cresume --fork-session "HW3"`, `cresume` uses the current session and passes `HW3` to `claude`.
- `cresume` consumes `--agent` and `--print` anywhere in the arguments and never passes them to the CLI. So it cannot pass Claude Code's own `--agent` or `--print` options to `claude`.
- Any argument that contains the text `service_tier` stops `cresume` from adding the Codex default.
- When a Codex ID is not in the state database or `session_index.jsonl`, `cresume` looks for an uncompressed rollout file (`rollout-*<id>.jsonl`) under `sessions/` only. It does not read compressed (`.zst`) rollouts or `archived_sessions/`.
- `cresume` never waits for a busy Codex session.
- The wait for a busy Claude Code or Antigravity session has no time limit. A stale Claude registry entry whose process ID was reused, or an Antigravity row left as running after a crash, keeps `cresume` waiting until you press `Ctrl-C`.
