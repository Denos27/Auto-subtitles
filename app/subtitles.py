"""Subtitle utilities: word grouping, SRT, ASS and preview.

Shared by the interface (real-time preview) and the exports
(SRT/ASS + ffmpeg burn-in) to guarantee identical rendering.
"""

from __future__ import annotations

import unicodedata
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

PUNCT_END = (".", "!", "?", "…", ",", ";", ":")
# minimum pause (s) after punctuation before splitting a cue
MIN_PAUSE_AFTER_PUNCT = 0.15
# punctuation removed from display when style["strip_punct"] is active
# (the apostrophe is NOT included: it is part of words like "aujourd'hui")
STRIP_CHARS = ",.;:!?…«»()[]\"“”„«»"
# apostrophes recognized for merging words split by Whisper
APOS_CHARS = ("'", "’", "ʼ")

DEFAULT_STYLE: Dict = {
    "font_family": "Arial Black",
    "font_size_pct": 5.0,      # % of the video height
    "outline_pct": 0.8,        # outline thickness, % of the height
    "position": "bottom",      # "bottom" | "middle"
    "mode": "reveal",          # "reveal" (word by word) | "karaoke" (highlighted)
    "text_color": "#FFFFFF",
    "highlight_color": "#FFE039",
    "secondary_color": "#BBBBBB",  # words not yet spoken (karaoke mode)
    "uppercase": False,
    "strip_punct": False,      # remove . , ! ? … from subtitles (Shorts style)
    "max_words": 3,
    "split_punct": True,
    "max_gap": 0.60,           # speech gap (s) that splits a cue
}


def strip_punctuation(text: str) -> str:
    """Strip punctuation at the start/end of a word (never the apostrophe)."""
    return (text or "").strip().strip(STRIP_CHARS).strip()


def merge_apostrophe_words(words: List[Dict]) -> List[Dict]:
    """Merge words that Whisper splits on an apostrophe.

    E.g. "aujourd" + "'hui" -> a single word "aujourd'hui" spanning
    [start of the first, end of the last]: the word can no longer be split
    across cues or displayed in two pieces. Idempotent.
    """
    out: List[Dict] = []
    for src in words:
        text = str(src.get("w") or "").strip()
        if not text:
            continue
        start = float(src.get("start") or 0.0)
        end = float(src.get("end") or start)
        if out:
            prev = out[-1]
            if text[0] in APOS_CHARS or any(prev["w"].endswith(a) for a in APOS_CHARS):
                prev["w"] += text
                prev["end"] = max(prev["end"], end)
                continue
        out.append({"w": text, "start": start, "end": end})
    return out


def merge_apostrophe_cues(cues: List[Dict]) -> List[Dict]:
    """Cue-level version of merge_apostrophe_words, for transcriptions
    loaded from transcript.json (idempotent, preserves the cue split):
    merges inside each cue first, then merges two consecutive cues when
    their boundary cuts an apostrophized word."""
    out: List[Dict] = []
    for cue in cues:
        words = merge_apostrophe_words(cue.get("words") or [])
        start = float(cue.get("start") or (words[0]["start"] if words else 0.0))
        end = float(cue.get("end") or (words[-1]["end"] if words else start))
        if words and out:
            prev = out[-1]
            plw = prev["words"][-1] if prev["words"] else None
            if plw and (words[0]["w"][:1] in APOS_CHARS
                        or any(plw["w"].endswith(a) for a in APOS_CHARS)):
                plw["w"] += words[0]["w"]
                plw["end"] = max(plw["end"], words[0]["end"])
                prev["words"].extend(words[1:])
                prev["end"] = max(prev["end"], end)
                continue
        out.append({"start": start, "end": end, "words": words})
    return out


def display_word(word_text: str, style: Dict) -> str:
    """Displayed text of a word, according to the style (case, punctuation)."""
    text = str(word_text or "").strip()
    if style.get("strip_punct"):
        text = strip_punctuation(text)
    if style.get("uppercase"):
        text = text.upper()
    return text


