"""Page 4 - execution settings, live dashboard, per-subject progress, log.

Performance notes: no per-row widgets (progress bars are painted by a delegate), progress/overall events are
coalesced and applied every 100 ms, and log lines are inserted in one batch.
"""
from __future__ import annotations

import html
import os
import time
from collections import Counter
from datetime import datetime

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QStyledItemDelegate,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..widgets import scrollable, BasePage, Card, hint, muted, page_title, row, spin

STATE_TEXT = {"queued": "Queued", "running": "Running", "ok": "Done", "failed": "Failed",
              "skipped": "Skipped (already done)", "cancelled": "Cancelled"}
STATE_COLOR = {"ok": "ok", "failed": "danger", "running": "accent", "skipped": "muted",
               "cancelled": "warn", "queued": "muted"}
LEVEL_COLOR = {"INFO": "text", "WARNING": "warn", "ERROR": "danger", "CRITICAL": "danger", "DEBUG": "muted"}
WARN_LEVELS = ("WARNING", "ERROR", "CRITICAL")
STAGE_TEXT = {"loading": "loading + preprocessing", "epoching": "epoching", "features": "single-channel measures",
              "connectivity": "connectivity", "graph": "graph metrics", "done": "done"}
FLUSH_MS = 100
MAX_RAW_LOG = 5000
MAX_SAVED_LOG = 50000


