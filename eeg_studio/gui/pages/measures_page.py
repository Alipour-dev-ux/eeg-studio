"""Page 3 - choose measures; connectivity and graph options (incl. the PLV definition)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QRadioButton, QTabWidget, QVBoxLayout, QWidget)

from ...core.config import (GRAPH_SOURCES, PLV_ACROSS_EPOCHS,
                            PLV_MODES, PLV_WITHIN_EPOCH)
from ...core.measure_specs import SINGLE_CHANNEL_SPECS, SINGLE_GROUPS
from ...core.presets import CUSTOM_PRESET, PRESETS
from ..widgets import BasePage, Card, dspin, hint, hint_line, muted, page_title, row, scrollable

CONN_ITEMS = [
    ("pli_mne", "PLI", "Phase Lag Index (MNE). Ignores zero-lag coupling, so it is robust to volume conduction. "
                       "Also the default source for graph metrics."),
    ("wpli_mne", "wPLI", "Weighted PLI (MNE). Like PLI but weights phase leads/lags by the size of the imaginary "
                         "cross-spectrum, which makes it less sensitive to noise."),
    ("imcoh_mne", "Imaginary coherence", "Imaginary part of coherency (MNE). The reported mean keeps its sign; "
                                         "graph weights use the absolute value."),
    ("plv_pn_eeg", "PLV (pn_eegPLV port)", "FIR band-pass + Hilbert phase locking, ported from pn_eegPLV.m. "
                                           "Choose the definition below."),
    ("coh", "Coherence", "Magnitude-squared coherence, band average (Coherence). Sensitive to volume conduction."),
    ("wpli_debiased", "Debiased wPLI", "Debiased squared wPLI (wPLI_debiased); better with few epochs; can be slightly negative."),
    ("aec_orth", "AEC (orthogonalised)", "Amplitude-envelope correlation after pairwise orthogonalisation (AEC_orth); robust to volume conduction."),
    ("pac", "Phase-amplitude coupling", "Tort modulation index, theta (4-8 Hz) phase to gamma (30-45 Hz) amplitude, mean over channels (PAC_MI)."),
    ("mi", "Mutual information", "Rank-binned MI of the band-filtered signals, nonlinear coupling (MI). Also usable as graph matrix."),
    ("sync_lik", "Synchronization likelihood", "Stam and van Dijk SL (Sync_Likelihood); nonlinear, 0 = independent, 1 = identical. Slow."),
    ("s_est", "S-estimator", "Global synchronisation from the eigenvalues of the channel correlation matrix (S_Estimator)."),
    ("pdc", "PDC (directed)", "Partial directed coherence from an MVAR model (PDC; MVAR_Order). Matrix saved directed; graph uses a symmetrised copy."),
    ("dtf", "DTF (directed)", "Directed transfer function from an MVAR model (DTF)."),
    ("ste", "Symbolic transfer entropy", "Directed information flow between channels (STE, nats)."),
    ("pac_mvl", "PAC - mean vector length", "Normalised mean vector length, theta phase to gamma amplitude (PAC_MVL)."),
    ("pac_plv", "PAC - envelope PLV", "Phase locking between theta phase and the phase of the gamma envelope (PAC_PLV)."),
]
GRAPH_ITEMS = [
    ("degree", "Degree", "Mean number of connections per channel (Degree_Avg)."),
    ("clustering", "Clustering", "Mean weighted clustering coefficient (Clustering_Avg)."),
    ("path_length", "Path length", "Mean shortest path; edge length = 1 / strength (Path_Length)."),
    ("global_efficiency", "Global efficiency", "Mean inverse shortest path over all channel pairs (Global_Efficiency)."),
    ("modularity", "Modularity", "Greedy-modularity community structure strength (Modularity)."),
    ("betweenness", "Betweenness", "Mean betweenness centrality (Betweenness_Avg)."),
    ("eigenvector", "Eigenvector centrality", "Mean eigenvector centrality (Eigenvector_Avg)."),
    ("assortativity", "Assortativity", "Degree assortativity coefficient (Assortativity)."),
    ("strength", "Node strength", "Mean weighted node strength = sum of edge weights per channel (Strength_Avg). Use with threshold 0 for a full weighted graph."),
    ("small_world", "Small-worldness (σ)", "Weighted sigma = (C/C_rand)/(L/L_rand) against 20 weight-shuffled surrogates (Small_World_Sigma). Slower."),
    ("mst", "Minimum spanning tree", "Threshold-free backbone: mean edge strength, leaf fraction, diameter (MST_*)."),
    ("local_efficiency", "Local efficiency", "Mean efficiency inside each channel's neighbourhood (Local_Efficiency)."),
    ("participation", "Participation coefficient", "How evenly channels connect across modules (Participation_Avg)."),
    ("rich_club", "Rich club", "Weight share of the strongest edges that sit among the highest-degree channels (Rich_Club)."),
    ("hubs", "Hubs", "Channels with high strength + betweenness: Hub_Count, Hub_Strength_Max."),
    ("algebraic_connectivity", "Algebraic connectivity", "Fiedler value of the graph Laplacian and spectral radius (Algebraic_Connectivity, Spectral_Radius)."),
]
CONN_GROUPS = {
    "Phase synchrony": ["pli_mne", "wpli_mne", "wpli_debiased", "plv_pn_eeg"],
    "Amplitude and spectral coupling": ["coh", "imcoh_mne", "aec_orth"],
    "Nonlinear / information": ["mi", "sync_lik", "s_est"],
    "Directed (effective) connectivity": ["pdc", "dtf", "ste"],
    "Cross-frequency coupling": ["pac", "pac_mvl", "pac_plv"],
}
GRAPH_GROUPS = {
    "Degree and strength": ["degree", "strength"],
    "Integration (paths)": ["path_length", "global_efficiency", "algebraic_connectivity"],
    "Segregation (clusters)": ["clustering", "local_efficiency", "modularity", "participation"],
    "Centrality and hubs": ["betweenness", "eigenvector", "hubs", "rich_club"],
    "Global structure": ["assortativity", "small_world", "mst"],
}
BANDS = [("Delta  (0.5–4 Hz)", 0.5, 4.0), ("Theta  (4–8 Hz)", 4.0, 8.0), ("Alpha  (8–13 Hz)", 8.0, 13.0),
         ("Beta  (13–30 Hz)", 13.0, 30.0), ("Gamma  (30–45 Hz)", 30.0, 45.0)]
CUSTOM_BAND = "Custom"



def _bulk_buttons(on_all, on_none, all_text="Select all", none_text="Clear"):
    """A small 'select all / clear' pair; returns (layout, all_button, none_button)."""
    lay = QHBoxLayout()
    lay.setContentsMargins(0, 0, 0, 0)
    a, n = QPushButton(all_text), QPushButton(none_text)
    for b in (a, n):
        b.setFlat(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
    a.clicked.connect(on_all)
    n.clicked.connect(on_none)
    lay.addStretch(1)
    lay.addWidget(a)
    lay.addWidget(n)
    return lay, a, n


def _set_boxes(boxes, on: bool) -> None:
    """Tick / untick several check boxes with one refresh at the end (each box still emits its own signal)."""
    for cb in boxes:
        if cb.isChecked() != on:
            cb.setChecked(on)


class MeasuresPage(BasePage):
    TIPS = {
        "preset": 'Quick selections that cover all three tabs (single-channel, connectivity, graph). A preset only ticks boxes; you can still change them, and the box then reads "Custom selection".',
        "search": 'Filter the measures on all three tabs (single-channel, connectivity, graph) by name, description or '
                  'output column. "Select all shown" and "Clear shown" act on what the filter leaves visible, on every tab.',
        "band": 'Frequency band used by every connectivity method.',
        "fmin": 'Lower edge of the connectivity band in Hz.',
        "fmax": 'Upper edge of the connectivity band in Hz.',
        "conn_summaries": 'Extra columns next to the whole-head mean. Regions follow 10-20 channel names (frontal = Fp, AF, F; parietal = P; interhemispheric = left/right pairs such as F3-F4). Off by default.',
        "save_matrices": 'Keep one channel × channel matrix per subject and method (needed for the connectivity heat maps in Results).',
        "graph_source": 'Which connectivity matrix the graph metrics are computed from.',
        "graph_pct": 'Edges weaker than this percentile of the positive weights are removed before computing graph metrics.',
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.single_boxes: dict[str, QCheckBox] = {}
        # Filter registry (all tabs): (tab, key) -> (widget to hide, search text, check box)
        self._rows: dict[tuple[str, str], tuple[QWidget, str, QCheckBox]] = {}
        self._group_boxes: list[tuple[str, QGroupBox, list[str]]] = []      # (tab, box, keys)
        self.tab_titles = {"single": "Single-channel", "conn": "Connectivity", "graph": "Graph"}
        self.conn_boxes: dict[str, QCheckBox] = {}
        self.graph_boxes: dict[str, QCheckBox] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        root.addWidget(page_title("Measures",
                                  "Every measure is independent. Hover a name for details; “slow” measures "
                                  "dominate the run time."))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search measures on all tabs…")
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip(self.TIPS["search"])
        self.search.setMinimumWidth(320)
        self.preset = QComboBox()
        self.preset.addItems(list(PRESETS) + [CUSTOM_PRESET])
        self.preset.setMinimumWidth(300)
        self.preset.setToolTip(self.TIPS["preset"])
        root.addLayout(row(muted("Preset"), self.preset, None))
        self.btn_on, self.btn_off = QPushButton("Select all shown"), QPushButton("Clear shown")
        root.addLayout(row(muted("Search"), self.search, self.btn_on, self.btn_off))
        self.search_info = muted("")
        root.addWidget(self.search_info)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_single(), self.tab_titles["single"])
        self.tabs.addTab(self._build_connectivity(), self.tab_titles["conn"])
        self.tabs.addTab(self._build_graph(), self.tab_titles["graph"])
        self.search.textChanged.connect(self._filter)
        self.btn_on.clicked.connect(lambda: self._set_shown(True))
        self.btn_off.clicked.connect(lambda: self._set_shown(False))
        self.btn_all_everything = QPushButton("Select all measures (all tabs)")
        self.btn_none_everything = QPushButton("Clear all measures (all tabs)")
        self.btn_all_everything.setToolTip("Tick every single-channel measure, every connectivity method and every "
                                           "graph metric. Slow measures are included.")
        self.btn_none_everything.setToolTip("Untick everything on the three tabs.")
        self.btn_all_everything.clicked.connect(lambda: self.select_everything(True))
        self.btn_none_everything.clicked.connect(lambda: self.select_everything(False))
        root.addLayout(row(self.btn_all_everything, self.btn_none_everything, None))
        root.addWidget(self.tabs, 1)
        self.summary = muted("")
        root.addWidget(self.summary)
        self.preset.currentTextChanged.connect(self._apply_preset)
        for cb in list(self.single_boxes.values()) + list(self.conn_boxes.values()) + list(self.graph_boxes.values()):
            cb.toggled.connect(self._refresh_summary)
            cb.toggled.connect(self._mark_custom)
        self._refresh_summary()

    # ── single-channel tab ────────────────────────────────────────
    def _build_single(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(10)
        for group in SINGLE_GROUPS:
            box = QGroupBox(group)
            gl = QVBoxLayout(box)
            gl.setSpacing(8)
            keys = []
            gkeys = [m.key for m in SINGLE_CHANNEL_SPECS if m.group == group]
            blay, _a, _n = _bulk_buttons(
                lambda _=False, k=gkeys: _set_boxes([self.single_boxes[x] for x in k], True),
                lambda _=False, k=gkeys: _set_boxes([self.single_boxes[x] for x in k], False),
                "All in this category", "None")
            gl.addLayout(blay)
            for spec in [m for m in SINGLE_CHANNEL_SPECS if m.group == group]:
                rw = QWidget()
                rl = QVBoxLayout(rw)
                rl.setContentsMargins(0, 0, 0, 0)
                rl.setSpacing(0)
                cb = QCheckBox(spec.label)
                cb.setToolTip(f"{spec.description}\n\nColumns: {', '.join(spec.outputs)}")
                top = QHBoxLayout()
                top.setContentsMargins(0, 0, 0, 0)
                top.addWidget(cb)
                if spec.slow:
                    tag = QLabel("SLOW")
                    tag.setObjectName("TagSlow")
                    top.addWidget(tag)
                top.addStretch(1)
                rl.addLayout(top)
                gl.addWidget(rw)
                self.single_boxes[spec.key] = cb
                self._rows[("single", spec.key)] = (rw, f"{spec.label} {spec.key} {spec.description} "
                                                          f"{' '.join(spec.outputs)}".lower(), cb)
                keys.append(spec.key)
            self._group_boxes.append(("single", box, keys))
            bl.addWidget(box)
        bl.addStretch(1)
        lay.addWidget(scrollable(body), 1)

        return w

    def _all_boxes(self):
        return {"single": self.single_boxes, "conn": self.conn_boxes, "graph": self.graph_boxes}

    def _apply_preset(self, name: str) -> None:
        """Tick exactly the measures of the preset on all three tabs."""
        if name not in PRESETS:
            return
        for tab, boxes in self._all_boxes().items():
            keys = set(PRESETS[name][tab])
            for k, cb in boxes.items():
                cb.blockSignals(True)
                cb.setChecked(k in keys)
                cb.blockSignals(False)
        self._refresh_summary()

    def _mark_custom(self, *_a) -> None:
        """Show the preset that matches the current ticks on every tab, or 'Custom selection'."""
        current = {t: {k for k, cb in boxes.items() if cb.isChecked()} for t, boxes in self._all_boxes().items()}
        target = CUSTOM_PRESET
        for name, sel in PRESETS.items():
            if all(current[t] == set(sel[t]) for t in current):
                target = name
                break
        if self.preset.currentText() != target:
            self.preset.blockSignals(True)
            self.preset.setCurrentText(target)
            self.preset.blockSignals(False)

    def _filter(self, text: str = "") -> None:
        """Filter every tab: hide the rows that do not match and the categories that end up empty."""
        q = self.search.text().strip().lower()
        counts = {t: 0 for t in self.tab_titles}
        for (tab, _k), (rw, hay, _cb) in self._rows.items():
            hit = not q or q in hay
            rw.setVisible(hit)
            counts[tab] += hit
        for tab, box, keys in self._group_boxes:
            box.setVisible(not q or any(q in self._rows[(tab, k)][1] for k in keys))
        for i, tab in enumerate(self.tab_titles):
            self.tabs.setTabText(i, self.tab_titles[tab] + (f" ({counts[tab]})" if q else ""))
        self.search_info.setText("" if not q else
                                 f"{sum(counts.values())} match(es): " + ", ".join(
                                     f"{self.tab_titles[t]} {n}" for t, n in counts.items()))

    def _set_shown(self, on: bool) -> None:
        """Tick / untick what the filter shows, on every tab (all measures when the filter is empty)."""
        q = self.search.text().strip().lower()
        for (_tab, _k), (_rw, hay, cb) in self._rows.items():
            if not q or q in hay:
                cb.setChecked(on)

    # ── connectivity tab ──────────────────────────────────────────
    def _build_connectivity(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)

        lay.addWidget(self._grouped_items(CONN_ITEMS, CONN_GROUPS, self.conn_boxes, "Select all methods", "Clear methods", "conn"))

        b = Card("Frequency band", "Used by all connectivity methods and by the PLV band-pass.")
        self.band = QComboBox()
        self.band.addItems([n for n, _, _ in BANDS] + [CUSTOM_BAND])
        self.fmin = dspin(0.1, 500, 8.0, 0.5, 1, " Hz")
        self.fmax = dspin(0.2, 500, 13.0, 0.5, 1, " Hz")
        b.body.addLayout(row(muted("Band"), self.band, muted("from"), self.fmin, muted("to"), self.fmax,
                             stretch_last=True))
        lay.addWidget(b)

        p = Card("PLV definition", "These two definitions give different numbers. Pick the one that matches "
                                   "your recording design.")
        self.plv_radios: dict[str, QRadioButton] = {}
        for mode in (PLV_WITHIN_EPOCH, PLV_ACROSS_EPOCHS):
            title, desc = PLV_MODES[mode]
            rb = QRadioButton(title)
            self.plv_radios[mode] = rb
            p.body.addWidget(rb)
            d = hint(desc)
            d.setContentsMargins(26, 0, 0, 6)
            p.body.addWidget(d)
        lay.addWidget(p)

        o = Card("Output")
        self.save_matrices = QCheckBox("Save connectivity matrices per subject (.npz, one channel × channel matrix "
                                       "per method)")
        o.body.addWidget(self.save_matrices)
        self.conn_summaries = QCheckBox("Add regional summary columns per method (frontal, fronto-parietal, "
                                        "interhemispheric, maximum)")
        o.body.addWidget(self.conn_summaries)
        lay.addWidget(o)
        lay.addStretch(1)

        self.band.currentTextChanged.connect(self._on_band)
        self.fmin.valueChanged.connect(self._on_band_edit)
        self.fmax.valueChanged.connect(self._on_band_edit)
        return scrollable(inner)

    def _grouped_items(self, items, groups, boxes, all_text, none_text, tab: str = "") -> QWidget:
        """Check boxes arranged by category; each category and the whole tab get select-all / clear buttons."""
        host = QWidget()
        hl = QVBoxLayout(host)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        info = {k: (label, desc) for k, label, desc in items}
        for k, (label, desc) in info.items():
            cb = QCheckBox(label)
            cb.setToolTip(desc)
            boxes[k] = cb
            if tab:
                self._rows[(tab, k)] = (cb, f"{label} {k} {desc}".lower(), cb)
        placed = set()
        top, _a, _n = _bulk_buttons(lambda _=False: _set_boxes(boxes.values(), True),
                                    lambda _=False: _set_boxes(boxes.values(), False), all_text, none_text)
        hl.addLayout(top)
        for title, keys in groups.items():
            keys = [k for k in keys if k in boxes]
            if not keys:
                continue
            box = QGroupBox(title)
            gl = QVBoxLayout(box)
            gl.setSpacing(6)
            blay, _a, _n = _bulk_buttons(
                lambda _=False, kk=keys: _set_boxes([boxes[x] for x in kk], True),
                lambda _=False, kk=keys: _set_boxes([boxes[x] for x in kk], False),
                "All in this category", "None")
            gl.addLayout(blay)
            for k in keys:
                gl.addWidget(boxes[k])
                placed.add(k)
            if tab:
                self._group_boxes.append((tab, box, keys))
            hl.addWidget(box)
        rest = [k for k in boxes if k not in placed]          # safety net: never hide an item
        if rest:
            box = QGroupBox("Other")
            gl = QVBoxLayout(box)
            for k in rest:
                gl.addWidget(boxes[k])
            if tab:
                self._group_boxes.append((tab, box, rest))
            hl.addWidget(box)
        return host

    def select_everything(self, on: bool) -> None:
        """Every measure on every tab ."""
        for boxes in (self.single_boxes, self.conn_boxes, self.graph_boxes):
            _set_boxes(boxes.values(), on)
        self._mark_custom()
        self._refresh_summary()

    def _on_band(self, name: str) -> None:
        for n, lo, hi in BANDS:
            if n == name:
                for s, v in ((self.fmin, lo), (self.fmax, hi)):
                    s.blockSignals(True)
                    s.setValue(v)
                    s.blockSignals(False)

    def _on_band_edit(self) -> None:
        for n, lo, hi in BANDS:
            if abs(self.fmin.value() - lo) < 1e-9 and abs(self.fmax.value() - hi) < 1e-9:
                self.band.blockSignals(True)
                self.band.setCurrentText(n)
                self.band.blockSignals(False)
                return
        self.band.blockSignals(True)
        self.band.setCurrentText(CUSTOM_BAND)
        self.band.blockSignals(False)

    # ── graph tab ─────────────────────────────────────────────────
    def _build_graph(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)

        s = Card("Network", "Graph metrics are computed from one connectivity matrix per subject.")
        self.graph_source = QComboBox()
        for key, label in GRAPH_SOURCES.items():
            self.graph_source.addItem(label, key)
        self.graph_source.setMinimumWidth(340)
        self.graph_pct = dspin(0, 99, 80, 5, 0, " th percentile")
        s.body.addLayout(row(muted("Matrix"), self.graph_source, stretch_last=True))
        s.body.addLayout(row(muted("Edge threshold"), self.graph_pct, stretch_last=True))
        s.body.addWidget(hint("Edges weaker than this percentile of the positive weights are removed "
                              "(80 keeps the strongest 20 %)."))
        self.graph_warn = QLabel("")
        self.graph_warn.setObjectName("Banner")
        self.graph_warn.setWordWrap(True)
        s.body.addWidget(self.graph_warn)
        lay.addWidget(s)

        lay.addWidget(self._grouped_items(GRAPH_ITEMS, GRAPH_GROUPS, self.graph_boxes, "Select all metrics", "Clear metrics", "graph"))
        lay.addStretch(1)
        self.graph_source.currentIndexChanged.connect(self._refresh_summary)
        return scrollable(inner)

    # ── summary / validation hints ────────────────────────────────
    def _refresh_summary(self, *_args) -> None:
        n_single = sum(cb.isChecked() for cb in self.single_boxes.values())
        n_slow = sum(1 for m in SINGLE_CHANNEL_SPECS if self.single_boxes[m.key].isChecked() and m.slow)
        n_conn = sum(cb.isChecked() for cb in self.conn_boxes.values())
        n_graph = sum(cb.isChecked() for cb in self.graph_boxes.values())
        self.summary.setText(f"{n_single} single-channel measure(s) ({n_slow} slow)  ·  "
                             f"{n_conn} connectivity method(s)  ·  {n_graph} graph metric(s)")
        # a graph metric needs a matching connectivity matrix
        src = self.graph_source.currentData() if hasattr(self, "graph_source") else "auto"
        need = {"auto": ["pli_mne", "wpli_mne", "imcoh_mne"], "pli": ["pli_mne"], "wpli": ["wpli_mne"],
                "imcoh": ["imcoh_mne"], "plv": ["plv_pn_eeg"], "coh": ["coh"], "wpli_deb": ["wpli_debiased"],
                "aec": ["aec_orth"], "mi": ["mi"], "sl": ["sync_lik"], "pdc": ["pdc"]}.get(src, [])
        if hasattr(self, "graph_warn"):
            bad = n_graph > 0 and not any(self.conn_boxes[k].isChecked() for k in need)
            self.graph_warn.setVisible(bad)
            if bad:
                names = " / ".join(k.replace("_mne", "").replace("_pn_eeg", "").upper() for k in need)
                self.graph_warn.setText(f"Graph metrics are selected, but the chosen matrix source is not computed. "
                                        f"Enable {names} on the Connectivity tab or pick another source.")

    # ── config <-> widgets ────────────────────────────────────────
    def load(self, cfg) -> None:
        for k, cb in self.single_boxes.items():
            cb.blockSignals(True)
            cb.setChecked(k in cfg.enabled_single)
            cb.blockSignals(False)
        for k, cb in self.conn_boxes.items():
            cb.blockSignals(True)
            cb.setChecked(k in cfg.enabled_connectivity)
            cb.blockSignals(False)
        for k, cb in self.graph_boxes.items():
            cb.blockSignals(True)
            cb.setChecked(k in cfg.enabled_graph)
            cb.blockSignals(False)
        self._mark_custom()
        self.fmin.setValue(cfg.conn_fmin)
        self.fmax.setValue(cfg.conn_fmax)
        self._on_band_edit()
        self.plv_radios.get(cfg.plv_mode, self.plv_radios[PLV_WITHIN_EPOCH]).setChecked(True)
        idx = self.graph_source.findData(cfg.graph_source)
        self.graph_source.setCurrentIndex(max(idx, 0))
        self.graph_pct.setValue(cfg.graph_threshold_pct)
        self.save_matrices.setChecked(cfg.save_matrices)
        self.conn_summaries.setChecked(cfg.conn_summaries)
        self._refresh_summary()

    def store(self, cfg) -> None:
        order = [m.key for m in SINGLE_CHANNEL_SPECS]
        cfg.enabled_single = [k for k in order if self.single_boxes[k].isChecked()]
        cfg.enabled_connectivity = [k for k, cb in self.conn_boxes.items() if cb.isChecked()]
        cfg.enabled_graph = [k for k, cb in self.graph_boxes.items() if cb.isChecked()]
        cfg.conn_fmin = float(self.fmin.value())
        cfg.conn_fmax = float(self.fmax.value())
        cfg.plv_mode = PLV_ACROSS_EPOCHS if self.plv_radios[PLV_ACROSS_EPOCHS].isChecked() else PLV_WITHIN_EPOCH
        cfg.graph_source = self.graph_source.currentData()
        cfg.graph_threshold_pct = float(self.graph_pct.value())
        cfg.save_matrices = self.save_matrices.isChecked()
        cfg.conn_summaries = self.conn_summaries.isChecked()
