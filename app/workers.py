"""Background workers (QThread): Whisper transcription and FFmpeg rendering."""

from __future__ import annotations

import re
import subprocess
from typing import Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from .i18n import tr

# Cache of WhisperModel instances (reused between transcriptions)
_MODEL_CACHE: Dict[str, object] = {}


# --------------------------------------------------------------------------- #
#  Transcription (faster-whisper, same recipe as the faceless-yt project)
# --------------------------------------------------------------------------- #

class TranscribeWorker(QThread):
    """Transcribes the video audio with faster-whisper (word timestamps)."""

    stage = Signal(str)
    progress = Signal(int)                      # 0..100 (approx, fin de segment)
    finished_ok = Signal(list, dict)            # words[], meta
    failed = Signal(str)

    def __init__(self, video_path: str, model_name: str, language: str,
                 vad_filter: bool, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.model_name = model_name
        self.language = language
        self.vad_filter = vad_filter

    def run(self):  # pragma: no cover - thread executed by Qt
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # dependency missing / broken
            self.failed.emit(tr("worker.no_whisper", exc=exc))
            return

        try:
            self.stage.emit(tr("worker.loading_model", model=self.model_name))
            model = _MODEL_CACHE.get(self.model_name)
            if model is None:
                model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
                _MODEL_CACHE[self.model_name] = model

            self.stage.emit(tr("worker.transcribing"))
            kwargs = {
                "word_timestamps": True,
                "vad_filter": self.vad_filter,
            }
            if self.language and self.language != "auto":
                kwargs["language"] = self.language

            segments, info = model.transcribe(self.video_path, **kwargs)

            duration = float(getattr(info, "duration", 0.0) or 0.0)
            words: List[Dict] = []
            for seg in segments:
                for w in (seg.words or []):
                    text = str(w.word or "").strip()
                    if not text:
                        continue
                    start = float(w.start or 0.0)
                    end = float(w.end if w.end is not None else start)
                    words.append({"w": text, "start": start, "end": end})
                if duration > 0:
                    self.progress.emit(int(min(100, max(0, seg.end / duration * 100))))

            meta = {
                "language": getattr(info, "language", "auto"),
                "duration": duration,
                "model": self.model_name,
            }
            self.finished_ok.emit(words, meta)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------- #
#  MP4 rendering (ffmpeg burn-in of the ASS subtitles)
# --------------------------------------------------------------------------- #

_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")


class RenderWorker(QThread):
    """Burns the subtitles (.ass file) into the video via ffmpeg."""

    progress = Signal(int)
    stage = Signal(str)
    finished_ok = Signal(str)   # out_path
    failed = Signal(str)

    def __init__(self, video_path: str, ass_path: str, out_path: str,
                 duration: float, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.ass_path = ass_path
        self.out_path = out_path
        self.duration = max(0.1, float(duration or 0.0))
        self._proc: Optional[subprocess.Popen] = None

    def request_stop(self):
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass

    def run(self):  # pragma: no cover
        filter_str = f"subtitles='{self.ass_path}'"
        filter_str = filter_str.replace("\\", "/").replace(":", "\\:")
        cmd = [
            "ffmpeg", "-y", "-i", self.video_path,
            "-vf", filter_str,
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            self.out_path,
        ]
        self.stage.emit(tr("worker.rendering"))
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW,
                text=True, errors="replace",
            )
        except FileNotFoundError:
            self.failed.emit(tr("worker.no_ffmpeg"))
            return
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return

        assert self._proc is not None
        proc = self._proc
        tail: List[str] = []
        buf = ""
        # ffmpeg writes its status line with '\r' (not '\n'):
        # read character by character, flush on \r and \n.
        err = proc.stderr or ""
        while True:
            ch = err.read(1)
            if not ch:
                break
            if ch in ("\r", "\n"):
                line = buf.strip()
                buf = ""
                if line:
                    tail.append(line)
                    if len(tail) > 12:
                        tail.pop(0)
                    m = _TIME_RE.search(line)
                    if m:
                        hh, mm, ss = m.groups()
                        t = int(hh) * 3600 + int(mm) * 60 + float(ss)
                        self.progress.emit(int(min(100, t / self.duration * 100)))
            else:
                buf += ch
        code = proc.wait()
        if code == 0:
            self.progress.emit(100)
            self.finished_ok.emit(self.out_path)
        else:
            detail = "\n".join(tail[-6:]) or tr("worker.no_ffmpeg_output")
            if "Killed" in detail or code in (-9, 9):
                self.failed.emit(tr("worker.render_cancelled"))
            else:
                self.failed.emit(tr("worker.render_failed", code=code, detail=detail))
