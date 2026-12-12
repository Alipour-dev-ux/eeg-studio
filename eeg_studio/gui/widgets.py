"""Small reusable widgets and helpers."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)


class Card(QFrame):
    """Rounded panel with an optional title and subtitle. Add content to `.body`."""

    def __init__(self, title: str = "", subtitle: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        if title:
            t = QLabel(title)
            t.setObjectName("CardTitle")
            outer.addWidget(t)
        if subtitle:
            outer.addWidget(hint(subtitle))
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body)


def hint(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Hint")
    lab.setWordWrap(True)
    return lab


class ElidedLabel(QLabel):
    """Single-line label that shortens long text with "…" (full text in the tooltip).

    Word-wrapped labels force Qt to recompute heights for every resize step, which makes pages with dozens of
    descriptions (Measures, Preprocessing) stutter while the window is resized. This one has a constant size
    hint and paints one elided line.
    """

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setText(text)

    def setText(self, text: str) -> None:       # noqa: N802
        self._full = text
        self.setToolTip(text)
        super().setText("")                       # nothing for Qt to lay out
        self.updateGeometry()
        self.update()

    def text(self) -> str:
        return self._full

    def sizeHint(self) -> QSize:                # noqa: N802
        m = self.contentsMargins()
        return QSize(100, self.fontMetrics().height() + 2 + m.top() + m.bottom())

    def minimumSizeHint(self) -> QSize:         # noqa: N802
        return QSize(20, self.sizeHint().height())

    def paintEvent(self, _event) -> None:       # noqa: N802
        p = QPainter(self)
        r = self.contentsRect()
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(r, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, r.width()))


def hint_line(text: str) -> ElidedLabel:
    lab = ElidedLabel(text)
    lab.setObjectName("Hint")
    return lab


def muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Muted")
    return lab


def page_title(text: str, sub: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 4)
    lay.setSpacing(2)
    t = QLabel(text)
    t.setObjectName("PageTitle")
    lay.addWidget(t)
    if sub:
        lay.addWidget(hint(sub))
    return w


def row(*widgets, stretch_last: bool = False, spacing: int = 10) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for w in widgets:
        if isinstance(w, int):
            lay.addSpacing(w)
        elif w is None:
            lay.addStretch(1)
        else:
            lay.addWidget(w)
    if stretch_last:
        lay.addStretch(1)
    return lay


def spin(minimum: int, maximum: int, value: int, step: int = 1, suffix: str = "",
         special: str = "") -> QSpinBox:
    s = QSpinBox()
    s.setRange(minimum, maximum)
    s.setValue(value)
    s.setSingleStep(step)
    if suffix:
        s.setSuffix(suffix)
    if special:
        s.setSpecialValueText(special)       # shown when value == minimum
    s.setMinimumWidth(110)
    s.setKeyboardTracking(False)
    return s


def dspin(minimum: float, maximum: float, value: float, step: float = 0.5, decimals: int = 2,
          suffix: str = "") -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setSingleStep(step)
    s.setValue(value)
    if suffix:
        s.setSuffix(suffix)
    s.setMinimumWidth(110)
    s.setKeyboardTracking(False)
    return s


class PathEdit(QWidget):
    """Line edit + Browse button for a folder (or an existing file)."""
    changed = Signal(str)

    def __init__(self, placeholder: str = "", mode: str = "dir", caption: str = "Select",
                 file_filter: str = "All files (*)", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._mode, self._caption, self._filter = mode, caption, file_filter
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.btn = QPushButton("Browse…")
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.btn)
        self.btn.clicked.connect(self._browse)
        self.edit.editingFinished.connect(lambda: self.changed.emit(self.edit.text().strip()))

    def _browse(self) -> None:
        start = self.edit.text().strip()
        if self._mode == "dir":
            path = QFileDialog.getExistingDirectory(self, self._caption, start)
        else:
            path, _ = QFileDialog.getOpenFileName(self, self._caption, start, self._filter)
        if path:
            self.edit.setText(path)
            self.changed.emit(path)

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, s: str) -> None:
        self.edit.setText(s or "")


def scrollable(inner: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(inner)
    return area


class BasePage(QWidget):
    """Pages read their widgets from a PipelineConfig and write them back.

    TIPS maps an attribute name to its hover text; it is applied once, so every option explains itself without
    putting a line of help text on screen. A tip that is already set (more specific) is kept.
    """
    TIPS: dict = {}
    _tips_done = False

    def apply_tips(self) -> None:
        if self._tips_done:
            return
        self._tips_done = True
        for attr, text in self.TIPS.items():
            w = getattr(self, attr, None)
            if w is not None and not w.toolTip():
                w.setToolTip(text)

    def showEvent(self, event) -> None:        # noqa: N802
        self.apply_tips()
        super().showEvent(event)

    def load(self, cfg) -> None:        # pragma: no cover - interface
        raise NotImplementedError

    def store(self, cfg) -> None:       # pragma: no cover - interface
        raise NotImplementedError
