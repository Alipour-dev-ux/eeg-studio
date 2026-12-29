"""Page 5 - browse, plot and export results.

Performance notes: tables are numpy-backed (see core/tabledata.py), CSV files are read in a background
thread, matplotlib is imported only when the first plot is drawn, big tables are sub-sampled for plots,
and Excel export runs in a worker thread.
"""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHeaderView, QLineEdit, QMessageBox,
                               QPushButton, QSplitter, QTableView, QTabWidget, QVBoxLayout,
                               QWidget)

from ..widgets import BasePage, hint, muted, page_title, row, scrollable

TABLE_TITLES = {"subject_summary": "Subject summary", "channel_summary": "Subject × channel",
                "epoch_channel": "Subject × epoch × channel"}
PLOT_MAX_ROWS = 200_000
ALL_CATS = "All categories"
CONN_MODES = ("Matrix heat map", "Group mean matrix")


def fill_grouped(combo: QComboBox, groups: dict, keep: str = "") -> None:
    """Fill a combo with non-selectable group headers followed by their items."""
    model = QStandardItemModel(combo)
    first = None
    for g, items in groups.items():
        if not items:
            continue
        head = QStandardItem(g)
        head.setFlags(Qt.ItemFlag.NoItemFlags)
        f = head.font()
        f.setBold(True)
        head.setFont(f)
        model.appendRow(head)
        for it in items:
            m = QStandardItem("    " + it)
            m.setData(it, Qt.ItemDataRole.UserRole)
            model.appendRow(m)
            if first is None:
                first = model.rowCount() - 1
    combo.setModel(model)
    target = first
    for r in range(model.rowCount()):
        if keep and model.item(r).data(Qt.ItemDataRole.UserRole) == keep:
            target = r
    if target is not None:
        combo.setCurrentIndex(target)


def grouped_value(combo: QComboBox) -> str:
    v = combo.currentData(Qt.ItemDataRole.UserRole)
    return v if isinstance(v, str) else ""
EXCEL_MAX_ROWS = 100_000          # openpyxl is slow; larger tables stay as CSV


# ───────────────────────────────────────────────────────────────────────
#  background workers
# ───────────────────────────────────────────────────────────────────────
class ResultsLoader(QThread):
    done = Signal(object, int)      # {key: (DataFrame, TableData)}, generation
    failed = Signal(str, int)

    def __init__(self, folder: str, generation: int, parent=None):
        super().__init__(parent)
        self._folder, self._gen = folder, generation

    def run(self) -> None:
        try:
            from ...core.results import load_tables
            from ...core.tabledata import TableData
            tables = load_tables(self._folder) if self._folder and os.path.isdir(self._folder) else {}
            payload = {k: (df, TableData.from_dataframe(df)) for k, df in tables.items()}
            try:                                    # warm up matplotlib (font cache) off the GUI thread
                import matplotlib
                import matplotlib.font_manager  # noqa: F401
                matplotlib.use("QtAgg", force=False)
            except Exception:  # noqa: BLE001
                pass
            self.done.emit(payload, self._gen)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e), self._gen)


class ExcelExporter(QThread):
    done = Signal(str, object)      # path, skipped table titles
    failed = Signal(str)

    def __init__(self, tables: dict, path: str, parent=None):
        super().__init__(parent)
        self._tables, self._path = tables, path

    def run(self) -> None:
        try:
            import pandas as pd
            skipped = []
            with pd.ExcelWriter(self._path, engine="openpyxl") as xw:
                wrote = False
                for key, df in self._tables.items():
                    if len(df) > EXCEL_MAX_ROWS:
                        skipped.append(TABLE_TITLES[key])
                        continue
                    df.to_excel(xw, sheet_name=TABLE_TITLES[key].replace("×", "x")[:31], index=False)
                    wrote = True
                if not wrote:
                    pd.DataFrame({"note": ["All tables are too large for Excel; use the CSV files."]}).to_excel(
                        xw, sheet_name="Info", index=False)
            self.done.emit(self._path, skipped)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


