---
name: video-project
description: "Use whenever the user asks to edit, cut, polish, or make a video, in any language of the request: they send recorded footage (a Tella video link or a local video file path) or describe a new video. Sets up a v2-tracked project in ~/Videos/projects/<slug>, brings the footage in, edits it with HyperFrames, saves each version with v2, and pushes it to v2.video so the user gets a link without asking. Not for questions about video tools. Inside a folder that already has a v2 AGENTS.md, follow that file instead."
---

# Video project

Every video the user asks for lives in its own v2 project, and every finished version ends on v2.video with a link. The user does not need to say "use v2".

## 1. Check the tools

Run `v2 --version`, `ffmpeg -version`, `git --version`, and `node --version` (HyperFrames needs Node.js 22 or newer).

- If `v2` is missing, download `https://v2.video/install.sh`, read it, then run it. Until a new terminal opens, call it as `~/.local/bin/v2`.
- If another tool is missing, tell the user the install command and stop.

## 2. Pick the project folder

- **The request continues a video that already exists** (the user names it, or says "the intro again", "next version"): find its folder in `~/Videos/projects/` by the title on the first line of each `README.md`, and work there.
- **A new video:** make a short slug from its title or content (lowercase ASCII words joined by hyphens). If `~/Videos/projects/<slug>` exists, add `-2`, `-3`, and so on. Then:

  ```bash
  mkdir -p ~/Videos/projects/<slug> && cd ~/Videos/projects/<slug> && v2 init
  ```

Read the `AGENTS.md` that `v2 init` wrote and follow it for the rest of the work. It is the authority on where files go, how to write `v2 save`, comments, restore, and publish. This skill only adds the steps around it.

## 3. Bring in the footage

**A local file:** `v2 import <path>`. It lands in `assets/imported/<name>`.

**A Tella link** (`tella.com/video/...` or a video ID that starts with `vid_`): use the Tella MCP tools.

1. Find the video ID in the link. Call `list_clips` to find the clip the user means ("clip 2", "the first clip in the timeline").
2. Call `export_video` with the `granularity` that fits the request:
   - `tracks`: camera and screen as separate files per clip, with Tella's cuts applied. The default for editing.
   - `raw`: the original recordings without cuts. Needs a paid plan, not the free trial. Check `get_account` first.
   - `clips` or `video`: one composed file per clip, or the whole video.

   `4k` and `60` FPS need a paid plan. "Full resolution" means the source resolution. Never say an upscaled file is native 4K.
3. Poll `get_export_status` until it gives a download URL. Download into `assets/scratch/tella/`, then `v2 import` the files you use.

If this agent has no Tella tools, say so, and ask the user to download the footage from Tella and send the file path.

## 4. Understand the footage before editing

- Transcribe with word timestamps: `npx hyperframes transcribe <file>`.
- Look at frames from each section: `ffmpeg -ss <time> -i <file> -frames:v 1 <out>.png`.
- From the transcript, list the mistakes, false starts, repeated takes, and long pauses before you cut anything.
- If the user asks another model (for example Gemini) to analyze the footage, give it the file path and ask for a timestamped analysis saved as `src/analysis/<model>.md`. That model only reads; it never edits the project.

## 5. Edit with HyperFrames

- Start from the `hyperframes` skill (the HyperFrames entry point). It routes cuts, captions, overlays on a talking head, intros, and transitions to the right workflow or reference.
- Put the HyperFrames project in `src/hyperframes/`. Run `npx hyperframes init` with `--skip-skills` so it does not install skills into the project, and delete any `.git/` the starter makes.
- Render to `out/final.mp4`. Set `assemble` (the render command) and `render` (`out/final.mp4`) in `.v2/config.json`.
- Before you save, watch the render: check frames at each cut and at the intro, and check that the audio and the captions line up.

## 6. Save and push without asking

1. `v2 save` as `AGENTS.md` describes: one `--prompt` per user message, copied exactly; `--model` set to the model ID you run as; one `--change` per change.
2. `v2 push` right after each save. The user wants the link every time; push uploads as private.
   - **Not signed in:** run `v2 login` in the background (it waits for approval). Read the code it prints, tell the user to approve that code on the page it opens, wait until login ends, then push again.
   - **A project with that name already exists:** ask the user for a new title.
3. Never run `v2 publish` or `v2 unpublish` unless the user asks.

## 7. Report

Reply in the user's language with:

- the v2.video link that push printed,
- the local path of the render,
- one line per change (what was cut, with times; what was added, and where),
- anything you could not do, and why (for example "the camera was recorded at 1080p, so 4K is upscaled").
