import json
import os
import tempfile
import unittest
from pathlib import Path

import agent_config_lint as lint


class AgentConfigLintTests(unittest.TestCase):
    def _make_clean_env(self, root: Path) -> dict:
        # Global AGENTS.md + symlink
        codex_dir = root / ".codex"
        claude_dir = root / ".claude"
        agents_skills = root / ".agents" / "skills"
        claude_skills = claude_dir / "skills"
        proj_dir = root / "proj"
        hooks_dir = claude_dir / "hooks"
        for d in (codex_dir, claude_dir, agents_skills / "ardia", claude_skills, proj_dir, hooks_dir):
            d.mkdir(parents=True, exist_ok=True)

        agents_md = codex_dir / "AGENTS.md"
        agents_md.write_text("# Rules\n\n- Keep it short.\n", encoding="utf-8")
        claude_md_link = claude_dir / "CLAUDE.md"
        claude_md_link.symlink_to(agents_md)

        (claude_skills / "ardia").symlink_to(agents_skills / "ardia")

        proj_agents = proj_dir / "AGENTS.md"
        proj_agents.write_text("# Project\n\n- Normal rule.\n", encoding="utf-8")
        (proj_dir / "CLAUDE.md").symlink_to("AGENTS.md")

        guard_script = hooks_dir / "agent_guard.py"
        guard_script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")

        settings_json = claude_dir / "settings.json"
        settings_json.write_text(
            json.dumps(
                {
                    "attribution": {"commit": "", "pr": ""},
                    "enabledPlugins": {"composio@composio": False},
                    "modelSettings": {"claude-opus-5-5": {"effortLevel": "xhigh"}},
                    "hooks": {
                        "PreToolUse": [
                            {"hooks": [{"type": "command", "command": f"python3 '{guard_script}'"}]}
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )

        config_toml = codex_dir / "config.toml"
        config_toml.write_text(
            '\n'.join(
                [
                    'model = "gpt-6.2-sol"',
                    'model_reasoning_effort = "high"',
                    'service_tier = "default"',
                    "",
                    "[agents]",
                    'default_subagent_model = "gpt-6.2-sol"',
                    'default_subagent_reasoning_effort = "high"',
                    "",
                    "[features]",
                    "hooks = true",
                    "",
                    '[plugins."composio@composio"]',
                    "enabled = false",
                    "",
                    "[desktop]",
                    'enabled-reasoning-efforts = ["medium", "high", "xhigh"]',
                    "",
                ]
            ),
            encoding="utf-8",
        )

        codex_hooks = codex_dir / "hooks.json"
        codex_hooks.write_text(
            json.dumps(
                {
                    "hooks": {
                        "PreToolUse": [
                            {"hooks": [{"type": "command", "command": f"python3 '{guard_script}'"}]}
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )

        rules_dir = codex_dir / "rules"
        rules_dir.mkdir(exist_ok=True)
        default_rules = rules_dir / "default.rules"
        default_rules.write_text('prefix_rule(pattern=["ps"], decision="allow")\n', encoding="utf-8")

        sched_dir = claude_dir / "scheduled-tasks"
        (sched_dir / "daily-check").mkdir(parents=True, exist_ok=True)
        (sched_dir / "daily-check" / "SKILL.md").write_text(
            "---\nname: daily-check\nmodel: claude-haiku-5-5\n---\n\nBody.\n",
            encoding="utf-8",
        )

        table = root / "rule-enforcers.md"
        table.write_text(
            "| Rule | Layer | Enforcer |\n|---|---|---|\n"
            f"| No AI attribution | Hook | `{guard_script}` |\n",
            encoding="utf-8",
        )

        return {
            "agents_md": {
                "path": str(agents_md),
                "max_lines": 50,
                "max_words": 450,
                "symlinks": [str(claude_md_link)],
            },
            "skills": {
                "canonical_dir": str(agents_skills),
                "mirror_dirs": [str(claude_skills)],
                "ignore": ["synced"],
                "conflicts": [["ardia", "ego-browser"]],
            },
            "project_rule_dirs": [str(proj_dir)],
            "claude": {
                "path": str(settings_json),
                "require_empty_attribution": True,
                "disabled_plugins": ["composio@composio"],
                "banned_model_settings_substrings": ["sonnet"],
                "required_pretool_hooks": ["agent_guard.py"],
            },
            "codex": {
                "config_path": str(config_toml),
                "hooks_path": str(codex_hooks),
                "rules_path": str(default_rules),
                "required_service_tier": "default",
                "banned_efforts": ["low", "max"],
                "no_second_tier_subagent_downgrade": True,
                "disabled_plugins": ["composio@composio"],
                "required_pretool_hooks": ["agent_guard.py"],
            },
            "stale_hook_checks": [{"token": "coord-guard", "active_hook_substring": "coord-guard"}],
            "scheduled_tasks": {
                "dir": str(sched_dir),
                "banned_models": ["fable", "sonnet"],
                "require_explicit_model": True,
            },
            "rule_enforcer_table": {"path": str(table)},
        }

    def test_clean_environment_passes_all_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            policy = self._make_clean_env(Path(tmp))
            findings = lint.run_all_checks(policy)
            failures = [f for f in findings if f.status == "FAIL"]
            self.assertEqual(failures, [], f"Unexpected failures: {failures}")

    def test_catches_prose_bloat_copied_skill_conflict_and_missing_pair(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self._make_clean_env(root)

            # Exceed prose budget
            Path(policy["agents_md"]["path"]).write_text("word " * 500 + "\n", encoding="utf-8")

            # Replace symlink with copied dir + add conflicting ego-browser skill
            mirror = Path(policy["skills"]["mirror_dirs"][0])
            (mirror / "ardia").unlink()
            (mirror / "ardia").mkdir()
            (Path(policy["skills"]["canonical_dir"]) / "ego-browser").mkdir()

            # Remove project CLAUDE.md symlink
            (Path(policy["project_rule_dirs"][0]) / "CLAUDE.md").unlink()

            findings = lint.run_all_checks(policy)
            failed_checks = {f.check for f in findings if f.status == "FAIL"}
            self.assertIn("agents_md_budget", failed_checks)
            self.assertIn("skill_sync", failed_checks)
            self.assertIn("skill_conflicts", failed_checks)
            self.assertIn("project_rule_pairs", failed_checks)

    def test_rejects_project_pair_with_claude_md_as_the_real_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self._make_clean_env(root)
            proj = Path(policy["project_rule_dirs"][0])
            # Reverse the pair: CLAUDE.md holds the text, AGENTS.md links to it.
            (proj / "CLAUDE.md").unlink()
            (proj / "AGENTS.md").rename(proj / "CLAUDE.md")
            (proj / "AGENTS.md").symlink_to("CLAUDE.md")

            failed = [f for f in lint.run_all_checks(policy) if f.status == "FAIL"]
            self.assertEqual([f.check for f in failed], ["project_rule_pairs"])

    def test_catches_conflicting_skill_in_extra_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self._make_clean_env(root)
            extra = root / ".gemini" / "skills"
            (extra / "ego-browser").mkdir(parents=True)
            policy["skills"]["extra_dirs"] = [str(extra)]

            findings = lint.run_all_checks(policy)
            failed = [f for f in findings if f.status == "FAIL"]
            self.assertEqual([f.check for f in failed], ["skill_conflicts"])
            self.assertEqual(failed[0].path, str(extra))

    def test_checks_antigravity_pretool_hook_registration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self._make_clean_env(root)
            hooks = root / "antigravity-hooks.json"
            group = {"PreToolUse": [{"matcher": "*", "hooks": [{"command": "python3 ~/.claude/hooks/agent_guard.py"}]}]}
            policy["antigravity"] = {"hooks_paths": [str(hooks)], "required_pretool_hooks": ["agent_guard.py"]}

            def failed_checks() -> list[str]:
                return [f.check for f in lint.run_all_checks(policy) if f.status == "FAIL"]

            self.assertEqual(failed_checks(), ["antigravity_pretool_hook"])
            hooks.write_text(json.dumps({"other": {"PreInvocation": [{"command": "true"}]}}), encoding="utf-8")
            self.assertEqual(failed_checks(), ["antigravity_pretool_hook"])
            hooks.write_text(json.dumps({"agent-guard": {"enabled": False, **group}}), encoding="utf-8")
            self.assertEqual(failed_checks(), ["antigravity_pretool_hook"])
            hooks.write_text(json.dumps({"agent-guard": group}), encoding="utf-8")
            self.assertEqual(failed_checks(), [])

    def test_catches_codex_downgrade_duplicates_and_stale_hook_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self._make_clean_env(root)

            # Downgrade subagent model & allow low effort
            cfg = Path(policy["codex"]["config_path"])
            cfg.write_text(
                cfg.read_text(encoding="utf-8")
                .replace('default_subagent_model = "gpt-6.2-sol"', 'default_subagent_model = "gpt-5.6"')
                .replace('["medium", "high", "xhigh"]', '["low", "medium", "high"]'),
                encoding="utf-8",
            )

            # Duplicate lines in default.rules
            rules = Path(policy["codex"]["rules_path"])
            rules.write_text(rules.read_text(encoding="utf-8") * 2, encoding="utf-8")

            # Add stale reference to inactive coord-guard hook
            proj_claude = Path(policy["project_rule_dirs"][0]) / "CLAUDE.md"
            proj_claude.write_text("The coord-guard hook in settings.json blocks merges.\n", encoding="utf-8")

            findings = lint.run_all_checks(policy)
            failed_checks = {f.check for f in findings if f.status == "FAIL"}
            self.assertIn("codex_subagent_model", failed_checks)
            self.assertIn("codex_efforts", failed_checks)
            self.assertIn("codex_default_rules", failed_checks)
            self.assertIn("stale_hook_refs", failed_checks)

    def test_catches_banned_or_missing_scheduled_task_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self._make_clean_env(root)
            sched_dir = Path(policy["scheduled_tasks"]["dir"])

            (sched_dir / "bad-fable").mkdir()
            (sched_dir / "bad-fable" / "SKILL.md").write_text(
                "---\nname: bad-fable\nmodel: claude-fable-5-5\n---\n",
                encoding="utf-8",
            )
            (sched_dir / "bad-sonnet").mkdir()
            (sched_dir / "bad-sonnet" / "SKILL.md").write_text(
                "---\nname: bad-sonnet\nmodel: claude-sonnet-5-5\n---\n",
                encoding="utf-8",
            )
            (sched_dir / "missing-model").mkdir()
            (sched_dir / "missing-model" / "SKILL.md").write_text(
                "---\nname: missing-model\n---\n",
                encoding="utf-8",
            )

            findings = lint.run_all_checks(policy)
            sched_fails = [f for f in findings if f.check == "scheduled_tasks" and f.status == "FAIL"]
            self.assertEqual(len(sched_fails), 3, f"Expected 3 scheduled_tasks failures, got {sched_fails}")


if __name__ == "__main__":
    unittest.main()
