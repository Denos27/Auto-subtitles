"""Entry point for Auto-Subtitles (Qt window)."""

from __future__ import annotations

import sys

from app.i18n import load_saved_language, tr


def _apply_dark(app) -> None:
    from PySide6.QtGui import QColor, QPalette

    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#212126"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#e3e3e6"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#1a1a1f"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#222227"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#e3e3e6"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#33333b"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#e3e3e6"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#cf5f7a"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#33333b"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#e3e3e6"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#8a8a92"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#77777e"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#77777e"))
    app.setPalette(pal)


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(tr("main.no_pyside6"))
        return 1

    load_saved_language()  # English by default, French if previously selected

    app = QApplication(sys.argv)
    app.setApplicationName("Auto-Subtitles")
    _apply_dark(app)

    try:
        from app.main_window import MainWindow
    except ImportError as exc:
        print(tr("main.import_failed", exc=exc))
        return 1

    win = MainWindow()
    win.show()
    if len(sys.argv) > 1:
        win._open_video(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
