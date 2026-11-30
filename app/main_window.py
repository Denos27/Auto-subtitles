"""Main window of Auto-Subtitles.

Interface: video drag & drop -> faster-whisper transcription -> dynamic
subtitles (synced preview) -> CapCut-style editing -> SRT/ASS/MP4 exports.
The interface language is English by default; French can be selected live.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QFontMetricsF, QKeySequence,
                           QPainter, QPainterPath, QPixmap, QPen, QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QDockWidget,
    QFileDialog, QFormLayout, QFontComboBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QSlider, QSpinBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QToolBar, QVBoxLayout, QWidget,
)

from .i18n import (available_languages, current_language, load_saved_language,
                   set_language, tr)
from .subtitles import (DEFAULT_STYLE, active_cue_index, align_script_to_words,
                        ass_style_params, build_ass, build_srt, display_word,
                        group_words, merge_apostrophe_cues, merge_apostrophe_words,
                        script_tokens, word_states)
from .workers import RenderWorker, TranscribeWorker

APP_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = APP_ROOT / "workspace"

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".mpg", ".mpeg", ".ts", ".wmv"}

# Languages that can be spoken in the video (labels are translated at runtime).
LANG_CODES = [
    "auto", "fr", "en", "es", "de", "it", "pt", "nl", "ru", "ar",
    "zh", "ja", "ko", "hi", "tr", "pl", "ro",
]


def fmt_clock(t: float, decimals: int = 1) -> str:
    t = max(0.0, float(t or 0.0))
    m = int(t // 60)
    s = t - 60 * m
    return f"{m:02d}:{s:05.{decimals}f}"


def probe_video(path: str) -> Dict:
    """Resolution + duration via ffprobe. Defaults to 9:16 if the probe fails."""
    try:
        cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height:format=duration",
               "-of", "json", str(path)]
        res = subprocess.run(cmd, capture_output=True, text=True,
                             encoding="utf-8", errors="replace",
                             creationflags=0x08000000)
        data = json.loads(res.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        duration = float((data.get("format") or {}).get("duration") or 0)
        w = int(stream.get("width") or 0)
        h = int(stream.get("height") or 0)
        return {"w": w or 1080, "h": h or 1920, "duration": duration}
    except Exception:
        return {"w": 1080, "h": 1920, "duration": 0.0}


# --------------------------------------------------------------------------- #
#  Custom widgets
# --------------------------------------------------------------------------- #

class TimelineSlider(QSlider):
    """Timeline with marks at the start of each cue."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.cue_marks: List[float] = []

    def set_marks(self, seconds_list: List[float]):
        self.cue_marks = list(seconds_list)
        self.update()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if not self.cue_marks or self.maximum() <= 0:
            return
        p = QPainter(self)
        p.setPen(QPen(QColor(255, 255, 255, 110), 2.0))
        for ms in self.cue_marks:
            x = int(self.width() * ms / self.maximum())
            p.drawLine(x, int(self.height() * 0.18), x, int(self.height() * 0.82))


class ColorButton(QPushButton):
    """Color button: click -> QColorDialog, emits colorChanged('#rrggbb')."""

    colorChanged = Signal(str)

    def __init__(self, hex_color: str, parent=None):
        super().__init__("     ", parent)
        self.hex = hex_color
        self.set_color(hex_color)
        self.clicked.connect(self.pick)

    def set_color(self, hex_color: str):
        self.hex = (hex_color or "#FFFFFF").lower()
        c = QColor(self.hex)
        text_col = "#000000" if c.lightness() > 140 else "#FFFFFF"
        self.setStyleSheet(
            f"QPushButton{{background:{self.hex}; color:{text_col};"
            f"border:1px solid #777; border-radius:4px; min-width:64px;}}"
        )

    def pick(self):
        c = QColorDialog.getColor(QColor(self.hex), self, tr("dialog.color"))
        if c.isValid():
            self.set_color(c.name())
            self.colorChanged.emit(self.hex)


