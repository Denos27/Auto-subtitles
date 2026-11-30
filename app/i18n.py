"""Internationalization (i18n) for Auto-Subtitles.

English is the default interface language; French is available as an option.
The selected language is persisted in ``settings.json`` next to ``main.py``.

This module intentionally has no Qt dependency so it can be imported from
the GUI, from background workers and from the entry point alike.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

APP_ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = APP_ROOT / "settings.json"

DEFAULT_LANGUAGE = "en"

# Languages offered for the *interface* (native names stay untranslated).
UI_LANGUAGES: Tuple[Tuple[str, str], ...] = (
    ("en", "🇬🇧 English"),
    ("fr", "🇫🇷 Français"),
)

STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        # application / toolbar
        "app.title": "Auto-Subtitles 2.1 — dynamic subtitles",
        "status.welcome": "Drop a video into the window…",
        "action.open": "📂 Open video…",
        "action.analyze": "🔎 Analyze",
        "action.export_mp4": "🎬 Export MP4",
        "tip.model": "Whisper model (int8 CPU).\n"
                     "tiny = very fast / base / small = good balance (recommended)\n"
                     "medium = slower but more accurate.",
        "tip.language": "Video language (speeds up transcription)",
        "tip.vad": "Filters out silence/music before transcription\n"
                   "(useful for noisy videos)",
        "hint.drop": "🎬  Drop a video here\n(or click \"Open video…\")",
        "dock.cues": "Cues",
        "dock.style": "Style & transcription",

        # transport
        "transport.prev": "Previous cue",
        "transport.play": "Space: play / pause",
        "transport.next": "Next cue",
        "transport.speed": "Speed",
        "transport.volume": "Volume",
        "transport.preview": "Preview",
        "transport.preview_tip": "Show/hide subtitles in the preview",
        "transport.loop": "🔁 Loop cue",
        "transport.loop_tip": "Replay the selected cue in a loop\n(to fine-tune timings)",

        # cues panel
        "cues.merge": "↔ Merge",
        "cues.merge_tip": "Merge the selected cue with the next one",
        "cues.split": "✂ Split",
        "cues.split_tip": "Split the cue after the selected word\n(middle if no word is selected)",
        "cues.delete_tip": "Delete the cue (e.g. Whisper hallucination)",
        "cues.regroup": "⟳ Regenerate splitting",
        "cues.regroup_tip": "Rebuild the cues from the original transcription\n"
                            "using the style panel settings. Overwrites manual merges/splits.",
        "cues.follow": "Follow playback (auto-scroll)",
        "cues.hint": "Click a cue = move the playhead.\n"
                     "The spoken word is highlighted during playback.",

        # style panel
        "style.font": "Font",
        "style.font_tip": "Font used for all subtitles",
        "style.font_size": "Font size",
        "style.font_size_tip": "Font size (% of video height)",
        "style.outline": "Outline",
        "style.outline_tip": "Black outline thickness",
        "style.position": "Position",
        "style.pos_bottom": "Bottom of screen",
        "style.pos_middle": "Middle of screen",
        "style.mode": "Animation",
        "style.mode_reveal": "Word by word (revealed)",
        "style.mode_karaoke": "Karaoke (highlighted)",
        "style.text": "Text",
        "style.highlight": "Highlight",
        "style.colors": "Colors",
        "style.color_text_tip": "Text color",
        "style.color_high_tip": "Color of the spoken word (karaoke mode)",
        "style.uppercase": "UPPERCASE",
        "style.uppercase_tip": "Force uppercase (TikTok style)",
        "style.strip_punct": "Remove punctuation",
        "style.strip_punct_tip": "Removes . , ! ? … ; : from displayed words\n"
                                 "(apostrophes are kept: aujourd'hui)",
        "style.max_words": "Max words / cue",
        "style.max_words_tip": "Maximum number of words per cue\n(applied when regrouping)",
        "style.gap": "Silence split",
        "style.gap_tip": "Speech gap (in seconds) that splits a cue",
        "style.split_punct": "Split at punctuation",
        "style.split_punct_tip": "Split the cue after . , ! ? followed by a short pause",

        # script correction panel
        "script.title": "📜 Original script",
        "script.hint": "Text read in the video: after analysis, the displayed words "
                       "follow the script (timings still come from Whisper). "
                       "Automatic alignment, no LLM.",
        "script.placeholder": "Paste the script here, or load a .txt…",
        "script.load_tip": "Load the script from a file\n"
                           "(.txt, .md, .srt, .vtt — timecodes ignored)",
        "script.fix": "✨ Fix with script",
        "script.fix_tip": "Replaces the word text with the script's text (automatic alignment).\n"
                          "Whisper timings are kept; cue splitting is recalculated.\n"
                          "Tip: \"Regenerate splitting\" starts again from raw Whisper.",
        "script.autofix": "Auto-fix after analysis",
        "script.autofix_tip": "Apply the script correction automatically after each transcription",

        # detail editing panel
        "edit.title": "✍ Selected cue",
        "edit.hint": "Edit the text: timings are redistributed automatically between words.",
        "table.word": "Word",
        "table.start": "Start",
        "table.end": "End",
        "table.tip": "Double-click to edit a word or its timings.\n"
                     "The selected word is used by \"✂ Split\", \"➕\" and \"🗑\".",
        "word.add": "➕ Word",
        "word.add_tip": "Add a word after the selected word\n(splits that word's timing)",
        "word.delete": "🗑 Word",
        "word.delete_tip": "Delete the selected word",
        "word.seek": "⤓ Seek",
        "word.seek_tip": "Move playback to the start of the selected word",

        # dialogs / file filters
        "dialog.color": "Choose a color",
        "dialog.open_video": "Open a video",
        "dialog.open_script": "Open script",
        "dialog.video_filter": "Video (*.mp4 *.mov *.mkv *.webm *.m4v *.avi *.mpg *.mpeg *.ts *.wmv)",
        "dialog.text_filter": "Text (*.txt *.md *.srt *.vtt);;All files (*)",
        "dialog.save_srt": "Save SRT",
        "dialog.save_ass": "Save ASS",
        "dialog.save_video": "Save subtitled video",
        "dialog.srt_filter": "SRT subtitles (*.srt)",
        "dialog.ass_filter": "ASS subtitles (*.ass)",
        "dialog.mp4_filter": "MP4 video (*.mp4)",
        "dialog.add_word": "Add word",
        "dialog.new_word": "New word",
        "dialog.word_text": "Word text:",
        "dialog.script": "Script",
        "dialog.export": "Export",
        "dialog.export_mp4": "Export MP4",
        "dialog.render_mp4": "MP4 render",
        "dialog.transcription": "Transcription",
        "dialog.regroup": "Regrouping",

        # status / messages
        "msg.file_not_found": "File not found.",
        "msg.video_loaded": "Video loaded ({w}×{h}) — click \"Analyze\" to transcribe.",
        "msg.preview_error": "⚠ Preview unavailable (codec?) — transcription and export "
                             "still work. ({msg})",
        "msg.load_first": "Load a video first (drag & drop).",
        "msg.retranscribe": "Transcribe this video again? A new splitting will replace the existing one.",
        "msg.transcribing": "Transcribing…",
        "msg.transcribe_ok": "Transcription complete — language: {lang} — {nw} words — {nc} cues.",
        "msg.transcribe_script": " ✨ Script: {ok}/{total} words aligned, {ins} interpolated.",
        "msg.transcribe_failed": "Transcription failed.",
        "msg.no_transcription": "No transcription. Click \"Analyze\" first.",
        "msg.no_transcription_colon": "No transcription: click \"Analyze\" first.",
        "msg.regroup_confirm": "Regenerate the splitting?\nManual merges/splits will be lost.",
        "msg.regroup_ok": "Splitting regenerated: {n} cues.",
        "msg.select_word": "Select a word in the table first.",
        "msg.script_required": "Paste or load the original script first.",
        "msg.script_loaded": "Script loaded: {n} words.",
        "msg.script_applied": "Script applied: {ok}/{total} words aligned, {ins} interpolated, "
                              "{kept} Whisper words kept.",
        "msg.select_cue": "Select a cue.",
        "msg.last_cue": "Last cue: nothing to merge.",
        "msg.cue_too_short": "The cue has fewer than 2 words.",
        "msg.no_frames": "⚠ No video frame received from the player — the preview will stay "
                         "black. Subtitles and MP4 export still work.",
        "msg.state_loaded": "Transcription loaded: {n} cues{lang}.",
        "msg.state_loaded_lang": " — language {lang}",
        "msg.state_unreadable": "Could not read the transcription ({exc}) — re-analysis needed.",
        "msg.save_failed": "Could not save: {exc}",
        "msg.script_read_failed": "Could not read: {exc}",
        "msg.nothing_to_export": "No cues to export (analyze the video first).",
        "msg.srt_written": "SRT written: {path}",
        "msg.ass_written": "ASS written: {path}",
        "msg.ass_write_failed": "Could not write the ASS file: {exc}",
        "msg.rendering": "Rendering MP4…",
        "msg.mp4_ready": "MP4 ready: {path}",
        "msg.mp4_done": "Subtitled video:\n{path}",
        "default_stem": "subtitles",

        # languages (video transcription language names)
        "language.auto": "Auto-detect",
        "language.fr": "French",
        "language.en": "English",
        "language.es": "Spanish",
        "language.de": "German",
        "language.it": "Italian",
        "language.pt": "Portuguese",
        "language.nl": "Dutch",
        "language.ru": "Russian",
        "language.ar": "Arabic",
        "language.zh": "Chinese",
        "language.ja": "Japanese",
        "language.ko": "Korean",
        "language.hi": "Hindi",
        "language.tr": "Turkish",
        "language.pl": "Polish",
        "language.ro": "Romanian",

        # background workers
        "worker.no_whisper": "faster-whisper module not found. Run 'pip install "
                             "faster-whisper' in the venv. Detail: {exc}",
        "worker.loading_model": "Loading model \"{model}\" (CPU, int8)…",
        "worker.transcribing": "Transcribing…",
        "worker.rendering": "Rendering video…",
        "worker.no_ffmpeg": "ffmpeg not found: install it and add it to your PATH.",
        "worker.render_cancelled": "Render cancelled.",
        "worker.render_failed": "ffmpeg failed (code {code}).\n{detail}",
        "worker.no_ffmpeg_output": "no ffmpeg output",

        # entry point
        "main.no_pyside6": "PySide6 missing. Run: .venv\\Scripts\\pip install -r requirements.txt",
        "main.import_failed": "Import failed: {exc}",

        # launcher (mirrored in START.bat)
        "bat.creating_venv": "Creating virtual environment…",
        "bat.install_failed": "Installation failed. Check Python (python --version^)",
    },
    "fr": {
        "app.title": "Auto-Subtitles 2.1 — sous-titres dynamiques",
        "status.welcome": "Glisse une vidéo dans la fenêtre…",
        "action.open": "📂 Ouvrir la vidéo…",
        "action.analyze": "🔎 Analyser",
        "action.export_mp4": "🎬 Exporter MP4",
        "tip.model": "Modèle Whisper (int8 CPU).\n"
                     "tiny = très rapide / base / small = bon équilibre (recommandé)\n"
                     "medium = lent mais plus précis.",
        "tip.language": "Langue de la vidéo (accélère la transcription)",
        "tip.vad": "Filtre les silences/musique avant transcription\n"
                   "(utile sur vidéos avec bruit)",
        "hint.drop": "🎬  Glisse une vidéo ici\n(ou clique sur « Ouvrir la vidéo… »)",
        "dock.cues": "Répliques",
        "dock.style": "Style & transcription",

        "transport.prev": "Réplique précédente",
        "transport.play": "Espace : lecture / pause",
        "transport.next": "Réplique suivante",
        "transport.speed": "Vitesse",
        "transport.volume": "Volume",
        "transport.preview": "Aperçu",
        "transport.preview_tip": "Afficher/masquer les sous-titres dans l'aperçu",
        "transport.loop": "🔁 Boucle réplique",
        "transport.loop_tip": "Rejouer en boucle la réplique sélectionnée\n"
                              "(pour ajuster les temps)",

        "cues.merge": "↔ Fusion",
        "cues.merge_tip": "Fusionner la réplique sélectionnée avec la suivante",
        "cues.split": "✂ Scinder",
        "cues.split_tip": "Couper la réplique après le mot sélectionné\n"
                          "(milieu si aucun mot sélectionné)",
        "cues.delete_tip": "Supprimer la réplique (ex. hallucination Whisper)",
        "cues.regroup": "⟳ Regénérer le découpage",
        "cues.regroup_tip": "Reformer les répliques depuis la transcription d'origine\n"
                            "avec les réglages du panneau de style. Écrase les "
                            "fusions/scindements manuels.",
        "cues.follow": "Suivre la lecture (auto-défilement)",
        "cues.hint": "Clic sur une réplique = positionner la tête de lecture.\n"
                     "Le mot prononcé se surligne pendant la lecture.",

        "style.font": "Police",
        "style.font_tip": "Police de tous les sous-titres",
        "style.font_size": "Taille police",
        "style.font_size_tip": "Taille de la police (% de la hauteur vidéo)",
        "style.outline": "Contour",
        "style.outline_tip": "Épaisseur du contour noir",
        "style.position": "Position",
        "style.pos_bottom": "Bas de l'écran",
        "style.pos_middle": "Milieu de l'écran",
        "style.mode": "Dynamique",
        "style.mode_reveal": "Mot par mot (révélé)",
        "style.mode_karaoke": "Karaoké (surligné)",
        "style.text": "Texte",
        "style.highlight": "Surbrillance",
        "style.colors": "Couleurs",
        "style.color_text_tip": "Couleur du texte",
        "style.color_high_tip": "Couleur du mot prononcé (mode karaoké)",
        "style.uppercase": "MAJUSCULES",
        "style.uppercase_tip": "Forcer les majuscules (style TikTok)",
        "style.strip_punct": "Retirer la ponctuation",
        "style.strip_punct_tip": "Enlève . , ! ? … ; : des mots affichés\n"
                                 "(l'apostrophe est conservée : aujourd'hui)",
        "style.max_words": "Mots max / réplique",
        "style.max_words_tip": "Nombre max de mots par réplique\n"
                               "(appliqué lors du regroupement)",
        "style.gap": "Découpage silence",
        "style.gap_tip": "Trou de parole (en s) qui coupe une réplique",
        "style.split_punct": "Découper à la ponctuation",
        "style.split_punct_tip": "Couper la réplique après un . , ! ? suivi d'une micro-pause",

        "script.title": "📜 Script original",
        "script.hint": "Texte lu dans la vidéo : après l'analyse, les mots affichés "
                       "reprennent le script (les temps restent ceux de Whisper). "
                       "Alignement automatique, sans LLM.",
        "script.placeholder": "Colle le script ici, ou charge un .txt…",
        "script.load_tip": "Charger le script depuis un fichier\n"
                           "(.txt, .md, .srt, .vtt — timecodes ignorés)",
        "script.fix": "✨ Corriger avec le script",
        "script.fix_tip": "Remplace le texte des mots par celui du script (alignement automatique).\n"
                          "Les temps Whisper sont conservés ; le découpage est recalculé.\n"
                          "Astuce : « Regénérer le découpage » repartira du Whisper brut.",
        "script.autofix": "Corriger auto après l'analyse",
        "script.autofix_tip": "Applique la correction du script automatiquement après chaque "
                              "transcription",

        "edit.title": "✍ Réplique sélectionnée",
        "edit.hint": "Modifie le texte : les temps se redistribuent automatiquement entre les mots.",
        "table.word": "Mot",
        "table.start": "Début",
        "table.end": "Fin",
        "table.tip": "Double-clique pour corriger un texte ou des temps.\n"
                     "Le mot sélectionné est utilisé par « ✂ Scinder », « ➕ » et « 🗑 ».",
        "word.add": "➕ Mot",
        "word.add_tip": "Ajouter un mot après le mot sélectionné\n"
                        "(fractionne le temps de ce mot)",
        "word.delete": "🗑 Mot",
        "word.delete_tip": "Supprimer le mot sélectionné",
        "word.seek": "⤓ Viser",
        "word.seek_tip": "Positionner la lecture au début du mot sélectionné",

        "dialog.color": "Choisir la couleur",
        "dialog.open_video": "Ouvrir une vidéo",
        "dialog.open_script": "Charger le script",
        "dialog.video_filter": "Vidéo (*.mp4 *.mov *.mkv *.webm *.m4v *.avi *.mpg *.mpeg *.ts *.wmv)",
        "dialog.text_filter": "Texte (*.txt *.md *.srt *.vtt);;Tous les fichiers (*)",
        "dialog.save_srt": "Enregistrer le SRT",
        "dialog.save_ass": "Enregistrer le ASS",
        "dialog.save_video": "Enregistrer la vidéo sous-titrée",
        "dialog.srt_filter": "Sous-titres SRT (*.srt)",
        "dialog.ass_filter": "Sous-titres ASS (*.ass)",
        "dialog.mp4_filter": "Vidéo MP4 (*.mp4)",
        "dialog.add_word": "Ajouter un mot",
        "dialog.new_word": "Nouveau mot",
        "dialog.word_text": "Texte du mot :",
        "dialog.script": "Script",
        "dialog.export": "Export",
        "dialog.export_mp4": "Export MP4",
        "dialog.render_mp4": "Rendu MP4",
        "dialog.transcription": "Transcription",
        "dialog.regroup": "Regroupement",

        "msg.file_not_found": "Fichier introuvable.",
        "msg.video_loaded": "Vidéo chargée ({w}×{h}) — clique sur « Analyser » pour transcrire.",
        "msg.preview_error": "⚠ Aperçu impossible (codec?) — la transcription et l'export "
                             "fonctionnent quand même. ({msg})",
        "msg.load_first": "Charge d'abord une vidéo (glisser-déposer).",
        "msg.retranscribe": "Retranscrire cette vidéo ? Un nouveau découpage remplacera l'existant.",
        "msg.transcribing": "Transcription…",
        "msg.transcribe_ok": "Transcription OK — langue : {lang} — {nw} mots — {nc} répliques.",
        "msg.transcribe_script": " ✨ Script : {ok}/{total} mots alignés, {ins} interpolés.",
        "msg.transcribe_failed": "Transcription échouée.",
        "msg.no_transcription": "Aucune transcription. Clique d'abord sur « Analyser ».",
        "msg.no_transcription_colon": "Aucune transcription : clique d'abord sur « Analyser ».",
        "msg.regroup_confirm": "Regénérer le découpage ?\n"
                               "Les fusions/scindements manuels seront perdus.",
        "msg.regroup_ok": "Découpage regénéré : {n} répliques.",
        "msg.select_word": "Sélectionne d'abord un mot dans le tableau.",
        "msg.script_required": "Colle ou charge d'abord le script original.",
        "msg.script_loaded": "Script chargé : {n} mots.",
        "msg.script_applied": "Script appliqué : {ok}/{total} mots alignés, {ins} interpolés, "
                              "{kept} mots Whisper conservés.",
        "msg.select_cue": "Sélectionne une réplique.",
        "msg.last_cue": "Dernière réplique : rien à fusionner.",
        "msg.cue_too_short": "La réplique a moins de 2 mots.",
        "msg.no_frames": "⚠ Aucune frame vidéo reçue du lecteur — l'aperçu restera noir. "
                         "Les sous-titres et l'export MP4 fonctionnent quand même.",
        "msg.state_loaded": "Transcription chargée : {n} répliques{lang}.",
        "msg.state_loaded_lang": " — langue {lang}",
        "msg.state_unreadable": "Transcription illisible ({exc}) — re-analyse nécessaire.",
        "msg.save_failed": "Sauvegarde impossible : {exc}",
        "msg.script_read_failed": "Lecture impossible : {exc}",
        "msg.nothing_to_export": "Aucune réplique à exporter (analyser la vidéo d'abord).",
        "msg.srt_written": "SRT écrit : {path}",
        "msg.ass_written": "ASS écrit : {path}",
        "msg.ass_write_failed": "Écriture du fichier ASS impossible : {exc}",
        "msg.rendering": "Rendu MP4…",
        "msg.mp4_ready": "MP4 prêt : {path}",
        "msg.mp4_done": "Vidéo sous-titrée :\n{path}",
        "default_stem": "sous_titres",

        "language.auto": "Détection auto",
        "language.fr": "Français",
        "language.en": "Anglais",
        "language.es": "Espagnol",
        "language.de": "Allemand",
        "language.it": "Italien",
        "language.pt": "Portugais",
        "language.nl": "Néerlandais",
        "language.ru": "Russe",
        "language.ar": "Arabe",
        "language.zh": "Chinois",
        "language.ja": "Japonais",
        "language.ko": "Coréen",
        "language.hi": "Hindi",
        "language.tr": "Turc",
        "language.pl": "Polonais",
        "language.ro": "Roumain",

        "worker.no_whisper": "Module faster-whisper introuvable. Fais 'pip install "
                             "faster-whisper' dans le venv. Détail : {exc}",
        "worker.loading_model": "Chargement du modèle « {model} » (CPU, int8)…",
        "worker.transcribing": "Transcription en cours…",
        "worker.rendering": "Rendu vidéo…",
        "worker.no_ffmpeg": "ffmpeg introuvable : installe-le et ajoute-le au PATH.",
        "worker.render_cancelled": "Rendu annulé.",
        "worker.render_failed": "ffmpeg a échoué (code {code}).\n{detail}",
        "worker.no_ffmpeg_output": "aucune sortie ffmpeg",

        "main.no_pyside6": "PySide6 manquant. Lance : .venv\\Scripts\\pip install -r requirements.txt",
        "main.import_failed": "Import impossible : {exc}",

        "bat.creating_venv": "Création de l'environnement virtuel…",
        "bat.install_failed": "Echec de l'installation. Verifie Python (python --version^)",
    },
}

_current = DEFAULT_LANGUAGE


def available_languages() -> Tuple[Tuple[str, str], ...]:
    """Return the interface languages offered to the user."""
    return UI_LANGUAGES


def current_language() -> str:
    """Return the currently active interface language code."""
    return _current


def set_language(lang: str, persist: bool = True) -> str:
    """Activate ``lang`` (falling back to English) and optionally save it."""
    global _current
    _current = lang if lang in STRINGS else DEFAULT_LANGUAGE
    if persist:
        _save_settings()
    return _current


def load_saved_language() -> str:
    """Restore the interface language saved in ``settings.json``."""
    global _current
    _current = DEFAULT_LANGUAGE
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        lang = str(data.get("language", DEFAULT_LANGUAGE))
        if lang in STRINGS:
            _current = lang
    except Exception:
        pass
    return _current


def tr(key: str, **kwargs) -> str:
    """Translate ``key`` into the active language, formatting named placeholders."""
    text = STRINGS.get(_current, {}).get(key)
    if text is None:
        text = STRINGS[DEFAULT_LANGUAGE].get(key, key)
    return text.format(**kwargs) if kwargs else text


def _save_settings() -> None:
    try:
        SETTINGS_PATH.write_text(
            json.dumps({"language": _current}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass  # read-only install: the choice simply won't persist
