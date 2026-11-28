# agent-guard

A `PreToolUse` hook for Claude Code, Codex, and Antigravity that blocks recurring policy violations before a tool runs.

## What it does

`agent_guard.py` reads the `PreToolUse` JSON event from stdin and denies calls that match any enabled guard:

- **No AI attribution**: blocks `git commit`, `git tag`, `gh pr`, `gh issue`, `gh release`, and PR or issue MCP tool calls whose text includes AI trailers (`Co-Authored-By:` naming an AI tool or model, `Generated with`, `Claude-Session:`, or `🤖`). The hook also reads the file that `-F`, `--file`, `--body-file`, or `--notes-file` names. For MCP tools that push files, it checks only the commit message.
- **Destructive and bypass commands**: blocks `git push --force`, `git push -f`, `git push --mirror`, `git reset --hard`, `gh pr merge --admin`, `gh pr merge --bypass-checks`, and package publish commands (`npm`, `pnpm`, `yarn`, `cargo`, `uv`, `poetry`, and `twine`).
- **Model and effort rules**: blocks banned model substrings (default: `sonnet`), banned reasoning efforts (default: `low` and `max`), and non-default Codex `service_tier` values on subagent calls, delegation tools, and `claude` or `codex` CLI invocations.

On input that the hook does not recognize, it exits `0` with no output so it does not break a session.

## Why

Prose rules in `AGENTS.md` or `CLAUDE.md` are requests that models can ignore or forget. A `PreToolUse` hook turns verifiable rules into deterministic checks whose error message names the fix at the moment the violation happens.

## Install

Run `install.sh` once per harness config file:

```bash
./install.sh ~/.claude/settings.json
./install.sh ~/.codex/hooks.json
```

The installer copies `agent_guard.py` to `~/.claude/hooks/agent_guard.py`, saves a timestamped backup under `~/.claude/state/agent_guard/backups/`, and adds one `PreToolUse` entry without modifying existing hooks. Running it twice adds nothing.

The installer does not write Antigravity files. For Antigravity, add this hook group to the `hooks.json` in each customization root (for example `~/.gemini/config/hooks.json`):

```json
{
  "agent-guard": {
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [
          { "type": "command", "command": "python3 ~/.claude/hooks/agent_guard.py", "timeout": 10 }
        ]
      }
    ]
  }
}
```

The `run_command` matcher limits the hook to shell commands, which is the only Antigravity path that has been tested. The hook recognizes an Antigravity event by its `toolCall` field. It prints `{"decision": "deny", "reason": "..."}` to block a call and prints nothing otherwise. Antigravity denies the call if a `PreToolUse` hook prints `{}`, prints invalid JSON, or exits non-zero, so empty output with exit code `0` is the only way to let a call go ahead.

## Configure

All settings are optional. Place a JSON file at `~/.config/agent-guard/policy.json` (or set `AGENT_GUARD_POLICY` to another path):

```json
{
  "guard": {
    "block_ai_attribution": true,
    "block_destructive_git": true,
    "block_merge_bypass": true,
    "block_publish": true,
    "banned_models": ["sonnet"],
    "banned_efforts": ["low", "max"],
    "codex_required_service_tier": "default"
  }
}
```

Environment overrides for explicitly authorized one-off commands:

- `AGENT_GUARD_DISABLE=1`: turns all checks off for the process.
- `AGENT_GUARD_ALLOW_FORCE=1`: permits `git push --force` and `git reset --hard` for that command.
- `AGENT_GUARD_ALLOW_PUBLISH=1`: permits package publish commands for that command.
- `--exit-code-2`: prints the denial reason to stderr and exits `2` instead of printing Claude Code JSON output. Antigravity events ignore this flag.

## Test

```bash
python3 -m unittest test_agent_guard.py
```

## Limits

- The hook inspects only tool inputs that the harness passes to `PreToolUse`. It cannot inspect commits created outside the agent or prompts edited inside a web UI.
- The hook does not scan file writes (`Write`, `Edit`, `write_file`), because a rules file that names the banned strings would be blocked. It reads a message file only if the file exists when the command starts, resolved against the event's working directory and any `git -C` path; it does not follow a `cd` earlier in the same command.
- `git push --force-with-lease` is allowed by default; only `--force`, `-f`, and `--mirror` are blocked.
- Shell splitting covers standard POSIX quoting (`&&`, `||`, `;`, `|`, and newlines). Complex nested shell evaluations (such as `eval` or base64-decoded commands) are not parsed.