# ───────────────────────────────────────────────────────────────────────
#  table model / pane
# ───────────────────────────────────────────────────────────────────────
class TableModel(QAbstractTableModel):
    def __init__(self, td, parent=None):
        super().__init__(parent)
        self.td = td

    def rowCount(self, parent=QModelIndex()) -> int:      # noqa: B008
        return 0 if parent.isValid() else self.td.n_rows

    def columnCount(self, parent=QModelIndex()) -> int:   # noqa: B008
        return 0 if parent.isValid() else self.td.n_cols

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.td.text(index.row(), index.column())
        if role == Qt.ItemDataRole.TextAlignmentRole and self.td.is_numeric(index.column()):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return self.td.columns[section] if orientation == Qt.Orientation.Horizontal else str(section + 1)
        return None

    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder) -> None:
        self.beginResetModel()
        if column < 0:
            self.td.clear_sort()
        else:
            self.td.sort(column, order == Qt.SortOrder.AscendingOrder)
        self.endResetModel()

    def set_filter(self, query: str) -> None:
        self.beginResetModel()
        self.td.set_filter(query)
        self.endResetModel()


class _TablePane(QWidget):
    def __init__(self, td, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by subject / channel…")
        self.search.setClearButtonEnabled(True)
        self.count = muted("")
        self.cat_combo = QComboBox()
        self.cat_combo.setToolTip("Show only the columns of one feature category (identifier columns stay visible).")
        self.search.setToolTip("Keep rows whose subject, condition or channel contains this text.")
        lay.addLayout(row(self.search, self.cat_combo, self.count))
        self.model = TableModel(td)
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.view.horizontalHeader().setDefaultSectionSize(120)
        self.view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.view.setSortingEnabled(True)
        self.view.verticalHeader().setDefaultSectionSize(26)
        self.view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)   # no per-row measuring
        lay.addWidget(self.view, 1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._apply_filter)
        self.search.textChanged.connect(lambda _t: self._timer.start())
        from ...core.feature_catalog import CAT_INFO, categorize
        self._cats = categorize(list(td.columns))
        self._info_cat = CAT_INFO
        self.cat_combo.addItem(ALL_CATS)
        self.cat_combo.addItems(list(self._cats))
        self.cat_combo.currentIndexChanged.connect(self._apply_columns)
        self.cat_combo.setVisible(len(self._cats) > 2)
        self._update_count()

    def _apply_columns(self) -> None:
        cat = self.cat_combo.currentText()
        keep = None if cat == ALL_CATS else set(self._cats.get(cat, [])) | set(self._cats.get(self._info_cat, []))
        for i, name in enumerate(self.model.td.columns):
            self.view.setColumnHidden(i, keep is not None and name not in keep)

    def _apply_filter(self) -> None:
        self.model.set_filter(self.search.text())
        self._update_count()

    def _update_count(self) -> None:
        td = self.model.td
        shown = f"{td.n_rows:,}" if td.n_rows == td.n_base else f"{td.n_rows:,} of {td.n_base:,}"
        self.count.setText(f"{shown} rows × {td.n_cols} columns")


