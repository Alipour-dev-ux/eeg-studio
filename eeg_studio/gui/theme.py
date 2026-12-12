"""Dark / light theme (QSS generated from colour tokens)."""
from __future__ import annotations

import tempfile
from pathlib import Path
from string import Template

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

PALETTES = {
    "dark": dict(bg="#12161c", surface="#1a2029", surface2="#222a35", border="#2f3a49",
                 text="#e6eaf0", muted="#8d99ab", accent="#5b8def", accent_hover="#7aa3f5",
                 accent_text="#ffffff", ok="#3fb950", warn="#d6a23a", danger="#f0616a",
                 select="#2b3b57", log_bg="#0e1217"),
    "light": dict(bg="#f4f6fa", surface="#ffffff", surface2="#eef1f6", border="#d6dce6",
                  text="#1c2430", muted="#667085", accent="#2f6fed", accent_hover="#1f5bd1",
                  accent_text="#ffffff", ok="#1f9d3a", warn="#b7791f", danger="#d92d3a",
                  select="#dbe7ff", log_bg="#fbfcfe"),
}

_QSS = Template(r"""
QMainWindow, QDialog, QMessageBox { background: $bg; }
QToolTip { background: $surface2; color: $text; border: 1px solid $border; padding: 4px 6px; }

QFrame#Card { background: $surface; border: 1px solid $border; border-radius: 10px; }
QFrame#Card QLabel { background: transparent; }
QLabel#CardTitle { font-size: 11pt; font-weight: 600; background: transparent; }
QLabel#PageTitle { font-size: 17pt; font-weight: 700; background: transparent; }
QLabel#Hint { color: $muted; font-size: 9pt; background: transparent; }
QLabel#TileValue { font-size: 17pt; font-weight: 700; background: transparent; }
QLabel#Muted { color: $muted; background: transparent; }
QLabel#Value { font-weight: 600; background: transparent; }
QLabel#Tag { background: $surface2; color: $muted; border: 1px solid $border; border-radius: 8px;
             padding: 0px 6px; font-size: 8pt; }
QLabel#TagSlow { background: transparent; color: $warn; border: 1px solid $warn; border-radius: 8px;
                 padding: 0px 6px; font-size: 8pt; }
QLabel#Banner { background: $surface2; border: 1px solid $border; border-left: 3px solid $warn;
                border-radius: 6px; padding: 8px 10px; }

QFrame#Sidebar, QWidget#SidebarWrap { background: $surface; border-right: 1px solid $border; }
QLabel#Brand { font-size: 15pt; font-weight: 700; background: transparent; }
QLabel#BrandSub { color: $muted; font-size: 8pt; background: transparent; }
QListWidget#Nav { background: transparent; border: none; outline: none; }
QListWidget#Nav::item { padding: 11px 14px; margin: 2px 8px; border-radius: 8px; color: $muted; }
QListWidget#Nav::item:hover { background: $surface2; color: $text; }
QListWidget#Nav::item:selected { background: $select; color: $text; font-weight: 600; }

QPushButton { background: $surface2; border: 1px solid $border; border-radius: 7px; padding: 7px 14px; }
QPushButton:hover { border-color: $accent; }
QPushButton:pressed { background: $select; }
QPushButton:disabled { color: $muted; border-color: $border; background: $surface; }
QPushButton#Primary { background: $accent; border: 1px solid $accent; color: $accent_text; font-weight: 600; }
QPushButton#Primary:hover { background: $accent_hover; border-color: $accent_hover; }
QPushButton#Primary:disabled { background: $surface2; color: $muted; border-color: $border; }
QPushButton#Danger { background: transparent; border: 1px solid $danger; color: $danger; }
QPushButton#Danger:hover { background: $danger; color: #ffffff; }
QPushButton#Danger:disabled { border-color: $border; color: $muted; }
QPushButton#Flat { background: transparent; border: none; color: $muted; padding: 4px 8px; }
QPushButton#Flat:hover { color: $text; }

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {
    background: $surface2; border: 1px solid $border; border-radius: 6px; padding: 5px 8px;
    selection-background-color: $accent; selection-color: $accent_text; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border-color: $accent; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color: $muted; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 16px; border: none; background: transparent; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url("$chevron"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: $surface2; border: 1px solid $border; outline: none;
    selection-background-color: $select; selection-color: $text; }
QPlainTextEdit#Log { background: $log_bg; font-family: Consolas, "Cascadia Mono", monospace; font-size: 9pt; }

QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid $border; border-radius: 4px; background: $surface2; }
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; image: url("$check"); }
QCheckBox::indicator:disabled { background: $surface; }
QRadioButton::indicator { width: 16px; height: 16px; border: 1px solid $border; border-radius: 9px; background: $surface2; }
QRadioButton::indicator:hover { border-color: $accent; }
QRadioButton::indicator:checked { background: $accent; border: 4px solid $surface2; outline: 1px solid $accent; }

QTabWidget::pane { border: 1px solid $border; border-radius: 8px; top: -1px; background: $surface; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; color: $muted; padding: 8px 16px; margin-right: 2px;
    border: 1px solid transparent; border-top-left-radius: 8px; border-top-right-radius: 8px; }
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $text; background: $surface; border-color: $border; border-bottom-color: $surface; font-weight: 600; }

QGroupBox { background: transparent; border: 1px solid $border; border-radius: 8px; margin-top: 14px; padding: 12px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: $muted; font-weight: 600; background: $surface; }

QTableView, QTableWidget { background: $surface; alternate-background-color: $surface2; border: 1px solid $border;
    border-radius: 8px; gridline-color: $border; selection-background-color: $select; selection-color: $text; outline: none; }
QTableView::item, QTableWidget::item { padding: 3px 6px; }
QHeaderView::section { background: $surface2; color: $muted; border: none; border-right: 1px solid $border;
    border-bottom: 1px solid $border; padding: 6px 8px; font-weight: 600; }
QTableCornerButton::section { background: $surface2; border: none; }

QProgressBar { background: $surface2; border: 1px solid $border; border-radius: 6px; text-align: center; height: 16px; color: $text; }
QProgressBar::chunk { background: $accent; border-radius: 5px; }

QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: $border; border-radius: 5px; min-height: 28px; margin: 2px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: $border; border-radius: 5px; min-width: 28px; margin: 2px; }
QScrollBar::handle:horizontal:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenuBar { background: $surface; border-bottom: 1px solid $border; }
QMenuBar::item { background: transparent; padding: 6px 12px; }
QMenuBar::item:selected { background: $surface2; }
QMenu { background: $surface; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 6px 24px; border-radius: 4px; }
QMenu::item:selected { background: $select; }
QMenu::separator { height: 1px; background: $border; margin: 4px 8px; }
QStatusBar { background: $surface; border-top: 1px solid $border; color: $muted; }
QSplitter::handle { background: $border; }
""")


