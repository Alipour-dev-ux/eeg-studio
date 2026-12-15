"""Page 2 - smart preprocessing."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QSpinBox, QVBoxLayout, QWidget

from ...core.config import PREPROCESSING_CHOICES
from ..widgets import BasePage, Card, dspin, hint, hint_line, muted, page_title, scrollable

STEP_INFO = {
    "pick_eeg": ("Keep EEG channels only",
                 "Drops EOG/ECG/stim and other non-EEG channels."),
    "notch": ("Notch filter (line noise)",
              "Auto: detects a 50/60 Hz peak in the spectrum and filters only when present. "
              "50 / 60 force a frequency."),
    "bandpass": ("Band-pass filter",
                 "Auto: filters only if the file's existing filter band is wider than the target band."),
    "resample": ("Resample",
                 "Downsamples to the target rate (after filtering, so nothing aliases). Auto: only when the file is more than 5 % above it."),
    "interpolate_bads": ("Interpolate bad channels",
                         "Interpolates channels marked bad in the file (needs electrode positions). Runs before the average reference so a bad channel never leaks into it."),
    "rereference": ("Average reference",
                    "Auto: applies unless the file already carries a custom reference."),
}
MODE_LABEL = {"auto": "Auto (only if needed)", "always": "Always", "skip": "Skip",
              "50": "Force 50 Hz", "60": "Force 60 Hz"}


class PreprocessPage(BasePage):
    TIPS = {
        "sfreq": 'Sampling rate the data is resampled to (after filtering).',
        "hp": 'High-pass cut-off in Hz: removes slow drift below this frequency.',
        "lp": 'Low-pass cut-off in Hz: removes fast activity above this frequency.',
        "line_thr": 'A 50/60 Hz peak counts as line noise when its power is this many times higher than the neighbouring frequencies.',
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        root.addWidget(page_title("Preprocessing",
                                  "Smart preprocessing inspects each recording and applies only what is "
                                  "needed. Set a step to “Always” or “Skip” to override."))

        t = Card("Targets")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        self.sfreq = dspin(1, 5000, 250, 50, 0, " Hz")
        self.hp = dspin(0, 100, 1.0, 0.5, 2, " Hz")
        self.lp = dspin(1, 1000, 40.0, 1.0, 1, " Hz")
        self.line_thr = dspin(1, 100, 3.0, 0.5, 1, " ×")
        g.addWidget(muted("Target sampling rate"), 0, 0)
        g.addWidget(self.sfreq, 0, 1)
        g.addWidget(muted("High-pass (low cut)"), 0, 2)
        g.addWidget(self.hp, 0, 3)
        g.addWidget(muted("Low-pass (high cut)"), 1, 0)
        g.addWidget(self.lp, 1, 1)
        g.addWidget(muted("Line-noise threshold"), 1, 2)
        g.addWidget(self.line_thr, 1, 3)
        g.setColumnStretch(4, 1)
        t.body.addLayout(g)
        root.addWidget(t)

        s = Card("Steps (run in this order)")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        self.combos = {}
        for r, (step, (title, desc)) in enumerate(STEP_INFO.items()):
            grid.addWidget(muted(f"{r + 1}."), r, 0)
            lab = muted(title)
            lab.setObjectName("Value")
            lab.setToolTip(desc)
            grid.addWidget(lab, r, 1)
            cb = QComboBox()
            for mode in PREPROCESSING_CHOICES[step]:
                cb.addItem(MODE_LABEL[mode], mode)
            cb.setMinimumWidth(190)
            cb.setToolTip(desc)
            grid.addWidget(cb, r, 2)
            self.combos[step] = cb
        grid.setColumnStretch(3, 1)
        s.body.addLayout(grid)
        root.addWidget(s)

        ac = Card("Burst repair with ASR (optional, step 7)",
                  "Off by default. Repairs short, very large artefacts (movement, electrode pops, muscle bursts) by rebuilding "
                  "only the affected signal components; clean stretches are left untouched. Runs before ICA.")
        self.asr = QCheckBox("Repair bursts with ASR (Artifact Subspace Reconstruction)")
        self.asr.setToolTip("Learns what clean data looks like from the cleanest parts of each recording, then rebuilds any short window "
                            "that goes far beyond it. Needs at least 8 channels, 30 s of clean data and a high-pass of 0.5 Hz or more. "
                            "Skipped (data unchanged, reason in the log) when these are not met. Do not use on files already cleaned "
                            "with ASR or ICA, such as the LEMON preprocessed set.")
        self.asr_cut = dspin(5.0, 100.0, 20.0, 1.0, 1, " SD")
        self.asr_max = dspin(0.1, 0.9, 0.66, 0.05, 2, "")
        self.asr_cut.setToolTip("How far above the clean reference a window must go before it is repaired. 20 is the clean_rawdata default; "
                                "10 is strong (may touch real EEG), 30 is gentle. Check the share of repaired windows in the log.")
        self.asr_max.setToolTip("At most this share of the components of a window may be rebuilt (0.66 = two thirds).")
        ag = QGridLayout()
        ag.setHorizontalSpacing(14)
        ag.setVerticalSpacing(10)
        ag.addWidget(muted("Cutoff (standard deviations)"), 0, 0)
        ag.addWidget(self.asr_cut, 0, 1)
        ag.addWidget(muted("Max share rebuilt per window"), 0, 2)
        ag.addWidget(self.asr_max, 0, 3)
        ag.setColumnStretch(4, 1)
        ac.body.addWidget(self.asr)
        ac.body.addLayout(ag)
        root.addWidget(ac)

        ic = Card("Eye-artefact removal with ICA (optional, step 8)",
                  "Off by default. Removes blink components after filtering, interpolation and the average reference. "
                  "It only recognises eye components (frontal and spiky); heartbeat and muscle are not removed.")
        self.ica = QCheckBox("Remove eye (blink) components with ICA")
        self.ica.setToolTip("Runs ICA (FastICA, fixed seed) on each recording and removes at most the chosen number of components "
                            "that are both frontal and spiky. Needs a high-pass of 1 Hz or more and at least 8 channels, "
                            "including frontal ones (Fp1, Fp2, AF7, ...). The log of every recording says what was removed.")
        self.ica_var = dspin(0.5, 0.999, 0.99, 0.01, 3, "")
        self.ica_ratio = dspin(1.0, 20.0, 2.5, 0.5, 1, " ×")
        self.ica_kurt = dspin(0.0, 100.0, 5.0, 1.0, 1, "")
        self.ica_max = QSpinBox()
        self.ica_max.setRange(1, 10)
        self.ica_max.setValue(2)
        self.ica_var.setToolTip("Number of components: as many as explain this share of the data variance (rank lost by "
                                "interpolation or re-referencing is handled).")
        self.ica_ratio.setToolTip("A component counts as an eye component only if its weights on the frontal channels are at least "
                                  "this many times the average weight. A project value: check a few recordings before and after.")
        self.ica_kurt.setToolTip("... and only if its time course is spiky: excess kurtosis at least this value (blinks are very spiky).")
        self.ica_max.setToolTip("Never remove more than this many components per recording.")
        ig = QGridLayout()
        ig.setHorizontalSpacing(14)
        ig.setVerticalSpacing(10)
        ig.addWidget(muted("Variance kept for components"), 0, 0)
        ig.addWidget(self.ica_var, 0, 1)
        ig.addWidget(muted("Frontal weight ratio (at least)"), 0, 2)
        ig.addWidget(self.ica_ratio, 0, 3)
        ig.addWidget(muted("Kurtosis (at least)"), 1, 0)
        ig.addWidget(self.ica_kurt, 1, 1)
        ig.addWidget(muted("Remove at most (components)"), 1, 2)
        ig.addWidget(self.ica_max, 1, 3)
        ig.setColumnStretch(4, 1)
        ic.body.addWidget(self.ica)
        ic.body.addLayout(ig)
        root.addWidget(ic)
        root.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(inner))

    def load(self, cfg) -> None:
        self.sfreq.setValue(cfg.target_sfreq)
        self.hp.setValue(cfg.highpass_hz)
        self.lp.setValue(cfg.lowpass_hz)
        self.line_thr.setValue(cfg.line_noise_threshold)
        for step, cb in self.combos.items():
            idx = cb.findData(cfg.preprocessing_mode.get(step))
            cb.setCurrentIndex(max(idx, 0))
        self.asr.setChecked(bool(getattr(cfg, "asr", False)))
        self.asr_cut.setValue(getattr(cfg, "asr_cutoff", 20.0))
        self.asr_max.setValue(getattr(cfg, "asr_max_removed", 0.66))
        self.ica.setChecked(bool(getattr(cfg, "ica", False)))
        self.ica_var.setValue(getattr(cfg, "ica_variance", 0.99))
        self.ica_ratio.setValue(getattr(cfg, "ica_frontal_ratio", 2.5))
        self.ica_kurt.setValue(getattr(cfg, "ica_kurtosis", 5.0))
        self.ica_max.setValue(int(getattr(cfg, "ica_max_remove", 2)))

    def store(self, cfg) -> None:
        cfg.target_sfreq = float(self.sfreq.value())
        cfg.highpass_hz = float(self.hp.value())
        cfg.lowpass_hz = float(self.lp.value())
        cfg.line_noise_threshold = float(self.line_thr.value())
        cfg.preprocessing_mode = {step: cb.currentData() for step, cb in self.combos.items()}
        cfg.asr = self.asr.isChecked()
        cfg.asr_cutoff = float(self.asr_cut.value())
        cfg.asr_max_removed = float(self.asr_max.value())
        cfg.ica = self.ica.isChecked()
        cfg.ica_variance = float(self.ica_var.value())
        cfg.ica_frontal_ratio = float(self.ica_ratio.value())
        cfg.ica_kurtosis = float(self.ica_kurt.value())
        cfg.ica_max_remove = int(self.ica_max.value())