# ───────────────────────────────────────────────────────────────────────
#  page
# ───────────────────────────────────────────────────────────────────────
class ResultsPage(BasePage):
    statusMessage = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tokens: dict = {}
        self._folder = ""
        self._tables: dict = {}           # key -> DataFrame
        self._generation = 0
        self._loader = None
        self._exporter = None
        self._canvas = None
        self._fig = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        area = scrollable(inner)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        outer.addWidget(area)
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        root.addWidget(page_title("Results"))
        self.folder_lbl = muted("No results loaded yet. Run an analysis, or open a results folder.")
        self.refresh_btn = QPushButton("Reload")
        self.load_btn = QPushButton("Open results folder…")
        self.excel_btn = QPushButton("Export to Excel…")
        self.open_btn = QPushButton("Show in file manager")
        self.export_plot_btn = QPushButton("Export plot…")
        self.load_btn.setToolTip("Choose a folder that holds subject_summary.csv and the other result files.")
        self.refresh_btn.setToolTip("Read the result files again (after a new run).")
        self.excel_btn.setToolTip("Save every table into one Excel workbook (large tables stay as CSV).")
        self.open_btn.setToolTip("Open the results folder in your file manager.")
        self.export_plot_btn.setToolTip("Save the plot on screen as PNG (300 dpi), SVG or PDF, or save the plotted values as CSV.")
        root.addLayout(row(self.load_btn, self.refresh_btn, self.excel_btn, self.export_plot_btn, self.open_btn, None))
        root.addWidget(self.folder_lbl)

        self.split = QSplitter(Qt.Orientation.Vertical)
        self.tabs = QTabWidget()
        self.split.addWidget(self.tabs)

        plot = QWidget()
        pl = QVBoxLayout(plot)
        pl.setContentsMargins(0, 8, 0, 0)
        pl.setSpacing(6)
        self.src_combo = QComboBox()
        self.mode_combo = QComboBox()
        self.cat_combo = QComboBox()
        self.feat_combo = QComboBox()
        self.feat2_combo = QComboBox()
        self.group_combo = QComboBox()
        self.lbl_feat, self.lbl_feat2, self.lbl_group = muted("Feature"), muted("vs"), muted("Group by")
        for c in (self.src_combo, self.mode_combo, self.cat_combo, self.feat_combo, self.feat2_combo, self.group_combo):
            c.setMinimumWidth(140)
        from ...core.feature_catalog import PLOT_GROUPS
        fill_grouped(self.mode_combo, PLOT_GROUPS)
        self.src_combo.setToolTip("Which result table to plot.")
        self.mode_combo.setToolTip("How to display it, grouped by purpose: Distribution, Comparison, Relationship (scatter, PCA of the features of the chosen category), Connectivity.")
        self.cat_combo.setToolTip("Narrow the feature list to one category (frequency, entropy, graph, ...).")
        self.feat_combo.setToolTip("The feature to plot (for connectivity: the method).")
        self.feat2_combo.setToolTip("Second feature for the scatter plot.")
        self.group_combo.setToolTip("Grouping column (for connectivity: the subject / condition to draw).")
        pl.addLayout(row(muted("Table"), self.src_combo, muted("Display"), self.mode_combo, muted("Category"),
                         self.cat_combo, None))
        pl.addLayout(row(self.lbl_feat, self.feat_combo, self.lbl_feat2, self.feat2_combo, self.lbl_group,
                         self.group_combo, None))
        self._figure_host = QVBoxLayout()
        self._plot_note = hint("Plots appear here once results are loaded.")
        self._figure_host.addWidget(self._plot_note)
        pl.addLayout(self._figure_host, 1)
        self.cursor_lbl = muted("Move the pointer over the plot to read the values.")
        self.cursor_lbl.setWordWrap(True)
        self.details_chk = QCheckBox("Show plot details (what is shown and the parameters used)")
        self.details_chk.setChecked(True)
        self.details_lbl = hint("")
        self.details_lbl.setWordWrap(True)
        self.details_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pl.addWidget(self.cursor_lbl)
        pl.addWidget(self.details_chk)
        pl.addWidget(self.details_lbl)
        plot.setMinimumHeight(620)
        self.split.addWidget(plot)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        root.addWidget(self.split, 1)
        self.tabs.setMinimumHeight(220)
        self.split.setChildrenCollapsible(False)
        self.details_chk.toggled.connect(self.details_lbl.setVisible)

        self.load_btn.clicked.connect(self._choose_folder)
        self.refresh_btn.clicked.connect(lambda: self.load_folder(self._folder))
        self.excel_btn.clicked.connect(self._export_excel)
        self.open_btn.clicked.connect(self._open_folder)
        self.export_plot_btn.clicked.connect(self._export_plot)
        self.src_combo.currentIndexChanged.connect(self._on_source)
        self.cat_combo.currentIndexChanged.connect(self._on_category)
        self.mode_combo.currentIndexChanged.connect(self._on_mode)
        for c in (self.feat_combo, self.feat2_combo, self.group_combo):
            c.currentIndexChanged.connect(self._plot)
        self._last_data = None
        self._pca_loadings = None
        self._matrix_parts = []

    # BasePage interface (results do not belong to the config)
    def load(self, cfg) -> None:
        pass

    def store(self, cfg) -> None:
        pass

    def set_tokens(self, tokens: dict) -> None:
        self._tokens = tokens
        if self._canvas is not None:
            self._plot()

    # ── loading (background) ──────────────────────────────────────
    def _choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Results folder", self._folder or "")
        if path:
            self.load_folder(path)

    def load_folder(self, folder: str) -> None:
        self._folder = folder
        self._generation += 1
        self.folder_lbl.setText(f"Loading results from {folder} …" if folder else "No folder selected.")
        for b in (self.refresh_btn, self.load_btn, self.excel_btn):
            b.setEnabled(False)
        self._loader = ResultsLoader(folder, self._generation, self)
        self._loader.done.connect(self._on_loaded)
        self._loader.failed.connect(self._on_load_failed)
        self._loader.start()

    def _on_load_failed(self, msg: str, gen: int) -> None:
        if gen != self._generation:
            return
        for b in (self.refresh_btn, self.load_btn, self.excel_btn):
            b.setEnabled(True)
        self.folder_lbl.setText(f"Could not load results: {msg}")

    def _on_loaded(self, payload: dict, gen: int) -> None:
        if gen != self._generation:
            return                                   # a newer load superseded this one
        for b in (self.refresh_btn, self.load_btn, self.excel_btn):
            b.setEnabled(True)
        self.tabs.clear()
        self._tables = {}
        self._matrix_parts = []
        self.src_combo.blockSignals(True)
        self.src_combo.clear()
        for key in TABLE_TITLES:
            if key in payload:
                df, td = payload[key]
                self._tables[key] = df
                self.tabs.addTab(_TablePane(td), TABLE_TITLES[key])
                self.src_combo.addItem(TABLE_TITLES[key], key)
        self.src_combo.blockSignals(False)
        if not self._tables:
            self.folder_lbl.setText(f"No result tables found in: {self._folder or '(no folder)'}")
            self._clear_plot()
            return
        self.folder_lbl.setText(self._folder)
        self._on_source()

    # ── plot source selection ─────────────────────────────────────
    def _numeric_cols(self, df) -> list:
        import pandas as pd
        return [c for c in df.columns if c != "epoch" and pd.api.types.is_numeric_dtype(df[c])
                and not str(c).startswith("n_")]

    def _is_conn_mode(self) -> bool:
        return grouped_value(self.mode_combo) in CONN_MODES

    def _on_source(self) -> None:
        from ...core.feature_catalog import categorize
        key = self.src_combo.currentData()
        if key not in self._tables:
            return
        df = self._tables[key]
        self._cats = categorize(self._numeric_cols(df))
        self.cat_combo.blockSignals(True)
        prev = self.cat_combo.currentText()
        self.cat_combo.clear()
        self.cat_combo.addItems([ALL_CATS] + list(self._cats))
        if prev in self._cats:
            self.cat_combo.setCurrentText(prev)
        self.cat_combo.blockSignals(False)
        self._on_mode(replot=False)
        self._on_category(replot=False)
        self._plot()

    def _on_category(self, *_a, replot: bool = True) -> None:
        if self._is_conn_mode():
            return
        cat = self.cat_combo.currentText()
        groups = self._cats if cat in (ALL_CATS, "") else {cat: self._cats.get(cat, [])}
        for combo in (self.feat_combo, self.feat2_combo):
            combo.blockSignals(True)
            fill_grouped(combo, groups, grouped_value(combo))
            combo.blockSignals(False)
        if self.feat2_combo.count() > 2 and grouped_value(self.feat2_combo) == grouped_value(self.feat_combo):
            self.feat2_combo.setCurrentIndex(self.feat2_combo.currentIndex() + 1
                                             if self.feat2_combo.currentIndex() + 1 < self.feat2_combo.count() else 1)
        if replot:
            self._plot()

    def _on_mode(self, *_a, replot: bool = True) -> None:
        mode = grouped_value(self.mode_combo)
        conn = mode in CONN_MODES
        self.src_combo.setEnabled(not conn)
        self.cat_combo.setEnabled(not conn)
        self.feat2_combo.setEnabled(mode == "Scatter")
        self.lbl_feat.setText("Method" if conn else "Feature")
        self.lbl_group.setText("Condition" if mode == "Group mean matrix" else "Subject" if conn else "Group by")
        self.group_combo.setEnabled(conn or mode in ("By group", "PCA of features"))
        self.feat_combo.setEnabled(mode != "PCA of features")
        if mode == "PCA of features":
            self.lbl_group.setText("Colour by")
        if conn:
            self._fill_connectivity()
        else:
            key = self.src_combo.currentData()
            df = self._tables.get(key)
            groups = [c for c in ("subject", "condition", "channel") if df is not None and c in df.columns]
            self.group_combo.blockSignals(True)
            prev = self.group_combo.currentText()
            self.group_combo.clear()
            self.group_combo.addItems(groups)
            if prev in groups:
                self.group_combo.setCurrentText(prev)
            self.group_combo.blockSignals(False)
            self._on_category(replot=False)
        if replot:
            self._plot()

    def _fill_connectivity(self) -> None:
        from ...core import conn_view
        summ = self._tables.get("subject_summary")
        valid = None
        if summ is not None and "subject" in summ.columns:
            conds = summ["condition"].astype(str) if "condition" in summ.columns else [""] * len(summ)
            valid = set(zip(summ["subject"].astype(str), conds))
        self._matrix_parts = conn_view.list_matrix_parts(self._folder, valid) if self._folder else []
        mode = grouped_value(self.mode_combo)
        self.group_combo.blockSignals(True)
        self.feat_combo.blockSignals(True)
        self.group_combo.clear()
        if mode == "Group mean matrix":
            self.group_combo.addItems(sorted({c for _s, c, _p in self._matrix_parts}) or [""])
        else:
            self.group_combo.addItems([f"{s} · {c}" if c else s for s, c, _p in self._matrix_parts])
        methods = []
        if self._matrix_parts:
            try:
                _ch, mats = conn_view.load_matrices(self._matrix_parts[0][2])
                methods = [k for k in mats]
            except Exception:  # noqa: BLE001
                methods = []
        fill_grouped(self.feat_combo, {"Connectivity method": methods}, grouped_value(self.feat_combo))
        self.group_combo.blockSignals(False)
        self.feat_combo.blockSignals(False)

    # ── plotting (matplotlib is created lazily) ───────────────────
    def _ensure_canvas(self) -> bool:
        if self._canvas is not None:
            return True
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
        except Exception as e:  # noqa: BLE001
            self._plot_note.setText(f"Plots unavailable (matplotlib Qt backend missing: {e})")
            return False
        self._fig = Figure(figsize=(6, 3), layout="constrained")
        self._canvas = FigureCanvasQTAgg(self._fig)
        self._canvas.setMinimumHeight(340)
        self._tip = None
        self._canvas.mpl_connect("motion_notify_event", self._on_hover)
        self._canvas.mpl_connect("figure_leave_event", lambda _e: self._hide_tip())
        self._plot_note.hide()
        self._figure_host.addWidget(self._canvas, 1)
        return True

    # ── mouse readout and details (1.16.0) ────────────────────────
    def _hide_tip(self) -> None:
        if getattr(self, "_tip", None) is None:
            return
        try:
            self._tip.remove()
        except (ValueError, NotImplementedError):
            pass                                      # the figure was cleared in the meantime
        self._tip = None
        self._canvas.draw_idle()

    def _on_hover(self, event) -> None:
        hover = getattr(event.inaxes, "eegs_hover", None) if event.inaxes is not None else None
        found = hover(event.xdata, event.ydata) if hover else None
        if not found:
            self._hide_tip()
            return
        text, xy = found
        self.cursor_lbl.setText(text.replace("\n", "   ·   "))
        ax = event.inaxes
        if self._tip is not None:
            try:
                self._tip.remove()
            except (ValueError, NotImplementedError):
                pass
        # keep the box inside the figure: flip it to the other side of the pointer near the right / top edge
        w, h = self._fig.bbox.width, self._fig.bbox.height
        ax_x, ax_y = ax.transData.transform(xy)        # where the box is anchored, in figure pixels
        right, top = ax_x > 0.6 * w, ax_y > 0.6 * h
        c = self._colors()
        self._tip = ax.annotate(text, xy=xy, xytext=(-12 if right else 12, -12 if top else 12),
                                textcoords="offset points", ha="right" if right else "left",
                                va="top" if top else "bottom", fontsize=8, color=c["fg"], zorder=20,
                                bbox=dict(boxstyle="round", fc=c["bg"], ec=c["acc"], alpha=0.95))
        self._tip.set_in_layout(False)                # the box must not resize the plot
        self._canvas.draw_idle()

    def _run_config(self):
        from ...core import plot_info
        return plot_info.load_run_config(self._folder) if self._folder else None

    def _clear_plot(self) -> None:
        self._last_data = None
        self._tip = None
        self.details_lbl.setText("")
        if self._canvas is not None:
            self._fig.clear()
            self._canvas.draw_idle()

    def _colors(self) -> dict:
        t = self._tokens or {}
        return {"bg": t.get("surface", "#ffffff"), "fg": t.get("text", "#000000"), "mu": t.get("muted", "#666666"),
                "acc": t.get("accent", "#2f6fed"), "bd": t.get("border", "#cccccc")}

    def _plot(self) -> None:
        mode = grouped_value(self.mode_combo)
        if mode in CONN_MODES:
            return self._plot_connectivity(mode)
        key = self.src_combo.currentData()
        feat = grouped_value(self.feat_combo)
        if key not in self._tables or (not feat and mode != "PCA of features"):
            self._clear_plot()
            return
        if not self._ensure_canvas():
            return
        import numpy as np
        from ...core import result_plots as RP
        df = self._tables[key]
        if len(df) > PLOT_MAX_ROWS:                       # keep plots instant on huge tables
            df = df.sample(n=PLOT_MAX_ROWS, random_state=0)
        df = df.replace([np.inf, -np.inf], np.nan)
        c = self._colors()
        self._fig.clear()
        self._tip = None
        self._fig.set_facecolor(c["bg"])
        self._pca_loadings = None
        from ...core import plot_info
        total = len(self._tables[key])
        g_now = self.group_combo.currentText()
        f2_now = grouped_value(self.feat2_combo) if mode == "Scatter" else ""
        bars = bool(mode == "By group" and key == "subject_summary" and g_now in df.columns
                    and df.groupby(g_now)[feat].count().max() <= 1)
        self.details_lbl.setText(plot_info.describe(
            mode, key, feat if mode != "PCA of features" else "", f2_now or "", g_now,
            n=int(df[feat].count()) if mode == "Histogram" else len(df), cfg=self._run_config(),
            sampled_from=total if total > len(df) else 0, bars=bars))
        if mode == "PCA of features":
            return self._plot_pca(df, c)
        ax = self._fig.add_subplot(111)
        ax.set_facecolor(c["bg"])
        try:
            if mode == "Histogram":
                self._last_data = RP.histogram(ax, df, feat, c, noun=plot_info.row_noun(key))
            elif mode == "Scatter":
                f2 = grouped_value(self.feat2_combo)
                self._last_data = RP.scatter(ax, df, feat, f2, c) if f2 else None
            else:
                g = self.group_combo.currentText()
                self._last_data = RP.by_group(ax, df, feat, g, key == "subject_summary", c) if g else None
        except Exception as e:  # noqa: BLE001
            self._last_data = None
            ax.text(0.5, 0.5, f"Cannot plot: {e}", ha="center", va="center", color=c["mu"], transform=ax.transAxes)
        self._canvas.draw_idle()

    def _plot_pca(self, df, c) -> None:
        """Exploration: principal components of the features of the chosen category (all categories when 'All')."""
        from ...core import result_plots as RP
        cat = self.cat_combo.currentText()
        cats = self._cats if cat in (ALL_CATS, "") else {cat: self._cats.get(cat, [])}
        feats = [f for k, v in cats.items() if k != "Run information" for f in v]
        group = self.group_combo.currentText() or None
        try:
            r = RP.pca_plot(self._fig, df, feats, group, c)
            self._last_data = r["scores"]
            self._pca_loadings = r["loadings"]
        except Exception as e:  # noqa: BLE001
            self._fig.clear()
            self._last_data = None
            ax = self._fig.add_subplot(111)
            ax.set_facecolor(c["bg"])
            ax.text(0.5, 0.5, f"Cannot compute PCA: {e}", ha="center", va="center", color=c["mu"],
                    transform=ax.transAxes, wrap=True)
            ax.set_axis_off()
        self._canvas.draw_idle()

    def _plot_connectivity(self, mode: str) -> None:
        if not self._ensure_canvas():
            return
        from ...core import conn_view, result_plots as RP
        c = self._colors()
        self._fig.clear()
        self._tip = None
        self.details_lbl.setText("")
        self._fig.set_facecolor(c["bg"])
        ax = self._fig.add_subplot(111)
        ax.set_facecolor(c["bg"])
        method = grouped_value(self.feat_combo)
        sel = self.group_combo.currentText()
        self._last_data = None
        if not self._matrix_parts or not method:
            ax.text(0.5, 0.5, "No connectivity matrices found.\nTick “Save connectivity matrices” in Run, then run again.",
                    ha="center", va="center", color=c["mu"], transform=ax.transAxes)
            ax.set_axis_off()
            self._canvas.draw_idle()
            return
        try:
            if mode == "Group mean matrix":
                parts = [p for p in self._matrix_parts if p[1] == sel]
                loaded = [conn_view.load_matrices(p[2]) for p in parts]
                use = [(ch, m[method]) for ch, m in loaded if method in m]
                ch = use[0][0]
                mat = conn_view.group_mean([m for chn, m in use if chn == ch])
                title = f"{conn_view.info_for(method)['label']} · mean of {len(use)} recording(s)" + (f" · {sel}" if sel else "")
            else:
                idx = max(0, self.group_combo.currentIndex())
                ch, mats = conn_view.load_matrices(self._matrix_parts[idx][2])
                mat = mats[method]
                title = f"{conn_view.info_for(method)['label']} · {sel}"
            self._last_data = RP.matrix(self._fig, ax, mat, ch, method, title, c)
            from ...core import plot_info
            inf = conn_view.info_for(method)
            self.details_lbl.setText(plot_info.describe_matrix(inf["label"], inf["text"], inf["rng"], self._run_config(),
                                                               group_mean=mode == "Group mean matrix"))
        except Exception as e:  # noqa: BLE001
            ax.text(0.5, 0.5, f"Cannot draw: {e}", ha="center", va="center", color=c["mu"], transform=ax.transAxes)
        self._canvas.draw_idle()

    def _export_plot(self) -> None:
        if self._canvas is None or self._last_data is None:
            QMessageBox.information(self, "Export plot", "There is no plot to export yet.")
            return
        path, flt = QFileDialog.getSaveFileName(
            self, "Export plot", os.path.join(self._folder or "", "plot.png"),
            "PNG image (*.png);;SVG vector (*.svg);;PDF (*.pdf);;Plotted values (*.csv)")
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".png", ".svg", ".pdf", ".csv"):
            ext = {"PNG": ".png", "SVG": ".svg", "PDF": ".pdf"}.get(flt[:3], ".csv")
            path += ext
        try:
            if ext == ".csv":
                self._last_data.to_csv(path, index=ext == ".csv" and self._is_conn_mode())
                if getattr(self, "_pca_loadings", None) is not None:      # PCA: the loadings go next to the scores
                    self._pca_loadings.to_csv(os.path.splitext(path)[0] + "_loadings.csv")
            else:
                self._hide_tip()
                self._fig.savefig(path, dpi=300, facecolor=self._fig.get_facecolor())
            self.statusMessage.emit(f"Saved {path}")
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Export failed", str(e))

    # ── export / open ─────────────────────────────────────────────
    def _export_excel(self) -> None:
        if not self._tables:
            QMessageBox.information(self, "Export", "There are no results to export yet.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export to Excel", os.path.join(self._folder, "results.xlsx"),
                                              "Excel workbook (*.xlsx)")
        if not path:
            return
        self.excel_btn.setEnabled(False)
        self.statusMessage.emit("Exporting to Excel…")
        self._exporter = ExcelExporter(dict(self._tables), path, self)
        self._exporter.done.connect(self._on_exported)
        self._exporter.failed.connect(self._on_export_failed)
        self._exporter.start()

    def _on_exported(self, path: str, skipped: list) -> None:
        self.excel_btn.setEnabled(True)
        self.statusMessage.emit(f"Saved {path}")
        msg = f"Saved: {path}"
        if skipped:
            msg += f"\n\nNot included (too large for a quick Excel export): {', '.join(skipped)}. Use the CSV file."
        QMessageBox.information(self, "Export", msg)

    def _on_export_failed(self, err: str) -> None:
        self.excel_btn.setEnabled(True)
        self.statusMessage.emit("Export failed")
        QMessageBox.critical(self, "Export failed", err)

    def _open_folder(self) -> None:
        if not self._folder or not os.path.isdir(self._folder):
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(self._folder)          # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self._folder])
            else:
                subprocess.Popen(["xdg-open", self._folder])
        except Exception:  # noqa: BLE001
            pass
