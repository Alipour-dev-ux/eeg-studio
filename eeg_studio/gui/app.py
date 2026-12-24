"""Qt application bootstrap: splash screen, taskbar identity, crash log."""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime

from .. import perf


def _resource(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base, "assets", name)


def _set_app_id() -> None:
    """Without this Windows groups the window under python.exe and shows its icon instead of ours."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EEGStudio.App")
        except Exception:  # noqa: BLE001
            pass


def _install_excepthook(app_dir: str) -> None:
    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            os.makedirs(app_dir, exist_ok=True)
            with open(os.path.join(app_dir, "error.log"), "a", encoding="utf-8") as fh:
                fh.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{text}")
        except OSError:
            pass
        try:
            from PySide6.QtWidgets import QMessageBox
            box = QMessageBox(QMessageBox.Icon.Critical, "Unexpected error",
                              f"{exc_type.__name__}: {exc}\n\nDetails were saved to:\n{app_dir}\\error.log")
            box.exec()
        except Exception:  # noqa: BLE001
            sys.__excepthook__(exc_type, exc, tb)
    sys.excepthook = hook


def run() -> int:
    try:
        import PySide6  # noqa: F401
    except ImportError:
        print("The graphical program needs PySide6. Install it with:  python -m pip install \"eeg-studio[gui]\"\n"
              "(from a source folder:  python -m pip install \".[gui]\").\n"
              "For batch runs without a window use the command-line runner:  eeg-studio-cli --help", file=sys.stderr)
        return 2
    _set_app_id()
    from PySide6.QtCore import QStandardPaths, Qt
    from PySide6.QtGui import QColor, QIcon, QPixmap
    from PySide6.QtWidgets import QApplication, QSplashScreen

    app = QApplication(sys.argv)
    app.setApplicationName("EEG Studio")
    app.setOrganizationName("EEGStudio")
    _install_excepthook(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    icon = _resource("icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    perf.mark("qt ready")

    splash = None
    art = _resource("splash.png")
    if os.path.exists(art):
        splash = QSplashScreen(QPixmap(art), Qt.WindowType.WindowStaysOnTopHint)
        splash.show()
        splash.showMessage("Starting…", Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
                           QColor("#9fb4d6"))
        app.processEvents()

    from .main_window import MainWindow
    perf.mark("modules imported")
    win = MainWindow()
    perf.mark("window built")
    win.show()
    if splash is not None:
        splash.finish(win)
    perf.mark("window shown")
    return app.exec()
