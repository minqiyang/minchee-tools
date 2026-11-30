"""Unit tests for cresume.py.

Run from this folder:
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest test_cresume.py

Every test runs against fixtures in a temporary folder. The module path
constants and the session environment variables are patched, so the tests
never read the real session stores and never start a real CLI.
"""
import contextlib
import io
import json
import os
import shlex
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import cresume

SESSION_ENV = (
    "CLAUDE_CODE_SESSION_ID",
    "CODEX_THREAD_ID",
    "CODEX_SESSION_ID",
    "ANTIGRAVITY_CONVERSATION_ID",
    "ANTIGRAVITY_APP_DATA_DIR",
)

CLAUDE_ID = "11111111-1111-4111-8111-111111111111"
CLAUDE_ID_2 = "22222222-2222-4222-8222-222222222222"
CODEX_ID = "33333333-3333-4333-8333-333333333333"
CODEX_ID_2 = "44444444-4444-4444-8444-444444444444"
AGY_ID = "55555555-5555-4555-8555-555555555555"
AGY_ID_2 = "66666666-6666-4666-8666-666666666666"
# Has letters, so .upper() changes it (the IDs above are all digits).
HEX_ID = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"

AGY_COLUMNS = ("conversation_id", "title", "preview", "workspace_uris",
               "last_modified_time", "status", "app_data_dir")


def compact(obj) -> str:
    # Claude and Codex write compact JSON; CWD_FIELD needs "cwd":"..." with no space.
    return json.dumps(obj, separators=(",", ":"))


class _Blocked(Exception):
    pass


def _blocked(*args, **kwargs):
    raise _Blocked(f"blocked call: {args!r}")


