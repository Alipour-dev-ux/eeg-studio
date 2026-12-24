"""Main window: sidebar navigation, config persistence, run orchestration."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import __version__, perf
from .. import citation, presets
from ..core.config import PipelineConfig
from .pages.dataset_page import DatasetPage
from .pages.measures_page import MeasuresPage
from .pages.preprocess_page import PreprocessPage
from .pages.results_page import ResultsPage
from .pages.run_page import RunPage
from .theme import DEFAULT_FONT_PT, apply_theme, clamp_font, tokens
from .workers import RunWorker

NAV = ["Dataset", "Preprocessing", "Measures", "Run", "Results"]
PAGE_FACTORIES = (DatasetPage, PreprocessPage, MeasuresPage, RunPage, ResultsPage)
DEPENDENCIES = ["numpy", "scipy", "pandas", "mne", "mne_connectivity", "networkx", "sklearn", "statsmodels",
                "matplotlib", "openpyxl", "PySide6"]


def _app_dir() -> str:
    d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    os.makedirs(d, exist_ok=True)
    return d


def _nav_icon(kind: int, normal: str, selected: str) -> QIcon:
    """Small line glyphs drawn with QPainter (no image files, crisp at any DPI)."""
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, normal), (QIcon.Mode.Selected, selected)):
        pm = QPixmap(48, 48)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 3.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == 0:      # folder
            p.drawRoundedRect(QRectF(7, 15, 34, 24), 4, 4)
            p.drawLine(QPointF(7, 15), QPointF(18, 15))
            p.drawLine(QPointF(18, 15), QPointF(22, 10))
        elif kind == 1:    # filter funnel
            p.drawPolyline([QPointF(8, 11), QPointF(40, 11), QPointF(28, 26), QPointF(28, 38), QPointF(20, 34),
                            QPointF(20, 26), QPointF(8, 11)])
        elif kind == 2:    # waveform
            p.drawPolyline([QPointF(5, 26), QPointF(13, 26), QPointF(18, 10), QPointF(25, 38), QPointF(31, 18),
                            QPointF(35, 26), QPointF(43, 26)])
        elif kind == 3:    # play
            p.drawPolygon([QPointF(14, 9), QPointF(38, 24), QPointF(14, 39)])
        else:              # bars
            for x, h in ((10, 14), (21, 26), (32, 20)):
                p.drawLine(QPointF(x, 40), QPointF(x, 40 - h))
        p.end()
        icon.addPixmap(pm, mode)
    return icon


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"EEG Studio {__version__}")
        self.resize(1320, 860)
        self.setMinimumSize(1020, 680)
        self.settings = QSettings("EEGStudio", "EEGStudio")
        self.theme = self.settings.value("theme", "dark")
        self.font_pt = clamp_font(self.settings.value("font_pt", DEFAULT_FONT_PT))
        self._worker: RunWorker | None = None
        self._last_summary: dict | None = None

        # ── pages: the first one is built now, the others while the window is already on screen ──
        self._cfg = self._load_last_config()
        self.pages: list = [None] * len(PAGE_FACTORIES)
        self.stack = QStackedWidget()
        for _ in PAGE_FACTORIES:
            self.stack.addWidget(QWidget())          # cheap placeholders keep the indexes stable
        self._tokens = tokens(self.theme)

        # ── sidebar ────────────────────────────────────────────────
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 18, 0, 14)
        sl.setSpacing(0)
        brand = QLabel("EEG Studio")
        brand.setObjectName("Brand")
        brand.setContentsMargins(22, 0, 0, 0)
        sub = QLabel("Feature extraction pipeline")
        sub.setObjectName("BrandSub")
        sub.setContentsMargins(22, 0, 0, 14)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setUniformItemSizes(True)
        self._nav_items = []
        for i, name in enumerate(NAV):
            it = QListWidgetItem(f"  {name}")
            it.setToolTip(f"{name}  (Ctrl+{i + 1})")
            self.nav.addItem(it)
            self._nav_items.append(it)
        self.nav.currentRowChanged.connect(self._on_nav)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("Flat")
        self.theme_btn.clicked.connect(self.toggle_theme)
        ver = QLabel(f"v{__version__}")
        ver.setObjectName("BrandSub")
        ver.setContentsMargins(22, 0, 0, 0)
        sl.addWidget(brand)
        sl.addWidget(sub)
        sl.addWidget(self.nav, 1)
        sl.addWidget(self.theme_btn)
        sl.addWidget(ver)

        central = QWidget()
        hl = QHBoxLayout(central)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        hl.addWidget(side)
        hl.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready")
        info = citation.info(__version__)
        parts = [f"Developer: {citation.AUTHOR}", f"Version {__version__}"] + ([f"\u00a9 {info['year']}"] if info.get("year") else [])
        foot = QLabel("   |   ".join(parts))
        foot.setObjectName("Muted")
        foot.setContentsMargins(8, 0, 8, 0)
        self.statusBar().addPermanentWidget(foot)

        self._build_menu()
        for i in range(len(PAGE_FACTORIES)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.nav.setCurrentRow(i))
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self._shortcut_run)

        self._apply_theme(self.theme)
        self._restore_geometry()
        self.ensure_page(0)
        last = self.settings.value("last_page", 0)
        self.nav.setCurrentRow(int(last) if str(last).isdigit() and int(last) < len(NAV) else 0)
        QTimer.singleShot(0, self._build_next)       # remaining pages are built in idle time

    def _restore_geometry(self) -> None:
        try:
            geo = self.settings.value("geometry")
            if geo:
                self.restoreGeometry(geo)
        except Exception:  # noqa: BLE001
            pass

    # ── lazy pages ─────────────────────────────────────────────────
    @property
    def dataset(self):
        return self.ensure_page(0)

    @property
    def preproc(self):
        return self.ensure_page(1)

    @property
    def measures(self):
        return self.ensure_page(2)

    @property
    def run_page(self):
        return self.ensure_page(3)

    @property
    def results(self):
        return self.ensure_page(4)

    def ensure_page(self, i: int):
        page = self.pages[i]
        if page is not None:
            return page
        page = PAGE_FACTORIES[i]()
        self.pages[i] = page
        old = self.stack.widget(i)
        was_current = self.stack.currentIndex() == i
        self.stack.removeWidget(old)
        old.deleteLater()
        self.stack.insertWidget(i, page)
        if was_current or self.nav.currentRow() == i:
            self.stack.setCurrentIndex(i)
        if i < 4:
            page.load(self._cfg)
        if i == 3:
            page.startRequested.connect(self.start_run)
            page.stopRequested.connect(self.stop_run)
            page.openFolderRequested.connect(self._open_output)
            page.set_tokens(self._tokens)
            self._update_run_summary()
        elif i == 4:
            page.set_tokens(self._tokens)
            page.statusMessage.connect(lambda m: self.statusBar().showMessage(m, 6000))
        return page

    def _build_next(self) -> None:
        for i, p in enumerate(self.pages):
            if p is None:
                self.ensure_page(i)
                QTimer.singleShot(15, self._build_next)
                return

    # ── menu ───────────────────────────────────────────────────────
    def _build_menu(self) -> None:
        mb = self.menuBar()
        f = mb.addMenu("&File")
        for text, slot, sc in (("Open settings…", self.open_config, "Ctrl+O"),
                               ("Save settings…", self.save_config, "Ctrl+S"),
                               ("Reset to defaults", self.reset_config, None)):
            a = QAction(text, self)
            if sc:
                a.setShortcut(sc)
            a.triggered.connect(slot)
            f.addAction(a)
        f.addSeparator()
        pm = f.addMenu("Dataset presets")
        pm.setToolTip("Ready-made preprocessing settings for public datasets. The dataset folder, output folder and measures are kept.")
        for nm in presets.names():
            a = QAction(nm, self)
            a.triggered.connect(lambda _c=False, n=nm: self.apply_preset(n))
            pm.addAction(a)
        f.addSeparator()
        q = QAction("Exit", self)
        q.setShortcut("Ctrl+Q")
        q.triggered.connect(self.close)
        f.addAction(q)
        v = mb.addMenu("&View")
        t = QAction("Dark / light theme", self)
        t.setShortcut("Ctrl+T")
        t.triggered.connect(self.toggle_theme)
        v.addAction(t)
        v.addSeparator()
        for text, delta, sc in (("Larger text", 1, "Ctrl+="), ("Smaller text", -1, "Ctrl+-"), ("Default text size", 0, "Ctrl+0")):
            a = QAction(text, self)
            a.setShortcut(sc)
            a.setToolTip("Change the text size of the whole application.")
            a.triggered.connect(lambda _c=False, d=delta: self.change_font(d))
            v.addAction(a)
        h = mb.addMenu("&Help")
        # same entries and order as the Hub, the Data Quality Checker and the Prediction Lab (1.15.1)
        for text, slot, sc in (("User guide (PDF)", self.open_guide, "F1"), ("How to cite / Terms", self.show_cite, ""), (None, None, ""),
                               ("System check", self.show_environment, ""), ("About", self.show_about, "")):
            if text is None:
                h.addSeparator()
                continue
            a = QAction(text, self)
            if sc:
                a.setShortcut(sc)
            a.triggered.connect(slot)
            h.addAction(a)

    # ── theme ──────────────────────────────────────────────────────
    def _apply_theme(self, name: str) -> None:
        self.theme = name
        self.setUpdatesEnabled(False)
        try:
            t = apply_theme(QApplication.instance(), name, self.font_pt)
            self._tokens = t
            for i in (3, 4):
                if self.pages[i] is not None:
                    self.pages[i].set_tokens(t)
            for i, it in enumerate(self._nav_items):
                it.setIcon(_nav_icon(i, t["muted"], t["text"]))
            self.theme_btn.setText("☀  Light theme" if name == "dark" else "☾  Dark theme")
            self.settings.setValue("theme", name)
        finally:
            self.setUpdatesEnabled(True)

    def change_font(self, delta: int) -> None:
        """Larger / smaller / default text for every page (delta 0 = default). The size is remembered."""
        self.font_pt = DEFAULT_FONT_PT if delta == 0 else clamp_font(self.font_pt + delta)
        self.settings.setValue("font_pt", self.font_pt)
        self._apply_theme(self.theme)
        self.statusBar().showMessage(f"Text size: {self.font_pt} pt", 3000)

    def toggle_theme(self) -> None:
        self._apply_theme("light" if self.theme == "dark" else "dark")

    # ── config ─────────────────────────────────────────────────────
    def _last_config_path(self) -> str:
        return os.path.join(_app_dir(), "last_settings.json")

    def _load_last_config(self) -> PipelineConfig:
        try:
            return PipelineConfig.load(self._last_config_path())
        except Exception:  # noqa: BLE001
            return PipelineConfig()

    def apply_config(self, cfg: PipelineConfig) -> None:
        self._cfg = cfg
        for p in self.pages[:4]:
            if p is not None:
                p.load(cfg)
        self._update_run_summary()

    def collect_config(self) -> PipelineConfig:
        cfg = PipelineConfig.from_dict(self._cfg.to_dict())    # unbuilt pages keep their loaded values
        for p in self.pages[:4]:
            if p is not None:
                p.store(cfg)
        self._cfg = cfg
        return cfg

    def _update_run_summary(self) -> None:
        if self.pages[3] is None:
            return
        cfg = self.collect_config()
        if cfg.files:
            n_sub = f"{len(cfg.files)} recording(s)"
        else:
            n_sub = f"{len(cfg.subjects) or cfg.max_subjects or 'all'} subject(s)"
        ep = cfg.max_epochs or "all"
        ch = len(cfg.channels) if cfg.channels else (cfg.max_channels or "all")
        self.run_page.set_summary(
            f"Selected: {n_sub}  ·  epochs/recording: {ep}  ·  channels: {ch}  ·  "
            f"{len(cfg.enabled_single)} single-channel, {len(cfg.enabled_connectivity)} connectivity, "
            f"{len(cfg.enabled_graph)} graph  ·  band {cfg.conn_fmin:g}–{cfg.conn_fmax:g} Hz  ·  PLV: {cfg.plv_mode}")

    def open_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open settings", "", "Settings (*.json)")
        if not path:
            return
        try:
            self.apply_config(PipelineConfig.load(path))
            self.statusBar().showMessage(f"Loaded settings from {path}", 5000)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Open settings", f"Could not read this file:\n{e}")

    def save_config(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save settings", "eeg_studio_settings.json",
                                              "Settings (*.json)")
        if path:
            try:
                self.collect_config().save(path)
                self.statusBar().showMessage(f"Saved settings to {path}", 5000)
            except Exception as e:  # noqa: BLE001
                QMessageBox.critical(self, "Save settings", str(e))

    def reset_config(self) -> None:
        if QMessageBox.question(self, "Reset", "Reset every setting to its default?") == \
                QMessageBox.StandardButton.Yes:
            self.apply_config(PipelineConfig())

    # ── navigation ─────────────────────────────────────────────────
    def _on_nav(self, row: int) -> None:
        if row < 0:
            return
        self.ensure_page(row)
        self.stack.setCurrentIndex(row)
        self.settings.setValue("last_page", row)
        if row == 3:
            self._update_run_summary()

    # ── run ────────────────────────────────────────────────────────
    def start_run(self) -> None:
        cfg = self.collect_config()
        errs = cfg.validate()
        if errs:
            QMessageBox.warning(self, "Check your settings", "Please fix the following:\n\n• " + "\n• ".join(errs))
            return
        from ..core.envcheck import problems
        env = problems(cfg)
        if env:
            QMessageBox.critical(self, "Missing components",
                                 "A library this analysis needs cannot be loaded:\n\n• " + "\n• ".join(env) +
                                 "\n\nSee also Help → Check environment.")
            return
        try:
            os.makedirs(cfg.output_dir, exist_ok=True)
        except OSError as e:
            QMessageBox.critical(self, "Output folder", f"Cannot create the output folder:\n{e}")
            return
        try:
            cfg.save(self._last_config_path())
        except Exception:  # noqa: BLE001
            pass
        self.run_page.reset()
        self.run_page.set_running(True)
        self.nav.setCurrentRow(3)
        self._worker = RunWorker(cfg, self)
        self._worker.event.connect(self.run_page.on_event)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()
        self.statusBar().showMessage("Analysis running…")

    def _shortcut_run(self) -> None:
        if self._worker is None or not self._worker.isRunning():
            self.start_run()

    def stop_run(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.run_page.set_stopping()
            self.statusBar().showMessage("Stopping…")

    def _on_finished(self, summary: dict) -> None:
        self._last_summary = summary
        c = summary["counts"]
        self.run_page.set_running(False)
        msg = (f"Finished: {c['ok']} done, {c['skipped']} skipped, {c['failed']} failed, "
               f"{c['cancelled']} cancelled")
        self.run_page.add_message("INFO", msg)
        self.run_page.set_state_text("Stopped" if summary["cancelled"] else "Finished")
        self.statusBar().showMessage(msg)
        self.results.load_folder(summary["output_dir"])
        if summary["outputs"] and not summary["cancelled"]:
            self.nav.setCurrentRow(4)
        if not self.isActiveWindow():                # taskbar flash + sound when the user is elsewhere
            QApplication.alert(self, 0)
            QApplication.beep()

    def _on_failed(self, text: str) -> None:
        self.run_page.set_running(False)
        self.run_page.add_message("ERROR", text.splitlines()[0] if text else "unknown error")
        self.statusBar().showMessage("Run failed")
        QMessageBox.critical(self, "Run failed", text.split("\n\n")[0])

    def _open_output(self) -> None:
        folder = self.dataset.out_edit.text()
        if folder and os.path.isdir(folder):
            try:
                if sys.platform.startswith("win"):
                    os.startfile(folder)                # type: ignore[attr-defined]
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", folder])
                else:
                    subprocess.Popen(["xdg-open", folder])
            except Exception:  # noqa: BLE001
                pass

    # ── help ───────────────────────────────────────────────────────
    def show_environment(self) -> None:
        from ..core.envcheck import pip_hint, try_import
        lines = [f"Python {sys.version.split()[0]}  ({'frozen exe' if getattr(sys, 'frozen', False) else 'source'})",
                 f"Interpreter: {sys.executable}", ""]
        bad = []
        for n in DEPENDENCIES:
            v, err = try_import(n)
            lines.append(f"{'OK     ' if v else 'MISSING'}  {n}  {v or ''}")
            if err:
                bad.append(n)
                lines.append(f"           {err}")
        if bad and not getattr(sys, "frozen", False):
            lines += ["", "Fix:  " + pip_hint(bad)]
        QMessageBox.information(self, "Environment", "\n".join(lines))

    def apply_preset(self, name: str) -> None:
        cfg = self.collect_config()
        notes = presets.apply(cfg, name)
        self.apply_config(cfg)
        QMessageBox.information(self, "Dataset preset applied: " + name,
                                "Preprocessing settings were changed. Dataset folder, output folder and measures were kept.\n\n"
                                + "\n\n".join("- " + n for n in notes))

    def open_guide(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        p = citation._find("docs/EEG_Studio_Guide_en.pdf")
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        else:
            QMessageBox.warning(self, "User guide", "The guide (EEG_Studio_Guide_en.pdf) was not found in the docs folder. Re-apply the latest update package.")

    def show_cite(self) -> None:
        text = citation.full_text(__version__)
        terms = citation.terms_text()
        if terms:
            text += "\n\n--- Terms of use ---\n" + terms
        box = QMessageBox(self)
        box.setWindowTitle("How to cite EEG Studio")
        box.setText("If you use EEG Studio, please cite it. The text below can be copied.")
        box.setDetailedText(text)
        box.setInformativeText(text.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>"))
        copy = box.addButton("Copy citation", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is copy:
            QApplication.clipboard().setText(text)

    def show_about(self) -> None:
        QMessageBox.about(self, "About EEG Studio",
                          f"<b>EEG Studio {__version__}</b><br>Graphical front end for the Universal EEG Analysis "
                          "Pipeline (EEG_pipline_finale_fixed).<br><br>Fractal, nonlinear, entropy, time- and "
                          "frequency-domain features, connectivity (PLI, wPLI, ImCoh, PLV) and graph metrics."
                          f"<br><br>Author: Mohammad T. Alipour. To cite this software see Help \u2192 How to cite."
                          f"<br><br><small>Startup timing:<br>{perf.report().replace(chr(10), '<br>')}</small>")

    # ── close ──────────────────────────────────────────────────────
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            r = QMessageBox.question(self, "Analysis running",
                                     "An analysis is still running. Stop it and exit?\n"
                                     "Finished subjects are kept and can be resumed later.")
            if r != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._worker.cancel()
            self._worker.wait(15000)
        try:
            self.settings.setValue("geometry", self.saveGeometry())
            self.collect_config().save(self._last_config_path())
        except Exception:  # noqa: BLE001
            pass
        event.accept()