def group_words(
    words: List[Dict],
    max_words: int = 3,
    max_gap: float = 0.60,
    split_punct: bool = True,
) -> List[Dict]:
    """Turn a flat list of timestamped words into cues.

    Each cue = {"start": float, "end": float, "words": [word, ...]}
    Input words are not modified (copies).
    """
    clean: List[Dict] = []
    for src in words:
        text = str(src.get("w") or "").strip()
        if not text:
            continue
        start = float(src.get("start") or 0.0)
        end = float(src.get("end") or start)
        if end < start:
            end = start + 0.10
        clean.append({"w": text, "start": start, "end": end})

    cues: List[Dict] = []
    cur: List[Dict] = []
    n = len(clean)
    for i, w in enumerate(clean):
        cur.append(w)
        if i + 1 >= n:
            close = True
        else:
            nxt = clean[i + 1]
            gap = nxt["start"] - w["end"]
            if len(cur) >= max_words:
                close = True
            elif gap >= max_gap:
                close = True
            elif split_punct and w["w"].rstrip()[-1:] in PUNCT_END and gap >= MIN_PAUSE_AFTER_PUNCT:
                close = True
            else:
                close = False
        if close and cur:
            cues.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": cur})
            cur = []
    if cur:
        cues.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": cur})
    return cues


# --------------------------------------------------------------------------- #
#  Timings / formats
# --------------------------------------------------------------------------- #

