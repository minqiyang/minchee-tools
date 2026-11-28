#!/usr/bin/env python3
"""PreToolUse guard hook for Claude Code, Codex, and Antigravity.

Deterministically blocks recurring policy violations before a tool runs:
  1. AI attribution in git commits, git tags, GitHub PRs, issues, or releases.
  2. Destructive or branch-bypass commands (git push --force/-f, git reset --hard,
     gh pr merge --admin, package publish commands).
  3. Disallowed model, reasoning effort, or Codex service_tier parameters in
     subagent/delegation calls and CLI invocations.

The hook exits 0 with no output on input it does not understand so it never breaks
a session. Policy defaults can be customized via ~/.config/agent-guard/policy.json
(or the path in AGENT_GUARD_POLICY).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from typing import Any

DEFAULT_POLICY_PATH = "~/.config/agent-guard/policy.json"

DEFAULT_GUARD_CONFIG: dict[str, Any] = {
    "block_ai_attribution": True,
    "block_destructive_git": True,
    "block_merge_bypass": True,
    "block_publish": True,
    "banned_models": ["sonnet"],
    "banned_efforts": ["low", "max"],
    "codex_required_service_tier": "default",
}

SHELL_TOOLS = {"bash", "exec_command", "shell_command", "shell", "run_command"}

ATTRIBUTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Co-Authored-By AI attribution",
        re.compile(
            r"co-authored-by\s*:[^\n]*\b("
            r"claude|codex|cursor|antigravity|gemini|gpt|openai|anthropic|"
            r"copilot|grok|bot|ai|noreply@anthropic\.com"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "Generated-with/by AI attribution",
        re.compile(
            r"\b(?:generated|authored|written|created)\s+(?:with|by)\b[^\n]{0,80}\b("
            r"claude|codex|cursor|antigravity|gemini|gpt|openai|anthropic|copilot|grok|ai"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "AI session link trailer",
        re.compile(r"\b(?:claude|codex|cursor|antigravity|ai)-session\s*:", re.IGNORECASE),
    ),
    (
        "Robot emoji signature",
        re.compile(r"\U0001F916"),
    ),
)

ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

GIT_VALUE_FLAGS = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--super-prefix",
    "--config-env",
}

PUBLISH_COMMANDS = {
    ("npm", "publish"),
    ("pnpm", "publish"),
    ("yarn", "publish"),
    ("cargo", "publish"),
    ("uv", "publish"),
    ("poetry", "publish"),
    ("twine", "upload"),
}

GH_TEXT_SCOPES = {
    ("pr", "create"),
    ("pr", "edit"),
    ("pr", "comment"),
    ("pr", "review"),
    ("issue", "create"),
    ("issue", "edit"),
    ("issue", "comment"),
    ("release", "create"),
    ("release", "edit"),
}

GIT_MESSAGE_FILE_FLAGS = ("--file",)
GH_MESSAGE_FILE_FLAGS = ("--body-file", "--notes-file")
MAX_MESSAGE_FILE_BYTES = 1_000_000

MCP_TEXT_TOOL_TOKENS = (
    "pull_request",
    "create_issue",
    "issue_comment",
    "issue_write",
    "comment_on_issue",
    "pending_review",
    "create_release",
    "git_commit",
)
# These tools also carry file contents, so only their commit message is checked.
MCP_COMMIT_MESSAGE_TOOL_TOKENS = ("push_files", "create_or_update_file")


def load_guard_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_GUARD_CONFIG)
    path = os.path.expanduser(os.environ.get("AGENT_GUARD_POLICY") or DEFAULT_POLICY_PATH)
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict):
            section = raw.get("guard") if isinstance(raw.get("guard"), dict) else raw
            for key in DEFAULT_GUARD_CONFIG:
                if key in section:
                    cfg[key] = section[key]
    except (OSError, ValueError):
        pass
    return cfg


def split_shell_segments(command: str) -> list[str]:
    """Split a shell command on unquoted &&, ||, ;, |, or newline boundaries."""
    segments: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(command)
    while i < n:
        ch = command[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\" and not in_single:
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue
        if not in_single and not in_double:
            if command[i : i + 2] in ("&&", "||"):
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                i += 2
                continue
            if ch in (";", "|", "\n"):
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    seg = "".join(buf).strip()
    if seg:
        segments.append(seg)
    return segments


def tokenize_segment(segment: str) -> list[str]:
    try:
        tokens = shlex.split(segment, posix=True)
    except ValueError:
        tokens = segment.split()
    return tokens


def strip_command_wrappers(tokens: list[str]) -> list[str]:
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        if tok in ("command", "builtin", "nohup", "time"):
            i += 1
            continue
        if tok == "env":
            i += 1
            while i < len(tokens) and (tokens[i].startswith("-") or ENV_ASSIGN_RE.match(tokens[i])):
                i += 1
            continue
        if tok == "sudo":
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                if tokens[i] in ("-u", "-g", "-p", "-C", "-T") and i + 1 < len(tokens):
                    i += 2
                else:
                    i += 1
            continue
        break
    return tokens[i:]


def find_attribution(text: str) -> str | None:
    for label, pattern in ATTRIBUTION_PATTERNS:
        m = pattern.search(text)
        if m:
            snippet = m.group(0).strip().replace("\n", " ")[:80]
            return f"{label} ({snippet!r})"
    return None


def git_subcommand(tokens: list[str]) -> tuple[str | None, list[str]]:
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok in GIT_VALUE_FLAGS:
            i += 2
            continue
        if tok.startswith("--git-dir=") or tok.startswith("--work-tree=") or tok.startswith("-C"):
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        return tok, tokens[i + 1 :]
    return None, []


def message_file_paths(args: list[str], long_flags: tuple[str, ...]) -> list[str]:
    """Return the files that `-F` or one of long_flags names in args."""
    paths: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "-F" or arg in long_flags:
            if i + 1 < len(args):
                paths.append(args[i + 1])
            i += 2
            continue
        if arg.startswith("-F") and not arg.startswith("--"):
            paths.append(arg[2:])
        for flag in long_flags:
            if arg.startswith(flag + "="):
                paths.append(arg[len(flag) + 1 :])
        i += 1
    return paths


def read_message_files(paths: list[str], base_dirs: list[str]) -> str:
    """Return the text of the message files that exist and are small enough to read."""
    chunks: list[str] = []
    for raw in paths:
        if raw in ("", "-"):
            continue
        path = os.path.expanduser(raw)
        candidates = [path] if os.path.isabs(path) else [os.path.join(b, path) for b in base_dirs]
        for candidate in candidates:
            try:
                if os.path.getsize(candidate) > MAX_MESSAGE_FILE_BYTES:
                    continue
                with open(candidate, encoding="utf-8", errors="replace") as fh:
                    chunks.append(fh.read())
                break
            except OSError:
                continue
    return "\n".join(chunks)


def git_work_dirs(tokens: list[str]) -> list[str]:
    return [tokens[i + 1] for i in range(1, len(tokens) - 1) if tokens[i] == "-C"]


def check_shell_segment(
    segment: str,
    full_command: str,
    cfg: dict[str, Any],
    cwd: str | None = None,
) -> str | None:
    tokens = strip_command_wrappers(tokenize_segment(segment))
    if not tokens:
        return None
    exe = os.path.basename(tokens[0])
    base_dirs = [d for d in (cwd, os.getcwd()) if d]

    # 1. Git checks
    if exe == "git":
        sub, args = git_subcommand(tokens)
        if sub in ("commit", "tag") and cfg.get("block_ai_attribution"):
            files = message_file_paths(args, GIT_MESSAGE_FILE_FLAGS)
            dirs = [os.path.join(b, d) for d in git_work_dirs(tokens) for b in base_dirs]
            hit = find_attribution(full_command + "\n" + read_message_files(files, dirs + base_dirs))
            if hit:
                return (
                    f"agent-guard: blocked AI attribution in `git {sub}`: {hit}. "
                    "Remove all AI attribution lines and retry."
                )
        if sub == "push" and cfg.get("block_destructive_git"):
            if os.environ.get("AGENT_GUARD_ALLOW_FORCE") != "1":
                for arg in args:
                    if arg in ("-f", "--force", "--mirror"):
                        return (
                            f"agent-guard: blocked `git push {arg}`. "
                            "Ask the user for explicit authorization before force-pushing "
                            "(or set AGENT_GUARD_ALLOW_FORCE=1 after approval)."
                        )
        if sub == "reset" and cfg.get("block_destructive_git"):
            if os.environ.get("AGENT_GUARD_ALLOW_FORCE") != "1":
                if "--hard" in args:
                    return (
                        "agent-guard: blocked `git reset --hard`. "
                        "Inspect `git status` and ask the user before discarding work."
                    )

    # 2. GitHub CLI checks
    if exe == "gh" and len(tokens) >= 3:
        scope = (tokens[1], tokens[2])
        args = tokens[3:]
        if scope == ("pr", "merge") and cfg.get("block_merge_bypass"):
            for arg in args:
                if arg in ("--admin", "--bypass-checks"):
                    return (
                        f"agent-guard: blocked `gh pr merge {arg}`. "
                        "Never bypass required checks or branch protection."
                    )
        if scope in GH_TEXT_SCOPES and cfg.get("block_ai_attribution"):
            files = message_file_paths(args, GH_MESSAGE_FILE_FLAGS)
            hit = find_attribution(full_command + "\n" + read_message_files(files, base_dirs))
            if hit:
                return (
                    f"agent-guard: blocked AI attribution in `gh {scope[0]} {scope[1]}`: {hit}. "
                    "Remove all AI attribution lines and retry."
                )

    # 3. Publish checks
    if cfg.get("block_publish") and len(tokens) >= 2:
        if os.environ.get("AGENT_GUARD_ALLOW_PUBLISH") != "1":
            pair = (exe, tokens[1])
            if pair in PUBLISH_COMMANDS:
                return (
                    f"agent-guard: blocked `{exe} {tokens[1]}`. "
                    "Ask the user for explicit authorization before publishing packages "
                    "(or set AGENT_GUARD_ALLOW_PUBLISH=1 after approval)."
                )

    # 4. CLI model/effort/service_tier checks for claude and codex
    if exe in ("claude", "codex"):
        reason = check_cli_model_flags(exe, tokens[1:], cfg)
        if reason:
            return reason

    return None


def _check_model_value(model: str, cfg: dict[str, Any]) -> str | None:
    banned = [str(m).lower() for m in (cfg.get("banned_models") or []) if m]
    low = model.lower()
    for b in banned:
        if b in low:
            return (
                f"agent-guard: blocked disallowed model {model!r} (matches banned pattern {b!r}). "
                "Use an allowed tier model instead."
            )
    return None


def _check_effort_value(effort: str, cfg: dict[str, Any]) -> str | None:
    banned = {str(e).lower() for e in (cfg.get("banned_efforts") or []) if e}
    low = effort.strip().lower()
    if low in banned:
        return (
            f"agent-guard: blocked disallowed reasoning effort {effort!r}. "
            "Use effort in [medium, high, xhigh]."
        )
    return None


def _check_service_tier(tier: str, cfg: dict[str, Any]) -> str | None:
    required = str(cfg.get("codex_required_service_tier") or "").strip().lower()
    if not required:
        return None
    low = tier.strip().strip('"').strip("'").lower()
    if low and low != required:
        return (
            f"agent-guard: blocked Codex service_tier={tier!r}. "
            f"Use service_tier={required!r} unless the user explicitly asked for another tier."
        )
    return None


def check_cli_model_flags(exe: str, args: list[str], cfg: dict[str, Any]) -> str | None:
    i = 0
    while i < len(args):
        tok = args[i]
        val: str | None = None
        if tok in ("--model", "-m") and i + 1 < len(args):
            val = args[i + 1]
            reason = _check_model_value(val, cfg)
            if reason:
                return reason
            i += 2
            continue
        if tok.startswith("--model="):
            reason = _check_model_value(tok.split("=", 1)[1], cfg)
            if reason:
                return reason
        if tok == "--effort" and i + 1 < len(args):
            reason = _check_effort_value(args[i + 1], cfg)
            if reason:
                return reason
            i += 2
            continue
        if tok.startswith("--effort="):
            reason = _check_effort_value(tok.split("=", 1)[1], cfg)
            if reason:
                return reason
        if exe == "codex" and tok in ("-c", "--config") and i + 1 < len(args):
            kv = args[i + 1]
            reason = _check_codex_kv(kv, cfg)
            if reason:
                return reason
            i += 2
            continue
        if exe == "codex" and tok.startswith("--config="):
            reason = _check_codex_kv(tok.split("=", 1)[1], cfg)
            if reason:
                return reason
        i += 1
    return None


def _check_codex_kv(kv: str, cfg: dict[str, Any]) -> str | None:
    if "=" not in kv:
        return None
    k, v = kv.split("=", 1)
    k = k.strip().lower()
    v = v.strip().strip('"').strip("'")
    if k == "service_tier":
        return _check_service_tier(v, cfg)
    if k in ("model_reasoning_effort", "default_subagent_reasoning_effort"):
        return _check_effort_value(v, cfg)
    return None


def _iter_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_iter_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_iter_strings(item))
    return out


def check_delegation_input(tool_input: dict[str, Any], cfg: dict[str, Any]) -> str | None:
    candidates: list[dict[str, Any]] = [tool_input]
    target = tool_input.get("target")
    if isinstance(target, dict):
        candidates.append(target)
        opts = target.get("options")
        if isinstance(opts, dict):
            candidates.append(opts)
    opts_top = tool_input.get("options")
    if isinstance(opts_top, dict):
        candidates.append(opts_top)

    for obj in candidates:
        for mk in ("model", "Model"):
            mv = obj.get(mk)
            if isinstance(mv, str) and mv.strip():
                reason = _check_model_value(mv, cfg)
                if reason:
                    return reason
        for ek in ("effort", "reasoning_effort", "reasoningEffort", "effortLevel"):
            ev = obj.get(ek)
            if isinstance(ev, str) and ev.strip():
                reason = _check_effort_value(ev, cfg)
                if reason:
                    return reason
        for sk in ("serviceTier", "service_tier"):
            sv = obj.get(sk)
            if isinstance(sv, str) and sv.strip():
                reason = _check_service_tier(sv, cfg)
                if reason:
                    return reason
    return None


def is_antigravity_payload(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("toolCall"), dict)


def evaluate(payload: dict[str, Any], cfg: dict[str, Any] | None = None) -> str | None:
    """Return a denial reason string, or None to allow the tool call."""
    if os.environ.get("AGENT_GUARD_DISABLE") == "1":
        return None
    if not isinstance(payload, dict):
        return None
    cfg = load_guard_config() if cfg is None else cfg
    if is_antigravity_payload(payload):
        tool_call = payload["toolCall"]
        payload = {
            "tool_name": tool_call.get("name"),
            "tool_input": tool_call.get("args"),
            "cwd": payload.get("cwd"),
        }
    tool_name = str(payload.get("tool_name") or "").strip()
    tool_input = payload.get("tool_input")
    if not tool_name or not isinstance(tool_input, dict):
        return None

    low_tool = tool_name.lower()

    # Shell tools
    if low_tool in SHELL_TOOLS:
        cmd = (
            tool_input.get("command")
            or tool_input.get("cmd")
            or tool_input.get("CommandLine")
            or ""
        )
        if not isinstance(cmd, str) or not cmd.strip():
            return None
        cwd = payload.get("cwd")
        for seg in split_shell_segments(cmd):
            reason = check_shell_segment(seg, cmd, cfg, cwd if isinstance(cwd, str) else None)
            if reason:
                return reason
        return None

    # MCP / native PR, issue, release, or commit tools
    if cfg.get("block_ai_attribution"):
        if any(tok in low_tool for tok in MCP_COMMIT_MESSAGE_TOOL_TOKENS):
            checked: Any = tool_input.get("message")
        elif any(tok in low_tool for tok in MCP_TEXT_TOOL_TOKENS):
            checked = tool_input
        else:
            checked = None
        for text in _iter_strings(checked):
            hit = find_attribution(text)
            if hit:
                return (
                    f"agent-guard: blocked AI attribution in `{tool_name}`: {hit}. "
                    "Remove all AI attribution lines and retry."
                )

    # Subagent / delegation tools
    if low_tool in ("agent", "task", "spawn_agent", "invoke_subagent") or any(
        tok in low_tool for tok in ("delegate_task", "swarm")
    ):
        return check_delegation_input(tool_input, cfg)

    return None


def format_deny(reason: str) -> str:
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        },
        ensure_ascii=False,
    )


def main(argv: list[str] | None = None, stdin: Any = None) -> int:
    argv = sys.argv if argv is None else argv
    stdin = sys.stdin if stdin is None else stdin
    use_exit2 = "--exit-code-2" in argv
    try:
        payload = json.load(stdin)
    except ValueError:
        return 0
    if is_antigravity_payload(payload):
        # Antigravity treats `{}`, a non-zero exit, and invalid JSON as a denial.
        # Only exit 0 with empty stdout lets the tool call go ahead.
        try:
            reason = evaluate(payload)
        except Exception:
            reason = None
        if reason:
            print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
        return 0
    reason = evaluate(payload)
    if not reason:
        return 0
    if use_exit2:
        print(reason, file=sys.stderr)
        return 2
    print(format_deny(reason))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
