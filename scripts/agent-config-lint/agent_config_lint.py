#!/usr/bin/env python3
"""Deterministic linter for local AI coding agent configs and rule files.

Reads a JSON policy file (default: ~/.config/agent-guard/policy.json) and checks:
  1. Global AGENTS.md line and word budgets plus required symlinks.
  2. Skill symlink parity and disallowed conflicting skills.
  3. Bidirectional CLAUDE.md / AGENTS.md symlinks across project folders.
  4. Claude settings.json and Codex config.toml / hooks.json / default.rules alignment.
  5. Stale references to inactive hooks in project rule files.
  6. Rule-to-Enforcer table presence and script path resolution.

Requires Python 3.11+ (uses stdlib tomllib only). Exits 0 on pass, 1 on violations.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

DEFAULT_POLICY_PATH = "~/.config/agent-guard/policy.json"


@dataclasses.dataclass
class Finding:
    check: str
    status: str  # "PASS" or "FAIL"
    message: str
    path: str | None = None
    fix: str | None = None


def expand(path_str: str) -> Path:
    return Path(os.path.expanduser(path_str))


def load_policy(policy_path: Path) -> dict[str, Any]:
    with policy_path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Policy root must be a JSON object: {policy_path}")
    return data


def check_agents_md(cfg: dict[str, Any], override_path: Path | None = None) -> list[Finding]:
    findings: list[Finding] = []
    target = override_path or expand(cfg["path"])
    if not target.is_file():
        return [
            Finding(
                check="agents_md_budget",
                status="FAIL",
                path=str(target),
                message=f"Global rules file not found: {target}",
            )
        ]

    text = target.read_text(encoding="utf-8")
    lines = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
    words = len(text.split())
    max_lines = int(cfg.get("max_lines", 50))
    max_words = int(cfg.get("max_words", 450))

    if lines > max_lines or words > max_words:
        findings.append(
            Finding(
                check="agents_md_budget",
                status="FAIL",
                path=str(target),
                message=(
                    f"Prose budget exceeded: {lines} lines / {words} words "
                    f"(limit: {max_lines} lines / {max_words} words)."
                ),
                fix="Move enforceable rules to hooks/config, duplicate triggers to skills, or project rules to project files.",
            )
        )
    else:
        findings.append(
            Finding(
                check="agents_md_budget",
                status="PASS",
                path=str(target),
                message=f"Within budget: {lines}/{max_lines} lines, {words}/{max_words} words.",
            )
        )

    if override_path is None:
        canonical_real = os.path.realpath(target)
        for link_str in cfg.get("symlinks", []):
            link = expand(link_str)
            if not link.is_symlink():
                findings.append(
                    Finding(
                        check="agents_md_symlinks",
                        status="FAIL",
                        path=str(link),
                        message=f"Expected symlink to {target}, found {'missing' if not link.exists() else 'non-symlink'}.",
                        fix=f"ln -sfn '{target}' '{link}'",
                    )
                )
            elif os.path.realpath(link) != canonical_real:
                findings.append(
                    Finding(
                        check="agents_md_symlinks",
                        status="FAIL",
                        path=str(link),
                        message=f"Symlink points to {os.path.realpath(link)}, expected {canonical_real}.",
                        fix=f"ln -sfn '{target}' '{link}'",
                    )
                )
            else:
                findings.append(
                    Finding(
                        check="agents_md_symlinks",
                        status="PASS",
                        path=str(link),
                        message=f"Symlink resolves to {target}.",
                    )
                )

    return findings


def _list_skills(directory: Path, ignore: set[str]) -> dict[str, Path]:
    if not directory.is_dir():
        return {}
    out: dict[str, Path] = {}
    for entry in sorted(directory.iterdir()):
        if entry.name.startswith(".") or entry.name in ignore:
            continue
        if entry.is_dir() or entry.is_symlink():
            out[entry.name] = entry
    return out


def check_skills(cfg: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    canonical_dir = expand(cfg["canonical_dir"])
    ignore = set(cfg.get("ignore", ["synced"]))
    if not canonical_dir.is_dir():
        return [
            Finding(
                check="skill_sync",
                status="FAIL",
                path=str(canonical_dir),
                message=f"Canonical skills directory missing: {canonical_dir}",
            )
        ]

    canonical_skills = _list_skills(canonical_dir, ignore)
    all_active_by_dir: dict[Path, dict[str, Path]] = {canonical_dir: canonical_skills}

    for mirror_str in cfg.get("mirror_dirs", []):
        mirror_dir = expand(mirror_str)
        mirror_skills = _list_skills(mirror_dir, ignore)
        all_active_by_dir[mirror_dir] = mirror_skills

        missing: list[str] = []
        non_symlinks: list[str] = []
        mismatched: list[str] = []

        for name, src in canonical_skills.items():
            dst = mirror_dir / name
            if not dst.exists() and not dst.is_symlink():
                missing.append(name)
            elif not dst.is_symlink():
                non_symlinks.append(name)
            elif os.path.realpath(dst) != os.path.realpath(src):
                mismatched.append(f"{name} -> {os.path.realpath(dst)}")

        if missing or non_symlinks or mismatched:
            parts = []
            if missing:
                parts.append(f"missing: {', '.join(missing)}")
            if non_symlinks:
                parts.append(f"copied dirs (not symlinks): {', '.join(non_symlinks)}")
            if mismatched:
                parts.append(f"wrong targets: {', '.join(mismatched)}")
            findings.append(
                Finding(
                    check="skill_sync",
                    status="FAIL",
                    path=str(mirror_dir),
                    message=f"Skill mirror drift against {canonical_dir}: {'; '.join(parts)}.",
                    fix="Replace copied skill directories with symlinks to the canonical skills folder.",
                )
            )
        else:
            findings.append(
                Finding(
                    check="skill_sync",
                    status="PASS",
                    path=str(mirror_dir),
                    message=f"All {len(canonical_skills)} skills are healthy symlinks to {canonical_dir}.",
                )
            )

    # An agent that loads an extra folder also loads the canonical folder.
    for extra_str in cfg.get("extra_dirs", []):
        extra_dir = expand(extra_str)
        all_active_by_dir[extra_dir] = {**canonical_skills, **_list_skills(extra_dir, ignore)}

    for pair in cfg.get("conflicts", []):
        if len(pair) != 2:
            continue
        a, b = pair
        collisions = [
            str(d) for d, skills in all_active_by_dir.items() if a in skills and b in skills
        ]
        if collisions:
            findings.append(
                Finding(
                    check="skill_conflicts",
                    status="FAIL",
                    path=collisions[0],
                    message=f"Conflicting skills both active ({a} and {b}) in: {', '.join(collisions)}.",
                    fix=f"Remove one of '{a}' or '{b}' from active skill directories.",
                )
            )
        else:
            findings.append(
                Finding(
                    check="skill_conflicts",
                    status="PASS",
                    message=f"No conflict between '{a}' and '{b}'.",
                )
            )

    return findings


def check_project_rule_pairs(dirs: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for d_str in dirs:
        d = expand(d_str)
        if not d.is_dir():
            findings.append(
                Finding(
                    check="project_rule_pairs",
                    status="FAIL",
                    path=str(d),
                    message=f"Project folder not found: {d}",
                )
            )
            continue
        claude_md = d / "CLAUDE.md"
        agents_md = d / "AGENTS.md"
        if not claude_md.exists() or not agents_md.exists():
            missing = [f.name for f in (claude_md, agents_md) if not f.exists()]
            findings.append(
                Finding(
                    check="project_rule_pairs",
                    status="FAIL",
                    path=str(d),
                    message=f"Missing {', '.join(missing)} in {d}.",
                    fix="Keep the rules in AGENTS.md and symlink CLAUDE.md to it so Claude Code, Codex, and Antigravity read the same rules.",
                )
            )
        elif os.path.realpath(claude_md) != os.path.realpath(agents_md):
            findings.append(
                Finding(
                    check="project_rule_pairs",
                    status="FAIL",
                    path=str(d),
                    message=f"CLAUDE.md and AGENTS.md in {d} are separate files, not linked to one source of truth.",
                    fix="Merge into AGENTS.md and make CLAUDE.md a symlink to it.",
                )
            )
        elif agents_md.is_symlink() or not claude_md.is_symlink():
            # The rule text lives in AGENTS.md; CLAUDE.md only points to it.
            findings.append(
                Finding(
                    check="project_rule_pairs",
                    status="FAIL",
                    path=str(d),
                    message=f"AGENTS.md in {d} is not the real file with CLAUDE.md as the symlink to it.",
                    fix="Move the rules into AGENTS.md, then run: ln -s AGENTS.md CLAUDE.md",
                )
            )
        else:
            findings.append(
                Finding(
                    check="project_rule_pairs",
                    status="PASS",
                    path=str(d),
                    message=f"AGENTS.md is the rule file and CLAUDE.md links to it ({d.name}).",
                )
            )
    return findings


def _hook_commands(hooks_obj: Any, event_name: str | None = None) -> list[str]:
    cmds: list[str] = []
    if not isinstance(hooks_obj, dict):
        return cmds
    events = [event_name] if event_name else list(hooks_obj.keys())
    for ev in events:
        entries = hooks_obj.get(ev)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            for hook in entry.get("hooks", []):
                if isinstance(hook, dict) and isinstance(hook.get("command"), str):
                    cmds.append(hook["command"])
    return cmds


def check_claude_settings(cfg: dict[str, Any]) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    path = expand(cfg["path"])
    if not path.is_file():
        return (
            [Finding(check="claude_settings", status="FAIL", path=str(path), message=f"Missing {path}")],
            [],
        )

    data = json.loads(path.read_text(encoding="utf-8"))
    all_hook_cmds = _hook_commands(data.get("hooks"))
    pretool_cmds = _hook_commands(data.get("hooks"), "PreToolUse")

    if cfg.get("require_empty_attribution"):
        attr = data.get("attribution")
        ok = isinstance(attr, dict) and attr.get("commit") == "" and attr.get("pr") == ""
        findings.append(
            Finding(
                check="claude_attribution",
                status="PASS" if ok else "FAIL",
                path=str(path),
                message=(
                    "attribution.commit and attribution.pr are empty."
                    if ok
                    else f"Expected empty attribution commit/pr, found {attr!r}."
                ),
                fix=None if ok else 'Set "attribution": {"commit": "", "pr": ""} in Claude settings.json.',
            )
        )

    enabled_plugins = data.get("enabledPlugins") or {}
    for plugin in cfg.get("disabled_plugins", []):
        active = bool(enabled_plugins.get(plugin, False))
        findings.append(
            Finding(
                check="claude_plugins",
                status="FAIL" if active else "PASS",
                path=str(path),
                message=(
                    f"Plugin '{plugin}' is enabled but policy requires it disabled."
                    if active
                    else f"Plugin '{plugin}' is disabled."
                ),
                fix=f'Set "{plugin}": false in {path}.' if active else None,
            )
        )

    model_settings = data.get("modelSettings") or {}
    banned_subs = [s.lower() for s in cfg.get("banned_model_settings_substrings", [])]
    bad_models = [k for k in model_settings if any(b in k.lower() for b in banned_subs)]
    findings.append(
        Finding(
            check="claude_model_settings",
            status="FAIL" if bad_models else "PASS",
            path=str(path),
            message=(
                f"Banned modelSettings entries found: {', '.join(bad_models)}."
                if bad_models
                else "No banned models in modelSettings."
            ),
            fix="Remove disallowed model keys from modelSettings." if bad_models else None,
        )
    )

    for req in cfg.get("required_pretool_hooks", []):
        found = any(req in cmd for cmd in pretool_cmds)
        findings.append(
            Finding(
                check="claude_pretool_hook",
                status="PASS" if found else "FAIL",
                path=str(path),
                message=(
                    f"PreToolUse hook '{req}' is registered."
                    if found
                    else f"Required PreToolUse hook '{req}' is not registered in {path}."
                ),
                fix="Run agent-guard install.sh against settings.json." if not found else None,
            )
        )

    return findings, all_hook_cmds


def check_codex_config(cfg: dict[str, Any]) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    config_path = expand(cfg["config_path"])
    if not config_path.is_file():
        return (
            [Finding(check="codex_config", status="FAIL", path=str(config_path), message=f"Missing {config_path}")],
            [],
        )

    data = tomllib.loads(config_path.read_text(encoding="utf-8"))

    req_tier = cfg.get("required_service_tier")
    if req_tier:
        actual = data.get("service_tier")
        ok = actual == req_tier
        findings.append(
            Finding(
                check="codex_service_tier",
                status="PASS" if ok else "FAIL",
                path=str(config_path),
                message=(
                    f"service_tier is '{actual}'."
                    if ok
                    else f"service_tier is {actual!r}, expected {req_tier!r}."
                ),
                fix=f'Set service_tier = "{req_tier}" in {config_path}.' if not ok else None,
            )
        )

    banned_efforts = {e.lower() for e in cfg.get("banned_efforts", [])}
    efforts_found: list[str] = []
    for label, val in (
        ("model_reasoning_effort", data.get("model_reasoning_effort")),
        ("agents.default_subagent_reasoning_effort", (data.get("agents") or {}).get("default_subagent_reasoning_effort")),
    ):
        if isinstance(val, str) and val.lower() in banned_efforts:
            efforts_found.append(f"{label}={val}")
    desktop_efforts = (data.get("desktop") or {}).get("enabled-reasoning-efforts") or []
    for e in desktop_efforts:
        if isinstance(e, str) and e.lower() in banned_efforts:
            efforts_found.append(f"desktop.enabled-reasoning-efforts contains {e!r}")
    findings.append(
        Finding(
            check="codex_efforts",
            status="FAIL" if efforts_found else "PASS",
            path=str(config_path),
            message=(
                f"Disallowed reasoning efforts configured: {'; '.join(efforts_found)}."
                if efforts_found
                else "Codex reasoning efforts conform to policy."
            ),
            fix="Keep Codex reasoning efforts within [medium, high, xhigh]." if efforts_found else None,
        )
    )

    if cfg.get("no_second_tier_subagent_downgrade"):
        main_model = str(data.get("model") or "")
        sub_model = str((data.get("agents") or {}).get("default_subagent_model") or "")
        second_tier_tokens = [t.lower() for t in cfg.get("second_tier_model_tokens", ["sol", "opus"])]
        is_second = any(tok in main_model.lower() for tok in second_tier_tokens)
        bad = is_second and bool(sub_model) and sub_model != main_model
        findings.append(
            Finding(
                check="codex_subagent_model",
                status="FAIL" if bad else "PASS",
                path=str(config_path),
                message=(
                    f"Second-tier model '{main_model}' downgrades subagents to '{sub_model}'."
                    if bad
                    else f"Subagent model '{sub_model or main_model}' aligns with main model '{main_model}'."
                ),
                fix=f'Set default_subagent_model = "{main_model}" in {config_path}.' if bad else None,
            )
        )

    plugins = data.get("plugins") or {}
    for p in cfg.get("disabled_plugins", []):
        p_cfg = plugins.get(p)
        active = isinstance(p_cfg, dict) and bool(p_cfg.get("enabled", False))
        findings.append(
            Finding(
                check="codex_plugins",
                status="FAIL" if active else "PASS",
                path=str(config_path),
                message=(
                    f"Codex plugin '{p}' is enabled but policy requires it disabled."
                    if active
                    else f"Codex plugin '{p}' is disabled."
                ),
                fix=f'Set [plugins."{p}"] enabled = false in {config_path}.' if active else None,
            )
        )

    hooks_enabled = bool((data.get("features") or {}).get("hooks", False))
    findings.append(
        Finding(
            check="codex_hooks_feature",
            status="PASS" if hooks_enabled else "FAIL",
            path=str(config_path),
            message="features.hooks is enabled." if hooks_enabled else "features.hooks is disabled.",
            fix="Set hooks = true under [features] in config.toml." if not hooks_enabled else None,
        )
    )

    codex_hook_cmds: list[str] = []
    hooks_path_str = cfg.get("hooks_path")
    if hooks_path_str:
        hooks_path = expand(hooks_path_str)
        if not hooks_path.is_file():
            findings.append(
                Finding(check="codex_pretool_hook", status="FAIL", path=str(hooks_path), message=f"Missing {hooks_path}")
            )
        else:
            hdata = json.loads(hooks_path.read_text(encoding="utf-8"))
            codex_hook_cmds = _hook_commands(hdata.get("hooks"))
            pretool_cmds = _hook_commands(hdata.get("hooks"), "PreToolUse")
            for req in cfg.get("required_pretool_hooks", []):
                found = any(req in cmd for cmd in pretool_cmds)
                findings.append(
                    Finding(
                        check="codex_pretool_hook",
                        status="PASS" if found else "FAIL",
                        path=str(hooks_path),
                        message=(
                            f"Codex PreToolUse hook '{req}' is registered."
                            if found
                            else f"Required PreToolUse hook '{req}' missing from {hooks_path}."
                        ),
                        fix="Run agent-guard install.sh against ~/.codex/hooks.json." if not found else None,
                    )
                )

    rules_path_str = cfg.get("rules_path")
    if rules_path_str:
        rules_path = expand(rules_path_str)
        if rules_path.is_file():
            raw_lines = [ln.strip() for ln in rules_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
            dups = sorted({ln for ln in raw_lines if raw_lines.count(ln) > 1})
            findings.append(
                Finding(
                    check="codex_default_rules",
                    status="FAIL" if dups else "PASS",
                    path=str(rules_path),
                    message=(
                        f"Duplicate lines in {rules_path}: {len(dups)} duplicated rule(s)."
                        if dups
                        else f"No duplicate rules in {rules_path.name} ({len(raw_lines)} rules)."
                    ),
                    fix="Deduplicate default.rules." if dups else None,
                )
            )

    return findings, codex_hook_cmds


def check_antigravity_hooks(cfg: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    for path_str in cfg.get("hooks_paths", []):
        hooks_path = expand(path_str)
        if not hooks_path.is_file():
            findings.append(
                Finding(check="antigravity_pretool_hook", status="FAIL", path=str(hooks_path), message=f"Missing {hooks_path}")
            )
            continue
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
        pretool_cmds: list[str] = []
        for spec in data.values() if isinstance(data, dict) else []:
            if isinstance(spec, dict) and spec.get("enabled", True) is not False:
                pretool_cmds.extend(_hook_commands(spec, "PreToolUse"))
        for req in cfg.get("required_pretool_hooks", []):
            found = any(req in cmd for cmd in pretool_cmds)
            findings.append(
                Finding(
                    check="antigravity_pretool_hook",
                    status="PASS" if found else "FAIL",
                    path=str(hooks_path),
                    message=(
                        f"Antigravity PreToolUse hook '{req}' is registered."
                        if found
                        else f"Required PreToolUse hook '{req}' missing from {hooks_path}."
                    ),
                    fix="Add the agent-guard entry from its README to this hooks.json." if not found else None,
                )
            )
    return findings


def check_stale_hooks(
    checks: list[dict[str, str]],
    project_dirs: list[str],
    active_hook_cmds: list[str],
) -> list[Finding]:
    findings: list[Finding] = []
    seen_real: set[str] = set()
    rule_files: list[Path] = []
    for d_str in project_dirs:
        d = expand(d_str)
        for name in ("CLAUDE.md", "AGENTS.md"):
            p = d / name
            if p.is_file():
                real = os.path.realpath(p)
                if real not in seen_real:
                    seen_real.add(real)
                    rule_files.append(p)

    for item in checks:
        token = item["token"]
        hook_sub = item.get("active_hook_substring", token)
        if any(hook_sub in cmd for cmd in active_hook_cmds):
            findings.append(
                Finding(
                    check="stale_hook_refs",
                    status="PASS",
                    message=f"Hook '{token}' is active; references are live.",
                )
            )
            continue

        stale_hits: list[str] = []
        cond_re = re.compile(r"\bif\b[^\n]{0,40}\bre-?enabled\b|\bdisabled\b|\bretired\b", re.IGNORECASE)
        for rf in rule_files:
            for lineno, line in enumerate(rf.read_text(encoding="utf-8").splitlines(), 1):
                if token.lower() in line.lower() and not cond_re.search(line):
                    stale_hits.append(f"{rf}:{lineno}")

        findings.append(
            Finding(
                check="stale_hook_refs",
                status="FAIL" if stale_hits else "PASS",
                message=(
                    f"Inactive hook '{token}' still referenced as active in: {', '.join(stale_hits)}."
                    if stale_hits
                    else f"No stale references to inactive hook '{token}'."
                ),
                fix="Remove or qualify references to retired hooks in project rule files." if stale_hits else None,
            )
        )
    return findings


def check_scheduled_tasks(cfg: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    tasks_dir = expand(cfg["dir"])
    if not tasks_dir.is_dir():
        return [
            Finding(
                check="scheduled_tasks",
                status="FAIL",
                path=str(tasks_dir),
                message=f"Scheduled tasks directory not found: {tasks_dir}",
            )
        ]

    banned = [str(b).lower() for b in cfg.get("banned_models", ["fable", "sonnet"])]
    require_model = bool(cfg.get("require_explicit_model", True))
    skill_files = sorted(tasks_dir.glob("*/SKILL.md"))
    if not skill_files:
        return [
            Finding(
                check="scheduled_tasks",
                status="PASS",
                path=str(tasks_dir),
                message="No scheduled task SKILL.md files found.",
            )
        ]

    fm_re = re.compile(r"\A---\s*\n(.*?)\n---", re.DOTALL)
    model_re = re.compile(r"^\s*model\s*:\s*([^\n#]+)", re.MULTILINE)

    for sf in skill_files:
        task_name = sf.parent.name
        text = sf.read_text(encoding="utf-8")
        fm = fm_re.match(text)
        m = model_re.search(fm.group(1)) if fm else None
        model_val = m.group(1).strip().strip('"').strip("'") if m else ""

        if not model_val:
            if require_model:
                findings.append(
                    Finding(
                        check="scheduled_tasks",
                        status="FAIL",
                        path=str(sf),
                        message=f"Scheduled task '{task_name}' has no explicit `model:` in frontmatter.",
                        fix="Pin `model:` to the latest Haiku or Opus in frontmatter.",
                    )
                )
            else:
                findings.append(
                    Finding(
                        check="scheduled_tasks",
                        status="PASS",
                        path=str(sf),
                        message=f"Scheduled task '{task_name}' has no disallowed model.",
                    )
                )
            continue

        hit = next((b for b in banned if b in model_val.lower()), None)
        if hit:
            findings.append(
                Finding(
                    check="scheduled_tasks",
                    status="FAIL",
                    path=str(sf),
                    message=f"Scheduled task '{task_name}' uses disallowed model '{model_val}' (matches '{hit}').",
                    fix="Change `model:` in frontmatter to the latest Haiku or Opus.",
                )
            )
        else:
            findings.append(
                Finding(
                    check="scheduled_tasks",
                    status="PASS",
                    path=str(sf),
                    message=f"Scheduled task '{task_name}' pins allowed model '{model_val}'.",
                )
            )

    return findings


def check_rule_enforcer_table(cfg: dict[str, Any]) -> list[Finding]:
    path = expand(cfg["path"])
    if not path.is_file():
        return [
            Finding(
                check="rule_enforcer_table",
                status="FAIL",
                path=str(path),
                message=f"Rule-to-Enforcer table missing: {path}",
            )
        ]

    text = path.read_text(encoding="utf-8")
    table_rows = [ln for ln in text.splitlines() if ln.strip().startswith("|") and not set(ln.strip()) <= set("|-: ")]
    if len(table_rows) < 2:
        return [
            Finding(
                check="rule_enforcer_table",
                status="FAIL",
                path=str(path),
                message="Rule-to-Enforcer table has no data rows.",
            )
        ]

    missing_paths: list[str] = []
    for m in re.finditer(r"`((?:~/|/)[^`\s]+)`", text):
        raw = m.group(1)
        if any(ch in raw for ch in ("*", "<", ">", "{", "}")):
            continue
        p = expand(raw)
        if not p.exists():
            missing_paths.append(raw)

    if missing_paths:
        return [
            Finding(
                check="rule_enforcer_table",
                status="FAIL",
                path=str(path),
                message=f"Enforcer paths in {path.name} do not exist: {', '.join(missing_paths)}.",
                fix="Update or remove stale paths in rule-enforcers.md.",
            )
        ]

    return [
        Finding(
            check="rule_enforcer_table",
            status="PASS",
            path=str(path),
            message=f"Rule-to-Enforcer table valid ({len(table_rows) - 1} rules, all referenced paths exist).",
        )
    ]


def run_all_checks(
    policy: dict[str, Any],
    override_agents_md: Path | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    if "agents_md" in policy:
        findings.extend(check_agents_md(policy["agents_md"], override_path=override_agents_md))
    if "skills" in policy:
        findings.extend(check_skills(policy["skills"]))
    project_dirs = policy.get("project_rule_dirs", [])
    if project_dirs:
        findings.extend(check_project_rule_pairs(project_dirs))

    active_hooks: list[str] = []
    if "claude" in policy:
        c_findings, c_hooks = check_claude_settings(policy["claude"])
        findings.extend(c_findings)
        active_hooks.extend(c_hooks)
    if "codex" in policy:
        x_findings, x_hooks = check_codex_config(policy["codex"])
        findings.extend(x_findings)
        active_hooks.extend(x_hooks)
    if "antigravity" in policy:
        findings.extend(check_antigravity_hooks(policy["antigravity"]))
    if "stale_hook_checks" in policy:
        findings.extend(check_stale_hooks(policy["stale_hook_checks"], project_dirs, active_hooks))
    if "scheduled_tasks" in policy:
        findings.extend(check_scheduled_tasks(policy["scheduled_tasks"]))
    if "rule_enforcer_table" in policy:
        findings.extend(check_rule_enforcer_table(policy["rule_enforcer_table"]))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint AI agent rules, symlinks, hooks, and config alignment.")
    parser.add_argument(
        "--policy",
        default=os.environ.get("AGENT_GUARD_POLICY") or DEFAULT_POLICY_PATH,
        help=f"Path to policy JSON (default: {DEFAULT_POLICY_PATH})",
    )
    parser.add_argument(
        "--check-agents-md",
        default=None,
        help="Override AGENTS.md file path for budget testing (for example, an older backup).",
    )
    parser.add_argument("--json", action="store_true", help="Print findings as JSON.")
    args = parser.parse_args(argv)

    policy_path = expand(args.policy)
    try:
        policy = load_policy(policy_path)
    except (OSError, ValueError) as exc:
        print(f"agent-config-lint: failed to load policy {policy_path}: {exc}", file=sys.stderr)
        return 2

    override = expand(args.check_agents_md) if args.check_agents_md else None
    findings = run_all_checks(policy, override_agents_md=override)
    failures = [f for f in findings if f.status == "FAIL"]

    if args.json:
        print(
            json.dumps(
                {
                    "ok": len(failures) == 0,
                    "passed": len(findings) - len(failures),
                    "failed": len(failures),
                    "findings": [dataclasses.asdict(f) for f in findings],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        for f in findings:
            loc = f" [{f.path}]" if f.path else ""
            print(f"[{f.status}] {f.check}{loc}: {f.message}")
            if f.fix:
                print(f"       fix: {f.fix}")
        print(f"\nSummary: {len(findings) - len(failures)} passed, {len(failures)} failed.")

    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
