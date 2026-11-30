#!/usr/bin/env python3
"""Continue a Claude Code, Codex, or Antigravity CLI session here.

Usage:
  cresume [--agent claude|codex|agy|auto] [TITLE | SESSION_ID] [--print] [cli options...]

TITLE is the session title (partial match, case-insensitive).
SESSION_ID is a Claude, Codex, or Antigravity session UUID.
With no TITLE or ID, cresume detects the current harness from:
  $CLAUDE_CODE_SESSION_ID, $CODEX_THREAD_ID / $CODEX_SESSION_ID,
  or $ANTIGRAVITY_CONVERSATION_ID.
--agent   Limit lookup to one harness (claude, codex, agy, or auto; default: auto).
--print   Print the resume command without running it.
Other options go to the underlying CLI (claude, codex resume, or agy).
"""
from datetime import datetime
import glob
import json
import os
import re
import shlex
import sqlite3
import sys
import time
from typing import NoReturn
from urllib.parse import unquote, urlparse

CLAUDE_PROJECTS = os.path.expanduser("~/.claude/projects")
CLAUDE_REGISTRY = os.path.expanduser("~/.claude/sessions")
CLAUDE_APP_STORE = os.path.expanduser("~/Library/Application Support/Claude/claude-code-sessions")

CODEX_HOME = os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")
CODEX_SESSIONS = os.path.join(CODEX_HOME, "sessions")
CODEX_INDEX = os.path.join(CODEX_HOME, "session_index.jsonl")

GEMINI_DEFAULT = os.path.expanduser("~/.gemini")
AGY_CLI_DB = os.path.join(GEMINI_DEFAULT, "antigravity-cli", "conversation_summaries.db")
AGY_APP_DB = os.path.join(GEMINI_DEFAULT, "antigravity", "conversation_summaries.db")

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
CWD_FIELD = re.compile(r'"cwd":"((?:[^"\\]|\\.)*)"')


def die(msg: str, code: int = 1) -> NoReturn:
    print(f"cresume: {msg}", file=sys.stderr)
    sys.exit(code)


def parse_iso_ts(value) -> float:
    if isinstance(value, (int, float)):
        return float(value) / 1000.0 if value > 1e12 else float(value)
    if not value or not isinstance(value, str):
        return 0.0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def first_line(text) -> str:
    if not text:
        return ""
    lines = str(text).splitlines()
    return lines[0].strip() if lines else ""