def fmt_duration(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def estimate_eta(durations: list, remaining: int, workers: int):
    """Seconds left, or None until at least one subject has finished."""
    if not durations or remaining <= 0:
        return None if not durations else 0.0
    avg = sum(durations) / len(durations)
    return remaining * avg / max(1, min(workers, remaining))


class ProgressDelegate(QStyledItemDelegate):
    """Paints a slim rounded progress bar from the item's UserRole (0..1). No widgets, so big runs stay fast."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.track = QColor("#2f3a49")
        self.fill = QColor("#5b8def")

    def set_colors(self, track: str, fill: str) -> None:
        self.track, self.fill = QColor(track), QColor(fill)

    def paint(self, painter, option, index) -> None:
        frac = index.data(Qt.ItemDataRole.UserRole) or 0.0
        r = QRectF(option.rect)
        bar = QRectF(r.left() + 8, r.center().y() - 4, max(r.width() - 16, 1), 8)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.track)
        painter.drawRoundedRect(bar, 4, 4)
        if frac > 0:
            painter.setBrush(self.fill)
            painter.drawRoundedRect(QRectF(bar.left(), bar.top(), max(bar.width() * float(frac), 8), bar.height()), 4, 4)
        painter.restore()


class Tile(QFrame):
    """Big number with a caption (live dashboard)."""

    def __init__(self, caption: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(0)
        self.value = QLabel("0")
        self.value.setObjectName("TileValue")
        cap = QLabel(caption)
        cap.setObjectName("Hint")
        lay.addWidget(self.value)
        lay.addWidget(cap)

    def set(self, text: str, color: str | None = None) -> None:
        self.value.setText(text)
        self.value.setStyleSheet(f"color: {color};" if color else "")


class RunPage(BasePage):
    TIPS = {
        "workers": 'Subjects processed at the same time (about CPU cores − 1).',
        "resume": 'Skip subjects already finished with identical settings, so an interrupted run continues where it stopped.',
        "save_epoch": 'Also write the epoch × channel table. Large, but needed for deep-learning datasets.',
        "start_btn": 'Check the settings and start the analysis.',
        "stop_btn": 'Stop after the current subjects finish; finished subjects are kept.',
        "open_btn": 'Open the output folder in your file manager.',
        "table": 'One row per subject: progress, time and messages.',
        "warn_only": 'Show only warnings and errors in the log.',
    }

    startRequested = Signal()
    stopRequested = Signal()
    openFolderRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tokens: dict = {}
        self._rows: dict[str, int] = {}
        self._state: dict[str, str] = {}
        self._durations: list[float] = []
        self._t_start = 0.0
        self._t_end = 0.0
        self._running = False
        self._pending_progress: dict[str, tuple] = {}
        self._pending_overall = None
        self._log_buffer: list[tuple] = []
        self._raw: list[tuple] = []
        self._log_lines: list[str] = []

        # 1.16.0: the whole page scrolls, so nothing is cut off in a small window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        area = scrollable(inner)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        outer.addWidget(area)
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        root.addWidget(page_title("Run", "Results are saved per subject as soon as each one finishes, so a "
                                         "stopped or crashed run can simply be started again and continues "
                                         "where it left off."))

        c = Card("Execution")
        self.workers = spin(1, max(1, (os.cpu_count() or 2) * 2), 1)
        self.workers.setToolTip("Subjects processed at the same time. Each worker needs its own copy of the "
                                "recording in memory; a sensible value is CPU cores − 1.")
        self.resume = QCheckBox("Resume: skip subjects already finished with identical settings")
        self.save_epoch = QCheckBox("Save epoch × channel table (large, needed for deep-learning datasets)")
        c.body.addLayout(row(muted("Parallel workers"), self.workers,
                             hint(f"This computer reports {os.cpu_count() or '?'} logical CPUs."), stretch_last=True))
        c.body.addWidget(self.resume)
        c.body.addWidget(self.save_epoch)
        self.summary_lbl = hint("")
        c.body.addWidget(self.summary_lbl)
        root.addWidget(c)

        # live dashboard
        self.t_done, self.t_run, self.t_fail = Tile("done"), Tile("running"), Tile("failed")
        self.t_skip, self.t_elapsed, self.t_eta = Tile("skipped"), Tile("elapsed"), Tile("time left (estimate)")
        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        for t in (self.t_done, self.t_run, self.t_fail, self.t_skip, self.t_elapsed, self.t_eta):
            tiles.addWidget(t, 1)
        root.addLayout(tiles)

        self.start_btn = QPushButton("Start analysis")
        self.start_btn.setObjectName("Primary")
        self.start_btn.setMinimumHeight(38)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("Danger")
        self.stop_btn.setMinimumHeight(38)
        self.stop_btn.setEnabled(False)
        self.open_btn = QPushButton("Open output folder")
        self.overall = QProgressBar()
        self.overall.setRange(0, 1000)
        self.overall.setFormat("%p%")
        self.overall.setMinimumWidth(260)
        self.state_lbl = muted("Idle")
        root.addLayout(row(self.start_btn, self.stop_btn, self.open_btn, self.overall, self.state_lbl))

        split = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Subject", "Status", "Progress", "Time", "Details"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        h = self.table.horizontalHeader()
        for col, width in ((0, 130), (1, 160), (2, 190), (3, 80)):
            h.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col, width)
        h.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._delegate = ProgressDelegate(self.table)
        self.table.setItemDelegateForColumn(2, self._delegate)
        self.table.setMinimumHeight(220)
        split.addWidget(self.table)

        logw = QWidget()
        ll = QVBoxLayout(logw)
        ll.setContentsMargins(0, 6, 0, 0)
        ll.setSpacing(6)
        self.warn_only = QCheckBox("Warnings and errors only")
        clear_btn, save_btn = QPushButton("Clear"), QPushButton("Save log…")
        ll.addLayout(row(muted("Log"), None, self.warn_only, clear_btn, save_btn))
        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(20000)
        self.log.setMinimumHeight(200)
        ll.addWidget(self.log, 1)
        split.addWidget(logw)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setChildrenCollapsible(False)
        split.setMinimumHeight(480)
        root.addWidget(split, 1)

        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(FLUSH_MS)
        self._flush_timer.timeout.connect(self.flush)
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(500)
        self._tick_timer.timeout.connect(self._tick)

        self.start_btn.clicked.connect(self.startRequested.emit)
        self.stop_btn.clicked.connect(self.stopRequested.emit)
        self.open_btn.clicked.connect(self.openFolderRequested.emit)
        clear_btn.clicked.connect(self._clear_log)
        save_btn.clicked.connect(self._save_log)
        self.warn_only.toggled.connect(self._rerender_log)
        self._refresh_tiles()

    # ── theme ─────────────────────────────────────────────────────
    def set_tokens(self, tokens: dict) -> None:
        self._tokens = tokens
        self._delegate.set_colors(tokens.get("surface2", "#2f3a49"), tokens.get("accent", "#5b8def"))
        self.table.viewport().update()
        self._rerender_log()
        self._refresh_tiles()

    def _color(self, name: str) -> str:
        return self._tokens.get(name, "#888888")

    # ── config ────────────────────────────────────────────────────
    def load(self, cfg) -> None:
        self.workers.setValue(int(cfg.n_workers))
        self.resume.setChecked(cfg.resume)
        self.save_epoch.setChecked(cfg.save_epoch_level)

    def store(self, cfg) -> None:
        cfg.n_workers = int(self.workers.value())
        cfg.resume = self.resume.isChecked()
        cfg.save_epoch_level = self.save_epoch.isChecked()

    def set_summary(self, text: str) -> None:
        self.summary_lbl.setText(text)

    # ── run state ─────────────────────────────────────────────────
    def reset(self) -> None:
        self.table.setRowCount(0)
        self._rows.clear()
        self._state.clear()
        self._durations.clear()
        self._pending_progress.clear()
        self._pending_overall = None
        self._t_start = time.monotonic()
        self._t_end = 0.0
        self.overall.setValue(0)
        self._refresh_tiles()

    def set_running(self, running: bool) -> None:
        self._running = running
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        for w in (self.workers, self.resume, self.save_epoch):
            w.setEnabled(not running)
        self.state_lbl.setText("Running…" if running else "Idle")
        if running:
            if not self._t_start or self._t_end:
                self._t_start = time.monotonic()
            self._t_end = 0.0
            self._flush_timer.start()
            self._tick_timer.start()
        else:
            self.flush()
            self._flush_timer.stop()
            self._tick_timer.stop()
            self._t_end = time.monotonic()
            self._refresh_tiles()

    def set_stopping(self) -> None:
        self.stop_btn.setEnabled(False)
        self.state_lbl.setText("Stopping… (finishing the current step)")

    def set_state_text(self, text: str) -> None:
        self.state_lbl.setText(text)

    # ── dashboard ─────────────────────────────────────────────────
    def _tick(self) -> None:
        self._refresh_tiles()

    def _refresh_tiles(self) -> None:
        counts = Counter(self._state.values())
        fin = counts["ok"] + counts["failed"] + counts["cancelled"]
        todo = sum(v for k, v in counts.items() if k != "skipped")
        self.t_done.set(f"{counts['ok']}/{todo}" if todo else "0", self._color("ok") if counts["ok"] else None)
        self.t_run.set(str(counts["running"]), self._color("accent") if counts["running"] else None)
        self.t_fail.set(str(counts["failed"]), self._color("danger") if counts["failed"] else None)
        self.t_skip.set(str(counts["skipped"]))
        if self._t_start:
            end = self._t_end or time.monotonic()
            self.t_elapsed.set(fmt_duration(end - self._t_start))
        else:
            self.t_elapsed.set("0:00")
        if self._running:
            eta = estimate_eta(self._durations, todo - fin, int(self.workers.value()))
            self.t_eta.set("…" if eta is None else fmt_duration(eta))
        else:
            self.t_eta.set("—")

    # ── events (coalesced) ────────────────────────────────────────
    def _row_for(self, sid: str) -> int:
        r = self._rows.get(sid)
        if r is not None:
            return r
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(sid))
        self.table.setItem(r, 1, QTableWidgetItem(""))
        prog = QTableWidgetItem()
        prog.setData(Qt.ItemDataRole.UserRole, 0.0)
        self.table.setItem(r, 2, prog)
        self.table.setItem(r, 3, QTableWidgetItem(""))
        self.table.setItem(r, 4, QTableWidgetItem(""))
        self._rows[sid] = r
        return r

    def on_event(self, ev: dict) -> None:
        t = ev.get("type")
        if t == "log":
            self._enqueue_log(ev["level"], ev.get("subject"), ev["message"])
        elif t == "status":
            self._on_status(ev)
        elif t == "progress":                       # applied by the flush timer
            self._pending_progress[ev["subject"]] = (ev["fraction"], ev.get("stage"))
        elif t == "overall":
            self._pending_overall = ev["fraction"]

    def _on_status(self, ev: dict) -> None:
        sid, state = ev["subject"], ev["state"]
        self._state[sid] = state
        r = self._row_for(sid)
        item = self.table.item(r, 1)
        item.setText(STATE_TEXT.get(state, state))
        item.setForeground(QColor(self._color(STATE_COLOR.get(state, "text"))))
        if state in ("ok", "skipped"):
            self._pending_progress.pop(sid, None)
            self.table.item(r, 2).setData(Qt.ItemDataRole.UserRole, 1.0)
        secs = ev.get("seconds")
        if secs:
            self.table.item(r, 3).setText(f"{secs:.0f} s" if secs < 120 else f"{secs / 60:.1f} min")
        if state == "ok" and secs:
            self._durations.append(float(secs))
        if state in ("failed", "skipped", "cancelled") and ev.get("message"):
            self.table.item(r, 4).setText(ev["message"])
        elif state == "ok":
            self.table.item(r, 4).setText("")
        self._refresh_tiles()

    def flush(self) -> None:
        """Apply coalesced progress and buffered log lines (called every 100 ms while running)."""
        if self._pending_progress:
            pending, self._pending_progress = self._pending_progress, {}
            for sid, (frac, stage) in pending.items():
                if self._state.get(sid) in ("ok", "skipped"):
                    continue
                r = self._row_for(sid)
                self.table.item(r, 2).setData(Qt.ItemDataRole.UserRole, float(frac))
                if stage:
                    self.table.item(r, 4).setText(STAGE_TEXT.get(stage, stage))
        if self._pending_overall is not None:
            self.overall.setValue(int(self._pending_overall * 1000))
            self._pending_overall = None
        self._flush_log()

    # ── log ───────────────────────────────────────────────────────
    def _fmt(self, level: str, subject, message: str) -> str:
        ts = datetime.now().strftime("%H:%M:%S")
        sub = f"[{html.escape(str(subject))}] " if subject else ""
        col = self._color(LEVEL_COLOR.get(level, "text"))
        return (f'<span style="color:{self._color("muted")}">{ts}</span> '
                f'<span style="color:{col}">{sub}{html.escape(message)}</span>')

    def _enqueue_log(self, level: str, subject, message: str) -> None:
        rec = (level, subject, message)
        self._raw.append(rec)
        if len(self._raw) > MAX_RAW_LOG:
            del self._raw[:len(self._raw) - MAX_RAW_LOG]
        self._log_lines.append(f"{datetime.now().strftime('%H:%M:%S')} [{level}] "
                               f"{(str(subject) + ': ') if subject else ''}{message}")
        if len(self._log_lines) > MAX_SAVED_LOG:
            del self._log_lines[:len(self._log_lines) - MAX_SAVED_LOG]
        self._log_buffer.append(rec)

    def _flush_log(self) -> None:
        if not self._log_buffer:
            return
        only = self.warn_only.isChecked()
        lines = [self._fmt(*rec) for rec in self._log_buffer if not only or rec[0] in WARN_LEVELS]
        self._log_buffer = []
        if not lines:
            return
        bar = self.log.verticalScrollBar()
        stick = bar.value() >= bar.maximum() - 4
        doc = self.log.document()
        cur = QTextCursor(doc)
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.beginEditBlock()                         # one layout pass for the whole batch
        for line in lines:
            if not doc.isEmpty():
                cur.insertBlock()
            cur.insertHtml(line)
        cur.endEditBlock()
        if stick:
            bar.setValue(bar.maximum())

    def _rerender_log(self) -> None:
        self.log.clear()
        self._log_buffer = list(self._raw)
        self._flush_log()

    def _clear_log(self) -> None:
        self._raw = []
        self._log_lines = []
        self._log_buffer = []
        self.log.clear()

    def _save_log(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save log", "eeg_studio_log.txt", "Text (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(self._log_lines))

    def add_message(self, level: str, message: str) -> None:
        self._enqueue_log(level, None, message)
        self._flush_log()
