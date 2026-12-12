"""Review the recordings after the channel check: ranked by usable channels, grouped by category, tick the ones to analyse."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..core import channels as C

COL_USE, COL_REC, COL_GOOD, COL_BAD, COL_FLAT, COL_MISS, COL_CAT, COL_LOST = range(8)
HEADERS = ["Use", "Recording", "Usable", "Bad", "Flat", "Missing", "Category", "Channels it cannot offer"]


class ChannelQualityDialog(QDialog):
    """report: result of core.channels.audit_channels. ticked: uids currently selected on the Dataset page."""

    def __init__(self, report: dict, ticked, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Recordings ranked by channel quality")
        self.resize(980, 600)
        self._report = report
        self._rows = C.rank_recordings(report)
        lay = QVBoxLayout(self)
        intro = QLabel("Recordings are listed from the most to the fewest usable channels. A recording that has many bad, flat "
                       "or missing channels shrinks the common channel set for everyone - untick it to keep more channels, "
                       "or keep it and accept the smaller set.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        top = QHBoxLayout()
        self.limit = QSpinBox()
        self.limit.setRange(0, 512)
        self.limit.setValue(5)
        self.limit.setToolTip("Recordings that cannot offer more than this many channels stay; the others are unticked when you press 'Untick'.")
        btn_apply = QPushButton("Untick")
        btn_apply.setToolTip("Untick every recording that loses more channels than the number on the left.")
        btn_apply.clicked.connect(self._untick_over_limit)
        self.cat = QComboBox()
        self.cat.addItem("All categories", None)
        for name, _limit in C.CATEGORIES:
            n = sum(1 for r in self._rows if r["category"] == name)
            self.cat.addItem(f"{name} ({n})", name)
        self.cat.setToolTip("Show only the recordings of one category.")
        self.cat.currentIndexChanged.connect(self._apply_filter)
        b_all, b_none = QPushButton("Tick all shown"), QPushButton("Untick all shown")
        b_all.clicked.connect(lambda: self._set_shown(True))
        b_none.clicked.connect(lambda: self._set_shown(False))
        for w in (QLabel("Untick recordings that lose more than"), self.limit, QLabel("channels"), btn_apply):
            top.addWidget(w)
        top.addStretch(1)
        top.addWidget(QLabel("Show"))
        top.addWidget(self.cat)
        top.addWidget(b_all)
        top.addWidget(b_none)
        lay.addLayout(top)

        self.table = QTableWidget(len(self._rows), len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        ticked = set(ticked)
        for i, r in enumerate(self._rows):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked if r["uid"] in ticked else Qt.CheckState.Unchecked)
            self.table.setItem(i, COL_USE, chk)
            vals = [r["uid"], r["n_good"], r["n_bad"], r["n_flat"], r["n_missing"], r["category"], ", ".join(r["lost"])]
            for j, v in enumerate(vals, start=1):
                it = QTableWidgetItem(str(v))
                if j in (COL_GOOD, COL_BAD, COL_FLAT, COL_MISS):
                    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if j == COL_LOST:
                    it.setToolTip(", ".join(r["lost"]) or "none")
                self.table.setItem(i, j, it)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(COL_LOST, QHeaderView.ResizeMode.Stretch)
        for c in range(COL_LOST):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemChanged.connect(lambda _it: self._update_summary())
        lay.addWidget(self.table, 1)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        ok, cancel = QPushButton("Use the ticked recordings"), QPushButton("Cancel")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        bottom.addWidget(cancel)
        bottom.addWidget(ok)
        lay.addLayout(bottom)
        self._update_summary()

    # ── selection ───────────────────────────────────────────────
    def selected_uids(self) -> list:
        return [self._rows[i]["uid"] for i in range(len(self._rows))
                if self.table.item(i, COL_USE).checkState() == Qt.CheckState.Checked]

    def _untick_over_limit(self) -> None:
        bad = set(C.exclusions_for(self._report, self.limit.value()))
        self.table.blockSignals(True)
        for i, r in enumerate(self._rows):
            if r["uid"] in bad:
                self.table.item(i, COL_USE).setCheckState(Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update_summary()

    def _apply_filter(self) -> None:
        want = self.cat.currentData()
        for i, r in enumerate(self._rows):
            self.table.setRowHidden(i, want is not None and r["category"] != want)

    def _set_shown(self, on: bool) -> None:
        self.table.blockSignals(True)
        for i in range(len(self._rows)):
            if not self.table.isRowHidden(i):
                self.table.item(i, COL_USE).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update_summary()

    def _update_summary(self) -> None:
        sel = self.selected_uids()
        n_all = len(C.common_for(self._report, [r["uid"] for r in self._rows]))
        n_sel = len(C.common_for(self._report, sel))
        self.summary.setText(f"{len(sel)} of {len(self._rows)} recordings ticked. Common channels: {n_sel} with this selection "
                             f"({n_all} if every recording is used).")