def fmt_srt_time(t: float) -> str:
    total = max(0, int(round(t * 1000)))
    h, rem = divmod(total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ass_time(t: float) -> str:
    centis = max(0, int(round(t * 100)))
    s, cs = divmod(centis, 100)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


# --------------------------------------------------------------------------- #
#  SRT
# --------------------------------------------------------------------------- #

def build_srt(cues: List[Dict], uppercase: bool = False, strip_punct: bool = False) -> str:
    out: List[str] = []
    st = {"uppercase": uppercase, "strip_punct": strip_punct}
    for i, cue in enumerate(cues, 1):
        words = [display_word(w["w"], st) for w in cue["words"]]
        text = " ".join(t for t in words if t)
        if uppercase:
            text = text.upper()
        out.append(str(i))
        out.append(f"{fmt_srt_time(cue['start'])} --> {fmt_srt_time(cue['end'])}")
        out.append(text)
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# --------------------------------------------------------------------------- #
#  ASS (ffmpeg burn-in: rendering identical to the preview)
# --------------------------------------------------------------------------- #

def _ass_color(hex_rgb: str, alpha: int = 0) -> str:
    """'#rrggbb' -> ASS color '&H<title>aa</title>bbggrr'. alpha 0 = opaque."""
    hx = (hex_rgb or "#FFFFFF").lstrip("#")
    if len(hx) != 6:
        hx = "FFFFFF"
    r, g, b = hx[0:2].upper(), hx[2:4].upper(), hx[4:6].upper()
    a = max(0, min(255, int(alpha)))
    return f"&H{a:02X}{b}{g}{r}"


def _esc(text: str) -> str:
    return text.replace("{", "[{").replace("}", "]}").replace("\\", "")


def ass_style_params(style: Dict, video_w: int, video_h: int) -> Dict:
    """Rendering parameters derived from style + resolution (shared preview/ASS)."""
    font_px = max(8, int(round(video_h * float(style["font_size_pct"]) / 100.0)))
    outline_px = max(0.5, video_h * float(style["outline_pct"]) / 100.0)
    h_margin = int(round(video_w * 0.04))
    if style.get("position", "bottom") == "middle":
        alignment = 5
        v_margin = 0
    else:
        alignment = 2
        v_margin = int(round(video_h * 0.10))
    return {
        "font_px": font_px,
        "outline_px": round(outline_px, 1),
        "h_margin": h_margin,
        "v_margin": v_margin,
        "alignment": alignment,
        "font_family": style.get("font_family") or "Arial Black",
        "text_color": _ass_color(style.get("text_color") or "#FFFFFF"),
        "highlight_color": _ass_color(style.get("highlight_color") or "#FFE039"),
        "secondary_color": _ass_color(style.get("secondary_color") or "#BBBBBB"),
    }


def ass_cue_text(cue: Dict, style: Dict) -> str:
    """ASS text of a cue with karaoke tags (\\ko / \\k).

    Reveal:  word hidden until its spoken moment, then shown.
    Karaoke: whole cue visible, current/past words highlighted.
    """
    mode = style.get("mode") or "reveal"
    words = cue["words"]
    tag = "ko" if mode == "reveal" else "k"
    # words actually displayed: punctuation-only entries are ignored,
    # karaoke tags stay aligned with the times of the kept words
    kept: List[tuple] = []
    for w in words:
        wt = _esc(display_word(w["w"], style))
        if wt:
            kept.append((wt, w))
    parts: List[str] = []
    for i, (wt, w) in enumerate(kept):
        next_start = kept[i + 1][1]["start"] if i + 1 < len(kept) else cue["end"]
        dur = max(1, int(round((next_start - w["start"]) * 100)))
        parts.append("{\\" + tag + str(dur) + "}" + wt + " ")
    return "".join(parts).rstrip()


def build_ass(cues: List[Dict], video_w: int, video_h: int, style: Dict) -> str:
    p = ass_style_params(style, video_w, video_h)
    mode = style.get("mode") or "reveal"
    if mode == "karaoke":
        # before speech: light gray (secondary), after: highlight color
        secondary = p["secondary_color"]
        primary = p["highlight_color"]
    else:
        # before speech: invisible (alpha FF), after: text color
        secondary = _ass_color("#FFFFFF", 0xFF)
        primary = p["text_color"]

    header = (
        "[Script Info]\n"
        "; Auto-Subtitles\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {int(video_w)}\n"
        f"PlayResY: {int(video_h)}\n"
        "WrapStyle: 0\n"
        "ScaleBorderAndShadow: yes\n"
        "YCbCr Matrix: TV.709\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: TT,{p['font_family']},{p['font_px']},{primary},{secondary},"
        f"&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,{p['outline_px']},0,"
        f"{p['alignment']},{p['h_margin']},{p['h_margin']},{p['v_margin']},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    dialogue_lines: List[str] = []
    for cue in cues:
        text = ass_cue_text(cue, style)
        if not text.strip():
            continue
        dialogue_lines.append(
            f"Dialogue: 0,{fmt_ass_time(cue['start'])},{fmt_ass_time(cue['end'])},TT,,0,0,0,,{text}"
        )
    return header + "\n".join(dialogue_lines) + "\n"


# --------------------------------------------------------------------------- #
#  Real-time preview: state of each word at time t
# --------------------------------------------------------------------------- #

def word_states(cue: Dict, t: float) -> List[Dict]:
    """For each word in a cue: "upcoming" / "active" / "spoken"."""
    out: List[Dict] = []
    for w in cue["words"]:
        if t < w["start"] - 0.017:
            state = "upcoming"
        elif t <= w["end"]:
            state = "active"
        else:
            state = "spoken"
        out.append({"w": w, "state": state})
    return out


def active_cue_index(cues: List[Dict], t: Optional[float]) -> int:
    """Index of the active cue at time t (-1 if none)."""
    if t is None:
        return -1
    if cues and t > cues[-1]["end"] + 0.001:
        return -1
    for i, cue in enumerate(cues):
        if cue["start"] <= t:
            if t <= cue["end"]:
                return i
        elif cue["start"] > t:
            return i - 1
    return min(0, len(cues) - 1) if cues else -1


# --------------------------------------------------------------------------- #
#  Original-script correction (sequence alignment, no LLM)
# --------------------------------------------------------------------------- #

def _norm_token(text: str) -> str:
    """Comparison key for a word: lowercased, with accents and typographic
    apostrophes neutralized (the displayed text stays the script's)."""
    t = (text or "").casefold().replace("’", "'").replace("ʼ", "'")
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return "".join(ch for ch in t if ch.isalnum() or ch == "'")


def script_tokens(text: str) -> List[str]:
    """Displayable tokens of the script.

    Punctuation-only tokens are ignored, except detached final punctuation
    ("amis !", "Suite…") which is reattached to the previous word so that
    cue splitting and punctuation stripping keep working.
    """
    out: List[str] = []
    for raw in (text or "").split():
        tok = raw.strip()
        if not tok:
            continue
        if not _norm_token(tok):
            if out and all(ch in PUNCT_END or ch == "»" for ch in tok):
                out[-1] += tok  # detached punctuation: reattached to previous word
            continue
        out.append(tok)
    return out


def align_script_to_words(
    script_text: str,
    words: List[Dict],
    drop_extra: bool = False,
) -> Tuple[List[Dict], Dict]:
    """Correct the Whisper transcription using the original script.

    Sequence alignment (difflib) between Whisper's timestamped words and
    the script tokens:
      - match              -> script text, Whisper timings unchanged
      - replacement        -> script text, Whisper timings spread over the cluster
                              (e.g. "a live" -> "alive" keeps [start..end])
      - extra Whisper word -> kept as-is (may be real speech),
                              or dropped if drop_extra=True
      - untimed script word -> timing interpolated in the nearby gap

    Returns (new_words, stats). Arguments are not modified.
    """
    s_toks = script_tokens(script_text)
    s_norms = [_norm_token(t) for t in s_toks]
    w_norms = [_norm_token(w.get("w") or "") for w in words]

    out: List[Dict] = []
    stats: Dict = {
        "script_words": len(s_toks),
        "aligned": 0,      # exact matches (up to normalization)
        "replaced": 0,     # script words placed on different Whisper words
        "kept_whisper": 0, # Whisper words with no equivalent, kept
        "dropped_whisper": 0,
        "inserted": 0,     # script words without Whisper timing (interpolated)
    }

    def add_span(text: str, start: float, end: float) -> None:
        start = max(0.0, float(start))
        end = float(end)
        if out and start < out[-1]["end"]:
            start = out[-1]["end"]
        if end < start + 0.02:
            end = start + 0.02
        out.append({"w": text, "start": round(start, 3), "end": round(end, 3)})

    def distribute(texts: List[str], start: float, end: float) -> None:
        """Distribute texts over [start, end] proportionally to their length."""
        if not texts:
            return
        weights = [max(1.0, float(len(_norm_token(t)))) for t in texts]
        total = sum(weights)
        span = max(0.04 * len(texts), float(end) - float(start))
        cur = float(start)
        for tok, wgt in zip(texts, weights):
            piece = span * (wgt / total)
            add_span(tok, cur, cur + piece)
            cur += piece

    def group_span(grp: List[Dict]) -> tuple:
        return float(grp[0]["start"]), float(grp[-1]["end"])

    sm = SequenceMatcher(None, w_norms, s_norms, autojunk=False)
    wi = 0
    for tag, w1, w2, s1, s2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(w2 - w1):
                w = words[w1 + k]
                add_span(s_toks[s1 + k], float(w["start"]), float(w["end"]))
                stats["aligned"] += 1
            wi = w2
        elif tag == "replace":
            wr = list(words[w1:w2])
            sr = list(s_toks[s1:s2])
            stats["replaced"] += len(sr)
            if len(wr) == len(sr):
                for w, tok in zip(wr, sr):
                    add_span(tok, float(w["start"]), float(w["end"]))
            elif len(wr) > len(sr):
                # several Whisper words for one script chunk: group them
                # proportionally to the script token lengths
                weights = [max(1.0, float(len(_norm_token(t)))) for t in sr]
                total = sum(weights)
                pos = 0
                for j, tok in enumerate(sr):
                    if j + 1 == len(sr):
                        grp = wr[pos:]
                        pos = len(wr)
                    else:
                        take = min(len(wr) - pos,
                                   max(1, int(round(len(wr) * weights[j] / total))))
                        grp = wr[pos:pos + take]
                        pos += take
                    start, end = group_span(grp)
                    add_span(tok, start, end)
            else:
                start, end = group_span(wr)
                distribute(sr, start, end)
            wi = w2
        elif tag == "delete":
            # Whisper words with no equivalent in the script
            for w in words[w1:w2]:
                if drop_extra:
                    stats["dropped_whisper"] += 1
                else:
                    out.append({"w": str(w.get("w") or ""),
                                "start": float(w["start"]),
                                "end": float(w["end"])})
                    stats["kept_whisper"] += 1
            wi = w2
        elif tag == "insert":
            # script tokens Whisper did not timestamp: interpolate
            # in the gap between the previous word and the next Whisper word
            sr = list(s_toks[s1:s2])
            stats["inserted"] += len(sr)
            prev_end = out[-1]["end"] if out else 0.0
            nxt = words[wi] if wi < len(words) else None
            gap_end = float(nxt["start"]) if nxt else prev_end + 0.40 * len(sr)
            distribute(sr, prev_end, gap_end)
    return out, stats
