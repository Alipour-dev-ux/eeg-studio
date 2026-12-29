"""Pipeline configuration: one serialisable object replaces the global variables."""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict, dataclass, field, fields
from typing import Dict, List, Optional

from .measure_specs import DEFAULT_SINGLE_CHANNEL

PREPROCESSING_STEPS = ("pick_eeg", "interpolate_bads", "resample", "notch", "bandpass", "rereference")

DEFAULT_PREPROCESSING_MODE: Dict[str, str] = {
    "pick_eeg": "always",
    "interpolate_bads": "auto",
    "resample": "auto",
    "notch": "auto",
    "bandpass": "auto",
    "rereference": "auto",
}

# Allowed modes per step (used by the GUI and by validation).
PREPROC_ORDER_VERSION = 2       # 1 = resample first (up to 1.8.0), 2 = filters first (1.9.0); part of the fingerprint
PREPROCESSING_CHOICES: Dict[str, List[str]] = {      # in the order the steps run
    "pick_eeg": ["always", "skip"],
    "notch": ["auto", "always", "skip", "50", "60"],
    "bandpass": ["auto", "always", "skip"],
    "resample": ["auto", "always", "skip"],
    "interpolate_bads": ["auto", "always", "skip"],
    "rereference": ["auto", "always", "skip"],
}

UPDATE9_CONNECTIVITY = ("mi", "sync_lik", "s_est", "pdc", "dtf", "ste", "pac_mvl", "pac_plv")   # opt-in (Update 9, 1.8.0)
CONNECTIVITY_KEYS = ["pli_mne", "wpli_mne", "imcoh_mne", "plv_pn_eeg", "coh", "wpli_debiased", "aec_orth", "pac"] + list(UPDATE9_CONNECTIVITY)
EXTRA_CONNECTIVITY = ("coh", "wpli_debiased", "aec_orth", "pac") + UPDATE9_CONNECTIVITY      # opt-in
DEFAULT_CONNECTIVITY = [k for k in CONNECTIVITY_KEYS if k not in EXTRA_CONNECTIVITY]
GRAPH_KEYS = ["degree", "clustering", "path_length", "global_efficiency",
              "modularity", "betweenness", "eigenvector", "assortativity", "strength", "small_world", "mst",
              "local_efficiency", "participation", "rich_club", "hubs", "algebraic_connectivity"]
DEFAULT_GRAPH = [k for k in GRAPH_KEYS if k not in ("strength", "small_world", "mst", "local_efficiency", "participation",
                                                     "rich_club", "hubs", "algebraic_connectivity")]   # 'strength' is opt-in: default output unchanged

PLV_WITHIN_EPOCH = "within_epoch"
PLV_ACROSS_EPOCHS = "across_epochs"
PLV_MODES = {
    PLV_WITHIN_EPOCH: (
        "Within-epoch (recommended for resting state)",
        "Phase locking is computed over time inside each epoch, then averaged over epochs. "
        "It measures a consistent phase relation inside every window. This is the behaviour "
        "of EEG_pipline_finale_fixed.py.",
    ),
    PLV_ACROSS_EPOCHS: (
        "Across-epochs (Lachaux / original script)",
        "Phase locking is computed across epochs at every time point, then averaged over time. "
        "It is meaningful for event-locked data. For resting state the epochs are not "
        "phase-aligned, so values drift towards ~1/sqrt(n_epochs). This is the behaviour of "
        "the original EEG_pipline_finale.py.",
    ),
}

GRAPH_SOURCES = {
    "auto": "Auto (PLI if enabled, else first enabled MNE method)",
    "pli": "PLI",
    "wpli": "wPLI",
    "imcoh": "Imaginary coherence (|value|)",
    "plv": "PLV (pn_eegPLV)",
    "coh": "Coherence",
    "wpli_deb": "Debiased wPLI",
    "aec": "AEC (orthogonalised)",
    "mi": "Mutual information",
    "sl": "Synchronization likelihood",
    "pdc": "PDC (symmetrised)",
}

# Fields that do not change the numbers that are computed for a subject.
# Output-file options are checked separately by results.is_complete (has_epoch_level / has_matrices).
# the label (condition) is part of every unit id, and the channel set is stored with each result (channel_set), so neither
# needs to be in the hash.
# Fields added by later updates: while they still have their default value they are left out of the fingerprint, so results
# computed by an earlier version stay valid for 'resume'.
_NEW_FIELD_DEFAULTS = {"csd": False, "ica": False, "ica_variance": 0.99, "ica_frontal_ratio": 2.5, "ica_kurtosis": 5.0,
                       "ica_max_remove": 2, "asr": False, "asr_cutoff": 20.0, "asr_max_removed": 0.66,
                       "conn_summaries": False}
