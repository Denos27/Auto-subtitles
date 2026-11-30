# Auto-Subtitles

Generate **dynamic TikTok / Shorts-style subtitles** from a video: drop the
video into the window, Whisper transcribes it (same engine as your
`faceless-yt` project: faster-whisper), and the words appear on screen exactly
when they are spoken. You can correct the transcription by hand like in
CapCut, then export a subtitled MP4, SRT or ASS file.

## Launch

Double-click **`START.bat`** (first run: it creates the virtual environment and
installs PySide6 + faster-whisper, a few minutes; afterwards it is instant).

Requirements: **ffmpeg / ffprobe on your PATH** (already the case on your
machine) and an internet connection for the first Whisper model download.

> Tip: if a `tiny` model was already used in `faceless-yt`, the HuggingFace
> caches are shared — no need to download it again.

## Interface language

**English is the default.** To use the French interface instead, pick
**🇫🇷 Français** from the language selector in the toolbar (next to the VAD
checkbox). The change is applied immediately and remembered for next time:
the choice is saved in `settings.json` next to `main.py`.

The **video language** selector (🌐) is a different setting: it tells Whisper
which language is *spoken in the video* and is available in both interface
languages.

## Usage

1. **Open or drag & drop** a video (mp4, mov, mkv, webm…).
2. Click **Analyze** — default model `small` (🔧 tiny/base/medium available).
   The spoken language is detected automatically, or choose it in the toolbar.
3. The cue list appears on the left. During playback, the subtitle text shows
   **word by word, in sync with the audio** (the video preview = the exact
   result of the ffmpeg burn-in).
4. **Correction (CapCut-style)**:
   - right panel ✍ Selected cue: edit the text, timings are redistributed
     automatically between words;
   - word table: fix a word or its start/end (seconds);
   - ➕ Word / 🗑 Word: add or remove a word;
   - ↔ Merge / ✂ Split: merge two cues or split a cue after the selected word;
   - 🗑: delete a cue (useful against Whisper hallucinations);
   - ⟳ Regenerate splitting: re-split the original transcription if you
     change "Max words / cue".
5. **Style** (right panel): font, size, outline, position, uppercase text,
   **Remove punctuation** (drops `. , ! ? …` from displayed subtitles,
   apostrophes are kept), colors, reveal mode:
   - *Word by word (revealed)*: each word appears when the voice says it;
   - *Karaoke (highlighted)*: the whole cue is visible, the current word is
     colored.

> Words that Whisper splits on an apostrophe (`aujourd` + `'hui`) are
> automatically merged into a single word `aujourd'hui` (both fresh
> transcriptions and transcripts reloaded from `transcript.json`).

6. **Correction with the original script (no LLM)**: paste the text read in the
   video into the 📜 **Original script** panel (or load a `.txt/.srt/.vtt`).
   After analysis, the displayed words follow the **script** (exact spelling,
   proper names, homophones) while keeping the **Whisper timings**: sequence
   alignment (`difflib`) bypasses Whisper hallucinations and missing words get
   an interpolated timing. Enable **Auto-fix after analysis** to do this
   automatically, or click **✨ Fix with script** manually.
   "Regenerate splitting" always starts again from raw Whisper, however.
7. **Exports**:
   - 🎬 **MP4**: video with burned-in subtitles (libass rendering identical to
     the preview) → `workspace/<video>/exports/<video>-ST.mp4`;
   - `.SRT` (works everywhere) and `.ASS` (full karaoke, importable into
     CapCut/Premiere/Resolve).

Everything is saved automatically in `workspace/<video>/transcript.json`:
reopen the same video later and find your corrections again.

## Structure

```
main.py              entry point (window)
app/main_window.py   Qt interface (player, editing, exports)
app/i18n.py          interface translations (English default, French option)
app/subtitles.py     word regrouping + SRT/ASS generation (shared by
                     preview/exports for consistent rendering)
app/workers.py       threads: faster-whisper transcription & ffmpeg rendering
START.bat            launcher (creates .venv on first run)
settings.json        saved interface language (created on first change)
workspace/           per-video output (transcript.json + exports/)
```