def tokens(name: str) -> dict:
    return PALETTES.get(name, PALETTES["dark"])


def _make_icons(t: dict) -> tuple[str, str]:
    """Draw the check mark / chevron as PNGs (no SVG plugin needed) and return their paths."""
    d = Path(tempfile.gettempdir()) / "eeg_studio_ui"
    d.mkdir(parents=True, exist_ok=True)
    size = 32

    def canvas():
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        return pm, p

    pm, p = canvas()
    pen = QPen(QColor(t["accent_text"]))
    pen.setWidthF(size * 0.14)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawLine(QPointF(size * .24, size * .52), QPointF(size * .43, size * .70))
    p.drawLine(QPointF(size * .43, size * .70), QPointF(size * .78, size * .30))
    p.end()
    check = d / "check.png"
    pm.save(str(check), "PNG")

    pm, p = canvas()
    pen = QPen(QColor(t["muted"]))
    pen.setWidthF(size * 0.11)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(QPointF(size * .24, size * .38), QPointF(size * .50, size * .64))
    p.drawLine(QPointF(size * .50, size * .64), QPointF(size * .76, size * .38))
    p.end()
    chev = d / f"chevron_{t['bg'][1:]}.png"
    pm.save(str(chev), "PNG")
    return check.as_posix(), chev.as_posix()


def _palette(t: dict) -> QPalette:
    """Base colours come from the palette (cheap, native) instead of a QSS rule on every QWidget."""
    pal = QPalette()
    P = QPalette.ColorRole
    for role, key in ((P.Window, "bg"), (P.WindowText, "text"), (P.Base, "surface2"), (P.AlternateBase, "surface"),
                      (P.Text, "text"), (P.Button, "surface2"), (P.ButtonText, "text"), (P.Highlight, "accent"),
                      (P.HighlightedText, "accent_text"), (P.ToolTipBase, "surface2"), (P.ToolTipText, "text"),
                      (P.PlaceholderText, "muted"), (P.Link, "accent")):
        pal.setColor(role, QColor(t[key]))
    for role in (P.WindowText, P.Text, P.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(t["muted"]))
    return pal


_style_ready = False
DEFAULT_FONT_PT = 10
MIN_FONT_PT, MAX_FONT_PT = 8, 20


def clamp_font(pt) -> int:
    try:
        return max(MIN_FONT_PT, min(MAX_FONT_PT, int(pt)))
    except (TypeError, ValueError):
        return DEFAULT_FONT_PT


def scale_qss(qss: str, font_pt: int) -> str:
    """Scale every `N pt` size in the style sheet by font_pt / 10 (the sheet was designed at 10 pt)."""
    import re
    k = font_pt / float(DEFAULT_FONT_PT)
    return re.sub(r"(\d+(?:\.\d+)?)pt", lambda m: f"{max(6, round(float(m.group(1)) * k))}pt", qss)


def apply_theme(app: QApplication, name: str, font_pt: int = DEFAULT_FONT_PT) -> dict:
    global _style_ready
    font_pt = clamp_font(font_pt)
    t = tokens(name)
    check, chev = _make_icons(t)
    if not _style_ready:
        app.setStyle("Fusion")
        _style_ready = True
    font = QFont("Segoe UI", font_pt)                # the size is applied on every call so the text-size menu works
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
    app.setPalette(_palette(t))
    app.setStyleSheet(scale_qss(_QSS.safe_substitute(chevron=chev, check=check, **t), font_pt))
    return t
