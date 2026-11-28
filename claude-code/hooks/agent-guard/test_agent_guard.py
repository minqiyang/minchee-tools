import io
import json
import os
import unittest
from unittest import mock

import agent_guard


class AgentGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = dict(agent_guard.DEFAULT_GUARD_CONFIG)

    def _eval(self, tool_name: str, tool_input: dict) -> str | None:
        return agent_guard.evaluate({"tool_name": tool_name, "tool_input": tool_input}, cfg=self.cfg)

    # --- AI attribution checks ---

    def test_blocks_co_authored_by_claude_in_git_commit(self) -> None:
        cmd = 'git commit -m "feat: add guard\n\nCo-Authored-By: Claude Opus <noreply@anthropic.com>"'
        reason = self._eval("Bash", {"command": cmd})
        self.assertIsNotNone(reason)
        self.assertIn("AI attribution", reason)

    def test_blocks_generated_with_in_gh_pr_create(self) -> None:
        cmd = 'gh pr create --title "Fix parser" --body "Fixes bug.\n\nGenerated with Codex"'
        reason = self._eval("exec_command", {"cmd": cmd})
        self.assertIsNotNone(reason)
        self.assertIn("gh pr create", reason)

    def test_blocks_claude_session_trailer_and_robot_emoji(self) -> None:
        self.assertIsNotNone(
            self._eval("Bash", {"command": 'git -C /tmp/repo commit -m "fix\nClaude-Session: abc"'})
        )
        self.assertIsNotNone(
            self._eval("Bash", {"command": 'gh pr comment 12 --body "Done \U0001F916"'})
        )

    def test_blocks_attribution_in_mcp_pr_tool(self) -> None:
        reason = self._eval(
            "mcp__github__create_pull_request",
            {"title": "Update docs", "body": "Co-authored-by: Cursor <bot@cursor.sh>"},
        )
        self.assertIsNotNone(reason)
        self.assertIn("AI attribution", reason)

    def test_allows_normal_commit_and_human_coauthor(self) -> None:
        self.assertIsNone(
            self._eval("Bash", {"command": 'git commit -m "fix: handle empty config"'})
        )
        self.assertIsNone(
            self._eval(
                "Bash",
                {"command": 'git commit -m "feat: pair\n\nCo-Authored-By: Jane Doe <jane@example.com>"'},
            )
        )

    def test_allows_searching_or_echoing_attribution_strings(self) -> None:
        self.assertIsNone(self._eval("Bash", {"command": 'rg "Co-Authored-By: Claude" .' }))
        self.assertIsNone(self._eval("Bash", {"command": 'echo "Generated with Claude"'}))

    # --- Destructive & bypass checks ---

    def test_blocks_force_push_hard_reset_admin_merge_and_publish(self) -> None:
        self.assertIsNotNone(self._eval("Bash", {"command": "git push --force origin main"}))
        self.assertIsNotNone(self._eval("Bash", {"command": "git -C /repo push -f"}))
        self.assertIsNotNone(self._eval("Bash", {"command": "git status && git reset --hard HEAD~1"}))
        self.assertIsNotNone(self._eval("Bash", {"command": "gh pr merge 42 --squash --admin"}))
        self.assertIsNotNone(self._eval("Bash", {"command": "npm publish"}))
        self.assertIsNotNone(self._eval("Bash", {"command": "uv publish"}))

    def test_allows_safe_git_and_gh_commands(self) -> None:
        self.assertIsNone(self._eval("Bash", {"command": "git push origin feat/clean"}))
        self.assertIsNone(self._eval("Bash", {"command": "git push --force-with-lease origin feat/clean"}))
        self.assertIsNone(self._eval("Bash", {"command": "gh pr merge 42 --squash --auto"}))
        self.assertIsNone(self._eval("Bash", {"command": "git reset --soft HEAD~1"}))

    def test_allow_override_env_for_force_and_publish(self) -> None:
        with mock.patch.dict(os.environ, {"AGENT_GUARD_ALLOW_FORCE": "1"}):
            self.assertIsNone(self._eval("Bash", {"command": "git push --force origin feat"}))
            self.assertIsNone(self._eval("Bash", {"command": "git reset --hard"}))
        with mock.patch.dict(os.environ, {"AGENT_GUARD_ALLOW_PUBLISH": "1"}):
            self.assertIsNone(self._eval("Bash", {"command": "npm publish"}))

    # --- Model, effort, and service_tier checks ---

    def test_blocks_banned_model_effort_and_service_tier_in_delegation(self) -> None:
        self.assertIsNotNone(self._eval("Agent", {"model": "claude-sonnet-5-5", "prompt": "hi"}))
        self.assertIsNotNone(
            self._eval(
                "mcp__t3-code__delegate_task",
                {"target": {"model": "gpt-6.2-sol", "options": {"effort": "low"}}},
            )
        )
        self.assertIsNotNone(
            self._eval(
                "mcp__t3-code__delegate_task",
                {"target": {"model": "gpt-6.2-sol", "options": {"effort": "max"}}},
            )
        )
        self.assertIsNotNone(
            self._eval(
                "mcp__t3-code__delegate_task",
                {"target": {"model": "gpt-6.2-sol", "options": {"serviceTier": "fast"}}},
            )
        )

    def test_allows_compliant_delegation(self) -> None:
        self.assertIsNone(
            self._eval(
                "Agent",
                {"model": "claude-opus-5-5", "effort": "high", "prompt": "review diff"},
            )
        )
        self.assertIsNone(
            self._eval(
                "mcp__t3-code__delegate_task",
                {
                    "target": {
                        "model": "gpt-6.2-sol",
                        "options": {"reasoningEffort": "xhigh", "serviceTier": "default"},
                    }
                },
            )
        )

    def test_blocks_disallowed_cli_flags_for_claude_and_codex(self) -> None:
        self.assertIsNotNone(self._eval("Bash", {"command": "claude -p --model sonnet 'hi'"}))
        self.assertIsNotNone(self._eval("Bash", {"command": "claude -p --effort low 'hi'"}))
        self.assertIsNotNone(
            self._eval("Bash", {"command": 'codex exec -c \'service_tier="fast"\' "check"'})
        )
        self.assertIsNotNone(
            self._eval("Bash", {"command": 'codex exec -c model_reasoning_effort=max "check"'})
        )
        self.assertIsNone(
            self._eval(
                "Bash",
                {"command": 'codex exec -c \'service_tier="default"\' -c model_reasoning_effort=high "check"'},
            )
        )

    # --- Fail-safe & CLI entrypoint ---

    def test_ignores_unknown_or_malformed_input(self) -> None:
        self.assertEqual(agent_guard.main(["agent_guard.py"], io.StringIO("not-json")), 0)
        self.assertEqual(agent_guard.main(["agent_guard.py"], io.StringIO("{}")), 0)

    def test_main_outputs_json_deny_and_exit2_mode(self) -> None:
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}})
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = agent_guard.main(["agent_guard.py"], io.StringIO(payload))
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["hookSpecificOutput"]["permissionDecision"], "deny")

        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            rc2 = agent_guard.main(["agent_guard.py", "--exit-code-2"], io.StringIO(payload))
        self.assertEqual(rc2, 2)
        self.assertIn("git reset --hard", err.getvalue())


if __name__ == "__main__":
    unittest.main()