class CresumeTestCase(unittest.TestCase):
    """Patches every store path, the environment, and process control."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        self.home = self.root / "home"
        self.home.mkdir()

        self.claude_projects = self.home / ".claude" / "projects"
        self.claude_registry = self.home / ".claude" / "sessions"
        self.claude_app = self.home / "Library" / "Application Support" / "Claude" / "claude-code-sessions"
        self.codex_home = self.home / ".codex"
        self.codex_sessions = self.codex_home / "sessions"
        self.codex_index = self.codex_home / "session_index.jsonl"
        self.agy_cli_db = self.home / ".gemini" / "antigravity-cli" / "conversation_summaries.db"
        self.agy_app_db = self.home / ".gemini" / "antigravity" / "conversation_summaries.db"
        for d in (self.claude_projects, self.claude_registry, self.claude_app, self.codex_sessions):
            d.mkdir(parents=True)

        constants = {
            "CLAUDE_PROJECTS": self.claude_projects,
            "CLAUDE_REGISTRY": self.claude_registry,
            "CLAUDE_APP_STORE": self.claude_app,
            "CODEX_HOME": self.codex_home,
            "CODEX_SESSIONS": self.codex_sessions,
            "CODEX_INDEX": self.codex_index,
            "AGY_CLI_DB": self.agy_cli_db,
            "AGY_APP_DB": self.agy_app_db,
        }
        for name, value in constants.items():
            p = mock.patch.object(cresume, name, str(value))
            p.start()
            self.addCleanup(p.stop)

        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        for key in SESSION_ENV:
            os.environ.pop(key, None)

        # A main() call without --print must fail here, never launch a CLI.
        for name in ("execvp", "chdir"):
            p = mock.patch.object(cresume.os, name, side_effect=_blocked)
            p.start()
            self.addCleanup(p.stop)

        self.stderr = io.StringIO()
        redirect = contextlib.redirect_stderr(self.stderr)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    # --- fixture helpers ---

    def mkdir(self, name: str) -> str:
        d = self.root / "work" / name
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    def add_claude_app(self, sid, title, cwd=None, origin_cwd=None, last=1_700_000_000_000,
                       archived=False, group="g1"):
        folder = self.claude_app / group / "inner"
        folder.mkdir(parents=True, exist_ok=True)
        data = {
            "cliSessionId": sid,
            "title": title,
            "cwd": cwd,
            "originCwd": origin_cwd,
            "lastActivityAt": last,
            "isArchived": archived,
        }
        (folder / f"local_{sid}.json").write_text(json.dumps(data), encoding="utf-8")

    def add_claude_transcript(self, sid, folder_cwd, line_cwds):
        folder = self.claude_projects / cresume.encode_claude_cwd(folder_cwd)
        folder.mkdir(parents=True, exist_ok=True)
        lines = [compact({"type": "user", "sessionId": sid, "cwd": c}) for c in line_cwds]
        (folder / f"{sid}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def codex_db(self, rows, name="state_5.sqlite"):
        self.codex_home.mkdir(parents=True, exist_ok=True)
        path = self.codex_home / name
        con = sqlite3.connect(str(path))
        con.execute(
            "CREATE TABLE threads (id TEXT PRIMARY KEY, name TEXT, title TEXT, cwd TEXT, "
            "rollout_path TEXT, updated_at TEXT, archived INTEGER)"
        )
        con.executemany(
            "INSERT INTO threads VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(r["id"], r.get("name", ""), r.get("title", ""), r.get("cwd", ""),
              r.get("rollout_path", ""), r.get("updated_at", "2026-11-01T10:00:00Z"),
              r.get("archived", 0)) for r in rows],
        )
        con.commit()
        con.close()
        return path

    def codex_index_lines(self, entries):
        self.codex_home.mkdir(parents=True, exist_ok=True)
        self.codex_index.write_text(
            "".join(compact(e) + "\n" for e in entries), encoding="utf-8")

    def codex_rollout(self, sid, cwd):
        folder = self.codex_sessions / "2026" / "11" / "30"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"rollout-2026-11-30T10-00-00-{sid}.jsonl"
        path.write_text(
            compact({"type": "session_meta", "payload": {"id": sid, "cwd": cwd}}) + "\n"
            + compact({"type": "event_msg", "payload": {}}) + "\n",
            encoding="utf-8")
        return str(path)

    def agy_db(self, path, rows):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(path))
        con.execute(
            "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, title TEXT, "
            "preview TEXT, workspace_uris TEXT, last_modified_time TEXT, status TEXT, app_data_dir TEXT)"
        )
        con.executemany(
            f"INSERT INTO conversation_summaries ({', '.join(AGY_COLUMNS)}) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(r["id"], r.get("title", ""), r.get("preview", ""),
              json.dumps(["file://" + c for c in r.get("cwds", [])]),
              r.get("mtime", "2026-11-01T10:00:00Z"), r.get("status", "CASCADE_RUN_STATUS_IDLE"),
              r.get("app_data_dir", "")) for r in rows],
        )
        con.commit()
        con.close()
        return str(path)

    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cresume.main(argv)
        return out.getvalue().strip()

    def assert_exits(self, fn, *args, code=1, **kwargs):
        with self.assertRaises(SystemExit) as cm:
            fn(*args, **kwargs)
        self.assertEqual(cm.exception.code, code)
        return self.stderr.getvalue()


# --- 1. parse_args ---

class ParseArgsTest(CresumeTestCase):
    def test_print_anywhere(self):
        self.assertEqual(cresume.parse_args(["--print", "Title"]), ("auto", True, ["Title"]))
        self.assertEqual(cresume.parse_args(["Title", "--print"]), ("auto", True, ["Title"]))
        self.assertEqual(cresume.parse_args(["Title", "--model", "x", "--print"]),
                         ("auto", True, ["Title", "--model", "x"]))

    def test_no_print(self):
        self.assertEqual(cresume.parse_args(["Title"]), ("auto", False, ["Title"]))

    def test_agent_separate_value(self):
        self.assertEqual(cresume.parse_args(["--agent", "Codex", "Title"]), ("codex", False, ["Title"]))

    def test_agent_equals_value(self):
        self.assertEqual(cresume.parse_args(["Title", "--agent=CLAUDE"]), ("claude", False, ["Title"]))

    def test_antigravity_alias(self):
        self.assertEqual(cresume.parse_args(["--agent", "antigravity"])[0], "agy")
        self.assertEqual(cresume.parse_args(["--agent=Antigravity"])[0], "agy")

    def test_unknown_agent_exits(self):
        err = self.assert_exits(cresume.parse_args, ["--agent", "gemini", "Title"])
        self.assertIn('unknown --agent "gemini"', err)

    def test_other_options_pass_through(self):
        agent, show, rest = cresume.parse_args(
            ["Title", "--fork-session", "-c", 'service_tier="fast"', "--print", "--agent=codex"])
        self.assertEqual((agent, show), ("codex", True))
        self.assertEqual(rest, ["Title", "--fork-session", "-c", 'service_tier="fast"'])

    def test_agent_without_value_exits(self):
        # F7
        err = self.assert_exits(cresume.parse_args, ["Title", "--agent"])
        self.assertIn("--agent needs a value", err)


# --- 2. detect_current ---

class DetectCurrentTest(CresumeTestCase):
    def test_none_set(self):
        self.assertEqual(cresume.detect_current(), (None, None))

    def test_claude_wins_over_all(self):
        os.environ.update({"CLAUDE_CODE_SESSION_ID": "c", "CODEX_THREAD_ID": "t",
                           "CODEX_SESSION_ID": "s", "ANTIGRAVITY_CONVERSATION_ID": "a"})
        self.assertEqual(cresume.detect_current(), ("claude", "c"))

    def test_codex_thread_over_codex_session_and_agy(self):
        os.environ.update({"CODEX_THREAD_ID": "t", "CODEX_SESSION_ID": "s",
                           "ANTIGRAVITY_CONVERSATION_ID": "a"})
        self.assertEqual(cresume.detect_current(), ("codex", "t"))

    def test_codex_session_over_agy(self):
        os.environ.update({"CODEX_SESSION_ID": "s", "ANTIGRAVITY_CONVERSATION_ID": "a"})
        self.assertEqual(cresume.detect_current(), ("codex", "s"))

    def test_agy_alone(self):
        os.environ["ANTIGRAVITY_CONVERSATION_ID"] = "a"
        self.assertEqual(cresume.detect_current(), ("agy", "a"))

    def test_empty_value_is_skipped(self):
        os.environ.update({"CLAUDE_CODE_SESSION_ID": "", "CODEX_SESSION_ID": "s"})
        self.assertEqual(cresume.detect_current(), ("codex", "s"))

    def test_requested_agent_reads_only_its_variables(self):
        # F3
        os.environ.update({"CLAUDE_CODE_SESSION_ID": "c", "CODEX_SESSION_ID": "s",
                           "ANTIGRAVITY_CONVERSATION_ID": "a"})
        self.assertEqual(cresume.detect_current("codex"), ("codex", "s"))
        self.assertEqual(cresume.detect_current("agy"), ("agy", "a"))
        self.assertEqual(cresume.detect_current("claude"), ("claude", "c"))
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual(cresume.detect_current("claude"), (None, None))


# --- 3. Claude ---

class ClaudeTest(CresumeTestCase):
    def test_title_substring_case_insensitive(self):
        self.add_claude_app(CLAUDE_ID, "Context bloat investigation")
        self.add_claude_app(CLAUDE_ID_2, "Something else", group="g2")
        found = cresume.find_claude("CONTEXT BLOAT")
        self.assertEqual([s["id"] for s in found], [CLAUDE_ID])

    def test_exact_title_preferred_over_substring(self):
        self.add_claude_app(CLAUDE_ID, "Deploy pipeline")
        self.add_claude_app(CLAUDE_ID_2, "Deploy", group="g2")
        found = cresume.find_claude("deploy")
        self.assertEqual([s["id"] for s in found], [CLAUDE_ID_2])

    def test_substring_returns_all_without_exact(self):
        self.add_claude_app(CLAUDE_ID, "Deploy pipeline")
        self.add_claude_app(CLAUDE_ID_2, "Deploy docs", group="g2")
        self.assertEqual(len(cresume.find_claude("deploy")), 2)

    def test_app_session_fields(self):
        a, b = self.mkdir("a"), self.mkdir("b")
        self.add_claude_app(CLAUDE_ID, "T", cwd=a, origin_cwd=b, last=1_700_000_000_000, archived=True)
        (s,) = cresume.find_claude(CLAUDE_ID.upper())
        self.assertEqual(s["cwds"], [a, b])
        self.assertTrue(s["archived"])
        self.assertEqual(s["time"], 1_700_000_000.0)

    def test_uuid_found_only_through_transcript(self):
        cwd = self.mkdir("proj")
        self.add_claude_transcript(CLAUDE_ID, cwd, [cwd])
        (s,) = cresume.find_claude(CLAUDE_ID)
        self.assertEqual((s["id"], s["title"], s["cwds"]), (CLAUDE_ID, "", []))

    def test_unknown_uuid_returns_empty(self):
        self.assertEqual(cresume.find_claude(CLAUDE_ID), [])

    def test_resolve_picks_cwd_matching_transcript_folder(self):
        other, right = self.mkdir("other"), self.mkdir("right")
        # The non-matching cwd comes first, so a cwds[0] fallback would be wrong.
        self.add_claude_app(CLAUDE_ID, "Pick me", cwd=other, origin_cwd=right)
        self.add_claude_transcript(CLAUDE_ID, right, [right])
        (s,) = cresume.find_claude("pick me")
        name, cwd, cmd = cresume.resolve_claude(s, ["--fork-session"])
        self.assertEqual(name, "Pick me")
        self.assertEqual(cwd, right)
        self.assertEqual(cmd, ["claude", "--resume", CLAUDE_ID, "--fork-session"])

    def test_resolve_transcript_only_reads_cwd_from_transcript(self):
        other, right = self.mkdir("other"), self.mkdir("right")
        self.add_claude_transcript(CLAUDE_ID, right, [other, right])
        (s,) = cresume.find_claude(CLAUDE_ID)
        name, cwd, cmd = cresume.resolve_claude(s, [])
        self.assertEqual((name, cwd), (CLAUDE_ID, right))
        self.assertEqual(cmd, ["claude", "--resume", CLAUDE_ID])

    def test_transcript_cwds_stop_at_matching_folder(self):
        a, b, c = self.mkdir("a"), self.mkdir("b"), self.mkdir("c")
        self.add_claude_transcript(CLAUDE_ID, b, [a, b, c])
        path = self.claude_projects / cresume.encode_claude_cwd(b) / f"{CLAUDE_ID}.jsonl"
        self.assertEqual(cresume.claude_transcript_cwds(str(path)), [a, b])

    def test_resolve_missing_transcript_exits(self):
        self.add_claude_app(CLAUDE_ID, "No transcript", cwd=self.mkdir("x"))
        (s,) = cresume.find_claude("no transcript")
        err = self.assert_exits(cresume.resolve_claude, s, [])
        self.assertIn("no Claude transcript", err)
        self.assertIn(CLAUDE_ID, err)

    def test_resolve_missing_folder_exits(self):
        gone = str(self.root / "work" / "gone")
        self.add_claude_app(CLAUDE_ID, "Gone", cwd=gone)
        self.add_claude_transcript(CLAUDE_ID, gone, [gone])
        (s,) = cresume.find_claude("gone")
        err = self.assert_exits(cresume.resolve_claude, s, [])
        self.assertIn("does not exist any more", err)

    def test_uppercase_uuid_finds_lowercase_transcript(self):
        # F2
        cwd = self.mkdir("proj")
        self.add_claude_transcript(HEX_ID, cwd, [cwd])
        (s,) = cresume.find_claude(HEX_ID.upper())
        self.assertEqual(s["id"], HEX_ID)

    def write_registry(self, name, sid, status):
        (self.claude_registry / name).write_text(
            json.dumps({"pid": 4242, "sessionId": sid, "status": status}), encoding="utf-8")
        return str(self.claude_registry / name)

    def test_status_matches_session_id_case_insensitively(self):
        # F2
        path = self.write_registry("a.json", HEX_ID, "busy")
        with mock.patch.object(cresume.os, "kill"), \
                mock.patch.object(cresume.glob, "glob", return_value=[path]):
            self.assertEqual(cresume.claude_status(HEX_ID.upper()), "busy")

    def test_status_prefers_busy_entry_over_idle(self):
        # F4
        idle = self.write_registry("idle.json", CLAUDE_ID, "idle")
        busy = self.write_registry("busy.json", CLAUDE_ID, "busy")
        other = self.write_registry("other.json", CLAUDE_ID_2, "busy")
        with mock.patch.object(cresume.os, "kill"):
            # The idle entry comes first, so the old first match logic returns idle.
            for paths, want in (([idle, busy, other], "busy"), ([idle, other], "idle"),
                                ([other], None)):
                with self.subTest(paths=paths), \
                        mock.patch.object(cresume.glob, "glob", return_value=paths):
                    self.assertEqual(cresume.claude_status(CLAUDE_ID), want)

    def test_resolve_uses_newest_transcript(self):
        # F5
        a, b = self.mkdir("a"), self.mkdir("b")
        self.add_claude_transcript(CLAUDE_ID, a, [a])
        self.add_claude_transcript(CLAUDE_ID, b, [b])
        path_a = self.claude_projects / cresume.encode_claude_cwd(a) / f"{CLAUDE_ID}.jsonl"
        path_b = self.claude_projects / cresume.encode_claude_cwd(b) / f"{CLAUDE_ID}.jsonl"
        # Flip the mtimes so a fixed glob order fails one of the two cases.
        for newer, older, want in ((path_a, path_b, a), (path_b, path_a, b)):
            with self.subTest(want=want):
                os.utime(newer, (1_800_000_000, 1_800_000_000))
                os.utime(older, (1_700_000_000, 1_700_000_000))
                (s,) = cresume.find_claude(CLAUDE_ID)
                _, cwd, _ = cresume.resolve_claude(s, [])
                self.assertEqual(cwd, want)

    def test_resolve_skips_dangling_transcript_link(self):
        # F5: a broken link with the session ID must not stop the sort.
        work = self.mkdir("work")
        self.add_claude_app(CLAUDE_ID, "Demo", cwd=work)
        self.add_claude_transcript(CLAUDE_ID, work, [work])
        stale = self.claude_projects / "-old-folder"
        stale.mkdir(parents=True)
        os.symlink(str(self.root / "gone.jsonl"), str(stale / f"{CLAUDE_ID}.jsonl"))
        (s,) = cresume.find_claude("demo")
        _, cwd, _ = cresume.resolve_claude(s, [])
        self.assertEqual(cwd, work)


# --- 4. Codex ---

class CodexTest(CresumeTestCase):
    def test_lookup_by_thread_name_in_index(self):
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "title": "first prompt text", "cwd": cwd}])
        self.codex_index_lines([{"id": CODEX_ID, "thread_name": "Release prep",
                                 "updated_at": "2026-11-02T10:00:00Z"}])
        (s,) = cresume.find_codex("release PREP")
        self.assertEqual((s["id"], s["title"], s["cwds"]), (CODEX_ID, "Release prep", [cwd]))

    def test_lookup_by_thread_name_in_db_name_column(self):
        self.codex_db([{"id": CODEX_ID, "name": "Named thread", "title": "prompt"}])
        (s,) = cresume.find_codex("named thread")
        self.assertEqual(s["title"], "Named thread")

    def test_lookup_by_first_line_of_title(self):
        self.codex_db([{"id": CODEX_ID, "title": "Fix the parser\nwith more detail below"},
                       {"id": CODEX_ID_2, "title": "Fix the parser tests"}])
        # The index name differs, so only alt_title (first line of title) can match.
        self.codex_index_lines([{"id": CODEX_ID, "thread_name": "Unrelated name"}])
        found = cresume.find_codex("fix the parser")
        self.assertEqual([s["id"] for s in found], [CODEX_ID])
        self.assertEqual(found[0]["alt_title"], "Fix the parser")

    def test_index_only_session(self):
        self.codex_index_lines([{"id": CODEX_ID, "thread_name": "Only in index"}])
        (s,) = cresume.find_codex("only in index")
        self.assertEqual(s["cwds"], [])

    def test_uuid_through_rollout_only(self):
        cwd = self.mkdir("rollout-cwd")
        rollout = self.codex_rollout(CODEX_ID, cwd)
        (s,) = cresume.find_codex(CODEX_ID)
        self.assertEqual((s["id"], s["cwds"], s["rollout"]), (CODEX_ID, [cwd], rollout))
        self.assertEqual(cresume.find_codex(CODEX_ID_2), [])

    def test_resolve_adds_default_service_tier(self):
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Tier", "cwd": cwd}])
        (s,) = cresume.find_codex("tier")
        name, got_cwd, cmd = cresume.resolve_codex(s, ["--model", "x"])
        self.assertEqual((name, got_cwd), ("Tier", cwd))
        self.assertEqual(cmd, ["codex", "resume", "-c", 'service_tier="default"', CODEX_ID, "--model", "x"])

    def test_resolve_keeps_caller_service_tier(self):
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Tier", "cwd": cwd}])
        (s,) = cresume.find_codex("tier")
        for rest in (["-c", 'service_tier="fast"'], ["--config", "service_tier=flex"],
                     ["--config=service_tier=flex"]):
            with self.subTest(rest=rest):
                _, _, cmd = cresume.resolve_codex(s, rest)
                self.assertEqual(cmd, ["codex", "resume", CODEX_ID, *rest])

    def test_resolve_puts_prompt_after_session_id(self):
        # F6
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Tier", "cwd": cwd}])
        (s,) = cresume.find_codex("tier")
        _, _, cmd = cresume.resolve_codex(s, ["fix the parser"])
        self.assertEqual(cmd, ["codex", "resume", "-c", 'service_tier="default"', CODEX_ID, "fix the parser"])

    def test_resolve_uses_rollout_cwd_when_db_has_none(self):
        cwd = self.mkdir("from-rollout")
        self.codex_rollout(CODEX_ID, cwd)
        (s,) = cresume.find_codex(CODEX_ID)
        s["cwds"] = []
        _, got_cwd, _ = cresume.resolve_codex(s, [])
        self.assertEqual(got_cwd, cwd)

    def test_only_newest_state_db_is_read(self):
        old = self.codex_db([{"id": CODEX_ID, "name": "Old db thread"},
                             {"id": CODEX_ID_2, "name": "Stale name"}], name="state_4.sqlite")
        new = self.codex_db([{"id": CODEX_ID_2, "name": "Fresh name"}], name="state_5.sqlite")
        # Set mtimes explicitly so the order does not depend on creation order.
        os.utime(old, (1_700_000_000, 1_700_000_000))
        os.utime(new, (1_800_000_000, 1_800_000_000))
        self.assertEqual(cresume.find_codex("old db thread"), [])
        self.assertEqual(cresume.find_codex("stale name"), [])
        (s,) = cresume.find_codex("fresh name")
        self.assertEqual(s["id"], CODEX_ID_2)

    def test_resolve_missing_folder_exits(self):
        self.codex_db([{"id": CODEX_ID, "name": "Gone", "cwd": str(self.root / "nope")}])
        (s,) = cresume.find_codex("gone")
        err = self.assert_exits(cresume.resolve_codex, s, [])
        self.assertIn("does not exist any more", err)


# --- 5. Antigravity ---

class AgyTest(CresumeTestCase):
    def test_cli_session_resolves_to_agy_resume(self):
        cwd = self.mkdir("agy")
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Agy work\nsecond line", "cwds": [cwd]}])
        (s,) = cresume.find_agy("agy work")
        self.assertTrue(s["resumable"])
        name, got_cwd, cmd = cresume.resolve_agy(s, ["--flag"])
        self.assertEqual((name, got_cwd), ("Agy work", cwd))
        self.assertEqual(cmd, ["agy", "--resume", AGY_ID, "--flag"])

    def test_preview_used_when_title_empty(self):
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "", "preview": "From preview"}])
        (s,) = cresume.find_agy("from preview")
        self.assertEqual(s["title"], "From preview")

    def test_cwd_falls_back_to_home(self):
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "T", "cwds": []}])
        (s,) = cresume.find_agy(AGY_ID)
        _, got_cwd, _ = cresume.resolve_agy(s, [])
        self.assertEqual(got_cwd, str(self.home))

    def test_resolve_missing_folder_exits(self):
        # F9
        gone = str(self.root / "missing")
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "T", "cwds": [gone]}])
        (s,) = cresume.find_agy(AGY_ID)
        err = self.assert_exits(cresume.resolve_agy, s, [])
        self.assertIn("does not exist any more", err)
        self.assertIn(gone, err)

    def test_workspace_file_falls_back_to_home(self):
        # F9: a workspace URI that names an existing file is not a missing folder.
        ws = self.root / "proj.code-workspace"
        ws.write_text("{}", encoding="utf-8")
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "T", "cwds": [str(ws)]}])
        (s,) = cresume.find_agy(AGY_ID)
        _, got_cwd, _ = cresume.resolve_agy(s, [])
        self.assertEqual(got_cwd, str(self.home))

    def test_workspace_uris_bad_values(self):
        # F1
        for raw in ("null", "5", '"file:///x"', '{"a": 1}', '["file://[bad"]'):
            with self.subTest(raw=raw):
                self.assertEqual(cresume.parse_workspace_uris(raw), [])
        self.assertEqual(
            cresume.parse_workspace_uris('[5, null, "file://[bad", "file:///ok%20dir"]'), ["/ok dir"])

    def test_env_app_data_dir_symlink_to_cli_store_is_skipped(self):
        # F8
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Cli store"}])
        link = self.root / "link-to-cli"
        os.symlink(self.agy_cli_db.parent, link)
        os.environ["ANTIGRAVITY_APP_DATA_DIR"] = str(link)
        dbs = cresume.agy_extra_non_cli_dbs()
        self.assertNotIn(str(link / "conversation_summaries.db"), dbs)

    def test_duplicate_id_keeps_resumable_row(self):
        # F8
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Dup"}])
        self.agy_db(self.agy_app_db, [{"id": AGY_ID, "title": "Dup", "app_data_dir": "antigravity"}])
        for query in ("dup", AGY_ID):
            with self.subTest(query=query):
                (s,) = cresume.find_agy(query, include_non_cli=True)
                self.assertTrue(s["resumable"])

    def test_app_db_session_needs_include_non_cli(self):
        self.agy_db(self.agy_app_db, [{"id": AGY_ID, "title": "App only", "app_data_dir": "antigravity"}])
        self.assertEqual(cresume.find_agy("app only"), [])
        (s,) = cresume.find_agy("app only", include_non_cli=True)
        self.assertFalse(s["resumable"])
        err = self.assert_exits(cresume.resolve_agy, s, [])
        self.assertIn('lives in "antigravity"', err)
        self.assertIn(AGY_ID, err)

    def test_t3_db_session_names_store_from_folder(self):
        t3_db = (self.home / ".t3" / "userdata" / "providers" / "antigravity" / "acct"
                 / "antigravity-acp" / "conversation_summaries.db")
        self.agy_db(t3_db, [{"id": AGY_ID, "title": "T3 only", "app_data_dir": ""}])
        self.assertEqual(cresume.find_agy(AGY_ID), [])
        (s,) = cresume.find_agy(AGY_ID, include_non_cli=True)
        self.assertEqual(s["db_path"], str(t3_db))
        err = self.assert_exits(cresume.resolve_agy, s, [])
        self.assertIn('lives in "antigravity-acp"', err)

    def test_env_app_data_dir_is_searched(self):
        env_dir = self.root / "custom-app-data"
        self.agy_db(env_dir / "conversation_summaries.db",
                    [{"id": AGY_ID, "title": "Env store", "app_data_dir": "custom-app-data"}])
        os.environ["ANTIGRAVITY_APP_DATA_DIR"] = str(env_dir)
        (s,) = cresume.find_agy("env store", include_non_cli=True)
        self.assertFalse(s["resumable"])

    def test_env_app_data_dir_equal_to_cli_store_not_listed_twice(self):
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Cli store"}])
        os.environ["ANTIGRAVITY_APP_DATA_DIR"] = str(self.agy_cli_db.parent)
        (s,) = cresume.find_agy("cli store", include_non_cli=True)
        self.assertTrue(s["resumable"])

    def test_exact_title_preferred(self):
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Plan"},
                                      {"id": AGY_ID_2, "title": "Plan the trip"}])
        self.assertEqual([s["id"] for s in cresume.find_agy("plan")], [AGY_ID])


# --- 6. main ---

class MainTest(CresumeTestCase):
    def test_print_claude(self):
        cwd = self.mkdir("claude proj")
        self.add_claude_app(CLAUDE_ID, "Claude main", cwd=cwd)
        self.add_claude_transcript(CLAUDE_ID, cwd, [cwd])
        out = self.run_main(["Claude main", "--print"])
        self.assertEqual(out, f"cd {shlex.quote(cwd)} && claude --resume {CLAUDE_ID}")

    def test_print_codex(self):
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Codex main", "cwd": cwd}])
        out = self.run_main(["--agent", "codex", "Codex main", "--print"])
        self.assertEqual(
            out, f"cd {shlex.quote(cwd)} && codex resume -c 'service_tier=\"default\"' {CODEX_ID}")

    def test_print_agy(self):
        cwd = self.mkdir("agy")
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Agy main", "cwds": [cwd]}])
        out = self.run_main(["--print", "Agy main", "--yolo"])
        self.assertEqual(out, f"cd {shlex.quote(cwd)} && agy --resume {AGY_ID} --yolo")

    def test_print_detects_current_session_from_env(self):
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Current", "cwd": cwd}])
        os.environ["CODEX_THREAD_ID"] = CODEX_ID
        out = self.run_main(["--print"])
        self.assertEqual(
            out, f"cd {shlex.quote(cwd)} && codex resume -c 'service_tier=\"default\"' {CODEX_ID}")

    def test_auto_falls_back_to_non_cli_agy(self):
        self.agy_db(self.agy_app_db, [{"id": AGY_ID, "title": "App main", "app_data_dir": "antigravity"}])
        err = self.assert_exits(self.run_main, ["App main", "--print"])
        self.assertIn('lives in "antigravity"', err)

    def test_more_than_one_match_exits_2(self):
        self.add_claude_app(CLAUDE_ID, "Shared title one", cwd=self.mkdir("a"))
        self.codex_db([{"id": CODEX_ID, "name": "Shared title two", "cwd": self.mkdir("b")}])
        err = self.assert_exits(self.run_main, ["shared title", "--print"], code=2)
        self.assertIn("more than one session matches", err)
        self.assertIn(CLAUDE_ID, err)
        self.assertIn(CODEX_ID, err)

    def test_agent_limits_lookup(self):
        claude_cwd, codex_cwd = self.mkdir("c"), self.mkdir("x")
        self.add_claude_app(CLAUDE_ID, "Same title", cwd=claude_cwd)
        self.add_claude_transcript(CLAUDE_ID, claude_cwd, [claude_cwd])
        self.codex_db([{"id": CODEX_ID, "name": "Same title", "cwd": codex_cwd}])
        self.assertEqual(self.run_main(["--agent", "claude", "Same title", "--print"]),
                         f"cd {shlex.quote(claude_cwd)} && claude --resume {CLAUDE_ID}")
        self.assertEqual(
            self.run_main(["--agent=codex", "Same title", "--print"]),
            f"cd {shlex.quote(codex_cwd)} && codex resume -c 'service_tier=\"default\"' {CODEX_ID}")
        self.assert_exits(self.run_main, ["Same title", "--print"], code=2)

    def test_auto_ignores_non_cli_agy_when_cli_matches(self):
        cwd = self.mkdir("agy")
        self.agy_db(self.agy_cli_db, [{"id": AGY_ID, "title": "Agy both", "cwds": [cwd]}])
        self.agy_db(self.agy_app_db, [{"id": AGY_ID_2, "title": "Agy both", "app_data_dir": "antigravity"}])
        self.assertEqual(self.run_main(["Agy both", "--print"]),
                         f"cd {shlex.quote(cwd)} && agy --resume {AGY_ID}")

    def test_no_match_exits(self):
        err = self.assert_exits(self.run_main, ["nothing here", "--print"])
        self.assertIn('no session in any supported harness', err)

    def test_no_query_and_no_env_exits(self):
        err = self.assert_exits(self.run_main, ["--print"])
        self.assertIn("give a session title or ID", err)

    def test_agent_picks_its_own_env_variable(self):
        # F3
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Current", "cwd": cwd}])
        os.environ.update({"CLAUDE_CODE_SESSION_ID": CLAUDE_ID, "CODEX_THREAD_ID": CODEX_ID})
        out = self.run_main(["--agent", "codex", "--print"])
        self.assertEqual(
            out, f"cd {shlex.quote(cwd)} && codex resume -c 'service_tier=\"default\"' {CODEX_ID}")

    def test_launch_failure_exits_with_message(self):
        # F10
        cwd = self.mkdir("codex")
        self.codex_db([{"id": CODEX_ID, "name": "Launch", "cwd": cwd}])
        cases: tuple[tuple[dict[str, Any], dict[str, Any]], ...] = (
            ({"return_value": None}, {"side_effect": FileNotFoundError(2, "No such file or directory")}),
            ({"side_effect": PermissionError(13, "Permission denied")}, {"side_effect": _blocked}),
        )
        for chdir_kw, execvp_kw in cases:
            with self.subTest(chdir=chdir_kw, execvp=execvp_kw), \
                    mock.patch.object(cresume.os, "chdir", **chdir_kw), \
                    mock.patch.object(cresume.os, "execvp", **execvp_kw):
                err = self.assert_exits(self.run_main, ["--agent", "codex", "Launch"])
                self.assertIn("cannot run codex:", err)


if __name__ == "__main__":
    unittest.main()
