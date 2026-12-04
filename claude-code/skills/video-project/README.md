# Video project

A Claude Code skill that runs an end-to-end video editing workflow using `v2`, Tella, FFmpeg, and HyperFrames.

## What it does

When you ask to edit, cut, polish, or create a video, [SKILL.md](SKILL.md) coordinates the full project lifecycle:

1. Verifies that `v2`, `ffmpeg`, `git`, and Node.js 22 or newer are available.
2. Creates or resumes a `v2`-tracked folder under `~/Videos/projects/<slug>`.
3. Imports local footage with `v2 import` or exports clips from Tella via Tella MCP tools.
4. Transcribes footage and extracts frames before making cuts.
5. Edits and renders the output in `src/hyperframes/` to `out/final.mp4` via HyperFrames.
6. Saves each version with `v2 save`, pushes privately to `v2.video` with `v2 push`, and reports the link and edit summary.

## Install

```bash
ln -s "$PWD/claude-code/skills/video-project" ~/.claude/skills/video-project
```

## Limits

- Requires `v2`, `ffmpeg`, `git`, Node.js 22 or newer, and the `hyperframes` skill. Tella links also require Tella MCP tools.
- Pushes privately to `v2.video` after each save, and never runs `v2 publish` or `v2 unpublish` unless you ask.
- Inside a folder that already has a `v2`-generated `AGENTS.md`, that file takes precedence.