def encode_claude_cwd(path: str) -> str:
    """Folder name that Claude Code uses under ~/.claude/projects for path."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


# --- Claude ---

def claude_app_sessions():
    for path in glob.glob(os.path.join(CLAUDE_APP_STORE, "*", "*", "local_*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if d.get("cliSessionId"):
            yield {
                "agent": "claude",
                "id": d["cliSessionId"],
                "title": d.get("title") or "",
                "cwds": [c for c in (d.get("cwd"), d.get("originCwd")) if c],
                "archived": bool(d.get("isArchived")),
                "time": (d.get("lastActivityAt") or 0) / 1000.0,
            }


def claude_transcript_cwds(path: str):
    cwds = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = CWD_FIELD.search(line)
            if m:
                cwd = json.loads('"' + m.group(1) + '"')
                if cwd not in cwds:
                    cwds.append(cwd)
                if encode_claude_cwd(cwd) == os.path.basename(os.path.dirname(path)):
                    break
    return cwds


def claude_status(session_id: str):
    statuses = []
    for path in glob.glob(os.path.join(CLAUDE_REGISTRY, "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if str(d.get("sessionId") or "").lower() != session_id.lower():
                continue
            os.kill(d["pid"], 0)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        statuses.append(d.get("status") or "idle")
    return next((st for st in statuses if st != "idle"), "idle" if statuses else None)


def find_claude(query: str):
    sessions = list(claude_app_sessions())
    if UUID.match(query):
        q = query.lower()
        found = [s for s in sessions if s["id"].lower() == q]
        if found:
            return found
        if glob.glob(os.path.join(CLAUDE_PROJECTS, "*", q + ".jsonl")):
            return [{"agent": "claude", "id": q, "title": "", "cwds": [], "archived": False, "time": 0.0}]
        return []
    q = query.casefold()
    found = [s for s in sessions if q in s["title"].casefold()]
    return [s for s in found if s["title"].casefold() == q] or found


def resolve_claude(s, rest):
    name = s["title"] or s["id"]
    transcripts = [t for t in glob.glob(os.path.join(CLAUDE_PROJECTS, "*", s["id"] + ".jsonl")) if os.path.isfile(t)]
    if not transcripts:
        die(f'no Claude transcript for "{name}" ({s["id"]})')
    transcripts.sort(key=os.path.getmtime, reverse=True)
    folder = os.path.basename(os.path.dirname(transcripts[0]))
    cwds = s["cwds"] or claude_transcript_cwds(transcripts[0])
    cwd = next((c for c in cwds if encode_claude_cwd(c) == folder), cwds[0] if cwds else None)
    if not cwd or not os.path.isdir(cwd):
        die(f'the folder of "{name}" does not exist any more: {cwd}')
    cmd = ["claude", "--resume", s["id"], *rest]
    return name, cwd, cmd


# --- Codex ---

def codex_state_dbs():
    dbs = glob.glob(os.path.join(CODEX_HOME, "state_*.sqlite"))
    dbs.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return dbs


def codex_index_names():
    names = {}
    if not os.path.isfile(CODEX_INDEX):
        return names
    try:
        with open(CODEX_INDEX, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                sid = d.get("id")
                if sid:
                    names[sid] = (d.get("thread_name") or "", parse_iso_ts(d.get("updated_at")))
    except OSError:
        pass
    return names


def codex_sessions():
    by_id = {}
    index_names = codex_index_names()
    for db in codex_state_dbs():
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            rows = con.execute(
                "SELECT id, COALESCE(NULLIF(name, ''), title), cwd, rollout_path, updated_at, archived "
                "FROM threads"
            ).fetchall()
            con.close()
        except sqlite3.Error:
            continue
        for sid, title, cwd, rollout_path, updated_at, archived in rows:
            idx_title, idx_ts = index_names.get(sid, ("", 0.0))
            alt = first_line(title)
            best_title = idx_title or alt
            by_id[sid] = {
                "agent": "codex",
                "id": sid,
                "title": best_title,
                "alt_title": alt,
                "cwds": [cwd] if cwd else [],
                "rollout": rollout_path or "",
                "archived": bool(archived),
                "time": max(parse_iso_ts(updated_at), idx_ts),
            }
        break
    for sid, (idx_title, idx_ts) in index_names.items():
        if sid not in by_id:
            by_id[sid] = {
                "agent": "codex",
                "id": sid,
                "title": idx_title,
                "alt_title": "",
                "cwds": [],
                "rollout": "",
                "archived": False,
                "time": idx_ts,
            }
    return list(by_id.values())


def codex_rollout_for(sid: str):
    matches = glob.glob(os.path.join(CODEX_SESSIONS, "*", "*", "*", f"rollout-*{sid}.jsonl"))
    return matches[0] if matches else None


def codex_rollout_cwd(path: str):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            first = f.readline()
        d = json.loads(first)
        return (d.get("payload") or {}).get("cwd")
    except (OSError, ValueError, AttributeError):
        return None


def find_codex(query: str):
    sessions = codex_sessions()
    if UUID.match(query):
        q = query.lower()
        found = [s for s in sessions if s["id"].lower() == q]
        if found:
            return found
        rollout = codex_rollout_for(query)
        if rollout:
            cwd = codex_rollout_cwd(rollout)
            return [{
                "agent": "codex",
                "id": query,
                "title": "",
                "alt_title": "",
                "cwds": [cwd] if cwd else [],
                "rollout": rollout,
                "archived": False,
                "time": os.path.getmtime(rollout),
            }]
        return []
    q = query.casefold()
    found = [
        s for s in sessions
        if q in s["title"].casefold() or q in s.get("alt_title", "").casefold()
    ]
    exact = [
        s for s in found
        if s["title"].casefold() == q or s.get("alt_title", "").casefold() == q
    ]
    return exact or found


def has_service_tier_override(args) -> bool:
    for i, a in enumerate(args):
        if "service_tier" in a:
            return True
        if a in ("-c", "--config") and i + 1 < len(args) and "service_tier" in args[i + 1]:
            return True
    return False


def resolve_codex(s, rest):
    name = s["title"] or s["id"]
    rollout = s.get("rollout") or codex_rollout_for(s["id"])
    cwd = s["cwds"][0] if s["cwds"] else (codex_rollout_cwd(rollout) if rollout else None)
    if not cwd or not os.path.isdir(cwd):
        die(f'the folder of Codex session "{name}" does not exist any more: {cwd}')
    tier = [] if has_service_tier_override(rest) else ["-c", 'service_tier="default"']
    cmd = ["codex", "resume", *tier, s["id"], *rest]
    return name, cwd, cmd


# --- Antigravity ---

def parse_workspace_uris(raw: str):
    if not raw:
        return []
    try:
        uris = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(uris, list):
        return []
    cwds = []
    for u in uris:
        if isinstance(u, str) and u.startswith("file://"):
            try:
                p = unquote(urlparse(u).path)
            except ValueError:
                continue
            if p and p not in cwds:
                cwds.append(p)
    return cwds


def read_agy_db(db_path: str, resumable: bool):
    if not db_path or not os.path.isfile(db_path):
        return []
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        rows = con.execute(
            "SELECT conversation_id, title, preview, workspace_uris, last_modified_time, status, app_data_dir "
            "FROM conversation_summaries"
        ).fetchall()
        con.close()
    except sqlite3.Error:
        return []
    out = []
    for cid, title, preview, uris, mtime, status, app_data_dir in rows:
        out.append({
            "agent": "agy",
            "id": cid,
            "title": first_line(title or preview),
            "cwds": parse_workspace_uris(uris),
            "archived": False,
            "time": parse_iso_ts(mtime),
            "status": status or "",
            "app_data_dir": app_data_dir or "",
            "db_path": db_path,
            "resumable": resumable,
        })
    return out


def agy_extra_non_cli_dbs():
    dbs = [AGY_APP_DB]
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR")
    if env_dir:
        cand = os.path.join(env_dir, "conversation_summaries.db")
        if os.path.realpath(cand) not in (os.path.realpath(AGY_CLI_DB), os.path.realpath(AGY_APP_DB)):
            dbs.insert(0, cand)
    for p in glob.glob(os.path.expanduser("~/.t3/userdata/providers/antigravity/*/antigravity-acp/conversation_summaries.db")):
        if p not in dbs:
            dbs.append(p)
    return dbs


def agy_status(db_path: str, cid: str):
    if not db_path or not os.path.isfile(db_path):
        return None
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        row = con.execute(
            "SELECT status FROM conversation_summaries WHERE conversation_id = ?", (cid,)
        ).fetchone()
        con.close()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def find_agy(query: str, include_non_cli: bool = False):
    sessions = read_agy_db(AGY_CLI_DB, resumable=True)
    if include_non_cli:
        seen = {s["id"] for s in sessions}
        for db in agy_extra_non_cli_dbs():
            for s in read_agy_db(db, resumable=False):
                # CLI rows come first, so a duplicate keeps the resumable one.
                if s["id"] not in seen:
                    seen.add(s["id"])
                    sessions.append(s)
    if UUID.match(query):
        q = query.lower()
        return [s for s in sessions if s["id"].lower() == q]
    q = query.casefold()
    found = [s for s in sessions if q in s["title"].casefold()]
    return [s for s in found if s["title"].casefold() == q] or found


def resolve_agy(s, rest):
    name = s["title"] or s["id"]
    if not s.get("resumable", True):
        store = s.get("app_data_dir") or os.path.basename(os.path.dirname(s.get("db_path", "")))
        die(
            f'Antigravity session "{name}" ({s["id"]}) lives in "{store}", not "antigravity-cli". '
            'Interactive `agy --resume` only reads ~/.gemini/antigravity-cli and cannot attach directly '
            f'to {store} sessions.'
        )
    if s["cwds"]:
        cwd = next((c for c in s["cwds"] if os.path.isdir(c)), None)
        if not cwd and any(os.path.exists(c) for c in s["cwds"]):
            cwd = os.path.expanduser("~")
        if not cwd:
            die(f'the folder of Antigravity session "{name}" does not exist any more: {", ".join(s["cwds"])}')
    else:
        cwd = os.path.expanduser("~")
    cmd = ["agy", "--resume", s["id"], *rest]
    return name, cwd, cmd


# --- Main ---

def detect_current(agent: str = "auto"):
    for name, var in (("claude", "CLAUDE_CODE_SESSION_ID"), ("codex", "CODEX_THREAD_ID"),
                      ("codex", "CODEX_SESSION_ID"), ("agy", "ANTIGRAVITY_CONVERSATION_ID")):
        if agent in ("auto", name) and os.environ.get(var):
            return name, os.environ[var]
    return None, None


def parse_args(argv):
    show = False
    agent = "auto"
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--print":
            show = True
            i += 1
        elif a == "--agent":
            if i + 1 >= len(argv):
                die("--agent needs a value (claude, codex, agy, or auto)")
            agent = argv[i + 1].lower()
            i += 2
        elif a.startswith("--agent="):
            agent = a.split("=", 1)[1].lower()
            i += 1
        else:
            rest.append(a)
            i += 1
    if agent == "antigravity":
        agent = "agy"
    if agent not in ("auto", "claude", "codex", "agy"):
        die(f'unknown --agent "{agent}" (expected claude, codex, agy, or auto)')
    return agent, show, rest


def main(argv):
    if argv and argv[0] in ("-h", "--help"):
        print((__doc__ or "").strip())
        return

    agent, show, rest = parse_args(argv)
    query = rest.pop(0) if rest and not rest[0].startswith("-") else None
    if not query:
        detected_agent, query = detect_current(agent)
        if not query:
            die('give a session title or ID, for example: cresume "Context bloat"')
        if agent == "auto":
            agent = detected_agent

    if agent == "claude":
        matches = find_claude(query)
    elif agent == "codex":
        matches = find_codex(query)
    elif agent == "agy":
        matches = find_agy(query, include_non_cli=True)
    else:
        matches = find_claude(query) + find_codex(query) + find_agy(query, include_non_cli=False)
        if not matches:
            matches = find_agy(query, include_non_cli=True)

    if not matches:
        scope = "any supported harness (claude, codex, agy)" if agent == "auto" else agent
        die(f'no session in {scope} matches "{query}"')

    if len(matches) > 1:
        matches.sort(key=lambda s: s["time"], reverse=True)
        rows = [
            f'  {time.strftime("%m-%d %H:%M", time.localtime(s["time"]))}  [{s["agent"]}]  {s["id"]}  {s["title"]}'
            + ("  (archived)" if s["archived"] else "")
            for s in matches[:15]
        ]
        die("more than one session matches. Run cresume again with --agent and one ID:\n" + "\n".join(rows), 2)

    s = matches[0]
    if s["agent"] == "claude":
        name, cwd, cmd = resolve_claude(s, rest)
    elif s["agent"] == "codex":
        name, cwd, cmd = resolve_codex(s, rest)
    else:
        name, cwd, cmd = resolve_agy(s, rest)

    if show:
        print(f"cd {shlex.quote(cwd)} && {shlex.join(cmd)}")
        return

    if s["agent"] == "claude":
        status = claude_status(s["id"])
        if status not in (None, "idle") and "--fork-session" not in rest:
            print(f'"{name}" is busy in another window. Waiting until it stops (Ctrl-C cancels)...', file=sys.stderr)
            while status not in (None, "idle"):
                time.sleep(1)
                status = claude_status(s["id"])
        if status:
            print(f'Note: "{name}" is still open in another window. Do not type in both places at the same time.',
                  file=sys.stderr)
    elif s["agent"] == "agy":
        status = agy_status(s["db_path"], s["id"])
        if status == "CASCADE_RUN_STATUS_RUNNING":
            print(f'"{name}" is running in another window. Waiting until it stops (Ctrl-C cancels)...', file=sys.stderr)
            while status == "CASCADE_RUN_STATUS_RUNNING":
                time.sleep(1)
                status = agy_status(s["db_path"], s["id"])

    print(f'Continuing [{s["agent"]}] "{name}" in {cwd}', file=sys.stderr)
    try:
        os.chdir(cwd)
        os.execvp(cmd[0], cmd)
    except OSError as e:
        die(f"cannot run {cmd[0]}: {e}")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        sys.exit(130)
