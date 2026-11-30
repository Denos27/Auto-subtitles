# AGENTS.md

## What this is
PySide6 Qt **desktop** app (not web) that generates word-synced TikTok/Shorts
subtitles: drag a video in → faster-whisper transcription → edit cues → export
SRT/ASS/burned-in MP4. Entry point `main.py`; window/UI in `app/main_window.py`.
There is **no test suite, no CI, no build/typecheck/lint config** — verification is
manual GUI testing. Don't invent test commands.

## Run
- `START.bat` is the normal launcher: creates `.venv` and installs
  `requirements.txt` on first run, then runs `main.py`. Use
  `.venv\Scripts\python.exe main.py` for direct runs.
- Requires **ffmpeg and ffprobe on PATH** and internet for the first Whisper
  model download (HuggingFace caches the model locally after first use).
- Windows-only tooling is intentional: subprocesses use
  `creationflags=subprocess.CREATE_NO_WINDOW` and success opens Explorer via
  `explorer /select,`. Don't "port" these without need.

## Dependency gotcha
`requirements.txt` pins **`av<17`** on purpose: PyAV >=17 removed the
`metadata_errors` argument that faster-whisper passes to `av.open`. Do not bump
it blindly.

## Architecture contracts that are easy to break
- **`app/subtitles.py` is the single source of truth for rendering.** Cue
  grouping (`group_words`), SRT/ASS generation (`build_srt`, `build_ass`,
  `ass_style_params`) and preview painting (`main_window.paint_cues` /
  `word_states`) must agree. The whole design goal is that the Qt preview and
  the ffmpeg/libass burn-in are pixel-identical — change subtitle appearance in
  `subtitles.py` and keep `paint_cues` in sync, never in the GUI alone.
- `app/workers.py` holds two `QThread`s. `TranscribeWorker` caches models in
  module-level `_MODEL_CACHE` (`WhisperModel(..., device="cpu",
  compute_type="int8")`, `word_timestamps=True`); `RenderWorker` burns the ASS
  into the video with a `subtitles` filter (backslash→`/`, `:`→`\:`) and
  libx264/yuv420p. Keep model loading and ffmpeg off the GUI thread; on shutdown
  call `render.request_stop()`.
- ffprobe failure silently falls back to **9:16, 1080x1920** (`probe_video`).

## Two different "language" settings — do not conflate
- **Interface language** (`app/i18n.py`): `en` default, `fr` optional, persisted
  as `{"language": "..."}` in repo-root `settings.json`. `i18n.py` deliberately
  has **no Qt dependency** (imported by entry point, GUI and workers). All
  user-facing text goes through `tr(key, **kwargs)` with a `STRINGS` dict; when
  adding a string, add it to **both** `en` and `fr` (unknown keys fall back to
  `en`, then the raw key).
- **Video spoken language** (`LANG_CODES` in `main_window.py`): passed to
  Whisper (`"auto"` or an ISO code); independent of the UI language.

## Persistence / generated files
- Per-video state is autosaved to `workspace/<video stem>/transcript.json`
  (schema `version: 1`: `video`, `meta`, `language`, `style`, `words`, `cues`,
  `script`, `auto_fix_script`). Reopening a video reloads it, so keep old files
  loadable — apostrophe-split words are merged idempotently on load.
- Exports default to `workspace/<video stem>/exports/`: `<stem>.srt`, `<stem>.ass`,
  `<stem>-ST.mp4`. `workspace/`, `settings.json`, and media outputs are
  gitignored.
- "Regenerate splitting" and "Fix with script" both start from raw Whisper
  words; script-based correction is `align_script_to_words` (difflib, no LLM) in
  `subtitles.py`.