CSD_VERSION = 2          # 2 = CSD also reaches the MNE connectivity measures (Update 12); CSD results of version 1 are recomputed on resume
_NON_RESULT_FIELDS = {"output_dir", "n_workers", "resume", "subjects", "max_subjects",
                      "save_epoch_level", "save_matrices", "conditions", "files", "channel_check_signal"}
CHANNEL_MODES = {
    "common": "Common healthy channels only (recommended)",
    "per_subject": "Each recording's own channels (not comparable between subjects)",
}


@dataclass
class PipelineConfig:
    # ── dataset ──────────────────────────────────────────────────────
    data_path: str = ""
    output_dir: str = ""
    conditions: List[str] = field(default_factory=list)  # labels to keep (EC, EO, task-rest, ...); empty = all
    files: List[str] = field(default_factory=list)       # explicit recordings (relative to data_path); wins over subjects
    subjects: List[str] = field(default_factory=list)   # explicit selection; empty = by max_subjects
    max_subjects: int = 3                     # 0 = all

    # ── preprocessing ───────────────────────────────────────────────
    target_sfreq: float = 250.0
    lowpass_hz: float = 40.0
    highpass_hz: float = 1.0
    preprocessing_mode: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PREPROCESSING_MODE))
    line_noise_threshold: float = 3.0
    reject_epoch_uv: Optional[float] = None   # absolute-peak criterion in µV
    epoch_duration: float = 2.0

    # ── processing scale (single-channel features) ──────────────────
    max_epochs: int = 5                       # 0 = all epochs
    max_channels: int = 10                    # 0 = all channels
    channels: List[str] = field(default_factory=list)   # explicit channel names; overrides max_channels
    channel_mode: str = "common"              # "common" = intersection of healthy channels over all recordings
    channel_check_signal: bool = True         # also drop flat / non-finite channels (reads the data once more)

    # ── measures ────────────────────────────────────────────────────
    enabled_single: List[str] = field(default_factory=lambda: list(DEFAULT_SINGLE_CHANNEL))
    enabled_connectivity: List[str] = field(default_factory=lambda: list(DEFAULT_CONNECTIVITY))
    enabled_graph: List[str] = field(default_factory=lambda: list(DEFAULT_GRAPH))

    # ── connectivity / graph options ────────────────────────────────
    conn_fmin: float = 8.0
    conn_fmax: float = 13.0
    plv_mode: str = PLV_WITHIN_EPOCH
    conn_summaries: bool = False              # 1.16.0: extra regional / max columns per connectivity method
    graph_source: str = "auto"
    csd: bool = False                         # Update 9: spherical-spline current source density before all measures (needs electrode positions)
    ica: bool = False                         # Update 15: remove eye (blink) components with ICA after re-referencing; off = unchanged
    ica_variance: float = 0.99                # components = as many as explain this share of the variance
    ica_frontal_ratio: float = 2.5            # eye component: frontal weights this many times the average weight ...
    ica_kurtosis: float = 5.0                 # ... and a spiky time course (excess kurtosis at least this)
    ica_max_remove: int = 2                   # never remove more components than this
    asr: bool = False                         # 1.14.0: repair short high-amplitude bursts (Artifact Subspace Reconstruction) before ICA; off = unchanged
    asr_cutoff: float = 20.0                  # standard deviations above the clean reference (clean_rawdata default 20; smaller = stronger)
    asr_max_removed: float = 0.66             # at most this share of the components of a window may be rebuilt
    graph_threshold_pct: float = 80.0         # keep edges at/above this percentile; 0 = no thresholding (full weighted graph)

    # ── execution / output ──────────────────────────────────────────
    n_workers: int = 1
    resume: bool = True
    save_epoch_level: bool = True
    save_matrices: bool = False

    # ── serialisation ───────────────────────────────────────────────
    def to_dict(self) -> dict:
        return copy.deepcopy(asdict(self))

    @classmethod
    def from_dict(cls, d: dict) -> "PipelineConfig":
        known = {f.name for f in fields(cls)}
        d = dict(d or {})
        if "condition" in d and "conditions" not in d:          # settings saved by earlier versions
            d["conditions"] = [d["condition"]] if d["condition"] else []
        clean = {k: v for k, v in d.items() if k in known}
        cfg = cls(**clean)
        mode = dict(DEFAULT_PREPROCESSING_MODE)
        mode.update(cfg.preprocessing_mode or {})
        cfg.preprocessing_mode = mode
        return cfg

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path: str) -> "PipelineConfig":
        with open(path, "r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def fingerprint(self) -> str:
        """Hash of everything that changes per-subject results (used by resume)."""
        d = {k: v for k, v in self.to_dict().items() if k not in _NON_RESULT_FIELDS
             and not (k in _NEW_FIELD_DEFAULTS and v == _NEW_FIELD_DEFAULTS[k])}
        for k in ("enabled_single", "enabled_connectivity", "enabled_graph", "channels"):
            d[k] = sorted(d[k]) if k != "channels" else list(d[k])
        d["_preproc_order"] = PREPROC_ORDER_VERSION      # a different step order gives different data
        if "imcoh_mne" in self.enabled_connectivity:
            d["_imcoh_columns"] = 2          # 1.16.0 added Imaginary_Coherence_abs: older parts are recomputed on resume
        if self.csd:
            d["_csd_version"] = CSD_VERSION
        if self.asr:
            from .asr import ASR_VERSION
            d["_asr_version"] = ASR_VERSION
        if self.ica:
            from .ica import ICA_VERSION
            d["_ica_version"] = ICA_VERSION
        else:                                            # the ICA settings mean nothing while ICA is off
            for k in [k for k in d if k.startswith("ica")]:
                d.pop(k)
        if not self.asr:
            for k in [k for k in d if k.startswith("asr")]:
                d.pop(k)
        blob = json.dumps(d, sort_keys=True, default=str)
        return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]

    # ── validation ──────────────────────────────────────────────────
    def validate(self) -> List[str]:
        """Return a list of human-readable problems (empty = OK)."""
        errs: List[str] = []
        if not self.data_path:
            errs.append("Dataset folder is not set.")
        if not self.output_dir:
            errs.append("Output folder is not set.")
        if self.epoch_duration <= 0:
            errs.append("Epoch duration must be > 0 s.")
        if self.target_sfreq <= 0:
            errs.append("Target sampling rate must be > 0 Hz.")
        if self.highpass_hz < 0 or self.lowpass_hz <= self.highpass_hz:
            errs.append("Band-pass: low-cut must be >= 0 and smaller than high-cut.")
        if self.lowpass_hz >= self.target_sfreq / 2 and \
                self.preprocessing_mode.get("resample") != "skip":
            errs.append("High-cut must be below the Nyquist frequency of the target sampling rate.")
        if self.asr:
            if self.preprocessing_mode.get("bandpass") != "skip" and self.highpass_hz < 0.5:
                errs.append("ASR needs data high-passed at 0.5 Hz or more: raise the high-pass (or skip the band-pass step if your "
                            "files are already filtered that way).")
            if not 5.0 <= self.asr_cutoff <= 100.0:
                errs.append("ASR cutoff must be between 5 and 100 standard deviations (the usual range is 10-30).")
            if not 0.1 <= self.asr_max_removed <= 0.9:
                errs.append("ASR: the share of components that may be rebuilt must be between 0.1 and 0.9.")
        if self.ica:
            if self.preprocessing_mode.get("bandpass") != "skip" and self.highpass_hz < 1.0:
                errs.append("ICA needs data high-passed at 1 Hz or more: raise the high-pass to 1 Hz (or skip the band-pass step "
                            "if your files are already filtered that way).")
            if not 0.5 <= self.ica_variance < 1.0:
                errs.append("ICA variance share must be between 0.5 and 0.999.")
            if self.ica_max_remove < 1:
                errs.append("ICA: the maximum number of removed components must be at least 1.")
        if self.conn_fmin <= 0 or self.conn_fmax <= self.conn_fmin:
            errs.append("Connectivity band: start must be > 0 and smaller than end.")
        if self.conn_fmax >= self.target_sfreq / 2:
            errs.append("Connectivity band end must be below the Nyquist frequency.")
        if not 0 <= self.graph_threshold_pct < 100:
            errs.append("Graph threshold percentile must be in [0, 100).")
        if self.channel_mode not in CHANNEL_MODES:
            errs.append(f"Unknown channel mode: {self.channel_mode}")
        if self.plv_mode not in PLV_MODES:
            errs.append(f"Unknown PLV mode: {self.plv_mode}")
        if self.graph_source not in GRAPH_SOURCES:
            errs.append(f"Unknown graph source: {self.graph_source}")
        if self.reject_epoch_uv is not None and self.reject_epoch_uv <= 0:
            errs.append("Epoch rejection threshold must be > 0 µV.")
        if self.n_workers < 1:
            errs.append("Number of workers must be >= 1.")
        if not (self.enabled_single or self.enabled_connectivity):
            errs.append("Select at least one measure.")
        for step, mode in self.preprocessing_mode.items():
            if step in PREPROCESSING_CHOICES and mode not in PREPROCESSING_CHOICES[step]:
                errs.append(f"Preprocessing step '{step}' has invalid mode '{mode}'.")
        return errs
