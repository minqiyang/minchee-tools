# Be ambitious

A Claude Code skill that turns a task or prompt into a deeper version of itself, without expanding its scope.

Adapted from [DannyMac180/skills](https://github.com/DannyMac180/skills/tree/main/be-ambitious) (MIT, see [LICENSE](LICENSE) and [UPSTREAM](UPSTREAM)), which builds on a prompt shared by Felix Rieseberg.

## What it does

When you run `/be-ambitious` or ask to raise the standard of a task, [SKILL.md](SKILL.md) names the field and answers four questions before rewriting the prompt:

1. What a top professional in that field would do that the prompt did not ask for.
2. What raw primary material they would start from instead of digested summaries.
3. Which named methods and tools they would use.
4. What external check, other than the user or the model, would show the result is right.

It then outputs the rewritten prompt in one copyable block and stops for confirmation before running.

## Install

```bash
ln -s "$PWD/claude-code/skills/be-ambitious" ~/.claude/skills/be-ambitious
```

## Limits

- It rewrites the prompt and stops. It does not execute the task until you ask.
- It aims for depth on the same goal, not extra features or deliverables.