def paint_cues(p: QPainter, W: float, H: float, cues: List[Dict],
               t: float, style: Dict) -> None:
    """Paint the active cue in the video's native coordinates.

    Reproduces the libass rendering (outline + per-word-state color) so the
    preview matches the exported MP4. The painter must already be in the
    native video coordinate system (W×H), possibly via a transform.
    """
    idx = active_cue_index(cues, t)
    if idx < 0:
        return
    cue = cues[idx]
    st = style
    prm = ass_style_params(st, int(W), int(H))
    font = QFont()
    font.setFamily(prm["font_family"])
    font.setPixelSize(prm["font_px"])
    font.setBold(True)
    p.setFont(font)
    fm = QFontMetricsF(font)
    space = fm.horizontalAdvance(" ")
    line_h = fm.height() * 1.24
    max_w = W - 2 * prm["h_margin"]
    mode = st.get("mode") or "reveal"

    # word states at time t
    states = word_states(cue, t)

    # wrap words across the video width
    lines: List[List[Dict]] = []
    cur: List[Dict] = []
    cur_w = 0.0
    for sw in states:
        disp = display_word(sw["w"].get("w", ""), st)
        if not disp:
            continue
        wpx = fm.horizontalAdvance(disp)
        if cur and cur_w + space + wpx > max_w:
            lines.append(cur)
            cur = []
            cur_w = 0.0
        cur.append({**sw, "disp": disp, "wpx": wpx})
        cur_w += wpx + (space if len(cur) > 1 else 0)
    if cur:
        lines.append(cur)
    if not lines:
        return

    total_h = line_h * len(lines)
    if st.get("position") == "middle":
        y0 = (H - total_h) / 2.0
    else:
        y0 = H - prm["v_margin"] - total_h

    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)
    outline = prm["outline_px"]
    stroke_pen = QPen(QColor(0, 0, 0),
                      outline * 2.0 if outline > 0 else 0.0,
                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    for li, line in enumerate(lines):
        line_w = 0.0
        for k, sw in enumerate(line):
            line_w += sw["wpx"] + (space if k > 0 else 0)
        x = (W - line_w) / 2.0
        baseline = y0 + line_h * li + (line_h + fm.ascent() - fm.descent()) / 2.0
        for sw in line:
            state = sw["state"]
            if mode == "reveal" and state == "upcoming":
                x += sw["wpx"] + space
                continue
            if mode == "karaoke":
                fill = QColor(st["highlight_color"]) if state in ("active", "spoken") \
                    else QColor(st["secondary_color"])
            else:
                fill = QColor(st["text_color"])
            path = QPainterPath()
            path.addText(QPointF(x, baseline), font, sw["disp"])
            if outline > 0:
                p.strokePath(path, stroke_pen)
            p.fillPath(path, QBrush(fill))
            x += sw["wpx"] + space


class VideoCanvas(QWidget):
    """Video area: decoded frame + subtitles, painted manually in software.

    Replaces the old QGraphicsView/QGraphicsScene: on some GPU setups Qt
    compositing (FFmpeg RHI backend) shows a black screen. Here everything
    goes through QPainter: identical rendering on every machine.
    """

    def __init__(self, on_click: Callable, parent=None):
        super().__init__(parent)
        self.on_click = on_click
        self.pixmap: Optional[QPixmap] = None
        self.native_w = 0.0
        self.native_h = 0.0
        self.cues: List[Dict] = []
        self.t = 0.0
        self.style: Dict = DEFAULT_STYLE.copy()
        self.show_subtitles = True
        self.setFocusPolicy(Qt.StrongFocus)

    # --------------------------- content ---------------------------------- #
    def set_frame(self, image) -> None:
        """New decoded frame (QImage) to display."""
        self.pixmap = QPixmap.fromImage(image)
        self.update()

    def set_native(self, w, h) -> None:
        self.native_w = float(w)
        self.native_h = float(h)
        self.update()

    def clear_frame(self) -> None:
        self.pixmap = None
        self.update()

    def set_overlay(self, cues: List[Dict], t: float, style: Dict, show: bool):
        self.cues = cues
        self.t = float(t or 0.0)
        self.style = style
        self.show_subtitles = bool(show)
        self.update()

    # --------------------------- rendering -------------------------------- #
    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        if not self.pixmap or self.pixmap.isNull() or self.native_w < 2.0 or self.native_h < 2.0:
            return
        W, H = float(self.width()), float(self.height())
        scale = min(W / self.native_w, H / self.native_h)
        rw, rh = self.native_w * scale, self.native_h * scale
        rx, ry = (W - rw) / 2.0, (H - rh) / 2.0
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawPixmap(QRectF(rx, ry, rw, rh), self.pixmap,
                     QRectF(0.0, 0.0, self.native_w, self.native_h))
        if self.show_subtitles and self.cues:
            p.save()
            p.translate(rx, ry)
            p.scale(rw / self.native_w, rh / self.native_h)
            paint_cues(p, self.native_w, self.native_h,
                       self.cues, self.t, self.style)
            p.restore()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.on_click:
            self.on_click()
            self.setFocus()
        super().mousePressEvent(ev)


# --------------------------------------------------------------------------- #
#  Main window
# --------------------------------------------------------------------------- #

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        load_saved_language()  # English by default, French if previously selected
        self.setWindowTitle(tr("app.title"))
        self.resize(1200, 850)
        self.setAcceptDrops(True)

        # ----- state ----- #
        self.video_path: Optional[str] = None
        self.work_dir: Optional[Path] = None
        self.meta: Dict = {"w": 1080, "h": 1920, "duration": 0.0}
        self.words_original: List[Dict] = []
        self.cues: List[Dict] = []
        self.style: Dict = DEFAULT_STYLE.copy()
        self.current_cue_idx: int = -1
        self.selected_word_row: int = -1
        self.autoscroll = False
        self.last_auto_row: int = -1
        self.busy = False
        self._detail_updating = False
        self._table_updating = False
        self._auto_scrolling = False
        self._last_playing_row = -1
        self.worker: Optional[TranscribeWorker] = None
        self.render: Optional[RenderWorker] = None
        self.detected_language: Optional[str] = None
        self._status_key: Optional[str] = None   # translatable status message
        self._status_kwargs: Dict = {}
        self._script_status_key: Optional[str] = None
        self._script_status_kwargs: Dict = {}

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(800)
        self.autosave_timer.timeout.connect(self._save_state)

        self._build_multimedia()
        self._build_ui()
        self._apply_style_controls()
        self._refresh_overlay()

        self._update_enabled()
        self.statusKey("status.welcome")

    # ----------------------------- multimedia ----------------------------- #
    def _build_multimedia(self):
        self.audio_out = QAudioOutput()
        self.audio_out.setVolume(1.0)
        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio_out)
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.errorOccurred.connect(self._on_player_error)

        # Manual video rendering: QGraphicsVideoItem/QGraphicsView show a
        # black screen on some setups (Qt's FFmpeg RHI backend compositing).
        # Frames are decoded via QVideoSink then painted by VideoCanvas
        # (software rendering, reliable everywhere).
        self._video_size = QSize()
        self._frames_ok = 0          # video frames received since opening
        self._warned_no_frames = False
        self.sink = QVideoSink()
        self.sink.videoFrameChanged.connect(self._on_video_frame)
        self.player.setVideoSink(self.sink)

    def _on_video_frame(self, frame):
        """Convert each decoder frame into the displayed pixmap (GUI thread)."""
        if not frame.isValid():
            return
        self._frames_ok += 1
        img = frame.toImage()
        if img.width() < 2:
            return
        size = img.size()
        if size != self._video_size:
            self._video_size = size
            self._on_native_size(QSizeF(size.width(), size.height()))
        self.canvas.set_frame(img)

    # ------------------------------- UI ---------------------------------- #
    def _build_ui(self):
        # ----- toolbar ----- #
        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)

        self.act_open = QAction("", self)
        self.act_open.triggered.connect(self._open_dialog)
        bar.addAction(self.act_open)

        self.act_transcribe = QAction("", self)
        self.act_transcribe.triggered.connect(self._start_transcription)
        bar.addAction(self.act_transcribe)
        bar.addSeparator()

        self.model_combo = QComboBox()
        self.model_combo.addItems(["tiny", "base", "small", "medium"])
        self.model_combo.setCurrentText("small")
        bar.addWidget(self._wrap("🎙", self.model_combo))

        self.lang_combo = QComboBox()
        bar.addWidget(self._wrap("🌐", self.lang_combo))

        self.vad_check = QCheckBox("VAD")
        self.vad_check.setChecked(True)
        bar.addWidget(self.vad_check)
        bar.addSeparator()

        # Interface language selector (English by default, French optional).
        self.ui_lang_combo = QComboBox()
        for code, label in available_languages():
            self.ui_lang_combo.addItem(label, code)
        idx = self.ui_lang_combo.findData(current_language())
        if idx >= 0:
            self.ui_lang_combo.setCurrentIndex(idx)
        self.ui_lang_combo.currentIndexChanged.connect(self._on_ui_language_changed)
        bar.addWidget(self.ui_lang_combo)
        bar.addSeparator()

        self.act_export_mp4 = QAction("", self)
        self.act_export_mp4.triggered.connect(self._export_mp4)
        bar.addAction(self.act_export_mp4)
        self.act_export_srt = QAction(".SRT", self)
        self.act_export_srt.triggered.connect(self._export_srt)
        bar.addAction(self.act_export_srt)
        self.act_export_ass = QAction(".ASS", self)
        self.act_export_ass.triggered.connect(self._export_ass)
        bar.addAction(self.act_export_ass)

        self.load_label = QLabel("")
        self.load_label.setStyleSheet("font-size:11px; color:#888;")
        bar.addWidget(self.load_label)

        # ----- central video area ----- #
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.stack = QStackedWidget()
        hint_page = QWidget()
        hint_layout = QVBoxLayout(hint_page)
        self.drop_hint_label = QLabel()
        self.drop_hint_label.setAlignment(Qt.AlignCenter)
        self.drop_hint_label.setObjectName("hint")
        hint_layout.addWidget(self.drop_hint_label)
        self.stack.addWidget(hint_page)

        self.canvas = VideoCanvas(on_click=self._toggle_play)
        self.stack.addWidget(self.canvas)
        self.stack.setCurrentIndex(0)
        layout.addWidget(self.stack, 1)

        layout.addWidget(self._build_transport())
        self.setCentralWidget(central)

        # ----- left dock: cues ----- #
        self.dock_cues = QDockWidget("", self)
        self.dock_cues.setFeatures(QDockWidget.DockWidgetFloatable |
                                   QDockWidget.DockWidgetMovable)
        self.dock_cues.setWidget(self._build_cues_panel())
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_cues)

        # ----- right dock: style + editing ----- #
        self.dock_style = QDockWidget("", self)
        self.dock_style.setFeatures(QDockWidget.DockWidgetFloatable |
                                    QDockWidget.DockWidgetMovable)
        self.dock_style.setWidget(self._build_style_panel())
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_style)

        # ----- status bar ----- #
        from PySide6.QtWidgets import QProgressBar
        self.status_msg = QLabel("")
        self.statusBar().addWidget(self.status_msg, 1)
        self.stage_label = QLabel("")
        self.statusBar().addPermanentWidget(self.stage_label)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(220)
        self.progress.setVisible(False)
        self.statusBar().addPermanentWidget(self.progress)

        # ----- shortcuts ----- #
        QShortcut(QKeySequence(Qt.Key_Space), self.canvas, self._toggle_play)
        QShortcut(QKeySequence(Qt.Key_Left), self.canvas, lambda: self._nudge(-2.0))
        QShortcut(QKeySequence(Qt.Key_Right), self.canvas, lambda: self._nudge(2.0))

        self.toggle_preview.toggled.connect(self._refresh_overlay)

        self.retranslate_ui()

    # ----------------------------- language -------------------------------- #
    def _on_ui_language_changed(self):
        """Switch the interface language live and remember the choice."""
        code = self.ui_lang_combo.currentData() or "en"
        set_language(code)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Apply the active interface language to every static UI string."""
        # title / docks / drop hint
        if self.video_path:
            self.setWindowTitle(f"Auto-Subtitles 2.1 — {Path(self.video_path).stem}")
        else:
            self.setWindowTitle(tr("app.title"))
        self.dock_cues.setWindowTitle(tr("dock.cues"))
        self.dock_style.setWindowTitle(tr("dock.style"))
        self.drop_hint_label.setText(tr("hint.drop"))

        # toolbar
        self.act_open.setText(tr("action.open"))
        self.act_transcribe.setText(tr("action.analyze"))
        self.act_export_mp4.setText(tr("action.export_mp4"))
        self.model_combo.setToolTip(tr("tip.model"))
        self.lang_combo.setToolTip(tr("tip.language"))
        self.vad_check.setToolTip(tr("tip.vad"))

        # video language combo (keep the current selection)
        cur = self.lang_combo.currentData()
        self.lang_combo.blockSignals(True)
        self.lang_combo.clear()
        for code in LANG_CODES:
            self.lang_combo.addItem(tr("language." + code), code)
        idx = self.lang_combo.findData(cur)
        self.lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.lang_combo.blockSignals(False)

        # transport
        self.btn_prev.setToolTip(tr("transport.prev"))
        self.btn_play.setToolTip(tr("transport.play"))
        self.btn_next.setToolTip(tr("transport.next"))
        self.speed_label.setText(tr("transport.speed"))
        self.vol_slider.setToolTip(tr("transport.volume"))
        self.toggle_preview.setText(tr("transport.preview"))
        self.toggle_preview.setToolTip(tr("transport.preview_tip"))
        self.loop_cue.setText(tr("transport.loop"))
        self.loop_cue.setToolTip(tr("transport.loop_tip"))

        # cues panel
        self.btn_merge.setText(tr("cues.merge"))
        self.btn_merge.setToolTip(tr("cues.merge_tip"))
        self.btn_split.setText(tr("cues.split"))
        self.btn_split.setToolTip(tr("cues.split_tip"))
        self.btn_del_rep.setToolTip(tr("cues.delete_tip"))
        self.btn_regroup.setText(tr("cues.regroup"))
        self.btn_regroup.setToolTip(tr("cues.regroup_tip"))
        self.follow_check.setText(tr("cues.follow"))
        self.hint_label.setText(tr("cues.hint"))

        # style panel form labels
        for field, key in (
            (self.font_combo, "style.font"),
            (self.size_spin, "style.font_size"),
            (self.outline_spin, "style.outline"),
            (self.pos_combo, "style.position"),
            (self.mode_combo, "style.mode"),
            (self.color_wrap, "style.colors"),
            (self.max_words_spin, "style.max_words"),
            (self.gap_spin, "style.gap"),
        ):
            label = self.style_form.labelForField(field)
            if label is not None:
                label.setText(tr(key))
        self.font_combo.setToolTip(tr("style.font_tip"))
        self.size_spin.setToolTip(tr("style.font_size_tip"))
        self.outline_spin.setToolTip(tr("style.outline_tip"))
        self.color_text.setToolTip(tr("style.color_text_tip"))
        self.color_high.setToolTip(tr("style.color_high_tip"))
        self.lbl_text.setText(tr("style.text"))
        self.lbl_highlight.setText(tr("style.highlight"))
        self.upper_check.setText(tr("style.uppercase"))
        self.upper_check.setToolTip(tr("style.uppercase_tip"))
        self.strip_check.setText(tr("style.strip_punct"))
        self.strip_check.setToolTip(tr("style.strip_punct_tip"))
        self.max_words_spin.setToolTip(tr("style.max_words_tip"))
        self.gap_spin.setToolTip(tr("style.gap_tip"))
        self.punct_check.setText(tr("style.split_punct"))
        self.punct_check.setToolTip(tr("style.split_punct_tip"))

        # position / animation combos (keep the current selection)
        for combo, items, default in (
            (self.pos_combo, (("style.pos_bottom", "bottom"),
                              ("style.pos_middle", "middle")), "bottom"),
            (self.mode_combo, (("style.mode_reveal", "reveal"),
                               ("style.mode_karaoke", "karaoke")), "reveal"),
        ):
            cur = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for key, data in items:
                combo.addItem(tr(key), data)
            idx = combo.findData(cur or default)
            combo.setCurrentIndex(idx if idx >= 0 else 0)
            combo.blockSignals(False)

        # original script panel
        self.script_label.setText(tr("script.title"))
        self.script_hint_label.setText(tr("script.hint"))
        self.script_edit.setPlaceholderText(tr("script.placeholder"))
        self.btn_script_load.setToolTip(tr("script.load_tip"))
        self.btn_script_apply.setText(tr("script.fix"))
        self.btn_script_apply.setToolTip(tr("script.fix_tip"))
        self.auto_fix_check.setText(tr("script.autofix"))
        self.auto_fix_check.setToolTip(tr("script.autofix_tip"))

        # selected cue panel
        self.edit_label.setText(tr("edit.title"))
        self.edit_hint_label.setText(tr("edit.hint"))
        self.word_table.setHorizontalHeaderLabels(
            [tr("table.word"), tr("table.start"), tr("table.end")])
        self.word_table.setToolTip(tr("table.tip"))
        self.btn_add_word.setText(tr("word.add"))
        self.btn_add_word.setToolTip(tr("word.add_tip"))
        self.btn_del_word.setText(tr("word.delete"))
        self.btn_del_word.setToolTip(tr("word.delete_tip"))
        self.btn_seek_word.setText(tr("word.seek"))
        self.btn_seek_word.setToolTip(tr("word.seek_tip"))

        # status bar / script feedback
        if self._status_key:
            self.status_msg.setText(tr(self._status_key, **self._status_kwargs))
        elif not self.video_path:
            self.status_msg.setText(tr("status.welcome"))
        if self._script_status_key:
            self.script_status.setText(
                tr(self._script_status_key, **self._script_status_kwargs))

    def _wrap(self, emoji: str, widget: QWidget) -> QWidget:
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(QLabel(emoji))
        lay.addWidget(widget)
        box = QWidget()
        box.setLayout(lay)
        return box

    def _build_transport(self) -> QWidget:
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 2, 8, 4)
        lay.setSpacing(6)

        self.btn_prev = QPushButton("⏮")
        self.btn_prev.setFixedWidth(44)
        self.btn_prev.clicked.connect(lambda: self._jump_cue(-1))
        self.btn_play = QPushButton("▶")
        self.btn_play.setFixedWidth(56)
        self.btn_play.clicked.connect(self._toggle_play)
        self.btn_next = QPushButton("⏭")
        self.btn_next.setFixedWidth(44)
        self.btn_next.clicked.connect(lambda: self._jump_cue(1))
        lay.addWidget(self.btn_prev)
        lay.addWidget(self.btn_play)
        lay.addWidget(self.btn_next)

        self.time_label = QLabel("00:00.0 / 00:00.0")
        self.time_label.setMinimumWidth(150)
        self.time_label.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.time_label)

        self.slider = TimelineSlider()
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(
            lambda v: self.player.setPosition(int(v)))
        lay.addWidget(self.slider, 1)

        self.speed_label = QLabel()
        lay.addWidget(self.speed_label)
        self.speed_combo = QComboBox()
        for v in ["0.25", "0.5", "0.75", "1", "1.25", "1.5", "2"]:
            self.speed_combo.addItem(v + "×", float(v))
        self.speed_combo.setCurrentText("1×")
        self.speed_combo.currentIndexChanged.connect(self._on_speed)
        lay.addWidget(self.speed_combo)

        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(100)
        self.vol_slider.setFixedWidth(80)
        self.vol_slider.valueChanged.connect(
            lambda v: self.audio_out.setVolume(v / 100.0))
        lay.addWidget(self.vol_slider)

        self.toggle_preview = QCheckBox()
        self.toggle_preview.setChecked(True)
        lay.addWidget(self.toggle_preview)

        self.loop_cue = QCheckBox()
        lay.addWidget(self.loop_cue)
        return bar

    def _build_cues_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(4)
        self.btn_merge = QPushButton()
        self.btn_merge.clicked.connect(self._merge_cue)
        self.btn_split = QPushButton()
        self.btn_split.clicked.connect(self._split_cue)
        row.addWidget(self.btn_merge)
        row.addWidget(self.btn_split)

        self.btn_del_rep = QPushButton("🗑")
        self.btn_del_rep.setFixedWidth(36)
        self.btn_del_rep.clicked.connect(self._delete_cue)
        row.addWidget(self.btn_del_rep)
        row.addStretch(1)
        lay.addLayout(row)

        self.btn_regroup = QPushButton()
        self.btn_regroup.clicked.connect(self._regroup_cues)
        lay.addWidget(self.btn_regroup)

        self.follow_check = QCheckBox()
        self.follow_check.toggled.connect(self._set_autoscroll)
        lay.addWidget(self.follow_check)

        self.cue_list = QListWidget()
        self.cue_list.currentRowChanged.connect(self._on_cue_row_changed)
        lay.addWidget(self.cue_list, 1)

        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)

        lay.addWidget(self.hint_label)
        return panel

    def _build_style_panel(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        lay_panel = QVBoxLayout(panel)
        scroll.setWidget(panel)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.style_form = form

        # --- visual style --- #
        self.font_combo = QFontComboBox()
        form.addRow("", self.font_combo)

        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(2.0, 14.0)
        self.size_spin.setSingleStep(0.5)
        self.size_spin.setDecimals(1)
        self.size_spin.setSuffix(" %H")
        form.addRow("", self.size_spin)

        self.outline_spin = QDoubleSpinBox()
        self.outline_spin.setRange(0.0, 3.0)
        self.outline_spin.setSingleStep(0.1)
        self.outline_spin.setDecimals(1)
        self.outline_spin.setSuffix(" %H")
        form.addRow("", self.outline_spin)

        self.pos_combo = QComboBox()
        self.pos_combo.addItem("", "bottom")
        self.pos_combo.addItem("", "middle")
        form.addRow("", self.pos_combo)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("", "reveal")
        self.mode_combo.addItem("", "karaoke")
        form.addRow("", self.mode_combo)

        row_col = QHBoxLayout()
        self.color_text = ColorButton(self.style["text_color"])
        self.color_text.colorChanged.connect(self._style_changed)
        self.color_high = ColorButton(self.style["highlight_color"])
        self.color_high.colorChanged.connect(self._style_changed)
        self.lbl_text = QLabel()
        self.lbl_highlight = QLabel()
        row_col.addWidget(self.lbl_text)
        row_col.addWidget(self.color_text)
        row_col.addWidget(self.lbl_highlight)
        row_col.addWidget(self.color_high)
        row_col.addStretch(1)
        self.color_wrap = QWidget()
        self.color_wrap.setLayout(row_col)
        form.addRow("", self.color_wrap)

        self.upper_check = QCheckBox()
        form.addRow(self.upper_check)

        self.strip_check = QCheckBox()
        form.addRow(self.strip_check)

        # --- splitting / regrouping --- #
        self.max_words_spin = QSpinBox()
        self.max_words_spin.setRange(1, 8)
        form.addRow("", self.max_words_spin)

        self.gap_spin = QDoubleSpinBox()
        self.gap_spin.setRange(0.1, 3.0)
        self.gap_spin.setSingleStep(0.1)
        self.gap_spin.setDecimals(1)
        form.addRow("", self.gap_spin)

        self.punct_check = QCheckBox()
        form.addRow(self.punct_check)

        style_box = QWidget()
        style_box.setLayout(form)
        lay_panel.addWidget(style_box)

        # --- original script (Whisper correction without LLM) --- #
        script_wrap = QWidget()
        vs = QVBoxLayout(script_wrap)
        vs.setContentsMargins(10, 0, 10, 10)
        self.script_label = QLabel()
        self.script_label.setStyleSheet("font-weight:600; margin-top:12px;")
        vs.addWidget(self.script_label)
        self.script_hint_label = QLabel()
        self.script_hint_label.setWordWrap(True)
        self.script_hint_label.setStyleSheet("color:#9a9aa0; font-size:11px;")
        vs.addWidget(self.script_hint_label)

        self.script_edit = QPlainTextEdit()
        self.script_edit.setFixedHeight(64)
        self.script_edit.textChanged.connect(self._script_changed)
        vs.addWidget(self.script_edit)

        srow = QHBoxLayout()
        srow.setSpacing(4)
        self.btn_script_load = QPushButton("📄 .txt")
        self.btn_script_load.clicked.connect(self._load_script_file)
        self.btn_script_apply = QPushButton()
        self.btn_script_apply.clicked.connect(self._apply_script_fix_clicked)
        srow.addWidget(self.btn_script_load)
        srow.addWidget(self.btn_script_apply)
        srow.addStretch(1)
        vs.addLayout(srow)

        self.auto_fix_check = QCheckBox()
        self.auto_fix_check.setChecked(True)
        vs.addWidget(self.auto_fix_check)
        self.script_status = QLabel("")
        self.script_status.setWordWrap(True)
        self.script_status.setStyleSheet("color:#9a9aa0; font-size:11px;")
        vs.addWidget(self.script_status)

        lay_panel.addWidget(script_wrap)

        # --- selected cue editing --- #
        self.edit_label = QLabel()
        self.edit_label.setStyleSheet("font-weight:600; margin-top:12px;")
        edit_wrap = QWidget()
        ve = QVBoxLayout(edit_wrap)
        ve.setContentsMargins(10, 0, 10, 10)
        ve.addWidget(self.edit_label)

        self.edit_hint_label = QLabel()
        self.edit_hint_label.setWordWrap(True)
        self.edit_hint_label.setStyleSheet("color:#9a9aa0; font-size:11px;")
        ve.addWidget(self.edit_hint_label)

        self.detail_edit = QPlainTextEdit()
        self.detail_edit.setFixedHeight(76)
        self.detail_edit.textChanged.connect(self._detail_changed)
        ve.addWidget(self.detail_edit)

        self.word_table = QTableWidget(0, 3)
        self.word_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.word_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.word_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.word_table.verticalHeader().setVisible(False)
        self.word_table.itemChanged.connect(self._word_table_changed)
        self.word_table.currentCellChanged.connect(self._word_row_changed)
        ve.addWidget(self.word_table, 1)

        wrow = QHBoxLayout()
        wrow.setSpacing(4)
        self.btn_add_word = QPushButton()
        self.btn_add_word.clicked.connect(self._add_word)
        self.btn_del_word = QPushButton()
        self.btn_del_word.clicked.connect(self._delete_word)
        self.btn_seek_word = QPushButton()
        self.btn_seek_word.clicked.connect(self._seek_selected_word)
        wrow.addWidget(self.btn_add_word)
        wrow.addWidget(self.btn_del_word)
        wrow.addWidget(self.btn_seek_word)
        wrow.addStretch(1)
        ve.addLayout(wrow)

        lay_panel.addWidget(edit_wrap, 1)

        # style connections -> preview/save
        self.font_combo.currentTextChanged.connect(lambda *_: self._style_changed())
        self.size_spin.valueChanged.connect(lambda *_: self._style_changed())
        self.outline_spin.valueChanged.connect(lambda *_: self._style_changed())
        self.pos_combo.currentIndexChanged.connect(lambda *_: self._style_changed())
        self.mode_combo.currentIndexChanged.connect(lambda *_: self._style_changed())
        self.upper_check.toggled.connect(lambda *_: self._style_changed())
        self.strip_check.toggled.connect(lambda *_: self._style_changed())
        self.max_words_spin.valueChanged.connect(lambda *_: self._style_changed())
        self.gap_spin.valueChanged.connect(lambda *_: self._style_changed())
        self.punct_check.toggled.connect(lambda *_: self._style_changed())

        return scroll

    def _apply_style_controls(self):
        st = self.style
        self._set_font_combo(st.get("font_family", "Arial Black"))
        self.size_spin.setValue(float(st.get("font_size_pct", 5.0)))
        self.outline_spin.setValue(float(st.get("outline_pct", 0.8)))
        mode = st.get("mode", "reveal")
        idx = 0 if mode == "reveal" else 1
        self.mode_combo.setCurrentIndex(idx)
        pos = st.get("position", "bottom")
        self.pos_combo.setCurrentIndex(0 if pos == "bottom" else 1)
        self.color_text.blockSignals(True)
        self.color_text.set_color(st.get("text_color", "#FFFFFF"))
        self.color_text.blockSignals(False)
        self.color_high.blockSignals(True)
        self.color_high.set_color(st.get("highlight_color", "#FFE039"))
        self.color_high.blockSignals(False)
        self.upper_check.setChecked(bool(st.get("uppercase", False)))
        self.strip_check.setChecked(bool(st.get("strip_punct", False)))
        self.max_words_spin.setValue(int(st.get("max_words", 3)))
        self.gap_spin.setValue(float(st.get("max_gap", 0.6)))
        self.punct_check.setChecked(bool(st.get("split_punct", True)))

    def _set_font_combo(self, family: str):
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentFont(QFont(family))
        self.font_combo.blockSignals(False)

    # ----------------------------- drag & drop ---------------------------- #
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls() and any(
            Path(u.toLocalFile()).suffix.lower() in VIDEO_EXTS for u in ev.mimeData().urls()
        ):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        for url in ev.mimeData().urls():
            path = url.toLocalFile()
            if Path(path).suffix.lower() in VIDEO_EXTS:
                self._open_video(path)
                ev.acceptProposedAction()
                return

    def _open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.open_video"), str(Path.home()), tr("dialog.video_filter"))
        if path:
            self._open_video(path)

    # ----------------------------- video ----------------------------------- #
    def _open_video(self, path: str):
        path = str(Path(path).resolve())
        if not Path(path).exists():
            self.statusKey("msg.file_not_found")
            return
        self.meta = probe_video(path)
        stem = Path(path).stem
        self.work_dir = WORKSPACE / stem
        self.work_dir.mkdir(parents=True, exist_ok=True)

        self.video_path = path
        self.setWindowTitle(f"Auto-Subtitles 2.1 — {stem}")
        self.load_label.setText(stem)

        self.slider.setMaximum(0)
        self.canvas.clear_frame()  # clear the previous video's frame
        self.canvas.set_native(0, 0)
        self._video_size = QSize()
        self._frames_ok = 0
        self._warned_no_frames = False
        self.player.setSource(QUrl.fromLocalFile(path))
        self.stack.setCurrentIndex(1)

        # reset state then reload the transcription if one exists
        self.words_original = []
        self.cues = []
        self.current_cue_idx = -1
        self.detected_language = None
        self._load_detail(-1)
        loaded = self._load_state()
        if not loaded:
            self.statusKey("msg.video_loaded", w=self.meta["w"], h=self.meta["h"])
        self._slider_refresh()
        self._rebuild_cue_list()
        self._refresh_overlay()
        self._update_enabled()

    def _on_native_size(self, size: QSizeF):
        if size.width() > 1 and size.height() > 1:
            self.canvas.set_native(size.width(), size.height())
            self.meta["w"] = int(size.width())
            self.meta["h"] = int(size.height())
            self._refresh_overlay()

    def _on_player_error(self, err, msg):
        if err != QMediaPlayer.NoError:
            self.statusMessage(tr("msg.preview_error", msg=msg))

    def _on_duration(self, d_ms):
        if d_ms > 50 and self.slider.maximum() == 0:
            self.slider.setMaximum(int(d_ms))
        if d_ms > 50 and not self.meta.get("duration"):
            self.meta["duration"] = d_ms / 1000.0
            self._slider_refresh()

    def _slider_refresh(self):
        dur = float(self.meta.get("duration") or 0)
        if dur > 0:
            self.slider.setMaximum(int(dur * 1000))
            if not self.player.duration():
                pass
        self.slider.set_marks([c["start"] for c in self.cues])

    # ---------------------------- transcription --------------------------- #
    def _start_transcription(self):
        if not self.video_path:
            QMessageBox.warning(self, "Auto-Subtitles", tr("msg.load_first"))
            return
        if self.busy:
            return
        if self.cues and not _confirm(self, tr("msg.retranscribe")):
            return
        self._set_busy(True, tr("msg.transcribing"))
        language = self.lang_combo.currentData() or "auto"
        model = self.model_combo.currentText()
        vad = self.vad_check.isChecked()
        self.worker = TranscribeWorker(self.video_path, model, language, vad)
        self.worker.stage.connect(self.stage_label.setText)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.finished_ok.connect(self._on_transcribe_ok)
        self.worker.failed.connect(self._on_transcribe_failed)
        self.worker.start()

    def _on_transcribe_ok(self, words: List[Dict], meta: Dict):
        # merge words split by an apostrophe (aujourd + 'hui -> aujourd'hui)
        self.words_original = merge_apostrophe_words(sorted(words, key=lambda w: w["start"]))
        self.detected_language = meta.get("language")
        if not self.meta.get("duration") and meta.get("duration"):
            self.meta["duration"] = meta["duration"]
        self._regroup_cues(confirm=False)
        fix_stats = None
        if self.auto_fix_check.isChecked():
            fix_stats = self._apply_script_fix(auto=True)
        self._save_state()
        self._set_busy(False, "")
        n = len(self.cues)
        msg = tr("msg.transcribe_ok", lang=self.detected_language or "?",
                 nw=len(self.words_original), nc=n)
        if fix_stats:
            ok = fix_stats["aligned"] + fix_stats["replaced"]
            msg += tr("msg.transcribe_script", ok=ok,
                      total=fix_stats["script_words"], ins=fix_stats["inserted"])
        self.statusMessage(msg)
        if self.cue_list.count():
            self._on_cue_select(0, seek=False)

    def _on_transcribe_failed(self, msg: str):
        self._set_busy(False, "")
        QMessageBox.critical(self, tr("dialog.transcription"), msg)
        self.statusKey("msg.transcribe_failed")

    def _regroup_cues(self, confirm: bool = True):
        if not self.words_original:
            QMessageBox.information(
                self, tr("dialog.regroup"), tr("msg.no_transcription"))
            return
        if confirm and self.cues and not _confirm(
            self, tr("msg.regroup_confirm")
        ):
            return
        self.cues = group_words(
            self.words_original,
            max_words=self.max_words_spin.value(),
            max_gap=self.gap_spin.value(),
            split_punct=self.punct_check.isChecked(),
        )
        self.current_cue_idx = -1
        self._rebuild_cue_list()
        self._refresh_overlay()
        self._slider_refresh()
        self._update_enabled()
        if self.current_cue_idx < 0 and self.cue_list.count():
            self._on_cue_select(0, seek=False)
        if confirm:
            self.statusKey("msg.regroup_ok", n=len(self.cues))
            self._save_statesafe()

    # ------------------------------ cue list ------------------------------- #
    def _set_autoscroll(self, checked: bool):
        self.autoscroll = bool(checked)

    def _rebuild_cue_list(self):
        self.cue_list.blockSignals(True)
        self.cue_list.clear()
        for i, cue in enumerate(self.cues):
            text = " ".join(w["w"] for w in cue["words"])
            item = QListWidgetItem(f"{i + 1:>3}. {text[:72]}")
            item.setData(Qt.UserRole, i)
            item.setToolTip(f"[{fmt_clock(cue['start'], 2)} → {fmt_clock(cue['end'], 2)}]  {text}")
            self.cue_list.addItem(item)
        if 0 <= self.current_cue_idx < len(self.cues):
            self.cue_list.setCurrentRow(self.current_cue_idx)
        self.cue_list.blockSignals(False)
        self._slider_refresh()

    def _on_cue_row_changed(self, row: int):
        if self._auto_scrolling:
            return
        self._on_cue_select(row, seek=True)

    def _on_cue_select(self, idx: int, seek: bool = True):
        if idx < 0 or idx >= len(self.cues):
            self.current_cue_idx = -1
            self._load_detail(-1)
            return
        self.current_cue_idx = idx
        if self.cue_list.currentRow() != idx:
            self._auto_scrolling = True
            self.cue_list.setCurrentRow(idx)
            self._auto_scrolling = False
        if seek:
            self.player.setPosition(int(self.cues[idx]["start"] * 1000) + 1)
        self._load_detail(idx)
        self._refresh_overlay()
        self._update_enabled()

    # ------------------------------ detail editing ------------------------- #
    def _load_detail(self, idx: int):
        self._detail_updating = True
        if idx < 0 or idx >= len(self.cues):
            self.detail_edit.setPlainText("")
            self.word_table.setRowCount(0)
        else:
            cue = self.cues[idx]
            self.detail_edit.setPlainText(" ".join(w["w"] for w in cue["words"]))
            self._rebuild_word_table()
        self._detail_updating = False

    def _rebuild_word_table(self):
        self._table_updating = True
        self.word_table.setRowCount(0)
        if self.current_cue_idx < 0:
            self._table_updating = False
            return
        cue = self.cues[self.current_cue_idx]
        self.word_table.setRowCount(len(cue["words"]))
        for r, w in enumerate(cue["words"]):
            iw = QTableWidgetItem(w["w"])
            it_s = QTableWidgetItem(f"{w['start']:.3f}")
            it_e = QTableWidgetItem(f"{w['end']:.3f}")
            for col, it in enumerate((iw, it_s, it_e)):
                self.word_table.setItem(r, col, it)
            if r == self.selected_word_row:
                self.word_table.setCurrentCell(r, 0)
        self._table_updating = False

    def _detail_changed(self):
        if self._detail_updating or self.current_cue_idx < 0:
            return
        QTimer.singleShot(120, self._apply_detail_text)

    def _apply_detail_text(self):
        if self._detail_updating or self.current_cue_idx < 0:
            return
        cue = self.cues[self.current_cue_idx]
        tokens = self.detail_edit.toPlainText().split()
        if not tokens:
            return
        self._detail_updating = True
        words = cue["words"]
        if len(tokens) == len(words):
            for w, tok in zip(words, tokens):
                w["w"] = tok
        else:
            # redistribute proportionally to the alphabetical length
            t0 = words[0]["start"]
            t1 = words[-1]["end"]
            span = max(0.05, t1 - t0)
            weights = [max(1.0, len(tok)) for tok in tokens]
            total = sum(weights)
            cum = 0.0
            new_words = []
            for tok, weight in zip(tokens, weights):
                start = t0 + span * cum / total
                cum += weight
                end = min(t1, t0 + span * cum / total)
                if end <= start:
                    end = min(t1, start + 0.02)
                new_words.append({"w": tok, "start": round(start, 3), "end": round(end, 3)})
            cue["words"] = new_words
            cue["start"] = new_words[0]["start"]
            cue["end"] = new_words[-1]["end"]
        self._detail_updating = False
        self._rebuild_word_table()
        self._rebuild_cue_list()
        self._refresh_overlay()
        self._autosave()

    # --------------------------- word-level editing ------------------------ #
    def _word_table_changed(self, item: QTableWidgetItem):
        if self._table_updating or self._detail_updating or self.current_cue_idx < 0:
            return
        cue = self.cues[self.current_cue_idx]
        if not cue["words"]:
            return
        row, col = item.row(), item.column()
        if row >= len(cue["words"]):
            return
        w = cue["words"][row]
        if col == 0:
            self._table_updating = True
            w["w"] = item.text().strip() or w["w"]
            item.setText(w["w"])
            self._table_updating = False
        else:
            try:
                val = float(item.text().replace(",", "."))
            except ValueError:
                self._table_updating = True
                item.setText(f"{w['start' if col == 1 else 'end']:.3f}")
                self._table_updating = False
                return
            if col == 1:
                w["start"] = min(val, w["end"])
            else:
                w["end"] = max(val, w["start"])
            cue["start"] = cue["words"][0]["start"]
            cue["end"] = cue["words"][-1]["end"]
        self._detail_updating = True
        self._load_detail(self.current_cue_idx)
        self._detail_updating = False
        self._rebuild_cue_list()
        self._refresh_overlay()
        self._autosave()

    def _word_row_changed(self, row, col, prev_row=None, prev_col=None):
        self.selected_word_row = row

    def _add_word(self):
        if self.current_cue_idx < 0:
            return
        cue = self.cues[self.current_cue_idx]
        if self.selected_word_row < 0 or self.selected_word_row >= len(cue["words"]):
            QMessageBox.information(self, tr("dialog.add_word"), tr("msg.select_word"))
            return
        text, ok = QInputDialog.getText(self, tr("dialog.new_word"), tr("dialog.word_text"))
        if not ok or not text.strip():
            return
        w = cue["words"][self.selected_word_row]
        mid = (w["start"] + w["end"]) / 2.0
        new = {"w": text.strip(), "start": round(mid, 3), "end": w["end"]}
        w["end"] = round(mid, 3)
        cue["words"].insert(self.selected_word_row + 1, new)
        cue["start"] = cue["words"][0]["start"]
        cue["end"] = cue["words"][-1]["end"]
        self.selected_word_row += 1
        self._after_cue_edit()

    def _delete_word(self):
        if self.current_cue_idx < 0:
            return
        cue = self.cues[self.current_cue_idx]
        if self.selected_word_row < 0 or self.selected_word_row >= len(cue["words"]):
            return
        cue["words"].pop(self.selected_word_row)
        if not cue["words"]:
            self._delete_cue()
            return
        cue["start"] = cue["words"][0]["start"]
        cue["end"] = cue["words"][-1]["end"]
        self.selected_word_row = min(self.selected_word_row, len(cue["words"]) - 1)
        self._after_cue_edit()

    def _seek_selected_word(self):
        if self.current_cue_idx < 0:
            return
        cue = self.cues[self.current_cue_idx]
        if 0 <= self.selected_word_row < len(cue["words"]):
            self.player.setPosition(int(cue["words"][self.selected_word_row]["start"] * 1000))

    def _after_cue_edit(self):
        self._rebuild_cue_list()
        self._load_detail(self.current_cue_idx)
        self._refresh_overlay()
        self._autosave()

    # ------------------------- script correction --------------------------- #
    def _script_changed(self):
        self._update_enabled()
        self._autosave()

    def _load_script_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.open_script"), "", tr("dialog.text_filter"))
        if not path:
            return
        try:
            raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        except Exception as exc:
            QMessageBox.warning(self, tr("dialog.script"),
                                tr("msg.script_read_failed", exc=exc))
            return
        if Path(path).suffix.lower() in (".srt", ".vtt"):
            lines = []
            for ln in raw.splitlines():
                s = ln.strip()
                if not s or s == "WEBVTT" or s.isdigit() or "-->" in s:
                    continue
                lines.append(s)
            raw = "\n".join(lines)
        self.script_edit.setPlainText(raw.strip())
        self.statusKey("msg.script_loaded",
                       n=len(script_tokens(self.script_edit.toPlainText())))

    def _apply_script_fix(self, auto: bool = False) -> Optional[Dict]:
        """Align the current transcription on the script (script text + Whisper timings)."""
        script = self.script_edit.toPlainText().strip()
        if not script:
            if not auto:
                QMessageBox.information(
                    self, tr("dialog.script"), tr("msg.script_required"))
            return None
        if not self.cues:
            if not auto:
                QMessageBox.information(
                    self, tr("dialog.script"), tr("msg.no_transcription_colon"))
            return None
        words = [dict(w) for cue in self.cues for w in cue["words"]]
        new_words, stats = align_script_to_words(script, words)
        if not new_words:
            return None
        self.cues = group_words(
            new_words,
            max_words=self.max_words_spin.value(),
            max_gap=self.gap_spin.value(),
            split_punct=self.punct_check.isChecked(),
        )
        ok = stats["aligned"] + stats["replaced"]
        self._script_status_key = "msg.script_applied"
        self._script_status_kwargs = {
            "ok": ok,
            "total": stats["script_words"],
            "ins": stats["inserted"],
            "kept": stats["kept_whisper"],
        }
        self.script_status.setText(tr(self._script_status_key, **self._script_status_kwargs))
        self._after_cue_edit()
        return stats

    def _apply_script_fix_clicked(self):
        stats = self._apply_script_fix()
        if stats:
            self.statusMessage(self.script_status.text())

    # ------------------------- cue operations ------------------------------ #
    def _merge_cue(self):
        if self.current_cue_idx < 0:
            self.statusKey("msg.select_cue")
            return
        if self.current_cue_idx >= len(self.cues) - 1:
            self.statusKey("msg.last_cue")
            return
        cue = self.cues[self.current_cue_idx]
        nxt = self.cues[self.current_cue_idx + 1]
        cue["words"] = cue["words"] + nxt["words"]
        cue["end"] = nxt["end"]
        del self.cues[self.current_cue_idx + 1]
        self._after_cue_edit()

    def _split_cue(self):
        if self.current_cue_idx < 0:
            self.statusKey("msg.select_cue")
            return
        cue = self.cues[self.current_cue_idx]
        n = len(cue["words"])
        if n < 2:
            self.statusKey("msg.cue_too_short")
            return
        row = self.selected_word_row if 0 <= self.selected_word_row < n else n // 2 - 1
        if row >= n - 1:
            row = n - 2
        first = cue["words"][:row + 1]
        second = cue["words"][row + 1:]
        orig_end = cue["end"]
        cue["words"] = first
        cue["end"] = first[-1]["end"]
        new_cue = {"start": second[0]["start"], "end": orig_end,
                   "words": list(second)}
        self.cues.insert(self.current_cue_idx + 1, new_cue)
        self.selected_word_row = -1
        self._after_cue_edit()

    def _delete_cue(self):
        if self.current_cue_idx < 0:
            return
        del self.cues[self.current_cue_idx]
        self.selected_word_row = -1
        nxt = min(self.current_cue_idx, len(self.cues) - 1)
        self.current_cue_idx = -1
        self._rebuild_cue_list()
        self._refresh_overlay()
        self._update_enabled()
        if nxt >= 0:
            self._on_cue_select(nxt, seek=False)
        self._autosave()

    # ---------------------------- style ----------------------------------- #
    def _style_changed(self, *_):
        self.style = self._read_style()
        self._refresh_overlay()
        self._autosave()

    def _read_style(self) -> Dict:
        st = dict(self.style)
        st["font_family"] = self.font_combo.currentFont().family()
        st["font_size_pct"] = float(self.size_spin.value())
        st["outline_pct"] = float(self.outline_spin.value())
        st["position"] = self.pos_combo.currentData() or "bottom"
        st["mode"] = self.mode_combo.currentData() or "reveal"
        st["text_color"] = self.color_text.hex
        st["highlight_color"] = self.color_high.hex
        st["uppercase"] = self.upper_check.isChecked()
        st["strip_punct"] = self.strip_check.isChecked()
        st["max_words"] = int(self.max_words_spin.value())
        st["max_gap"] = float(self.gap_spin.value())
        st["split_punct"] = self.punct_check.isChecked()
        return st

    def _refresh_overlay(self, *_):
        if self.busy:
            return
        self.canvas.set_overlay(
            self.cues, self.player.position() / 1000.0 if self.player.position() else 0.0,
            self.style, self.toggle_preview.isChecked())

    # ---------------------------- playback --------------------------------- #
    def _toggle_play(self):
        if not self.video_path:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.btn_play.setText("▶")
        else:
            self.player.play()
            self.btn_play.setText("⏸")

    def _on_speed(self):
        self.player.setPlaybackRate(float(self.speed_combo.currentData() or 1.0))

    def _nudge(self, delta: float):
        ms = self.player.position() + int(delta * 1000)
        self.player.setPosition(max(0, ms))

    def _jump_cue(self, direction: int):
        if not self.cues:
            return
        t = self.player.position() / 1000.0
        if direction < 0:
            targets = [c["start"] for c in self.cues if c["start"] < t - 0.05]
            target = max(targets) if targets else 0.0
        else:
            targets = [c["start"] for c in self.cues if c["start"] > t + 0.05]
            target = min(targets) if targets else self.cues[-1]["start"]
        self.player.setPosition(int(target * 1000) + 1)

    def _on_position(self, ms: int):
        secs = ms / 1000.0
        # self-diagnostic: media is playing but no video frame was received
        if (self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
                and ms > 2500 and self._frames_ok == 0
                and not self._warned_no_frames and self.meta.get("w")):
            self._warned_no_frames = True
            self.statusKey("msg.no_frames")
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.time_label.setText(
            f"{fmt_clock(secs)} / {fmt_clock(self.meta.get('duration') or 0)}")
        self.canvas.set_overlay(self.cues, secs, self.style,
                                self.toggle_preview.isChecked())
        idx = active_cue_index(self.cues, secs)
        if idx != self._last_playing_row:
            self._last_playing_row = idx
            if idx >= 0 and self.autoscroll:
                self._auto_scrolling = True
                item = self.cue_list.item(idx)
                if item:
                    self.cue_list.setCurrentRow(idx)
                    self.cue_list.scrollToItem(item, QAbstractItemView.PositionAtCenter)
                self._auto_scrolling = False
        # loop the selected cue
        if self.loop_cue.isChecked() and self.current_cue_idx >= 0:
            cue = self.cues[self.current_cue_idx]
            if cue and secs > cue["end"]:
                self.player.setPosition(int(cue["start"] * 1000) + 1)

    # ---------------------------- busy / helpers --------------------------- #
    def _set_busy(self, busy: bool, stage: str):
        self.busy = busy
        self.progress.setVisible(busy)
        self.progress.setValue(0 if busy else 0)
        self.stage_label.setText(stage if busy else "")
        for act in (self.act_open, self.act_transcribe, self.act_export_mp4,
                    self.act_export_srt, self.act_export_ass):
            act.setEnabled(not busy)
        self._update_enabled()

    def _update_enabled(self):
        has = bool(self.video_path)
        has_cues = bool(self.cues)
        for w in (self.act_transcribe, self.act_export_mp4,
                  self.act_export_srt, self.act_export_ass):
            w.setEnabled(has and not self.busy)
        for b in (self.btn_merge, self.btn_split, self.btn_del_rep,
                  self.btn_regroup, self.btn_add_word, self.btn_del_word,
                  self.btn_seek_word, self.btn_script_load):
            b.setEnabled(has and not self.busy)
        self.btn_script_apply.setEnabled(
            has_cues and not self.busy
            and bool(self.script_edit.toPlainText().strip()))
        self.btn_play.setEnabled(has)
        self.btn_prev.setEnabled(has)
        self.btn_next.setEnabled(has)
        self.cue_list.setEnabled(has_cues)

    def statusMessage(self, text: str):
        """Show an already-translated status message."""
        self.status_msg.setText(text)
        self._status_key = None
        self._status_kwargs = {}

    def statusKey(self, key: str, **kwargs):
        """Show a translatable status message (re-applied on language change)."""
        self._status_key = key
        self._status_kwargs = kwargs
        self.status_msg.setText(tr(key, **kwargs))

    def _player_time(self) -> float:
        return self.player.position() / 1000.0

    # ----------------------------- persistence ----------------------------- #
    def _transcript_path(self) -> Optional[Path]:
        if not self.work_dir:
            return None
        return self.work_dir / "transcript.json"

    def _load_state(self) -> bool:
        path = self._transcript_path()
        if not path or not path.exists():
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.style = {**DEFAULT_STYLE, **data.get("style", {})}
            # words + cues: idempotent apostrophe merge (older files)
            self.words_original = merge_apostrophe_words(data.get("words") or [])
            self.cues = merge_apostrophe_cues(data.get("cues") or [])
            self.detected_language = data.get("language")
            if data.get("meta", {}).get("duration") and not self.meta.get("duration"):
                self.meta["duration"] = data["meta"]["duration"]
            self.script_edit.blockSignals(True)
            self.script_edit.setPlainText(data.get("script") or "")
            self.script_edit.blockSignals(False)
            self.auto_fix_check.setChecked(bool(data.get("auto_fix_script", True)))
            self._apply_style_controls()
            self._update_enabled()
            lang = (tr("msg.state_loaded_lang", lang=self.detected_language)
                    if self.detected_language else "")
            self.statusKey("msg.state_loaded", n=len(self.cues), lang=lang)
            if self.cues and self.cue_list.count() and self.current_cue_idx < 0:
                self.current_cue_idx = -1
            return True
        except Exception as exc:
            self.statusMessage(tr("msg.state_unreadable", exc=exc))
            return False

    def _autosave(self):
        if self.video_path:
            self.autosave_timer.start()

    def _save_statesafe(self):
        if self.video_path:
            self._save_state()

    def _save_state(self):
        path = self._transcript_path()
        if not path:
            return
        data = {
            "version": 1,
            "video": self.video_path,
            "meta": self.meta,
            "language": self.detected_language,
            "style": self.style,
            "words": self.words_original,
            "cues": self.cues,
            "script": self.script_edit.toPlainText(),
            "auto_fix_script": self.auto_fix_check.isChecked(),
        }
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                            encoding="utf-8")
        except Exception as exc:
            self.statusMessage(tr("msg.save_failed", exc=exc))

    # ------------------------------ exports -------------------------------- #
    @staticmethod
    def _default_export_dir() -> Optional[Path]:
        return None

    def _export_dir(self) -> Optional[Path]:
        if not self.work_dir:
            return None
        out = self.work_dir / "exports"
        out.mkdir(parents=True, exist_ok=True)
        return out

    def _check_export(self) -> bool:
        if not self.cues:
            QMessageBox.information(
                self, tr("dialog.export"), tr("msg.nothing_to_export"))
            return False
        return True

    def _export_srt(self):
        if not self._check_export():
            return
        out_dir = self._export_dir()
        stem = Path(self.video_path).stem if self.video_path else tr("default_stem")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("dialog.save_srt"), str(out_dir / f"{stem}.srt"),
            tr("dialog.srt_filter"))
        if not path:
            return
        Path(path).write_text(
            build_srt(self.cues, uppercase=self.style["uppercase"],
                      strip_punct=self.style.get("strip_punct", False)),
            encoding="utf-8")
        self.statusKey("msg.srt_written", path=path)

    def _export_ass(self):
        if not self._check_export():
            return
        out_dir = self._export_dir()
        stem = Path(self.video_path).stem if self.video_path else tr("default_stem")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("dialog.save_ass"), str(out_dir / f"{stem}.ass"),
            tr("dialog.ass_filter"))
        if not path:
            return
        text = build_ass(self.cues, self.meta["w"], self.meta["h"], self.style)
        Path(path).write_text(text, encoding="utf-8")
        self.statusKey("msg.ass_written", path=path)

    def _export_mp4(self):
        if not self._check_export() or not self.video_path or self.busy:
            return
        out_dir = self._export_dir()
        stem = Path(self.video_path).stem
        out_path, _ = QFileDialog.getSaveFileName(
            self, tr("dialog.save_video"),
            str(out_dir / f"{stem}-ST.mp4"), tr("dialog.mp4_filter"))
        if not out_path:
            return
        out_path = str(Path(out_path).with_suffix(".mp4"))
        ass_path = str(Path(out_path).with_suffix(".ass"))
        try:
            text = build_ass(self.cues, self.meta["w"], self.meta["h"], self.style)
            Path(ass_path).write_text(text, encoding="utf-8")
        except Exception as exc:
            QMessageBox.critical(self, tr("dialog.export"),
                                 tr("msg.ass_write_failed", exc=exc))
            return
        duration = float(self.meta.get("duration") or 0)
        self._set_busy(True, tr("msg.rendering"))
        self.render = RenderWorker(self.video_path, ass_path, out_path, duration)
        self.render.stage.connect(self.stage_label.setText)
        self.render.progress.connect(self.progress.setValue)
        self.render.finished_ok.connect(self._on_render_ok)
        self.render.failed.connect(self._on_render_failed)
        self.render.start()

    def _on_render_ok(self, out_path: str):
        self._set_busy(False, "")
        self.statusKey("msg.mp4_ready", path=out_path)
        QMessageBox.information(self, tr("dialog.export_mp4"),
                                tr("msg.mp4_done", path=out_path))
        try:
            subprocess.Popen(["explorer", "/select,", out_path])
        except Exception:
            pass

    def _on_render_failed(self, msg: str):
        self._set_busy(False, "")
        QMessageBox.critical(self, tr("dialog.render_mp4"), msg)

    # ------------------------------ shutdown -------------------------------- #
    def closeEvent(self, ev):
        if self.render and self.render.isRunning():
            self.render.request_stop()
        self._save_state()
        super().closeEvent(ev)


def _confirm(parent, text: str) -> bool:
    ans = QMessageBox.question(parent, "Auto-Subtitles", text,
                               QMessageBox.Yes | QMessageBox.No)
    return ans == QMessageBox.Yes
