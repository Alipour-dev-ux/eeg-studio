"""Page 1 - dataset folder, every recording found (with filters built from the files), channels, epochs."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGridLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ...core.config import CHANNEL_MODES
from ..widgets import BasePage, Card, PathEdit, dspin, hint, muted, page_title, row, scrollable, spin
from ..workers import AuditWorker, ScanWorker

NO_LABEL = "(no label)"
COL_CHECK, COL_SUBJECT, COL_LABEL, COL_FORMAT, COL_FILE, COL_NOTE = range(6)


def _rel(root: str, path: str) -> str:
    return os.path.relpath(path, root).replace("\\", "/")


class DatasetPage(BasePage):
    TIPS = {
        "scan_btn": 'Look inside the data folder and list every recording (subjects, labels, formats).',
        "label_list": 'Keep only recordings with the ticked labels (for example EC / EO / task names).',
        "format_list": 'Keep only the ticked file formats.',
        "search": 'Type part of a subject id or file name to narrow the table.',
        "table": 'Tick the recordings to analyse. Only ticked rows are processed.',
        "limit": 'How many subjects the “Tick first N” button selects. 0 = all.',
        "btn_limit": 'Tick the first N subjects of the visible list (quick test runs).',
        "btn_all": 'Tick every recording currently visible.',
        "btn_none": 'Untick every recording.',
        "ch_mode": 'How to choose the channels used for every subject: the ones present in all recordings, or a list you type.',
        "ch_signal": 'Also read the signal to find flat (dead) channels. Slower: each file is read once more.',
        "ch_btn": 'Audit every ticked recording and work out the channels that are usable in all of them.',
        "epoch_dur": 'Length of each analysis window (epoch) in seconds.',
        "reject_on": 'Drop epochs whose largest absolute amplitude exceeds the limit (artifact rejection).',
        "reject_uv": 'Peak-amplitude limit in microvolts; typical resting-state values are 100-150 µV.',
        "max_epochs": 'Use at most this many epochs per recording. 0 = all epochs.',
        "max_channels": 'Use at most this many channels (testing aid). 0 = all channels.',
        "channels": 'Comma-separated channel names to use; leave empty to use the common healthy channels.',
        "csd": 'Current source density (spherical spline): reference-free and reduces volume conduction. Needs electrode positions.',
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker = None
        self._audit_worker = None
        self._audit_note = ""
        self._audit_report = None
        self._audit_units: list = []
        self._pending_files: set[str] = set()
        self._pending_labels: set[str] = set()
        self._scanned = False
        self._structure: dict | None = None
        self._recs: list[dict] = []                 # one entry per table row

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        root.addWidget(page_title("Dataset",
                                  "Point the app at any folder of recordings. Every EEG file below it (any depth) "
                                  "is listed; subjects and labels (conditions, tasks, sessions…) are read from the "
                                  "file and folder names. A .set and its .fdt count as one recording "
                                  "(also EDF, BDF, BrainVision, FIF, GDF, CNT, EGI MFF, Curry, NeuroElectrics, eXimia and Persyst)."))

        # ── locations ──────────────────────────────────────────────
        c = Card("Locations")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        self.data_edit = PathEdit("Folder with your EEG files (sub-folders are scanned too)", caption="Dataset folder")
        self.out_edit = PathEdit("Where results are written (created if missing)", caption="Output folder")
        grid.addWidget(muted("Dataset folder"), 0, 0)
        grid.addWidget(self.data_edit, 0, 1)
        grid.addWidget(muted("Output folder"), 1, 0)
        grid.addWidget(self.out_edit, 1, 1)
        grid.setColumnStretch(1, 1)
        c.body.addLayout(grid)
        self.scan_btn = QPushButton("Scan dataset")
        self.scan_btn.setObjectName("Primary")
        self.scan_status = muted("Press “Scan dataset” to list every recording.")
        c.body.addLayout(row(self.scan_btn, self.scan_status, stretch_last=True))
        root.addWidget(c)

        # ── summary ────────────────────────────────────────────────
        s = Card("Detected")
        g = QGridLayout()
        g.setHorizontalSpacing(24)
        g.setVerticalSpacing(6)
        self.lbl = {}
        for i, key in enumerate(["Structure", "Subjects", "Recordings", "Labels", "Formats", "Companion files",
                                 "Location hint", "Channels (sample)", "Sampling rate (sample)",
                                 "Duration (sample)"]):
            g.addWidget(muted(key), i // 4 * 2, i % 4)
            v = QLabel("—")
            v.setObjectName("Value")
            g.addWidget(v, i // 4 * 2 + 1, i % 4)
            self.lbl[key] = v
        s.body.addLayout(g)
        root.addWidget(s)

        # ── recordings: filters + table ────────────────────────────
        rec = Card("Recordings",
                   "Narrow the list with the filters (built from the files that were found), then tick what to "
                   "process. Only ticked rows that are visible are analysed. Each subject + label is one analysis; "
                   "results get a “condition” column with the label.")
        self.label_list = QListWidget()
        self.label_list.setMaximumHeight(92)
        self.format_list = QListWidget()
        self.format_list.setMaximumHeight(92)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Text in the path, e.g.  set1, sub-0100, post   (comma = any of)")
        self.search.setClearButtonEnabled(True)
        fgrid = QGridLayout()
        fgrid.setHorizontalSpacing(14)
        fgrid.addWidget(muted("Label / condition"), 0, 0)
        fgrid.addWidget(muted("Format"), 0, 1)
        fgrid.addWidget(muted("Path contains"), 0, 2)
        fgrid.addWidget(self.label_list, 1, 0)
        fgrid.addWidget(self.format_list, 1, 1)
        fgrid.addWidget(self.search, 1, 2, Qt.AlignmentFlag.AlignTop)
        fgrid.setColumnStretch(0, 2)
        fgrid.setColumnStretch(1, 1)
        fgrid.setColumnStretch(2, 2)
        rec.body.addLayout(fgrid)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", "Subject", "Label", "Format", "File", "Notes"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hdr = self.table.horizontalHeader()
        for col, width in ((COL_CHECK, 40), (COL_SUBJECT, 120), (COL_LABEL, 140), (COL_FORMAT, 100),
                           (COL_NOTE, 190)):                   # fixed widths: no per-row content measuring
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col, width)
        hdr.setSectionResizeMode(COL_FILE, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.setMinimumHeight(260)
        self.limit = spin(0, 100000, 3, special="All subjects")
        self.btn_limit = QPushButton("Tick first N subjects")
        self.btn_all = QPushButton("Tick all visible")
        self.btn_none = QPushButton("Untick all")
        self.count_lbl = muted("0 selected")
        rec.body.addLayout(row(muted("N ="), self.limit, self.btn_limit, self.btn_all, self.btn_none, None,
                               self.count_lbl))
        rec.body.addWidget(self.table)
        root.addWidget(rec)

        # ── channels ───────────────────────────────────────────────
        ch = Card("Channels",
                  "For group analysis every analysis needs the same channels. The app can keep only the channels "
                  "that are present and healthy (not marked bad, not flat) in every selected recording.")
        self.ch_mode = QComboBox()
        for key, label in CHANNEL_MODES.items():
            self.ch_mode.addItem(label, key)
        self.ch_signal = QCheckBox("Also look at the signal to find flat (dead) channels (reads each file once more)")
        self.ch_btn = QPushButton("Check channels now")
        self.ch_review_btn = QPushButton("Review recordings by quality…")
        self.ch_review_btn.setEnabled(False)
        self.ch_status = muted("Tick recordings, then press “Check channels now” to preview the common set.")
        self.ch_report = QPlainTextEdit()
        self.ch_report.setReadOnly(True)
        self.ch_report.setMaximumHeight(130)
        self.ch_report.setPlaceholderText("The channel report appears here. It is also saved to the output folder "
                                          "(channel_audit.csv) every time you run.")
        ch.body.addLayout(row(muted("Channel set"), self.ch_mode, stretch_last=True))
        ch.body.addWidget(self.ch_signal)
        ch.body.addLayout(row(self.ch_btn, self.ch_review_btn, self.ch_status, stretch_last=True))
        ch.body.addWidget(self.ch_report)
        root.addWidget(ch)

        # ── epoching and scale ─────────────────────────────────────
        e = Card("Epochs and processing scale",
                 "Single-channel measures run on every selected epoch × channel. Connectivity and graph "
                 "metrics always use all epochs and every channel of the channel set above.")
        gg = QGridLayout()
        gg.setHorizontalSpacing(14)
        gg.setVerticalSpacing(10)
        self.epoch_dur = dspin(0.1, 600, 2.0, 0.5, 2, " s")
        self.reject_on = QCheckBox("Reject epochs with |peak| above")
        self.reject_uv = dspin(1, 5000, 150, 10, 0, " µV")
        self.max_epochs = spin(0, 100000, 5, special="All epochs")
        self.max_channels = spin(0, 1024, 10, special="All channels")
        self.channels = QLineEdit()
        self.channels.setPlaceholderText("Optional: channel names, comma separated (e.g. Fz, Cz, Pz, O1, O2)")
        gg.addWidget(muted("Epoch length"), 0, 0)
        gg.addWidget(self.epoch_dur, 0, 1)
        gg.addWidget(self.reject_on, 0, 2)
        gg.addWidget(self.reject_uv, 0, 3)
        gg.addWidget(muted("Epochs per recording"), 1, 0)
        gg.addWidget(self.max_epochs, 1, 1)
        gg.addWidget(muted("Channels for features"), 1, 2)
        gg.addWidget(self.max_channels, 1, 3)
        gg.addWidget(muted("Channel names"), 2, 0)
        gg.addWidget(self.channels, 2, 1, 1, 3)
        self.csd = QCheckBox("Current source density (spherical spline): reference-free, reduces volume conduction. "
                             "Needs electrode positions; amplitudes are no longer in volts.")
        gg.addWidget(self.csd, 3, 0, 1, 4)
        gg.setColumnStretch(4, 1)
        e.body.addLayout(gg)
        e.body.addWidget(hint("Defaults (3 subjects, 5 epochs, 10 channels) give a quick test run. "
                              "Set the limits to “All” for the full analysis. The channel limit takes the first N "
                              "channels of the common set; explicit channel names override it."))
        root.addWidget(e)
        root.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(inner))

        self.reject_on.toggled.connect(self.reject_uv.setEnabled)
        self.reject_uv.setEnabled(False)
        self.scan_btn.clicked.connect(self.scan)
        self.ch_btn.clicked.connect(self.check_channels)
        self.ch_review_btn.clicked.connect(self.review_quality)
        self.btn_all.clicked.connect(lambda: self._tick(lambda r, _i: not self.table.isRowHidden(r)))
        self.btn_none.clicked.connect(lambda: self._tick(lambda _r, _i: False))
        self.btn_limit.clicked.connect(self._tick_first_n)
        self.label_list.itemChanged.connect(lambda _i: self._apply_filters())
        self.format_list.itemChanged.connect(lambda _i: self._apply_filters())
        self.search.textChanged.connect(lambda _t: self._apply_filters())
        self.table.itemChanged.connect(lambda _it: self._update_count())

    # ── config <-> widgets ────────────────────────────────────────
    def load(self, cfg) -> None:
        self.data_edit.setText(cfg.data_path)
        self.out_edit.setText(cfg.output_dir)
        self.limit.setValue(int(cfg.max_subjects) or 3)
        self._pending_files = set(cfg.files)
        self._pending_labels = set(cfg.conditions)
        self.epoch_dur.setValue(cfg.epoch_duration)
        self.reject_on.setChecked(cfg.reject_epoch_uv is not None)
        if cfg.reject_epoch_uv is not None:
            self.reject_uv.setValue(cfg.reject_epoch_uv)
        self.max_epochs.setValue(int(cfg.max_epochs))
        self.max_channels.setValue(int(cfg.max_channels))
        self.channels.setText(", ".join(cfg.channels))
        idx = self.ch_mode.findData(cfg.channel_mode)
        self.ch_mode.setCurrentIndex(max(idx, 0))
        self.ch_signal.setChecked(cfg.channel_check_signal)
        self.csd.setChecked(bool(getattr(cfg, "csd", False)))

    def store(self, cfg) -> None:
        cfg.data_path = self.data_edit.text()
        cfg.output_dir = self.out_edit.text()
        if self._scanned and self._recs:
            cfg.files = self.checked_files()
            cfg.conditions = self._checked_labels(only_if_filtered=True)
            cfg.subjects = []
            cfg.max_subjects = 0
        else:
            cfg.files = sorted(self._pending_files)
            cfg.conditions = sorted(self._pending_labels)
            cfg.subjects = []
            cfg.max_subjects = int(self.limit.value())
        cfg.epoch_duration = float(self.epoch_dur.value())
        cfg.reject_epoch_uv = float(self.reject_uv.value()) if self.reject_on.isChecked() else None
        cfg.max_epochs = int(self.max_epochs.value())
        cfg.max_channels = int(self.max_channels.value())
        cfg.channels = [c.strip() for c in self.channels.text().split(",") if c.strip()]
        cfg.channel_mode = self.ch_mode.currentData() or "common"
        cfg.channel_check_signal = self.ch_signal.isChecked()
        cfg.csd = self.csd.isChecked()

    # ── scanning ──────────────────────────────────────────────────
    def scan(self) -> None:
        path = self.data_edit.text()
        if not path or not os.path.isdir(path):
            self.scan_status.setText("Choose an existing dataset folder first.")
            return
        self.scan_btn.setEnabled(False)
        self.scan_status.setText("Scanning…")
        self._worker = ScanWorker(path, self)
        self._worker.done.connect(self._on_scan)
        self._worker.failed.connect(self._on_scan_failed)
        self._worker.start()

    def _on_scan_failed(self, msg: str) -> None:
        self.scan_btn.setEnabled(True)
        self.scan_status.setText(f"Scan failed: {msg}")

    def _on_scan(self, payload: dict) -> None:
        self.scan_btn.setEnabled(True)
        st = payload["structure"]
        peek = payload.get("peek")
        if st["total_subjects"] == 0:
            self.scan_status.setText("No supported EEG files were found in this folder (or its sub-folders).")
            self._scanned = False
            self._recs = []
            self.table.setRowCount(0)
            return
        self._structure = st
        counts = st.get("condition_counts", {})
        self.lbl["Structure"].setText({"bids": "SUB-* FOLDERS", "flat": "FLAT FOLDER",
                                       "nested": "NESTED FOLDERS"}.get(st["structure_type"], "?"))
        self.lbl["Subjects"].setText(str(st["total_subjects"]))
        self.lbl["Recordings"].setText(str(st["total_files"]))
        self.lbl["Labels"].setText(", ".join(f"{k} ({v})" for k, v in counts.items()) or "—")
        self.lbl["Formats"].setText(", ".join(f"{k} ({v})" for k, v in st.get("formats", {}).items()))
        miss, orph = len(st.get("missing_companions", [])), len(st.get("orphans", []))
        self.lbl["Companion files"].setText("all present" if not (miss or orph) else
                                            f"{miss} recording(s) missing .fdt/.vmrk/.eeg, {orph} orphan file(s)")
        self.lbl["Companion files"].setToolTip("\n".join(
            [f"{os.path.basename(p)} lacks {', '.join(m)}" for p, m in st.get("missing_companions", [])[:20]] +
            [f"{os.path.basename(p)} has no matching recording" for p in st.get("orphans", [])[:20]]))
        pre = st.get("preprocessed_files", 0)
        self.lbl["Location hint"].setText(f"preprocessed folder ({pre} files)" if pre else "—")
        if peek:
            self.lbl["Channels (sample)"].setText(f"{peek['n_channels']} ({peek['n_eeg_channels']} EEG)")
            self.lbl["Sampling rate (sample)"].setText(f"{peek['sampling_rate']:g} Hz")
            self.lbl["Duration (sample)"].setText(f"{peek['duration_seconds']:.0f} s")
        else:
            for k in ("Channels (sample)", "Sampling rate (sample)", "Duration (sample)"):
                self.lbl[k].setText("n/a")

        self._fill_filters(st)
        self._fill_table(st)
        self._scanned = True
        self._apply_filters()
        if self._pending_files:
            keys = self._pending_files
            self._tick(lambda r, i: self._recs[i]["rel"] in keys and not self.table.isRowHidden(r))
        else:
            self._tick_first_n()
        extra = " Some .set files have no .fdt next to them (see “Companion files”)." if miss else ""
        self.scan_status.setText(f"Found {st['total_subjects']} subject(s), {st['total_files']} recording(s)." + extra)

    def _fill_filters(self, st: dict) -> None:
        for lst in (self.label_list, self.format_list):
            lst.blockSignals(True)
            lst.clear()
        labels = list(st.get("conditions", []))
        if st.get("condition_counts", {}).get("(none)"):
            labels.append(NO_LABEL)
        for lab in labels:
            it = QListWidgetItem(lab)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            on = not self._pending_labels or lab in self._pending_labels or lab == NO_LABEL
            it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            self.label_list.addItem(it)
        for fmt in st.get("formats", {}):
            it = QListWidgetItem(fmt)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.format_list.addItem(it)
        for lst in (self.label_list, self.format_list):
            lst.blockSignals(False)

    def _fill_table(self, st: dict) -> None:
        root = st["root_path"]
        recs = []
        for sid in st["subjects"]:
            for r in st["file_map"][sid]:
                recs.append({**r, "rel": _rel(root, r["file_path"])})
        dup: dict = {}
        for r in recs:
            dup[(r["subject"], r["condition"])] = dup.get((r["subject"], r["condition"]), 0) + 1
        self._recs = recs
        self.table.blockSignals(True)
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(recs))                      # allocate once instead of insertRow per recording
        for i, r in enumerate(recs):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Unchecked)
            notes = []
            if r["missing_companions"]:
                notes.append("missing " + "/".join(r["missing_companions"]))
            if dup[(r["subject"], r["condition"])] > 1:
                notes.append("duplicate label")
            if r["kind"]:
                notes.append("preprocessed folder")
            self.table.setItem(i, COL_CHECK, chk)
            self.table.setItem(i, COL_SUBJECT, QTableWidgetItem(r["subject"]))
            self.table.setItem(i, COL_LABEL, QTableWidgetItem(r["condition"] or NO_LABEL))
            self.table.setItem(i, COL_FORMAT, QTableWidgetItem(r["format"]))
            file_item = QTableWidgetItem(r["rel"])
            file_item.setToolTip(r["file_path"])
            self.table.setItem(i, COL_FILE, file_item)
            note_item = QTableWidgetItem(", ".join(notes))
            note_item.setToolTip(", ".join(notes))
            self.table.setItem(i, COL_NOTE, note_item)
        self.table.setUpdatesEnabled(True)
        self.table.blockSignals(False)

    # ── filters / selection ───────────────────────────────────────
    @staticmethod
    def _checked_texts(lst: QListWidget) -> set:
        return {lst.item(i).text() for i in range(lst.count())
                if lst.item(i).checkState() == Qt.CheckState.Checked}

    def _checked_labels(self, only_if_filtered: bool = False) -> list:
        """Labels ticked in the filter; [] when all are ticked (= no restriction)."""
        all_labels = [self.label_list.item(i).text() for i in range(self.label_list.count())]
        ticked = self._checked_texts(self.label_list)
        if only_if_filtered and len(ticked) == len(all_labels):
            return []
        return sorted(t for t in ticked if t != NO_LABEL)

    def _apply_filters(self) -> None:
        if not self._recs:
            return
        labels = self._checked_texts(self.label_list)
        formats = self._checked_texts(self.format_list)
        terms = [t.strip().lower() for t in self.search.text().split(",") if t.strip()]
        self.table.setUpdatesEnabled(False)
        for i, r in enumerate(self._recs):
            ok = ((r["condition"] or NO_LABEL) in labels and r["format"] in formats
                  and (not terms or any(t in r["rel"].lower() for t in terms)))
            self.table.setRowHidden(i, not ok)
        self.table.setUpdatesEnabled(True)
        self._update_count()

    def _tick(self, rule) -> None:
        """Set every checkbox from rule(row, index)."""
        self.table.blockSignals(True)
        for i in range(len(self._recs)):
            self.table.item(i, COL_CHECK).setCheckState(
                Qt.CheckState.Checked if rule(i, i) else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._pending_files = set()
        self._update_count()

    def _tick_first_n(self) -> None:
        n = int(self.limit.value())
        seen: list = []

        def rule(r, i):
            if self.table.isRowHidden(r):
                return False
            sid = self._recs[i]["subject"]
            if sid not in seen:
                seen.append(sid)
            return n <= 0 or seen.index(sid) < n
        self._tick(rule)

    def checked_files(self) -> list:
        return [self._recs[i]["rel"] for i in range(len(self._recs))
                if not self.table.isRowHidden(i) and self.table.item(i, COL_CHECK).checkState() == Qt.CheckState.Checked]

    def _update_count(self) -> None:
        shown = sum(1 for i in range(len(self._recs)) if not self.table.isRowHidden(i))
        picked = [self._recs[i] for i in range(len(self._recs))
                  if not self.table.isRowHidden(i) and self.table.item(i, COL_CHECK).checkState() == Qt.CheckState.Checked]
        self.count_lbl.setText(f"{len(picked)} recording(s) from {len({r['subject'] for r in picked})} subject(s) "
                               f"selected · {shown} of {len(self._recs)} shown")

    # ── channel check ─────────────────────────────────────────────
    def check_channels(self) -> None:
        from ...core.dataset import units_from_files
        if not self._structure:
            self.ch_status.setText("Scan the dataset first.")
            return
        units, problems = units_from_files(self._structure, self.checked_files())
        if not units:
            self.ch_status.setText("Tick at least one visible recording first.")
            return
        self.ch_btn.setEnabled(False)
        self.ch_report.clear()
        self.ch_status.setText(f"Checking {len(units)} recording(s)…")
        self._audit_note = "" if not problems else f"{len(problems)} selected file(s) not found."
        self._audit_units = units
        self._audit_worker = AuditWorker(units, self.ch_signal.isChecked(), self)
        self._audit_worker.progress.connect(lambda d, t: self.ch_status.setText(f"Checking… {d}/{t}"))
        self._audit_worker.done.connect(self._on_audit)
        self._audit_worker.failed.connect(self._on_audit_failed)
        self._audit_worker.start()

    def _on_audit_failed(self, msg: str) -> None:
        self.ch_btn.setEnabled(True)
        self.ch_status.setText(f"Channel check failed: {msg}")

    def _on_audit(self, report: dict) -> None:
        from ...core.channels import describe
        self.ch_btn.setEnabled(True)
        n = len(report["common"])
        self.ch_status.setText(f"{n} common healthy channel(s) over {report['n_inspected']} recording(s)."
                               + (" " + self._audit_note if self._audit_note else ""))
        self.ch_report.setPlainText("\n".join(describe(report)))
        self._audit_report = report
        self.ch_review_btn.setEnabled(bool(report.get("units")))
        from ...core.channels import exclusions_for
        if exclusions_for(report, 5):                  # some recording loses more than 5 channels: offer the review at once
            self.review_quality()

    def review_quality(self) -> None:
        """Rank the checked recordings by usable channels and let the user untick weak ones (selection = the file ticks above)."""
        from ..channel_quality_dialog import ChannelQualityDialog
        report = getattr(self, "_audit_report", None)
        if not report:
            return
        from ...core.dataset import rows_to_untick, units_with_ticked_rows
        units = list(getattr(self, "_audit_units", []))
        ticked = [i for i in range(len(self._recs))
                  if self.table.item(i, COL_CHECK).checkState() == Qt.CheckState.Checked]
        listed = units_with_ticked_rows(self._recs, units, ticked)
        dlg = ChannelQualityDialog(report, listed, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        kept_uids = set(dlg.selected_uids())
        shown = [u for u in units if u["uid"] in set(listed)]
        rows = rows_to_untick(self._recs, shown, kept_uids)
        keep = kept_uids
        drop = {u["uid"] for u in shown if u["uid"] not in kept_uids}
        self.table.blockSignals(True)
        for i in rows:
            self.table.item(i, COL_CHECK).setCheckState(Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update_count()
        from ...core.channels import common_for
        n = len(common_for(report, dlg.selected_uids()))
        self.ch_status.setText(f"{len(keep)} recording(s) kept, {len(drop)} unticked. Common channels with this selection: {n}. "
                               "Press “Check channels now” again to refresh the report.")
